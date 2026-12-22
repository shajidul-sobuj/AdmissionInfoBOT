"""Bangla HTML post rendering for Telegram (spec §10)."""

import re
from datetime import date
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

from admission_bot.analyze.schema import ExtractedFact
from admission_bot.db.models import Institution, TimelineEvent
from admission_bot.edit.safety import _text_is_unsafe
from admission_bot.text import bn_date, html_escape, to_bn_digits

MAX_TELEGRAM_LEN = 4096

PRIORITY_MARKERS: dict[str, str] = {
    "urgent": "🔴 জরুরি",
    "normal": "🟡",
    "low": "🟢",
}

SOURCE_LINES: dict[str, str] = {
    "official": "✅ সূত্র: অফিসিয়াল ওয়েবসাইট",
    "news": "📰 সূত্র: সংবাদমাধ্যম",
}

EVENT_LABELS_BN: dict[str, str] = {
    "application_start": "আবেদন শুরু",
    "application_deadline": "আবেদনের শেষ তারিখ",
    "registration": "রেজিস্ট্রেশন",
    "admit_card": "প্রবেশপত্র",
    "exam": "ভর্তি পরীক্ষা",
    "seat_plan": "আসন বিন্যাস",
    "result": "ফলাফল প্রকাশ",
    "merit_list": "মেধাতালিকা",
    "waiting_list": "অপেক্ষমাণ তালিকা",
    "other": "ভর্তি বিজ্ঞপ্তি",
}

EVENT_TAGS: dict[str, str] = {
    "application_start": "#আবেদন",
    "application_deadline": "#শেষ_তারিখ",
    "registration": "#রেজিস্ট্রেশন",
    "admit_card": "#প্রবেশপত্র",
    "exam": "#ভর্তি_পরীক্ষা",
    "seat_plan": "#আসন_বিন্যাস",
    "result": "#ফলাফল",
    "merit_list": "#মেধাতালিকা",
    "waiting_list": "#অপেক্ষমাণ",
    "other": "#ভর্তি_বিজ্ঞপ্তি",
}

_TAG_CLEAN_RE = re.compile(r"[^A-Za-z0-9_]+")


def _safe_http_href(url: str | None) -> str | None:
    """Return an HTML-attribute-safe http(s) URL rebuilt from parsed parts, or None."""
    if not url:
        return None
    raw = url.strip()
    if not raw or any(c == "\\" or c.isspace() or ord(c) < 0x20 or 0x7F <= ord(c) <= 0x9F for c in raw):
        return None
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https") or "@" in parts.netloc:
        return None
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        return None
    host_part = f"[{host}]" if ":" in host else host
    netloc = f"{host_part}:{port}" if port is not None else host_part
    rebuilt = urlunsplit((scheme, netloc, parts.path, parts.query, parts.fragment))
    return html_escape(rebuilt).replace('"', "&quot;")


def _fit_escaped(raw: str, max_len: int) -> str:
    """Escape `raw` for HTML and truncate safely before escaping so len <= max_len."""
    if max_len <= 0:
        return ""
    escaped = html_escape(raw)
    if len(escaped) <= max_len:
        return escaped
    if max_len == 1:
        return "…"
    lo, hi = 0, len(raw)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if len(html_escape(raw[:mid].rstrip()) + "…") <= max_len:
            lo = mid
        else:
            hi = mid - 1
    return html_escape(raw[:lo].rstrip()) + "…"


def _slug_hashtag(slug: str) -> str:
    cleaned = _TAG_CLEAN_RE.sub("_", (slug or "ADMISSION").upper()).strip("_")
    return f"#{cleaned or 'ADMISSION'}"


def _format_date_range(start: date | None, end: date | None) -> str:
    if start and end and end != start:
        return f"{bn_date(start)} – {bn_date(end)}"
    if start:
        return bn_date(start)
    return ""


def _format_fact_line(fact: ExtractedFact, post_unit: str, label_cap: int | None = None) -> str:
    label_raw = fact.display_bn.strip() or EVENT_LABELS_BN.get(fact.event_type, "তথ্য")
    if fact.unit.strip() and fact.unit.strip() != post_unit.strip():
        label_raw = f"[{fact.unit.strip()}] {label_raw}"
    label = _fit_escaped(label_raw, label_cap) if label_cap is not None else html_escape(label_raw)
    date_str = _format_date_range(fact.date, fact.end_date)
    time_raw = (fact.time_text or "").strip()
    time_part = f" ({html_escape(time_raw)})" if time_raw else ""
    if date_str:
        return f"• {label}: <b>{date_str}</b>{time_part}"
    return f"• {label}{time_part}"


def _build_tags(institution: Institution, kind: str, facts: list[ExtractedFact]) -> str:
    tags = [_slug_hashtag(institution.slug)]
    for fact in facts:
        tag = EVENT_TAGS.get(fact.event_type, "#ভর্তি_বিজ্ঞপ্তি")
        if tag not in tags:
            tags.append(tag)
    if kind == "date_change" and "#তারিখ_পরিবর্তন" not in tags:
        tags.append("#তারিখ_পরিবর্তন")
    elif kind == "correction" and "#সংশোধনী" not in tags:
        tags.append("#সংশোধনী")
    if len(tags) == 1:
        tags.append("#ভর্তি_বিজ্ঞপ্তি")
    return " ".join(tags)


def _join_blocks(blocks: list[str]) -> str:
    return "\n\n".join(b for b in blocks if b)


def render_post(
    kind: str,
    *,
    institution: Institution,
    unit: str,
    title_bn: str,
    facts: list[ExtractedFact],
    link: str | None,
    tier_label: Literal["official", "news"],
    priority: str,
    old_new: tuple[str, str] | None = None,
    summary_bn: str | None = None,
) -> str:
    """Render a Bangla HTML Telegram post guaranteed <= 4096 characters."""
    marker = PRIORITY_MARKERS.get(priority, PRIORITY_MARKERS["normal"])
    inst_raw = institution.name_bn.strip()
    unit_raw = unit.strip()
    header_title_raw = f"{inst_raw} — {unit_raw}" if unit_raw else inst_raw
    if kind == "date_change":
        header_title_raw = f"তারিখ পরিবর্তন | {header_title_raw}"
    elif kind == "correction":
        header_title_raw = f"সংশোধনী | {header_title_raw}"
    header = f"{marker} <b>{html_escape(header_title_raw)}</b>"

    title_raw = title_bn.strip()
    title_block = html_escape(title_raw) if title_raw else ""

    change_block = ""
    if old_new is not None:
        old_val, new_val = old_new
        change_block = f"📅 পুরনো → নতুন: {html_escape(old_val)} → {html_escape(new_val)}"

    summary_raw = (summary_bn or "").strip()
    summary_block = html_escape(summary_raw) if summary_raw else ""

    fact_lines = [_format_fact_line(f, unit_raw) for f in facts]
    facts_block = "\n".join(fact_lines)

    footer_lines: list[str] = []
    safe_href = _safe_http_href(link)
    if safe_href:
        footer_lines.append(f'🔗 <a href="{safe_href}">বিস্তারিত / লিংক</a>')
    footer_lines.append(SOURCE_LINES.get(tier_label, SOURCE_LINES["news"]))
    footer_lines.append(_build_tags(institution, kind, facts))
    footer_block = "\n".join(footer_lines)

    def assemble(
        hdr: str = header,
        ttl: str = title_block,
        chg: str = change_block,
        smr: str = summary_block,
        fcts: str = facts_block,
        ftr: str = footer_block,
    ) -> str:
        return _join_blocks([hdr, ttl, chg, smr, fcts, ftr])

    out = assemble()
    if len(out) <= MAX_TELEGRAM_LEN:
        return out

    # Step 1: truncate summary first (preferred per spec).
    if summary_raw:
        base_len = len(assemble(smr=""))
        # Reserve 2 chars for "\n\n" separator if summary will be non-empty.
        budget = MAX_TELEGRAM_LEN - base_len - (2 if base_len else 0)
        summary_block = _fit_escaped(summary_raw, budget) if budget >= 2 else ""
        out = assemble(smr=summary_block)
        if len(out) <= MAX_TELEGRAM_LEN:
            return out

    # Step 2: truncate title if it is unusually long.
    if title_raw:
        base_without_title = len(assemble(ttl="", smr=summary_block))
        title_budget = max(0, MAX_TELEGRAM_LEN - base_without_title - 2)
        if len(title_block) > min(title_budget, 300):
            title_block = _fit_escaped(title_raw, min(title_budget, 300))
            out = assemble(ttl=title_block, smr=summary_block)
            if len(out) <= MAX_TELEGRAM_LEN:
                return out

    # Step 3: trim trailing fact lines safely.
    if fact_lines:
        kept: list[str] = []
        base_no_facts = len(assemble(ttl=title_block, smr=summary_block, fcts=""))
        facts_budget = MAX_TELEGRAM_LEN - base_no_facts - 2
        ellipsis_line = "• …"
        for idx, line in enumerate(fact_lines):
            remaining = len(fact_lines) - idx - 1
            candidate = kept + [line] + ([ellipsis_line] if remaining > 0 else [])
            if len("\n".join(candidate)) <= facts_budget:
                kept.append(line)
            else:
                if kept or facts_budget >= len(ellipsis_line):
                    kept.append(ellipsis_line)
                break
        facts_block = "\n".join(kept)
        out = assemble(ttl=title_block, smr=summary_block, fcts=facts_block)
        if len(out) <= MAX_TELEGRAM_LEN:
            return out

    # Step 4: final safeguard on header/change/title so HTML tags are never broken.
    fixed_footer = len(footer_block)
    remaining_budget = max(0, MAX_TELEGRAM_LEN - fixed_footer - 4)
    header = f"{marker} <b>{_fit_escaped(header_title_raw, max(10, remaining_budget - len(marker) - 8))}</b>"
    return assemble(hdr=header, ttl="", chg="", smr="", fcts="")


def render_digest(items: list[tuple[Institution, str]], today: date) -> str:
    """Render an evening daily digest of low-priority items (HTML, <= 4096 chars)."""
    header = f"🟢 <b>দৈনিক ভর্তি সারসংক্ষেপ — {bn_date(today)}</b>"
    footer = "#ডাইজেস্ট #ভর্তি_সংবাদ"
    overhead = len(header) + len(footer) + 4  # two "\n\n" separators
    body_budget = MAX_TELEGRAM_LEN - overhead

    lines: list[str] = []
    used = 0
    for idx, (inst, raw_summary) in enumerate(items, start=1):
        remaining_after = len(items) - idx
        more_note = f"\n… আরও {to_bn_digits(remaining_after)}টি বিজ্ঞপ্তি" if remaining_after > 0 else ""
        clean_summary = " ".join((raw_summary or "").split())
        prefix = f"{to_bn_digits(idx)}. <b>{html_escape(inst.name_bn.strip())}</b>"
        sep = "\n" if lines else ""
        line = f"{prefix} — {html_escape(clean_summary)}" if clean_summary else prefix
        needed = len(sep) + len(line) + len(more_note)
        if used + needed <= body_budget:
            lines.append(line)
            used += len(sep) + len(line)
            continue
        # If first item itself is too long, fit its summary cleanly.
        if not lines and clean_summary:
            avail = body_budget - len(prefix) - 3 - len(more_note)
            if avail >= 2:
                fitted = f"{prefix} — {_fit_escaped(clean_summary, avail)}"
                lines.append(fitted)
                used = len(fitted)
                if remaining_after > 0:
                    lines.append(more_note.lstrip("\n"))
                break
        skipped = len(items) - idx + 1
        lines.append(f"… আরও {to_bn_digits(skipped)}টি বিজ্ঞপ্তি")
        break

    return _join_blocks([header, "\n".join(lines), footer])


def render_reminder(event: TimelineEvent, institution: Institution) -> str:
    """Render a 24-hour reminder post for a verified timeline event (HTML, <= 4096 chars)."""
    inst_name = html_escape(institution.name_bn.strip())
    header = f"⏰ <b>রিমাইন্ডার | {inst_name}</b>"

    raw_display = (event.display_bn or "").strip()
    if not raw_display or _text_is_unsafe(raw_display):
        label_raw = EVENT_LABELS_BN.get(event.event_type, "ভর্তি কার্যক্রম")
    else:
        label_raw = raw_display
    date_str = _format_date_range(event.date, event.end_date)
    raw_time = (event.time_text or "").strip()
    time_raw = "" if _text_is_unsafe(raw_time) else raw_time

    footer_lines: list[str] = []
    safe_href = _safe_http_href(institution.official_url)
    if safe_href:
        footer_lines.append(f'🔗 <a href="{safe_href}">অফিসিয়াল ওয়েবসাইট</a>')
    event_tag = EVENT_TAGS.get(event.event_type, "#ভর্তি_বিজ্ঞপ্তি")
    footer_lines.append(f"{_slug_hashtag(institution.slug)} {event_tag} #রিমাইন্ডার")
    footer = "\n".join(footer_lines)

    def make_detail(lbl: str, tm: str) -> str:
        t_part = f" ({tm})" if tm else ""
        if date_str:
            return f"📅 {lbl}: <b>{date_str}</b>{t_part}"
        return f"📅 {lbl}{t_part}"

    detail = make_detail(html_escape(label_raw), html_escape(time_raw))
    out = _join_blocks([header, detail, footer])
    if len(out) <= MAX_TELEGRAM_LEN:
        return out

    budget = max(0, MAX_TELEGRAM_LEN - len(header) - len(footer) - len(date_str) - 20)
    time_esc = _fit_escaped(time_raw, min(len(html_escape(time_raw)), 80)) if time_raw else ""
    label_budget = max(1, budget - len(time_esc) - (3 if time_esc else 0))
    detail = make_detail(_fit_escaped(label_raw, label_budget), time_esc)
    return _join_blocks([header, detail, footer])
