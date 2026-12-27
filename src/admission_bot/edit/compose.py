"""Bangla HTML post rendering for Telegram.

Each kind of news has its own shape (application, admit card, exam schedule, result, circular, ...):
a headline that states the news, the key dates in a quote box, fee and exam rules, and the channel
footer. `post_link_lines` writes the official links and our own page just above the footer.
Headlines are built from the extracted event types and dates, not from model prose, so every post of
one kind reads the same way. Every model-authored string is HTML-escaped; links are http(s) only.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlsplit, urlunsplit

from pydantic import ValidationError

from admission_bot.analyze.schema import ExtractedFact
from admission_bot.db.models import AdmissionCycle, Institution
from admission_bot.edit.safety import _text_is_unsafe
from admission_bot.registry.eligibility import RuleSet
from admission_bot.registry.loader import OTHER_SLUG
from admission_bot.text import bn_date, has_date, html_escape, normalize, to_bn_digits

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
LAST_DAY_PHRASE = "আজই আবেদনের শেষ দিন!"  # true for one day only: the publisher looks for it
NICKNAME_CATEGORIES = frozenset({"public", "engineering"})  # private aliases are name fragments


@dataclass(frozen=True)
class PostLinks:
    apply: str | None = None
    admit: str | None = None
    result: str | None = None
    notice: str | None = None  # the circular / notice itself


# --- small helpers -------------------------------------------------------------------------------

_WATCH_HASH_RE = re.compile(r"[0-9a-f]{12}")  # collector: one watched page, many notices


def safe_url(url: str | None) -> str | None:
    """An http(s) URL rebuilt from parsed parts, or None. Without the "#hash" the collector adds."""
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
    fragment = "" if _WATCH_HASH_RE.fullmatch(parts.fragment) else parts.fragment
    return urlunsplit((scheme, netloc, parts.path, parts.query, fragment))


def _safe_http_href(url: str | None) -> str | None:
    rebuilt = safe_url(url)
    return html_escape(rebuilt).replace('"', "&quot;") if rebuilt else None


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
    """'11:00 am' -> 'সকাল ১১টা', '9:30 am' -> 'সকাল ৯:৩০টা'; any other digits become Bangla digits."""

    def spoken(m: re.Match[str]) -> str:
        minutes = "" if m[2] in (None, "00") else f":{m[2]}"
        return f"{_period(int(m[1]), m[3].lower())} {int(m[1])}{minutes}টা"

    out = _AMPM_RE.sub(spoken, raw.strip())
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
    if u in ("ক", "খ"):
        return f"{u} গ্রুপ"  # the engineering universities' own word
    return f"{u} ইউনিট" if _UNIT_CODE_RE.match(u) else u


_UNIT_LETTERS = {"এ": "A", "বি": "B", "সি": "C", "ডি": "D", "ই": "E", "এফ": "F"}
_LETTER = rf"(?:[A-Za-z]\d?|{'|'.join(_UNIT_LETTERS)})"
_AND = r"\s*(?:,|/|-|ও|এবং)\s*"
_TITLE_UNIT_RE = re.compile(
    rf"(?<![\u0980-\u09ffA-Za-z0-9])({_LETTER}(?:{_AND}{_LETTER})*)[\s-]*ইউনিট", re.ASCII
)
# What comes before or after "C ইউনিট" when it is an exclusion or part of a longer list.
_LIST_BEFORE_RE = re.compile(r"(?:[,/&+–—-]|(?<!\S)(?:ও|এবং|আর|থেকে|হতে))\s*$")
_NOT_ALONE_AFTER_RE = re.compile(
    unicodedata.normalize("NFC", r"\s*(?:[,/&+–—-]|(?:ও|এবং|আর|থেকে|হতে|ছাড়া|ব্যতীত|বাদে|বাদ)(?!\S))")
)
MAX_HEADLINE_UNITS = 4


def unit_code(unit: str) -> str:
    """'Unit B', 'B ইউনিট' and 'বি ইউনিট' are all the "B" the database uses."""
    u = " ".join(re.sub(r"(?i)\bunit\b|ইউনিট|(?<=^[কখ]) গ্রুপ$", " ", (unit or "").strip()).split()).strip(
        " -:"
    )
    return _UNIT_LETTERS.get(u, u.upper() if len(u) == 1 else u)


def _title_units(title: str) -> str:
    """'A ও C' from a title plainly about those units; "" when it says anything less clear."""
    title = unicodedata.normalize("NFC", title or "")
    found = list(_TITLE_UNIT_RE.finditer(title))
    if len(found) != 1 or title.count("ইউনিট") != 1:
        return ""
    before, after = title[: found[0].start()], title[found[0].end() :]
    return "" if _LIST_BEFORE_RE.search(before) or _NOT_ALONE_AFTER_RE.match(after) else found[0][1]


def _headline_units(shape: str, facts: list[ExtractedFact], title: str) -> str:
    """The units a notice is about when no single one was given: 'A ও C ইউনিট', or the title's own words."""
    units = list(dict.fromkeys(_safe_unit(f.unit) for f in facts))
    if len(units) <= 1:
        named = _title_units(title)
        return f"{named} ইউনিট" if named else ""
    # The headline states one date, so it may name several units only when they share it. A schedule
    # lists its units below; news that is partly for everybody names none.
    same = len({(f.event_type, f.date, f.end_date) for f in facts}) == 1
    if shape == "exam" or not same or len(units) > MAX_HEADLINE_UNITS:
        return ""
    if not all(_UNIT_CODE_RE.match(u) for u in units):
        return ""
    return f"{', '.join(units[:-1])} ও {units[-1]} ইউনিট"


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


def plain_name(inst: Institution) -> str:
    """The name without the "ভর্তি" some carry: 'কৃষি গুচ্ছ ভর্তি' -> 'কৃষি গুচ্ছ'."""
    return re.sub(r"\s+ভর্তি(?=\s*\(|$)", "", (inst.name_bn or "").strip())


def _subject(inst: Institution, *, possessive: bool) -> str:
    name = plain_name(inst)
    nick = nickname(inst)
    base = genitive(name) if possessive else name
    return html_escape(f"{base} ({nick})" if nick else base)


def _join(blocks: list[str]) -> str:
    return "\n\n".join(b for b in blocks if b)


def _quote(lines: list[str]) -> str:
    return f"<blockquote>{chr(10).join(lines)}</blockquote>" if lines else ""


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


def closing_day(fact: ExtractedFact | None) -> date | None:
    """The last day of a deadline; one written as a range closes at its end."""
    return (fact.end_date or fact.date) if fact else None


def _headline_phrase(shape: str, facts: list[ExtractedFact], today: date) -> tuple[str, bool, bool]:
    """(phrase after the subject, deadline-today warning, whether the phrase states the date)."""
    if shape == "application" and not _one_window(facts):
        return "ভর্তি আবেদনের সময়সূচি প্রকাশিত।", False, False
    if shape == "application":
        deadline = _first(facts, {"application_deadline"})
        start = _first(facts, {"application_start"})
        last = closing_day(deadline)
        if last == today:
            return LAST_DAY_PHRASE, True, True
        closes = last or (start.end_date if start else None)
        if closes and closes < today:
            return "আবেদনের সময় শেষ হয়েছে।", False, False
        if start and start.date:
            if start.date > today:
                return f"ভর্তি আবেদন শুরু হবে {bn_date(start.date)}।", False, True
            return "ভর্তি আবেদন শুরু হয়েছে।", False, start.date == today
        if last and not start:
            return f"আবেদনের শেষ তারিখ {bn_date(last)}।", False, True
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
    if f.date and has_date(raw):  # the date is written after the label
        raw = raw.split(":")[0].strip()
        if has_date(raw):
            raw = ""
    return raw if raw and not _text_is_unsafe(raw) else EVENT_LABELS_BN.get(f.event_type, "তথ্য")


def _box_lines(shape: str, facts: list[ExtractedFact], post_unit: str, headline_has_date: bool) -> list[str]:
    one_plain = len(facts) == 1 and not facts[0].end_date and not _safe_time(facts[0].time_text)
    if one_plain and (headline_has_date or not facts[0].date):
        return []  # the headline already says it
    undated = not any(_when(f.date, f.end_date, f.time_text) for f in facts)
    if undated and len({_fact_label(f) for f in facts}) == 1 and _headline_units(shape, facts, ""):
        return []  # "A ও C ইউনিটের ফলাফল" is all there is to say
    lines: list[str] = []
    rest = facts
    app = [f for f in facts if f.event_type in APPLICATION_TYPES]
    if app and _one_window(app):
        start = _first(app, {"application_start"})
        deadline = _first(app, {"application_deadline"})
        s = start.date if start else None
        e = closing_day(deadline) or (start.end_date if start else None)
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


def cycle_details(cycle: AdmissionCycle | None, facts: list[ExtractedFact]) -> list[tuple[str, str]]:
    """Fee, eligibility and exam rules the admin has checked, for the news they matter to."""
    shape = _shape(facts)
    if cycle is None or shape not in ("application", "circular", "exam"):
        return []
    rows = [("📝 পরীক্ষা", cycle.exam_pattern_bn), ("➖ নেগেটিভ মার্কিং", cycle.negative_marking_bn)]
    if shape != "exam":
        rows = [("💳 ফি", cycle.application_fee_bn), ("✅ যোগ্যতা", cycle.eligibility_bn), *rows]
    return [(label, text.strip()) for label, text in rows if text and text.strip()]


_FEE_PART_RE = re.compile(
    r"\s*([A-Z][A-Z0-9]*(?:\s*,\s*[A-Z][A-Z0-9]*)*)\s*[-–:]\s*([০-৯0-9,]+ টাকা)\s*(?:[;,]|$)"
)


def _fee_by_unit(fee: str | None) -> dict[str, str]:
    """'A,B - ১০০০ টাকা; C - ১২০০ টাকা' by unit, or nothing when any part of it reads differently."""
    out: dict[str, str] = {}
    pos, text = 0, (fee or "").strip()
    while pos < len(text):
        m = _FEE_PART_RE.match(text, pos)
        if m is None:
            return {}
        for code in (c.strip() for c in m[1].split(",")):
            if code in out:
                return {}
            out[code] = m[2]
        pos = m.end()
    return out


def _rule_text(rule: dict) -> str:
    def gpa(key: str) -> str:
        return to_bn_digits(f"{rule[key]:.2f}") if rule.get(key) else ""

    total = " থেকে ".join(v for v in (gpa("total"), gpa("total_hi")) if v)
    parts = [
        f"মোট GPA {total}" if total else "",
        f"SSC ও HSC আলাদাভাবে {gpa('each')}" if gpa("each") else "",
        f"SSC GPA {gpa('ssc')}" if gpa("ssc") else "",
        f"HSC GPA {gpa('hsc')}" if gpa("hsc") else "",
        (rule.get("condition") or "").strip(),
    ]
    return ", ".join(p for p in parts if p)


def _same_text(a: str | None, b: str | None) -> bool:
    return unicodedata.normalize("NFC", a or "").strip() == unicodedata.normalize("NFC", b or "").strip()


_STREAMS = {"science": "বিজ্ঞান", "humanities": "মানবিক", "business": "বাণিজ্য"}


def _streams(rule: dict) -> str:
    names = [_STREAMS[g] for g in rule["groups"]] + (["অন্যান্য"] if rule["other_groups"] == "maybe" else [])
    return " ও ".join(filter(None, [", ".join(names[:-1]), names[-1]]))


def _told_apart(unit_rules: list[dict]) -> bool:
    """Several rules for one unit make sense only when each names its own streams."""
    groups = [g for rule in unit_rules for g in rule["groups"]]
    return len(unit_rules) == 1 or (
        all(r["groups"] for r in unit_rules)
        and len(groups) == len(set(groups))
        and sum(r["other_groups"] == "maybe" for r in unit_rules) <= 1
    )


def unit_details(
    cycle: AdmissionCycle | None,
    facts: list[ExtractedFact],
    unit_names: dict[str, str | None],
    exams: dict[str, list[str]],
    title: str = "",
) -> tuple[list[str], list[tuple[str, str]]]:
    """(one HTML block per unit, the rows that are the same for every unit).

    No blocks unless the checked rules cover several units and still match the official text. `exams`
    holds the exam times by unit code.
    """
    shared = cycle_details(cycle, facts)
    try:
        rules = RuleSet.model_validate(cycle.eligibility_rules).model_dump() if cycle else {}
    except ValidationError:  # none yet, or edited by hand
        rules = {}
    if _shape(facts) not in ("application", "circular") or not rules.get("units"):
        return [], shared
    if not _same_text(rules.get("source_text"), cycle.eligibility_bn):
        return [], shared
    if not all(_rule_text(rule) for rule in rules["units"]):
        return [], shared  # a unit without a condition would look as if it had none
    named: dict[str, list[dict]] = {}
    for rule in rules["units"]:
        for code in rule["unit_codes"]:
            named.setdefault(code, []).append(rule)
    wanted = {unit_code(f.unit) for f in facts}
    if wanted == {""}:
        wanted = {unit_code(u) for u in re.split(_AND, _title_units(title))}
    if "" in wanted:
        wanted = set()  # at least partly for everybody
    by_unit = all(rule["unit_codes"] for rule in rules["units"]) and any(
        set(rule["unit_codes"]) != set(named) for rule in rules["units"]
    )
    if not by_unit:  # the rules differ by the student's stream, not by unit
        if wanted or len(rules["units"]) < 2:
            return [], shared
        named = {f"{i}": [rule] for i, rule in enumerate(rules["units"])}
        exams = {}
    elif not wanted <= set(named) or not all(_told_apart(unit_rules) for unit_rules in named.values()):
        return [], shared
    fees = _fee_by_unit(cycle.application_fee_bn) if by_unit else {}
    if set(named) != set(fees):
        fees = {}
    if any(f.event_type == "exam" for f in facts):
        exams = {}  # the notice's own dates are already in the box

    blocks = []
    for code, unit_rules in sorted(named.items()) if by_unit else named.items():
        if wanted and code not in wanted:
            continue
        name = (unit_names.get(code) or "").strip() if by_unit else ""
        heading = _unit_phrase(code) if by_unit else unit_rules[0]["label"]
        if name and name != code:
            heading = f"{heading} ({name})"
        rows = [
            (f"✅ যোগ্যতা ({_streams(rule)})" if len(unit_rules) > 1 else "✅ যোগ্যতা", _rule_text(rule))
            for rule in unit_rules
        ]
        rows += [("💳 ফি", fees.get(code, "")), ("🗓 পরীক্ষা", "; ".join(exams.get(code, [])))]
        lines = [f"{label}: {html_escape(text)}" for label, text in rows if text]
        blocks.append("\n".join([f"🔹 <b>{html_escape(heading)}</b>", *lines]))
    split = {"✅ যোগ্যতা"} | ({"💳 ফি"} if fees else set())
    return blocks, [row for row in shared if row[0] not in split]


def post_link_lines(
    facts: list[ExtractedFact], links: PostLinks, institution: Institution, site: str | None, today: date
) -> str:
    """What a reader does next (apply, get the admit card, see the result), the notice, and our page."""
    shape = _shape(facts)
    closed = any(f.event_type == "application_deadline" and f.date and closing_day(f) < today for f in facts)
    action = {
        "application": ("আবেদন করো", None if closed else links.apply),
        "circular": ("আবেদন করো", None if closed else links.apply),
        "admit_card": ("প্রবেশপত্র নামাও", links.admit),
        "seat_plan": ("আসনবিন্যাস দেখো", links.notice),
        "result": ("ফলাফল দেখো", links.result or links.notice),
        "merit_list": ("মেধাতালিকা দেখো", links.result or links.notice),
        "waiting_list": ("তালিকা দেখো", links.result or links.notice),
    }.get(shape)
    official = [*([action] if action else []), ("মূল বিজ্ঞপ্তি", links.notice)]
    return link_lines(official, institution, site, portal=links.apply)


def link_lines(
    official: list[tuple[str, str | None]], institution: Institution, site: str | None, portal: str | None
) -> str:
    """The official links, then our page. Without a direct link: the admission portal, else the home page."""
    has_page = site and institution.slug != OTHER_SLUG
    page = f"{site.rstrip('/')}/u/{institution.slug}" if has_page else None
    first = (
        anchors(official)
        or anchors([("ভর্তির সাইট", portal)])
        or anchors([("মূল সাইট", institution.official_url)])
    )
    return "\n".join(line for line in (f"🔗 অফিসিয়াল: {first}" if first else "", site_line(page)) if line)


def story_line(url: str, source_name: str) -> str:
    """A newspaper story, named after the paper: "আজকের পত্রিকা (RSS) — খবরের তালিকা" is "আজকের পত্রিকা"."""
    link = anchors([(re.split(r"\s+[—(]", source_name)[0].strip() or "খবর", url)])
    return f"📰 পুরো লেখা: {link}" if link else ""


def site_line(url: str | None, label: str = "বিস্তারিত দেখো") -> str:
    link = anchors([(label, url)])
    return f"🌐 ওয়েবসাইট: {link}" if link else ""


def anchors(items: list[tuple[str, str | None]]) -> str:
    """'<a ...>label</a> | <a ...>label</a>' of the usable links, each address once."""
    out: dict[str, str] = {}
    for label, url in items:
        if href := _safe_http_href(url):
            out.setdefault(href, f'<a href="{href}">{html_escape(label)}</a>')
    return " | ".join(out.values())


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
    old_new: tuple[str, str] | None = None,
    summary_bn: str | None = None,
    today: date | None = None,
    session: str | None = None,
    details: list[tuple[str, str]] | None = None,
    unit_blocks: list[str] | None = None,
    own_title: bool = False,
    footer: str = "",
) -> str:
    """Render a Bangla HTML Telegram post guaranteed <= 4096 characters.

    `details` are (trusted HTML label, text) pairs, `unit_blocks` trusted HTML
    from `unit_details`. The summary is shown only when the post would otherwise be a bare headline.
    """
    today = today or date.today()
    shape = _shape(facts)
    unit_raw = _safe_unit(unit)
    session_bn = _session_bn(session)

    warn = shows_date = False
    if own_title:
        shape = "title"  # not an admission notice: our admission headlines would be untrue
    elif institution.slug == OTHER_SLUG:
        shape = "title"  # no institution name to build a headline around
    elif not unit_raw and _PROGRAMME_RE.search(title_bn or ""):
        shape = "title"  # the standard headline would hide which programme this is
    if kind == "date_change":
        label = EVENT_LABELS_BN.get(facts[0].event_type, "ভর্তি কার্যক্রম") if facts else "ভর্তি কার্যক্রম"
        what = label if label.endswith("তারিখ") else f"{genitive(label)} তারিখ"
        phrase = f"{what} পরিবর্তন করা হয়েছে।"
    elif shape == "title":
        phrase = ""
    else:
        phrase, warn, shows_date = _headline_phrase(shape, facts, today)

    if shape == "title" and kind != "date_change":
        title = (title_bn or "").strip() or "ভর্তি বিজ্ঞপ্তি"
        nick = nickname(institution)
        named = own_title and nick and normalize(title).startswith(normalize(nick))
        headline_text = _fit_escaped(title, 300) if named else _title_headline(institution, title)
    else:
        parts = [_subject(institution, possessive=True)]
        if session_bn:
            parts.append(f"{session_bn} শিক্ষাবর্ষের")
        if about := _unit_phrase(unit_raw) if unit_raw else _headline_units(shape, facts, title_bn):
            parts.append(html_escape(genitive(about)))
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
    if detail_block and len(unit_blocks or []) > 1:
        by_unit = all(re.search("ইউনিট|গ্রুপ", block.split("\n")[0]) for block in unit_blocks)
        detail_block = f"<b>{'সব ইউনিটের জন্য' if by_unit else 'অন্যান্য তথ্য'}</b>\n{detail_block}"
    detail_block = _join([*(unit_blocks or []), detail_block])
    summary = "" if box or detail_block else _fit_escaped((summary_bn or "").strip(), MAX_DETAIL_LEN)

    out = _join([headline, box, detail_block, summary, footer])
    if len(out) <= MAX_TELEGRAM_LEN:
        return out
    out = _join([headline, box, footer])
    return out if len(out) <= MAX_TELEGRAM_LEN else _join([headline, footer])


# --- evening digest -----------------------------------------------------------------------------


def render_digest(items: list[tuple[Institution, str]], today: date, *, footer: str = "") -> str:
    """Render the evening digest of low-priority items (HTML, <= 4096 chars)."""
    header = f"🗞 <b>আজকের ভর্তি আপডেট — {bn_date(today)}</b>"
    budget = MAX_TELEGRAM_LEN - len(header) - len(footer) - 4
    lines: list[str] = []
    used = 0
    for idx, (inst, raw_summary) in enumerate(items):
        summary = " ".join((raw_summary or "").split())
        name = f"📌 <b>{html_escape(plain_name(inst))}</b>"
        line = f"{name} — {_fit_escaped(summary, 300)}" if summary else name
        more = f"\n… আরও {to_bn_digits(len(items) - idx)}টি বিজ্ঞপ্তি"
        reserve = len(more) if idx < len(items) - 1 else 0
        if used + len(line) + 1 + reserve > budget:
            lines.append(more.strip())
            break
        lines.append(line)
        used += len(line) + 1
    return _join([header, "\n".join(lines), footer])
