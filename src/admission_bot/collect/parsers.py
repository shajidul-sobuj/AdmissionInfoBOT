"""Turn fetched pages / feeds into candidate links. Pure functions, no I/O."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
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


def page_watch_diff(html: str, previous_lines: list[str]) -> tuple[list[str], list[str]]:
    """(new admission-related lines, all current lines)."""
    current = page_lines(html)
    prev = {normalize(line) for line in previous_lines}
    new = [line for line in current if normalize(line) not in prev and looks_admission_related(line)]
    return new, current
