"""Bangla HTML post rendering for Telegram.

Each kind of news has its own shape (application, admit card, exam schedule, result, circular, ...):
a headline that states the news, the key dates in a quote box, the official links written out in
full, optional exam rules, the long summary in a tap-to-expand box, and the channel footer.
Headlines are built from the extracted event types and dates, not from model prose, so every post of
one kind reads the same way. Every model-authored string is HTML-escaped; links are http(s) only.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal
from urllib.parse import urlsplit, urlunsplit

from admission_bot.analyze.schema import ExtractedFact
from admission_bot.db.models import Institution, TimelineEvent
from admission_bot.edit.safety import _text_is_unsafe
from admission_bot.registry.loader import OTHER_SLUG
from admission_bot.text import bn_date, html_escape, to_bn_digits

MAX_TELEGRAM_LEN = 4096
MAX_DETAIL_LEN = 300
MAX_URL_LEN = 300  # longer links are dropped rather than swamp the post
MAX_UNIT_LEN = 60

EVENT_LABELS_BN: dict[str, str] = {
    "application_start": "আবেদন শুরু",
    "application_deadline": "আবেদনের শেষ তারিখ",
    "registration": "রেজিস্ট্রেশন",
    "admit_card": "প্রবেশপত্র",
    "exam": "ভর্তি পরীক্ষা",
    "seat_plan": "আসনবিন্যাস",
    "result": "ফলাফল প্রকাশ",
    "merit_list": "মেধাতালিকা",
    "waiting_list": "অপেক্ষমাণ তালিকা",
    "other": "ভর্তি বিজ্ঞপ্তি",
}

FACT_EMOJI: dict[str, str] = {
    "application_start": "⏰",
    "application_deadline": "⏰",
    "registration": "🗓",
    "admit_card": "🪪",
    "exam": "📝",
    "seat_plan": "🪑",
    "result": "📊",
    "merit_list": "📋",
    "waiting_list": "📋",
    "other": "•",
}

# "registration" is not here: in notices it is mostly enrolment of already selected students.
APPLICATION_TYPES = frozenset({"application_start", "application_deadline"})
NICKNAME_CATEGORIES = frozenset({"public", "engineering"})  # private aliases are name fragments


@dataclass(frozen=True)
class PostLinks:
    apply: str | None = None
    admit: str | None = None
    result: str | None = None
    notice: str | None = None  # the circular / notice itself


# --- small helpers -------------------------------------------------------------------------------


def _safe_http_href(url: str | None) -> str | None:
    """Return an HTML-attribute-safe http(s) URL rebuilt from parsed parts, or None."""
    if not url:
        return None
    raw = url.strip()
    if (
        not raw
        or len(raw) > MAX_URL_LEN
        or any(c == "\\" or c.isspace() or ord(c) < 0x20 or 0x7F <= ord(c) <= 0x9F for c in raw)
    ):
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


_VOWEL_ENDINGS = set("ািীুূৃেৈোৌঅআইঈউঊঋএঐওঔ")


def genitive(word: str) -> str:
    """Bangla possessive: ঢাকা -> ঢাকার, বিশ্ববিদ্যালয় -> বিশ্ববিদ্যালয়ের, M. Pharm. -> M. Pharm.-এর."""
    w = word.rstrip()
    if not w:
        return w
    last = w[-1]
    if last in _VOWEL_ENDINGS:
        return w + "র"
    if "\u0980" <= last <= "\u09ff":
        return w + "ের"
    return w + "-এর"


_BANGLA_ONLY_RE = re.compile(r"^[\u0980-\u09ff]{2,10}$")


def nickname(inst: Institution) -> str | None:
    """The one short Bangla nickname (ঢাবি, জাবি, বুয়েট) among the aliases, if exactly one exists."""
    if inst.category not in NICKNAME_CATEGORIES:
        return None
    name = (inst.name_bn or "").strip()
    found = {
        a.strip() for a in (inst.aliases or []) if _BANGLA_ONLY_RE.match(a.strip()) and a.strip() != name
    }
    return next(iter(found)) if len(found) == 1 else None


_AMPM_RE = re.compile(r"(?i)(?<![\d:])(\d{1,2})(?::(\d{2}))?\s*([ap])\.?\s*m\.?(?![a-z])")


def _period(hour: int, ap: str) -> str:
    if ap == "a":
        return "রাত" if hour == 12 or hour < 4 else "সকাল"
    h24 = hour % 12 + 12
    if h24 < 16:
        return "দুপুর"
    if h24 < 18:
        return "বিকাল"
    return "সন্ধ্যা" if h24 < 19 else "রাত"


def bn_time(raw: str) -> str:
    """'11:00 am' -> 'সকাল ১১:০০টা'; any other digits become Bangla digits."""
    out = _AMPM_RE.sub(
        lambda m: f"{_period(int(m[1]), m[3].lower())} {int(m[1])}:{m[2] or '00'}টা", raw.strip()
    )
    return to_bn_digits(out)


_SESSION_RE = re.compile(r"^\s*([0-9০-৯]{4})\s*[-–]\s*([0-9০-৯]{2})\s*$")


def _session_bn(session: str | None) -> str:
    m = _SESSION_RE.match(session or "")
    return to_bn_digits(f"{m[1]}-{m[2]}") if m else ""


_UNIT_CODE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,3}$")


def _safe_unit(unit: str) -> str:
    """Unit text comes from the model: cap it and drop it if it carries links, handles or numbers."""
    u = (unit or "").strip()[:MAX_UNIT_LEN]
    return "" if not u or _text_is_unsafe(u) else u


def _unit_phrase(unit: str) -> str:
    u = unit.strip()
    return f"{u} ইউনিট" if _UNIT_CODE_RE.match(u) else u


def _date_text(start: date | None, end: date | None) -> str:
    if start and end and end != start:
        return f"{bn_date(start)} থেকে {bn_date(end)}"
    return bn_date(start) if start else (bn_date(end) if end else "")


def _safe_time(raw: str | None) -> str:
    t = (raw or "").strip()
    return "" if not t or _text_is_unsafe(t) else bn_time(t)


def _when(start: date | None, end: date | None, time_raw: str | None) -> str:
    """'২ জানুয়ারি ২০২৭, সকাল ১১:০০টা' (escaped)."""
    parts = [p for p in (_date_text(start, end), html_escape(_safe_time(time_raw))) if p]
    return ", ".join(parts)


def _subject(inst: Institution, *, possessive: bool) -> str:
    name = (inst.name_bn or "").strip()
    nick = nickname(inst)
    base = genitive(name) if possessive else name
    return html_escape(f"{base} ({nick})" if nick else base)


def _join(blocks: list[str]) -> str:
    return "\n\n".join(b for b in blocks if b)


def _quote(lines: list[str]) -> str:
    return f"<blockquote>{chr(10).join(lines)}</blockquote>" if lines else ""


def _link_line(label: str, url: str | None, seen: set[str]) -> str:
    href = _safe_http_href(url)
    if not href or href in seen:
        return ""
    seen.add(href)
    return f'{label}: <a href="{href}">{href}</a>'


def channel_footer(name: str, url: str | None) -> str:
    """'🎓 <a href=...>Admission Info Lagbe</a>' (plain text without a valid link, empty without a name)."""
    label = html_escape((name or "").strip())
    if not label:
        return ""
    href = _safe_http_href(url)
    return f'🎓 <a href="{href}">{label}</a>' if href else f"🎓 {label}"


# --- posts ---------------------------------------------------------------------------------------


def _shape(facts: list[ExtractedFact]) -> str:
    types = {f.event_type for f in facts} - {"other"}
    if not types:
        return "title"
    if types <= APPLICATION_TYPES:
        return "application"
    if len(types) == 1:
        return next(iter(types))
    return "circular"


def _first(facts: list[ExtractedFact], types: set[str] | frozenset[str]) -> ExtractedFact | None:
    dated = sorted((f for f in facts if f.event_type in types), key=lambda f: f.date or date.max)
    return dated[0] if dated else None


def _one_window(facts: list[ExtractedFact]) -> bool:
    """True when the application facts describe a single window (not one per unit)."""
    types = [f.event_type for f in facts if f.event_type in APPLICATION_TYPES]
    return len(types) == len(set(types))


def _headline_phrase(shape: str, facts: list[ExtractedFact], today: date) -> tuple[str, bool, bool]:
    """(phrase after the subject, deadline-today warning, whether the phrase states the date)."""
    if shape == "application" and not _one_window(facts):
        return "ভর্তি আবেদনের সময়সূচি প্রকাশিত।", False, False
    if shape == "application":
        deadline = _first(facts, {"application_deadline"})
        start = _first(facts, {"application_start"})
        if deadline and deadline.date == today:
            return "আজই আবেদনের শেষ দিন!", True, True
        closes = (deadline.date if deadline else None) or (start.end_date if start else None)
        if closes and closes < today:
            return "আবেদনের সময় শেষ হয়েছে।", False, False
        if start and start.date:
            if start.date > today:
                return f"ভর্তি আবেদন শুরু হবে {bn_date(start.date)}।", False, True
            return "ভর্তি আবেদন শুরু হয়েছে।", False, start.date == today
        if deadline and deadline.date and not start:
            return f"আবেদনের শেষ তারিখ {bn_date(deadline.date)}।", False, True
        return "ভর্তি আবেদনের সময়সূচি প্রকাশিত।", False, False
    if shape == "registration":
        f = facts[0] if len(facts) == 1 else None
        if f is None or not f.date:
            return "ভর্তি ও রেজিস্ট্রেশনের সময়সূচি প্রকাশিত।", False, False
        if f.date > today:
            return f"ভর্তি ও রেজিস্ট্রেশন শুরু হবে {bn_date(f.date)}।", False, True
        if f.end_date and f.end_date < today:
            return "ভর্তি ও রেজিস্ট্রেশনের সময় শেষ হয়েছে।", False, False
        return "ভর্তি ও রেজিস্ট্রেশন শুরু হয়েছে।", False, f.date == today
    if shape == "admit_card":
        f = _first(facts, {"admit_card"})
        if f and f.date and f.date > today:
            return f"প্রবেশপত্র ডাউনলোড শুরু হবে {bn_date(f.date)} থেকে।", False, True
        return "প্রবেশপত্র ডাউনলোড শুরু হয়েছে।", False, bool(f and f.date == today)
    if shape == "exam":
        exams = [f for f in facts if f.event_type == "exam"]
        if len(exams) == 1 and exams[0].date:
            d = exams[0].date
            if d >= today:
                return f"ভর্তি পরীক্ষা অনুষ্ঠিত হবে {bn_date(d)}।", False, True
            return "ভর্তি পরীক্ষা অনুষ্ঠিত হয়েছে।", False, False
        return "ভর্তি পরীক্ষার সময়সূচি প্রকাশিত!", False, False
    if shape == "result":
        f = _first(facts, {"result"})
        if f and f.date and f.date > today:
            return f"ভর্তি পরীক্ষার ফলাফল প্রকাশিত হবে {bn_date(f.date)}।", False, True
        return "ভর্তি পরীক্ষার ফলাফল প্রকাশিত!", False, bool(f and f.date == today)
    phrase = {
        "seat_plan": "ভর্তি পরীক্ষার আসনবিন্যাস প্রকাশিত হয়েছে।",
        "merit_list": "মেধাতালিকা প্রকাশিত হয়েছে।",
        "waiting_list": "অপেক্ষমাণ তালিকা প্রকাশিত হয়েছে।",
    }.get(shape, "ভর্তি বিজ্ঞপ্তি প্রকাশিত।")
    return phrase, False, len(facts) == 1 and facts[0].date == today


def _fact_label(f: ExtractedFact) -> str:
    raw = (f.display_bn or "").strip()
    return raw if raw and not _text_is_unsafe(raw) else EVENT_LABELS_BN.get(f.event_type, "তথ্য")


def _box_lines(shape: str, facts: list[ExtractedFact], post_unit: str, headline_has_date: bool) -> list[str]:
    one_plain = len(facts) == 1 and not facts[0].end_date and not _safe_time(facts[0].time_text)
    if one_plain and (headline_has_date or not facts[0].date):
        return []  # the headline already says it
    lines: list[str] = []
    rest = facts
    app = [f for f in facts if f.event_type in APPLICATION_TYPES]
    if app and _one_window(app):
        start = _first(app, {"application_start"})
        deadline = _first(app, {"application_deadline"})
        s = start.date if start else None
        e = (deadline.date if deadline else None) or (start.end_date if start else None)
        time = html_escape(_safe_time((deadline or start).time_text if (deadline or start) else None))
        if s and e and s != e:
            until = f" ({time})" if time else ""
            lines.append(f"⏰ আবেদনের সময়সীমা: {bn_date(s)} থেকে {bn_date(e)}{until} পর্যন্ত।")
        elif s or e:
            label = "আবেদন শুরু" if s and not deadline else "আবেদনের শেষ তারিখ"
            lines.append(f"⏰ {label}: {bn_date(s or e)}{f', {time}' if time else ''}")
        rest = [f for f in facts if f.event_type not in APPLICATION_TYPES]
    schedule = shape == "exam" and len(rest) > 1
    for f in rest:
        when = _when(f.date, f.end_date, f.time_text)
        unit = _safe_unit(f.unit)
        if schedule:
            label = html_escape(_unit_phrase(unit) if unit else _fact_label(f))
            lines.append(f"• {label}: {when}" if when else f"• {label}")
            continue
        label = _fact_label(f)
        if unit and unit != post_unit.strip():
            label = f"{label} ({_unit_phrase(unit)})"
        emoji = FACT_EMOJI.get(f.event_type, "•")
        lines.append(f"{emoji} {html_escape(label)}: {when}" if when else f"{emoji} {html_escape(label)}")
    return lines


def _detail_lines(details: list[tuple[str, str]] | None) -> str:
    out: list[str] = []
    for label, text in details or []:
        t = (text or "").strip()
        if not t or _text_is_unsafe(t):
            continue
        body = _fit_escaped(t, MAX_DETAIL_LEN)
        out.append(f"{label}:\n{body}" if "<u>" in label else f"{label}: {body}")
    return "\n".join(out)


def _links_block(shape: str, links: PostLinks, fallback_notice: str | None) -> str:
    items = {
        "apply": ("🖇 আবেদন লিংক", links.apply),
        "admit": ("🪪 প্রবেশপত্র ডাউনলোড", links.admit),
        "result": ("🔗 ফলাফল দেখুন", links.result),
    }
    first = {"admit_card": "admit", "result": "result", "merit_list": "result", "waiting_list": "result"}
    order = [first.get(shape, "apply")] + [k for k in ("apply", "admit", "result") if k != first.get(shape)]
    seen: set[str] = set()
    lines = [_link_line(*items[k], seen) for k in order]
    notice_href = _safe_http_href(links.notice or fallback_notice)
    if notice_href and notice_href not in seen:
        lines.append(f'• বিস্তারিত: <a href="{notice_href}">ভর্তি বিজ্ঞপ্তি</a>')
    return "\n".join(line for line in lines if line)


# Programmes a reader would mistake for first-year undergraduate admission if the headline omitted them.
_PROGRAMME_RE = re.compile(
    r"এম\.?\s?ফিল|পিএইচ\.?\s?ডি|পিজিডি|ডিপ্লোমা|মাস্টার্স|স্নাতকোত্তর|এমবিএ|এমএফএ|এম\.?\s?ফার্ম|এমএড|বি\.?এড|প্রফেশনাল"
    r"|\(পাস\)|সান্ধ্য|M\.?\s?Phil|Ph\.?\s?D|PGD|Diploma|Masters?\b|MBA|MFA|M\.?\s?Pharm|M\.?Ed\b|B\.?Ed\b",
    re.IGNORECASE,
)


def _title_headline(inst: Institution, title: str) -> str:
    """Model title as headline, without repeating the institution name it often starts with."""
    if inst.slug == OTHER_SLUG:
        return _fit_escaped(title, 300)
    name = unicodedata.normalize("NFC", (inst.name_bn or "").strip())
    title = unicodedata.normalize("NFC", title)  # য় may be one code point or য + nukta
    nick = nickname(inst)
    for form in (genitive(name), name + "ে") if name else ():
        if title.startswith(form + " "):
            subject = html_escape(f"{form} ({nick})" if nick else form)
            return f"{subject} {_fit_escaped(title[len(form) :].strip(), 300)}"
    if name and title.startswith(name) and not "\u0980" <= title[len(name) :][:1] <= "\u09ff":
        title = title[len(name) :].lstrip(" :—–-,|").strip() or title
    return f"{_subject(inst, possessive=False)}: {_fit_escaped(title, 300)}"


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
    today: date | None = None,
    session: str | None = None,
    links: PostLinks | None = None,
    details: list[tuple[str, str]] | None = None,
    footer: str = "",
) -> str:
    """Render a Bangla HTML Telegram post guaranteed <= 4096 characters.

    `link` is the fallback notice link; `details` are (trusted HTML label, model text) pairs.
    `tier_label` and `priority` are kept for callers; the new format shows neither.
    """
    today = today or date.today()
    links = links or PostLinks()
    shape = _shape(facts)
    unit_raw = _safe_unit(unit)
    session_bn = _session_bn(session)

    warn = shows_date = False
    if institution.slug == OTHER_SLUG:
        shape = "title"  # no institution name to build a headline around
    elif not unit_raw and _PROGRAMME_RE.search(title_bn or ""):
        shape = "title"  # the standard headline would hide which programme this is
    if kind == "date_change":
        label = EVENT_LABELS_BN.get(facts[0].event_type, "ভর্তি কার্যক্রম") if facts else "ভর্তি কার্যক্রম"
        phrase = f"{genitive(label)} তারিখ পরিবর্তন করা হয়েছে।"
    elif shape == "title":
        phrase = ""
    else:
        phrase, warn, shows_date = _headline_phrase(shape, facts, today)

    if shape == "title" and kind != "date_change":
        headline_text = _title_headline(institution, (title_bn or "").strip() or "ভর্তি বিজ্ঞপ্তি")
    else:
        parts = [_subject(institution, possessive=True)]
        if session_bn:
            parts.append(f"{session_bn} শিক্ষাবর্ষের")
        if unit_raw:
            parts.append(html_escape(genitive(_unit_phrase(unit_raw))))
        parts.append(phrase)
        headline_text = " ".join(parts)
    if kind == "correction":
        headline_text = f"সংশোধনী: {headline_text}"
    headline = f"{'⚠️' if warn else '📌'} <b>{headline_text}</b>"

    if kind == "date_change" and old_new is not None:
        box = _quote([f"আগে: {html_escape(old_new[0])}", f"এখন: {html_escape(old_new[1])}"])
    else:
        box = _quote(_box_lines(shape, facts, unit_raw, shows_date))
    detail_block = _detail_lines(details)
    links_block = _links_block(shape, links, link)
    summary_raw = (summary_bn or "").strip()

    def summary_block(text: str) -> str:
        return f"<blockquote expandable>📄 বিস্তারিত\n{text}</blockquote>" if text else ""

    def assemble(smr: str, dtl: str = detail_block, bx: str = box) -> str:
        return _join([headline, bx, dtl, summary_block(smr), links_block, footer])

    out = assemble(html_escape(summary_raw))
    if len(out) <= MAX_TELEGRAM_LEN:
        return out
    if summary_raw:  # 1) shorten the summary
        wrapper = len(summary_block("x")) - 1
        budget = MAX_TELEGRAM_LEN - len(assemble("")) - 2 - wrapper
        out = assemble(_fit_escaped(summary_raw, budget) if budget >= 20 else "")
        if len(out) <= MAX_TELEGRAM_LEN:
            return out
    out = assemble("", dtl="")  # 2) drop the summary and rules
    if len(out) <= MAX_TELEGRAM_LEN:
        return out
    return _join([headline, links_block, footer])  # 3) bare essentials (all short by construction)


# --- reminders and digest ------------------------------------------------------------------------

REMINDER_PHRASES: dict[str, str] = {
    "application_start": "ভর্তি আবেদন শুরু",
    "registration": "ভর্তি ও রেজিস্ট্রেশন শুরু",
    "application_deadline": "আবেদনের শেষ দিন",
    "admit_card": "প্রবেশপত্র ডাউনলোড শুরু",
    "exam": "ভর্তি পরীক্ষা",
    "seat_plan": "আসনবিন্যাস প্রকাশ",
    "result": "ফলাফল প্রকাশ",
    "merit_list": "মেধাতালিকা প্রকাশ",
    "waiting_list": "অপেক্ষমাণ তালিকা প্রকাশ",
}


def _reminder_link(event_type: str, links: PostLinks, inst: Institution) -> str:
    """`links` must already be limited to official/portal hosts by the caller."""
    if event_type in APPLICATION_TYPES and _safe_http_href(links.apply):
        return _link_line("🖇 আবেদন লিংক", links.apply, set())
    if event_type == "admit_card" and _safe_http_href(links.admit):
        return _link_line("🪪 প্রবেশপত্র ডাউনলোড", links.admit, set())
    if event_type in ("result", "merit_list", "waiting_list") and _safe_http_href(links.result):
        return _link_line("🔗 ফলাফল দেখুন", links.result, set())
    return _link_line("🌐 অফিসিয়াল ওয়েবসাইট", inst.official_url, set())


def render_reminder(
    event: TimelineEvent,
    institution: Institution,
    *,
    today: date | None = None,
    links: PostLinks | None = None,
    unit: str = "",
    footer: str = "",
) -> str:
    """Render the day-before / same-day reminder for a verified timeline event (HTML, <= 4096 chars)."""
    today = today or date.today()
    subject = _subject(institution, possessive=True)
    unit_raw = _safe_unit(unit)
    if unit_raw:
        subject = f"{subject} {html_escape(genitive(_unit_phrase(unit_raw)))}"
    if event.event_type == "application_deadline" and event.date == today:
        headline = f"⚠️ <b>আজই {subject} আবেদনের শেষ দিন!</b>"
    else:
        if event.date == today:
            when = "আজ"
        elif event.date == today + timedelta(days=1):
            when = "আগামীকাল"
        else:
            when = bn_date(event.date) if event.date else ""
        phrase = REMINDER_PHRASES.get(event.event_type, "ভর্তি কার্যক্রম")
        headline = f"⏰ <b>মনে করিয়ে দিচ্ছি: {' '.join(p for p in (when, subject, phrase) if p)}।</b>"

    raw_label = (event.display_bn or "").strip()
    label = (
        raw_label
        if raw_label and not _text_is_unsafe(raw_label)
        else EVENT_LABELS_BN.get(event.event_type, "ভর্তি কার্যক্রম")
    )
    when_text = _when(event.date, event.end_date, event.time_text)
    emoji = FACT_EMOJI.get(event.event_type, "•")
    label_esc = _fit_escaped(label, 200)
    box = _quote([f"{emoji} {label_esc}: {when_text}" if when_text else f"{emoji} {label_esc}"])
    return _join([headline, box, _reminder_link(event.event_type, links or PostLinks(), institution), footer])


def render_digest(items: list[tuple[Institution, str]], today: date, *, footer: str = "") -> str:
    """Render the evening digest of low-priority items (HTML, <= 4096 chars)."""
    header = f"🗞 <b>আজকের ভর্তি আপডেট — {bn_date(today)}</b>"
    budget = MAX_TELEGRAM_LEN - len(header) - len(footer) - 4
    lines: list[str] = []
    used = 0
    for idx, (inst, raw_summary) in enumerate(items):
        summary = " ".join((raw_summary or "").split())
        name = f"📌 <b>{html_escape(inst.name_bn.strip())}</b>"
        line = f"{name} — {_fit_escaped(summary, 300)}" if summary else name
        more = f"\n… আরও {to_bn_digits(len(items) - idx)}টি বিজ্ঞপ্তি"
        reserve = len(more) if idx < len(items) - 1 else 0
        if used + len(line) + 1 + reserve > budget:
            lines.append(more.strip())
            break
        lines.append(line)
        used += len(line) + 1
    return _join([header, "\n".join(lines), footer])
