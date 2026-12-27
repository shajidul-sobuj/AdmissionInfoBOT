"""Collector worker: sources -> candidate links -> `Document` rows (status new -> fetched | error)."""

import hashlib
import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
from PIL import Image
from pypdf import PdfReader
from selectolax.lexbor import LexborHTMLParser
from sqlalchemy import select
from sqlalchemy.orm import Session

from admission_bot.collect.http import make_http_client
from admission_bot.collect.parsers import (
    FoundLink,
    WatchBlock,
    embedded_file,
    html_has_links,
    page_lines,
    page_watch_diff,
    parse_html_links,
    parse_json_links,
    parse_rss,
    rss_has_entries,
    without_title_filters,
)
from admission_bot.config import Settings
from admission_bot.db.models import AppSetting, Document, Post, Source
from admission_bot.storage import Storage
from admission_bot.text import (
    MIN_HEADING_CHARS,
    TITLE_ONLY,
    content_hash,
    html_escape,
    is_office_notice,
    normalize,
    strip_nul,
    to_bn_digits,
)

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
PDF_PAGES = 5
MAX_IMAGE_PIXELS = 16_000_000  # what we decode at once (about 64 MB); the free server has 512 MB
IMAGE_BOX = (2500, 3500)  # an A4 page at 300 dpi, plenty for the AI to read
IMAGE_MAGIC = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")
FRESH_DAYS = 7  # a notice dated within this many days is news even when its source is new
OLD_NOTICE_DAYS = 45  # an API notice older than this is history, even when first seen today
MAX_TEXT_CHARS = 50_000
MAX_TITLE_CHARS = 300
COLLECT_DEADLINE_SECONDS = 8 * 60.0
PAGE_WATCH_BURST_LIMIT = 15
LEFT_OUT_BURST_LIMIT = 15  # more new headings at once is a new page layout, not news
MAX_SEEN_HEADINGS = 1500


class ChallengePage(Exception):
    """The site answered with a robot check. We never try to pass it; a later run may be let in."""


_CHALLENGE_RE = re.compile(
    r"request is being verified|checking your browser|verify(ing)? (that )?you are (a )?human"
    r"|just a moment\.\.\.|enable javascript and cookies to continue",
    re.IGNORECASE,
)


def _is_challenge(content: bytes) -> bool:
    if len(content) > 100_000 or content.startswith(b"%PDF-"):
        return False
    text = content.decode("utf-8", errors="replace")
    return bool(_CHALLENGE_RE.search(text)) and len(page_lines(text)) <= 5


class NoLinksError(Exception):
    pass


def extract_pdf_text(data: bytes) -> str:
    """Text of the first pages, capped at MAX_TEXT_CHARS; "" for scanned / unreadable PDFs."""
    parts: list[str] = []
    total = 0
    try:
        for page in PdfReader(BytesIO(data)).pages[:PDF_PAGES]:
            text = (page.extract_text() or "").strip()
            if text:
                parts.append(text)
                total += len(text)
            if total >= MAX_TEXT_CHARS:
                break
    except Exception:
        log.warning("pdf text extraction failed", exc_info=True)
        return ""
    return "\n".join(parts)[:MAX_TEXT_CHARS]


def extract_html_text(html: str) -> str:
    tree = LexborHTMLParser(html)
    tree.strip_tags(["script", "style", "noscript", "template", "svg"])
    root = tree.css_first("article") or tree.css_first("main") or tree.body or tree.root
    if root is None:
        return ""
    return root.text(separator="\n", strip=True)[:MAX_TEXT_CHARS]


class DownloadTooLarge(Exception):
    pass


class RedirectBlocked(Exception):
    pass


MAX_REDIRECTS = 5


def _get_capped(
    client: httpx.Client, url: str, settings: Settings, source_url: str, cfg: dict[str, Any]
) -> tuple[bytes, httpx.Response]:
    """GET with streaming; aborts once the decompressed body exceeds settings.max_download_bytes.

    Redirects are followed manually (max 5 hops); every hop must pass host_allowed, so an offsite
    host is never requested.
    """
    limit = settings.max_download_bytes
    for _ in range(MAX_REDIRECTS + 1):
        with client.stream("GET", url, follow_redirects=False) as resp:
            if resp.is_redirect and resp.headers.get("location"):
                url = urljoin(str(resp.url), resp.headers["location"])
                if resp.url.scheme == "https" and not url.startswith("https://"):
                    raise RedirectBlocked("redirect from https to http")  # anyone could answer there
                if not host_allowed(url, source_url, cfg):
                    raise RedirectBlocked(f"redirect to disallowed host: {urlsplit(url).hostname}")
                continue
            if resp.status_code not in cfg.get("accept_statuses", ()):
                resp.raise_for_status()
            buf = bytearray()
            for chunk in resp.iter_bytes():
                buf += chunk
                if len(buf) > limit:
                    raise DownloadTooLarge(f"download exceeds {limit} bytes: {url}")
            if _is_challenge(bytes(buf)):
                raise ChallengePage(f"robot check instead of the page: {url}")
            return bytes(buf), resp
    raise RedirectBlocked(f"too many redirects (> {MAX_REDIRECTS})")


def _decode(content: bytes, resp: httpx.Response) -> str:
    return content.decode(resp.charset_encoding or "utf-8", errors="replace")


def _is_pdf(url: str, resp: httpx.Response, content: bytes) -> bool:
    ctype = resp.headers.get("content-type", "").lower()
    return "pdf" in ctype or urlsplit(url).path.lower().endswith(".pdf") or content[:5] == b"%PDF-"


_DRIVE_FILE_RE = re.compile(r"https://drive\.google\.com/file/d/([\w-]+)")


def _download_url(url: str) -> str:
    """A Google Drive "view" link opens a viewer page; the file itself is at the download address."""
    m = _DRIVE_FILE_RE.match(url)
    return f"https://drive.google.com/uc?export=download&id={m.group(1)}" if m else url


def _image_to_pdf(data: bytes) -> bytes:
    """Scanned notices published as pictures: the AI providers and the storage bucket take PDFs."""
    out = BytesIO()
    with Image.open(BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as img:
        # Before any decoding: some JPEG layouts are buffered at full size even when shrunk by draft().
        if img.width * img.height > MAX_IMAGE_PIXELS:
            raise DownloadTooLarge(f"image is {img.width}x{img.height}")
        img.draft("RGB", IMAGE_BOX)  # JPEG only: decodes large scans at reduced size
        img.thumbnail(IMAGE_BOX)
        (img if img.mode == "RGB" else img.convert("RGB")).save(out, "PDF")
    return out.getvalue()


def _fetch_body(doc: Document, client: httpx.Client, storage: Storage, settings: Settings) -> None:
    cfg = doc.source.parser_config or {}
    url = _download_url(doc.url)
    content, resp = _get_capped(client, url, settings, doc.source.url, cfg)
    ctype = resp.headers.get("content-type", "").lower()
    if url != doc.url and "html" in ctype:
        raise ValueError("Google Drive returned a page instead of the file")
    if cfg.get("page_file") and "html" in ctype:  # the page is only a frame around the notice's PDF
        file_url = embedded_file(_decode(content, resp), str(resp.url), cfg["page_file"])
        if file_url and resp.url.scheme == "https":
            file_url = re.sub(r"^http://", "https://", file_url)
        if file_url and host_allowed(file_url, doc.source.url, cfg):
            content, resp = _get_capped(client, file_url, settings, doc.source.url, cfg)
            ctype = resp.headers.get("content-type", "").lower()
    is_image = ctype.startswith("image/") or content.startswith(IMAGE_MAGIC)
    if is_image:
        content = _image_to_pdf(content)
    if _is_pdf(doc.url, resp, content):
        doc.storage_path = storage.put(f"{doc.source_id}/{doc.content_hash}.pdf", content, "application/pdf")
        doc.text = "" if is_image else strip_nul(extract_pdf_text(content))
    else:
        doc.text = strip_nul(extract_html_text(_decode(content, resp)))


def _registrable(host: str) -> str:
    labels = host.lower().rstrip(".").split(".")
    second_level = {"ac", "gov", "com", "edu", "org", "net", "co", "mil"}
    n = 3 if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in second_level else 2
    return ".".join(labels[-n:])


def host_allowed(url: str, source_url: str, cfg: dict[str, Any]) -> bool:
    """http(s) only; host must be the source's host, share its registrable domain, or be allow-listed."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    host, source_host = parts.hostname.lower(), (urlsplit(source_url).hostname or "").lower()
    if host == source_host or host in {h.lower() for h in cfg.get("allowed_hosts") or []}:
        return True
    return bool(source_host) and _registrable(host) == _registrable(source_host)


def _attempt_body(
    session: Session, doc: Document, client: httpx.Client, storage: Storage, settings: Settings, now: datetime
) -> None:
    """One body-fetch attempt in its own savepoint: status becomes fetched, or error (retried later).

    The attempt is counted and flushed first, so it survives a failure (including a DB error) that
    rolls back only this document's savepoint.
    """
    doc.attempts = (doc.attempts or 0) + 1
    session.flush()
    try:
        with session.begin_nested():
            _fetch_body(doc, client, storage, settings)
            doc.status, doc.error, doc.fetched_at = "fetched", None, now
            session.flush()
    except Exception as e:  # one bad document must not fail the source
        doc.status, doc.error = "error", strip_nul(_describe(e))


def _json_has_items(content: bytes, cfg: dict[str, Any]) -> bool:
    try:
        data = json.loads(content)
    except ValueError:
        return False
    items = data.get(cfg["json_items"]) if isinstance(data, dict) else data
    return isinstance(items, list) and bool(items)


@dataclass
class WatchLink(FoundLink):
    text: str = ""
    lines: list[str] = field(default_factory=list)


def _discover(
    source: Source,
    client: httpx.Client,
    session: Session,
    settings: Settings,
    everything: list[FoundLink] | None = None,
) -> tuple[list[FoundLink], list[str] | None]:
    """Candidate links of a source; for page_watch also the full current lines to persist after success.

    `everything`, when given, receives every heading, also those whose title says nothing about admission.
    """
    cfg = source.parser_config or {}
    open_cfg = without_title_filters(cfg, paper=source.kind == "rss")

    def note_all(parse: Callable[..., list[FoundLink]], *args: Any) -> None:
        if everything is None:
            return
        try:
            everything.extend(parse(*args))
        except Exception as e:  # noqa: BLE001 - an extra list must not cost the real notices
            log.warning("could not list all headings of source %s: %s", source.id, type(e).__name__)

    content, resp = _get_capped(
        client, source.url, settings, source.url, {"accept_statuses": cfg.get("accept_statuses", ())}
    )
    if source.kind == "rss":
        if not rss_has_entries(content):
            raise NoLinksError("feed has no entries")
        note_all(parse_rss, content, open_cfg)
        return parse_rss(content, cfg), None
    if cfg.get("json_items"):  # notice board served as a JSON API (JavaScript portals)

        def allowed(url: str) -> bool:
            return host_allowed(url, source.url, cfg)

        links = parse_json_links(content, source.url, cfg, allowed)
        note_all(parse_json_links, content, source.url, open_cfg, allowed)
        links.sort(key=lambda x: x.published_at or datetime.max.replace(tzinfo=UTC), reverse=True)
        if not links and not _json_has_items(content, cfg):
            raise NoLinksError("JSON API returned no items (format may have changed)")
        return links, None
    html = _decode(content, resp)
    if source.kind == "page_watch":
        state = session.get(AppSetting, f"page_watch:{source.id}")
        new, current = page_watch_diff(html, list(state.value) if state else [], cfg)
        if not current:
            raise NoLinksError("page has no text")
        if state and len(state.value) >= 10 and len(current) <= 2:  # an error page; keep what we know
            raise NoLinksError("page is almost empty")
        if new and not source.baseline_done:  # the page as it stands is one text to read, not many news
            lines = [line for b in new for line in b.lines]
            new = [WatchBlock(source.name, "\n".join(b.text for b in new), lines)]
        page_url = cfg.get("page_url") or source.url  # what readers open, when we read a bare data file
        note_all(lambda: [FoundLink(page_url, line) for line in current])
        links = [
            WatchLink(
                f"{page_url}#{hashlib.sha256(b.text.encode()).hexdigest()[:12]}",
                b.title[:MAX_TITLE_CHARS],
                None,
                b.text,
                b.lines,
            )
            for b in new
        ]
        return links, current
    if not html_has_links(html):
        raise NoLinksError("page has no links (layout may have changed)")
    # Links all filtered out by keywords is a healthy run, not a failure.
    note_all(parse_html_links, html, source.url, open_cfg)
    return parse_html_links(html, source.url, cfg), None


def _keep_left_out(
    session: Session, source: Source, headings: list[FoundLink], kept: set[str], now: datetime
) -> None:
    """Record new headings the title filters dropped, so the admin can still ask for a post about one.

    `headings` is all the page shows, `kept` the titles and lines that became notices. The first look at a
    source only remembers what is there. Only the title and address are stored.
    """
    if source.kind != "page_watch":
        cfg = source.parser_config or {}
        headings = [x for x in headings if host_allowed(x.url, source.url, cfg)]
    found: dict[str, FoundLink] = {}
    for x in headings:
        if len(x.title) < MIN_HEADING_CHARS or len(x.title.split()) < 3 or is_office_notice(x.title):
            continue
        # "3 hours ago", a visitor counter: changed digits alone do not make a heading new.
        title = re.sub(r"\d+", "#", normalize(x.title))
        found.setdefault(content_hash(x.url, title)[:16], x)
    state = session.get(AppSetting, f"left_out:{source.id}")
    seen = list(state.value) if state else []
    known = set(seen)
    limit = max(MAX_SEEN_HEADINGS, len(found))  # never forget what the page still shows
    fresh = [x for key, x in found.items() if key not in known and x.title not in kept]
    if state is None:
        session.add(AppSetting(key=f"left_out:{source.id}", value=list(found)))
        return
    if found.keys() - known:
        state.value = list(dict.fromkeys([*found, *seen]))[:limit]
    if len(fresh) > LEFT_OUT_BURST_LIMIT:
        return
    for x in fresh:
        chash = content_hash(x.url, x.title)
        if session.scalar(select(Document.id).where(Document.content_hash == chash)):
            continue
        is_line = source.kind == "page_watch"  # the line is all there is to read
        session.add(
            Document(
                source_id=source.id, institution_id=source.institution_id, url=x.url,
                title=x.title[:MAX_TITLE_CHARS], published_at=x.published_at, content_hash=chash,
                tier=source.tier, status="irrelevant", error=TITLE_ONLY, baseline=True,
                text=x.title if is_line else None, fetched_at=now if is_line else None,
            )
        )  # fmt: skip


def _collect_source(
    session: Session,
    source: Source,
    client: httpx.Client,
    storage: Storage,
    settings: Settings,
    now: datetime,
) -> tuple[int, int]:
    everything: list[FoundLink] = []
    links, watch_lines = _discover(source, client, session, settings, everything)
    kept = {t for x in links for t in (x.title, *getattr(x, "lines", ()))}
    if source.kind != "page_watch":  # off-site / non-http links are skipped, never fetched
        links = [x for x in links if host_allowed(x.url, source.url, source.parser_config or {})]
    baseline = not source.baseline_done
    alerts = 0
    overflow_norm: set[str] = set()
    if source.kind == "page_watch":
        if source.baseline_done and len(links) > PAGE_WATCH_BURST_LIMIT:
            baseline = True
            session.add(
                Post(
                    kind="alert",
                    status="scheduled",
                    scheduled_for=now,
                    priority_level="urgent",
                    reason="page_watch_layout_change",
                    text=(
                        f"⚠️ <b>{html_escape(source.name)}</b>: একবারে {to_bn_digits(len(links))}টি নতুন লেখা "
                        "দেখা গেছে, সম্ভবত সাইটের পাতা বদলেছে। এগুলো পুরোনো হিসেবে রাখা হয়েছে, পোস্ট হবে না। "
                        f"নতুন কোনো নোটিশ আছে কিনা একবার দেখে নিন: {html_escape(source.url)}"
                    ),
                )
            )
            alerts += 1
        if not baseline and len(links) > settings.max_items_per_source:
            overflow_norm = {
                normalize(line) for x in links[settings.max_items_per_source :] for line in x.lines
            }
    links = links[: settings.max_items_per_source]
    new_docs = 0
    retry = session.scalars(
        select(Document)
        .where(Document.source_id == source.id, Document.status == "error", Document.attempts < MAX_ATTEMPTS)
        .order_by(Document.id)
        .limit(settings.max_items_per_source)
    ).all()
    for doc in retry:
        _attempt_body(session, doc, client, storage, settings, now)
    fresh_after = now - timedelta(days=FRESH_DAYS)
    old_before = now - timedelta(days=OLD_NOTICE_DAYS)
    is_api = bool((source.parser_config or {}).get("json_items"))
    for link in links:
        chash = content_hash(link.url, link.title)
        doc = session.scalar(select(Document).where(Document.content_hash == chash))
        if doc and not (doc.status == "irrelevant" and doc.error == TITLE_ONLY):
            continue
        is_old = (baseline and not (link.published_at and link.published_at >= fresh_after)) or bool(
            is_api and link.published_at and link.published_at < old_before
        )
        if doc:  # left out by its title before, wanted now (another source, or a changed filter)
            doc.source_id, doc.institution_id, doc.tier = source.id, source.institution_id, source.tier
            doc.status, doc.error, doc.baseline, doc.created_at = "new", None, is_old, now
        else:
            doc = Document(
                source_id=source.id, institution_id=source.institution_id, url=strip_nul(link.url),
                title=strip_nul(link.title), published_at=link.published_at, content_hash=chash,
                tier=source.tier, status="new", baseline=is_old,
            )  # fmt: skip
            session.add(doc)
        session.flush()
        new_docs += 1
        if source.kind == "page_watch":
            doc.text = strip_nul(link.text)[:MAX_TEXT_CHARS]
            doc.status, doc.fetched_at = "fetched", now
        else:
            _attempt_body(session, doc, client, storage, settings, now)
    if watch_lines is not None:
        # Leave overflow admission lines unseen so the next run picks them up.
        seen_lines = (
            [line for line in watch_lines if normalize(line) not in overflow_norm]
            if overflow_norm
            else watch_lines
        )
        state = session.get(AppSetting, f"page_watch:{source.id}")
        if state:
            state.value = seen_lines
        else:
            session.add(AppSetting(key=f"page_watch:{source.id}", value=seen_lines))
    try:
        with session.begin_nested():
            _keep_left_out(session, source, everything, kept, now)
    except Exception as e:  # noqa: BLE001 - an extra list must not cost the real notices
        log.warning("could not keep the left-out headings of source %s: %s", source.id, type(e).__name__)
    source.fail_count, source.last_error = 0, None
    source.last_checked_at = source.last_success_at = now
    source.baseline_done = True
    session.commit()
    return new_docs, alerts


def _describe(e: Exception) -> str:
    if isinstance(e, httpx.HTTPStatusError):
        return f"HTTP {e.response.status_code} for {e.request.url}"[:500]
    return f"{type(e).__name__}: {e}"[:500]


def _record_failure(session: Session, source_id: int, error: str, settings: Settings, now: datetime) -> bool:
    """Count the failure; queue an admin alert exactly when the threshold is reached."""
    clean_error = strip_nul(error)
    source = session.get(Source, source_id)
    source.fail_count += 1
    source.last_error, source.last_checked_at = clean_error, now
    # A robot check hits many sites at once and passes by itself; the report after each run lists them.
    is_check = clean_error.startswith(ChallengePage.__name__)
    alerted = source.fail_count == settings.source_fail_alert_threshold and not is_check
    if alerted:
        session.add(
            Post(
                kind="alert", status="scheduled", scheduled_for=now, reason="source_failure",
                text=(
                    f"⚠️ <b>{html_escape(source.name)}</b>: পরপর {to_bn_digits(source.fail_count)} বার "
                    f"সাইটটা পড়া যায়নি ({html_escape(source.url)})\n<code>{html_escape(clean_error)}</code>"
                ),
            )
        )  # fmt: skip
    session.commit()
    return alerted


def collect(
    session: Session,
    client: httpx.Client,
    storage: Storage,
    settings: Settings,
    now: datetime,
    *,
    deadline_seconds: float = COLLECT_DEADLINE_SECONDS,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    stats: dict[str, Any] = {"sources_ok": 0, "sources_failed": 0, "new_documents": 0, "alerts": 0}
    started = clock()
    insecure_client: httpx.Client | None = None
    try:
        for source_id in session.scalars(select(Source.id).where(Source.enabled).order_by(Source.id)).all():
            if clock() - started >= deadline_seconds:
                stats["deadline_hit"] = True
                log.warning(
                    "collector hit %ss deadline; stopping before source %s", deadline_seconds, source_id
                )
                break
            source = session.get(Source, source_id)
            use = client
            if (source.parser_config or {}).get("insecure_tls"):
                insecure_client = insecure_client or make_http_client(
                    settings, verify=False, resolver=getattr(client, "resolver", None)
                )
                use = insecure_client
            try:
                docs_added, src_alerts = _collect_source(session, source, use, storage, settings, now)
                stats["new_documents"] += docs_added
                stats["alerts"] += src_alerts
                stats["sources_ok"] += 1
            except Exception as e:
                session.rollback()
                err = strip_nul(_describe(e))
                log.warning("collector source %s failed: %s", source_id, err)
                stats["sources_failed"] += 1
                stats["alerts"] += _record_failure(session, source_id, err, settings, now)
    finally:
        if insecure_client:
            insecure_client.close()
    return stats
