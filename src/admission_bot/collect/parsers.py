"""Turn fetched pages / feeds into candidate links. Pure functions, no I/O."""

import json
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from html import unescape
from time import struct_time
from typing import Any
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

import feedparser
from selectolax.lexbor import LexborHTMLParser, LexborNode

from admission_bot.text import (
    EN_MONTHS,
    has_date,
    is_menu_label,
    looks_admission_related,
    matches_any,
    normalize,
    strip_nul,
)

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


def without_title_filters(cfg: dict[str, Any], *, paper: bool) -> dict[str, Any]:
    """The same source read without judging titles, to see what the filters leave out.

    A paper keeps its required words: otherwise every headline of the day would count as left out.
    """
    drop = ("exclude_keywords",) if paper else ("exclude_keywords", "include_keywords", "require_keywords")
    return {k: v for k, v in cfg.items() if k not in drop} | {"all_titles": True}


def _date_from_url(url: str) -> datetime | None:
    m = _PUB_DATE_RE.search(url)
    if not m:
        return None
    day, month, year = (int(g) for g in m.groups())
    try:
        return datetime(year, month, day, tzinfo=_DHAKA)
    except ValueError:
        return None


_ROW_LABELS = frozenset(
    {"view", "view notice", "download", "pdf", "details", "open", "দেখুন", "ডাউনলোড", "বিস্তারিত"}
)
_ROW_MONTHS = "|".join(m[:3] for m in EN_MONTHS)
_ROW_DATE_RES = (
    re.compile(rf"(?P<m>{_ROW_MONTHS})[a-z]*\.? (?P<d>\d{{1,2}}), (?P<y>20\d{{2}})"),
    re.compile(rf"\b(?P<d>\d{{1,2}}) (?P<m>{_ROW_MONTHS})[a-z]*\.?,? (?P<y>(?:20)?\d{{2}})\b"),
)


def _row_of(a: LexborNode) -> LexborNode | None:
    """The table row or list item around a bare "Download" link."""
    node = a.parent
    for _ in range(4):
        if node is None:
            return None
        rest = " ".join(node.text(separator=" ").split()).removesuffix(
            " ".join(a.text(separator=" ").split())
        )
        if node.tag != "td" and len(rest.strip()) >= 12:
            return node
        node = node.parent
    return None


def _row_title(row: LexborNode, link_text: str) -> str:
    """The longest cell of the row: number, date and status cells are all shorter than the title."""
    cells = [" ".join(c.text(separator=" ").split()) for c in row.iter(include_text=False)]
    return max((c for c in cells if c != link_text), key=len, default="")


def _row_date(row: LexborNode) -> datetime | None:
    stamp = row.css_first("time[datetime]")
    if stamp is not None and (found := _json_date(stamp.attributes.get("datetime"))):
        return found
    text = normalize(row.text(separator=" "))
    for pattern in _ROW_DATE_RES:
        if m := pattern.search(text):
            month = _ROW_MONTHS.split("|").index(m["m"]) + 1
            try:
                return datetime(int(m["y"]) % 100 + 2000, month, int(m["d"]), tzinfo=_DHAKA)
            except ValueError:
                return None
    return None


def html_has_links(html: str) -> bool:
    """True if the page has any anchor at all (before any filtering)."""
    return LexborHTMLParser(html).css_first("a[href]") is not None


def parse_html_links(html: str, base_url: str, cfg: dict[str, Any]) -> list[FoundLink]:
    """Links of an HTML listing page. Same URL appearing twice (icon + text anchor) is merged.

    With none of link_contains / include_keywords / require_keywords configured, only links whose
    title looks admission-related are kept (so a whole homepage is not ingested).
    A bare "View" or "Download" link takes the title and date of its table row or list item.
    """
    link_contains = cfg.get("link_contains")
    unfiltered = not (
        link_contains or cfg.get("all_titles") or cfg.get("include_keywords") or cfg.get("require_keywords")
    )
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
        published = _date_from_url(url)
        if title.lower().strip(" »›>") in _ROW_LABELS and (row := _row_of(a)) is not None:
            title, published = _row_title(row, title) or title, published or _row_date(row)
        found[url] = FoundLink(url=strip_nul(url), title=strip_nul(title), published_at=published)
    out = []
    for link in found.values():
        if not link.title or is_menu_label(link.title):
            continue
        if unfiltered and not looks_admission_related(link.title):
            continue
        if _passes_keywords(link.title, cfg):
            out.append(link)
    return out


def _entry_date(entry: Any) -> datetime | None:
    parsed: struct_time | None = entry.get("published_parsed") or entry.get("updated_parsed")
    return datetime(*parsed[:6], tzinfo=UTC) if parsed else None


_SITEMAP = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
_NEWS = "{http://www.google.com/schemas/sitemap-news/0.9}"


def _is_sitemap(content: bytes) -> bool:
    return b"<urlset" in content[:2000]


def _news_sitemap(content: bytes) -> list[FoundLink]:
    """Headlines of a Google News sitemap: the papers' own list of the last two days, newest first."""
    try:
        text = content.decode("utf-8-sig")  # any other encoding could hide what the next line looks for
        if "<!DOCTYPE" in text or "<!ENTITY" in text:  # no paper needs one; entities can fill the memory
            return []
        root = ET.fromstring(text)
    except (ET.ParseError, UnicodeDecodeError):
        return []
    out = []
    for item in root.iter(f"{_SITEMAP}url"):
        url = strip_nul((item.findtext(f"{_SITEMAP}loc") or "").strip())
        title = strip_nul(" ".join((item.findtext(f"{_NEWS}news/{_NEWS}title") or "").split()))
        if url and title:
            published = _json_date(item.findtext(f"{_NEWS}news/{_NEWS}publication_date"))
            out.append(FoundLink(url=url, title=title, published_at=published))
    return out


def rss_has_entries(content: bytes) -> bool:
    return bool(_news_sitemap(content) if _is_sitemap(content) else feedparser.parse(content).entries)


def parse_rss(content: bytes, cfg: dict[str, Any]) -> list[FoundLink]:
    if _is_sitemap(content):
        return [x for x in _news_sitemap(content) if _passes_keywords(x.title, cfg)]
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


@dataclass
class WatchBlock:
    """One piece of news on a watched page: the changed lines that belong together."""

    title: str
    text: str
    lines: list[str]  # the new lines it was made from


_LABEL_REACH = 3  # a date belongs to a label at most this many lines above it
_SHORT_LINE = 70  # rows of a schedule table are shorter, sentences of an announcement longer


def page_watch_diff(
    html: str, previous_lines: list[str], cfg: dict[str, Any] | None = None
) -> tuple[list[WatchBlock], list[str]]:
    """(new pieces of news that pass the keyword filters, all current lines).

    A date often stands in its own cell under its label, so a new date is read together with the nearest
    admission line above it; neighbouring rows of one schedule become one piece.
    """
    current = page_lines(html)
    prev = {normalize(line) for line in previous_lines}
    blocks: list[WatchBlock] = []
    label_at = last_at = -1  # last admission line seen; last line put into the open block
    label_used = -1
    for i, line in enumerate(current):
        is_label = looks_admission_related(line) and not is_menu_label(line)
        is_new = normalize(line) not in prev
        if is_label:
            label_at = i
        if not is_new:
            continue
        near = blocks and i - last_at <= _LABEL_REACH
        if is_label:
            row = (
                near
                and len(line) < _SHORT_LINE
                and has_date(blocks[-1].text)
                and len(blocks[-1].title) < _SHORT_LINE
            )
            if row:
                blocks[-1].text += f"\n{line}"
                blocks[-1].lines.append(line)
            else:
                blocks.append(WatchBlock(line, line, [line]))
            label_used = last_at = i
        elif label_at >= 0 and i - label_at <= _LABEL_REACH and has_date(line):
            label = current[label_at]
            if label_used != label_at:  # "18-12-2026 to 31-12-2026" with only the end new: keep the start
                label = "\n".join([label, *(x for x in current[label_at + 1 : i] if has_date(x))])
            if label_used == label_at and blocks:
                blocks[-1].text += f"\n{line}"
                blocks[-1].lines.append(line)
            elif near and len(current[label_at]) < _SHORT_LINE:
                blocks[-1].text += f"\n{label}\n{line}"
                blocks[-1].lines.append(line)
            else:
                blocks.append(WatchBlock(f"{current[label_at]}: {line}", f"{label}\n{line}", [line]))
            label_used, last_at = label_at, i
    return [b for b in blocks if _passes_keywords(b.text, cfg or {})], current
