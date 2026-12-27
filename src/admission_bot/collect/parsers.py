"""Turn fetched pages / feeds into candidate links. Pure functions, no I/O."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from html import unescape
from time import struct_time
from typing import Any
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

import feedparser
from selectolax.lexbor import LexborHTMLParser

from admission_bot.text import looks_admission_related, matches_any, normalize, strip_nul

_DHAKA = ZoneInfo("Asia/Dhaka")
_PUB_DATE_RE = re.compile(r"pub_date_(\d{2})(\d{2})(\d{4})")
MAX_WATCH_LINES = 2000
MIN_NOTICE_TEXT_CHARS = 200  # a shorter post body means the notice itself is an attached file


@dataclass
class FoundLink:
    url: str
    title: str
    published_at: datetime | None = None


def _passes_keywords(text: str, cfg: dict[str, Any]) -> bool:
    """include/require: each, when configured, needs at least one match; exclude vetoes."""
    if cfg.get("exclude_keywords") and matches_any(text, cfg["exclude_keywords"]):
        return False
    return all(not cfg.get(k) or matches_any(text, cfg[k]) for k in ("include_keywords", "require_keywords"))


def _date_from_url(url: str) -> datetime | None:
    m = _PUB_DATE_RE.search(url)
    if not m:
        return None
    day, month, year = (int(g) for g in m.groups())
    try:
        return datetime(year, month, day, tzinfo=_DHAKA)
    except ValueError:
        return None


def html_has_links(html: str) -> bool:
    """True if the page has any anchor at all (before any filtering)."""
    return LexborHTMLParser(html).css_first("a[href]") is not None


def parse_html_links(html: str, base_url: str, cfg: dict[str, Any]) -> list[FoundLink]:
    """Links of an HTML listing page. Same URL appearing twice (icon + text anchor) is merged.

    With none of link_contains / include_keywords / require_keywords configured, only links whose
    title looks admission-related are kept (so a whole homepage is not ingested).
    """
    link_contains = cfg.get("link_contains")
    unfiltered = not (link_contains or cfg.get("include_keywords") or cfg.get("require_keywords"))
    found: dict[str, FoundLink] = {}
    for a in LexborHTMLParser(html).css("a[href]"):
        href = (a.attributes.get("href") or "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        url = urljoin(base_url, href)
        if link_contains and link_contains not in urlsplit(url).path:
            continue
        title = " ".join((a.text(separator=" ") or "").split())
        if not title:
            img = a.css_first("img")
            title = " ".join(
                ((a.attributes.get("title") or (img.attributes.get("alt") if img else "")) or "").split()
            )
        if url in found:
            if not found[url].title and title:
                found[url].title = title
            continue
        found[url] = FoundLink(url=strip_nul(url), title=strip_nul(title), published_at=_date_from_url(url))
    out = []
    for link in found.values():
        if not link.title:
            continue
        if unfiltered and not looks_admission_related(link.title):
            continue
        if _passes_keywords(link.title, cfg):
            out.append(link)
    return out


def _entry_date(entry: Any) -> datetime | None:
    parsed: struct_time | None = entry.get("published_parsed") or entry.get("updated_parsed")
    return datetime(*parsed[:6], tzinfo=UTC) if parsed else None


def rss_has_entries(content: bytes) -> bool:
    return bool(feedparser.parse(content).entries)


def parse_rss(content: bytes, cfg: dict[str, Any]) -> list[FoundLink]:
    out = []
    for e in feedparser.parse(content).entries:
        url = strip_nul((e.get("link") or "").strip())
        title = strip_nul(" ".join((e.get("title") or "").split()))
        if not url or not title:
            continue
        if _passes_keywords(f"{title} {e.get('summary') or ''}", cfg):
            out.append(FoundLink(url=url, title=title, published_at=_entry_date(e)))
    return out


def _json_date(value: Any) -> datetime | None:
    """ISO date or datetime ('2026-12-22', '2026-12-21T16:34:10.000000Z'); a bare date is Dhaka local."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=_DHAKA)


def _first_str(item: dict[str, Any], keys: Any) -> str:
    for key in [keys] if isinstance(keys, str) else list(keys or []):
        val: Any = item
        for part in key.split("."):  # "title.rendered" reaches into nested objects (WordPress)
            val = val.get(part) if isinstance(val, dict) else None
        if isinstance(val, str) and val.strip():
            return val
    return ""


def _attached_file(html: str, post_url: str, allowed: Callable[[str], bool] | None) -> str | None:
    """The PDF (or else scanned image) of a post whose body has no real text of its own."""
    tree = LexborHTMLParser(html)
    root = tree.body or tree.root
    if root is None or len(root.text(strip=True)) >= MIN_NOTICE_TEXT_CHARS:
        return None
    tags = (("a", "href"), ("iframe", "src"), ("embed", "src"), ("object", "data"), ("img", "src"))
    urls: list[str] = []
    for tag, attr in tags:
        for node in tree.css(f"{tag}[{attr}]"):
            try:
                url = urljoin(post_url, (node.attributes.get(attr) or "").strip())
                if allowed is None or allowed(url):
                    urls.append(url)
            except ValueError:  # malformed link in the post
                continue
    for suffixes in ((".pdf",), (".jpg", ".jpeg", ".png", ".webp")):
        for url in urls:
            if urlsplit(url).path.lower().endswith(suffixes):
                return url
    return None


def parse_json_links(
    content: bytes | str,
    base_url: str,
    cfg: dict[str, Any],
    allowed: Callable[[str], bool] | None = None,
) -> list[FoundLink]:
    """Notice links from a JSON API (portals whose notice board is a JavaScript app).

    cfg: json_items = top-level key holding the list; json_title / json_url = key or list of keys
    (first non-empty wins; dots reach into nested objects); json_date = key with an ISO date;
    json_base = folder the addresses are relative to, when that is not the API's own address;
    json_file = key holding the post's HTML, whose attached file replaces the link
    when `allowed` accepts its address.
    Keyword filters apply as for HTML.
    """
    try:
        data = json.loads(content)
    except ValueError:
        return []
    items = data.get(cfg.get("json_items", "data")) if isinstance(data, dict) else data
    if not isinstance(items, list):
        return []
    out: list[FoundLink] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = strip_nul(" ".join(unescape(_first_str(item, cfg.get("json_title", "title"))).split()))
        href = _first_str(item, cfg.get("json_url", "url")).strip()
        if not title or not href or not _passes_keywords(title, cfg):
            continue
        try:
            url = urljoin(cfg.get("json_base") or base_url, href)
        except ValueError:
            continue
        if cfg.get("json_file"):
            url = _attached_file(_first_str(item, cfg["json_file"]), url, allowed) or url
        published = _json_date(item.get(cfg.get("json_date", "")))
        out.append(FoundLink(strip_nul(url), title, published))
    return out


def page_lines(html: str) -> list[str]:
    """Visible text lines of a page (scripts/styles removed), de-duplicated, order preserved."""
    tree = LexborHTMLParser(html)
    tree.strip_tags(["script", "style", "noscript", "template", "svg"])
    root = tree.body or tree.root
    if root is None:
        return []
    seen: dict[str, None] = {}
    for raw in root.text(separator="\n", strip=True).split("\n"):
        line = strip_nul(" ".join(raw.split()))
        if len(line) >= 8:
            seen.setdefault(line, None)
    return list(seen)[:MAX_WATCH_LINES]


def embedded_file(html: str, page_url: str, path_part: str) -> str | None:
    """Address of the PDF shown inside a notice page: the first one whose address contains `path_part`."""
    for node in LexborHTMLParser(html).css("iframe[src], embed[src], object[data], a[href]"):
        attrs = node.attributes
        try:
            link = attrs.get("src") or attrs.get("data") or attrs.get("href") or ""
            url = urljoin(page_url, link.strip())
            path = urlsplit(url).path
        except ValueError:  # malformed link in the page
            continue
        if path_part in path and path.lower().endswith(".pdf"):
            return url
    return None


def page_watch_diff(
    html: str, previous_lines: list[str], cfg: dict[str, Any] | None = None
) -> tuple[list[str], list[str]]:
    """(new admission-related lines that pass the keyword filters, all current lines)."""
    current = page_lines(html)
    prev = {normalize(line) for line in previous_lines}
    new = [
        line
        for line in current
        if normalize(line) not in prev and looks_admission_related(line) and _passes_keywords(line, cfg or {})
    ]
    return new, current
