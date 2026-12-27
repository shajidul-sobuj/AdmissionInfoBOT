"""Bangla/English text helpers: digit normalization, date formatting, admission keyword matching."""

import hashlib
import re
from datetime import date
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

BN_DIGITS = "০১২৩৪৫৬৭৮৯"
_TO_ASCII = str.maketrans(BN_DIGITS, "0123456789")
_TO_BN = str.maketrans("0123456789", BN_DIGITS)

BN_MONTHS = [
    "জানুয়ারি",
    "ফেব্রুয়ারি",
    "মার্চ",
    "এপ্রিল",
    "মে",
    "জুন",
    "জুলাই",
    "আগস্ট",
    "সেপ্টেম্বর",
    "অক্টোবর",
    "নভেম্বর",
    "ডিসেম্বর",
]
# Spelling variants seen on official notices.
BN_MONTH_VARIANTS = {
    1: ["জানুয়ারি", "জানুয়ারী", "জানুয়ারি", "জানুয়ারী"],
    2: ["ফেব্রুয়ারি", "ফেব্রুয়ারী", "ফেব্রুয়ারি", "ফেব্রুয়ারী"],
    3: ["মার্চ"],
    4: ["এপ্রিল"],
    5: ["মে"],
    6: ["জুন"],
    7: ["জুলাই"],
    8: ["আগস্ট", "আগষ্ট"],
    9: ["সেপ্টেম্বর"],
    10: ["অক্টোবর"],
    11: ["নভেম্বর"],
    12: ["ডিসেম্বর"],
}
EN_MONTHS = [
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
]  # fmt: skip

ADMISSION_KEYWORDS = [
    "ভর্তি", "আবেদন", "প্রবেশপত্র", "ফলাফল", "মেধাতালিকা", "মেধা তালিকা", "অপেক্ষমাণ", "আসন বিন্যাস",
    "ভর্তি পরীক্ষা", "গুচ্ছ", "রেজিস্ট্রেশন", "নিবন্ধন", "এমবিবিএস", "বিডিএস", "মাইগ্রেশন",
    "admission", "admit card", "result", "merit list", "waiting list", "seat plan", "application",
    "registration", "mbbs", "bds", "migration", "honours", "undergraduate",
]  # fmt: skip
_ADMISSION_RE = re.compile("|".join(re.escape(k) for k in ADMISSION_KEYWORDS), re.IGNORECASE)


def to_ascii_digits(s: str) -> str:
    return s.translate(_TO_ASCII)


def to_bn_digits(s: str | int) -> str:
    return str(s).translate(_TO_BN)


# য়, ড় and ঢ় exist as one code point and as letter + dot; sites use either, so compare one spelling.
_ONE_SPELLING = {"\u09df": "\u09af\u09bc", "\u09dc": "\u09a1\u09bc", "\u09dd": "\u09a2\u09bc"}


def _plain(s: str) -> str:
    """Lowercase, ASCII digits, unified whitespace."""
    s = to_ascii_digits(s).replace("\u200c", "").replace("\u200d", "")
    return re.sub(r"\s+", " ", s).strip().lower()


def normalize(s: str) -> str:
    """Lowercase, ASCII digits, unified whitespace and one spelling of য়/ড়/ঢ়."""
    s = _plain(s)
    for single, pair in _ONE_SPELLING.items():
        s = s.replace(single, pair)
    return s


def looks_admission_related(text: str) -> bool:
    return bool(_ADMISSION_RE.search(text or ""))


# Site menus and form labels use the same words as notices ("Undergraduate", "Admission Notice").
_MENU_WORDS = frozenset({
    "undergraduate", "graduate", "postgraduate", "masters", "admission", "admissions", "program",
    "programs", "programme", "programmes", "studies", "study", "research", "result", "results",
    "requirement", "requirements", "procedure", "dates", "apply", "online", "browse", "application",
    "form", "forms", "registration", "foreign", "students", "international", "student", "and", "of",
    "for", "the", "new", "old", "fill-up", "&", "email", "institutional", "id", "card", "course",
})  # fmt: skip
_MENU_BN_RE = re.compile(r"(আবেদন ও আপি?ী?ল ফরম|অভিযোগ দাখিল.*|আবেদন ফরম|রেজিস্ট্রেশন|নিবন্ধন|ভর্তি|ফলাফল|আবেদন)")


def is_menu_label(text: str) -> bool:
    """True for a bare menu entry or form label: it announces nothing."""
    t = normalize(text).strip(" :#-–")
    words = re.split(r"[\s/]+", t)
    return all(w.strip("():,.") in _MENU_WORDS for w in words) or bool(_MENU_BN_RE.fullmatch(t))


_MONTH_WORD = (
    "|".join(m[:3] for m in EN_MONTHS) + "|" + "|".join(v for vs in BN_MONTH_VARIANTS.values() for v in vs)
)
_DATE_RE = re.compile(
    rf"\d{{1,2}}(?:st|nd|rd|th|শে|ই|লা|রা|ঠা)?[\s,./-]*(?:{_MONTH_WORD})|(?:{_MONTH_WORD})[a-z]*\.?\s*\d{{1,2}}\b"
    r"|\b\d{1,2}[-/.]\d{1,2}[-/.](?:20)?\d{2}\b|\b20\d{2}-\d{2}-\d{2}\b"
)


def has_date(text: str) -> bool:
    return bool(_DATE_RE.search(normalize(text or "")))


_SESSION_YEARS_RE = re.compile(r"(?<!\d)(20\d{2})\s*[-–—/]\s*(?:20)?(\d{2})(?!\d)")


def latest_session_start(text: str) -> int | None:
    """2026 for "২০২৫-২৬ ... ২০২৬-২৭"; None when no academic session is written."""
    pairs = _SESSION_YEARS_RE.findall(to_ascii_digits(text or ""))
    starts = [int(a) for a, b in pairs if (int(a) + 1) % 100 == int(b)]
    return max(starts, default=None)


# Programmes for people who already have a degree. "\\b" does not work next to Bangla vowel signs.
_POSTGRAD_RE = re.compile(
    r"এম\.?\s?ফিল|পি\.?এইচ\.?\s?ডি|পিজিডি|মাস্টার্স|মাস্টার অব|স্নাতকোত্তর|এমবিএ|এমএফএ|এম\.?\s?ফার্ম|এমএড"
    r"|এমএসসি|এমএস |এম এ |M\.?\s?Phil\b|Ph\.?\s?D\b|\bPGD\b|Masters?\b|Master of\b|Post-?\s?graduate"
    r"|\bE?MBA\b|\bMFA\b|\bM\.?\s?(?:Pharm|Sc|Eng|Engg|Ed|Arch)\b|\bLL\.?M\b|\bM(?:SS|DS|PH|PT|S)\b",
    re.IGNORECASE,
)
_UNDERGRAD_RE = re.compile(
    r"স্নাতক(?!োত্তর)|সম্মান|অনার্স|১ম বর্ষ|প্রথম বর্ষ|এমবিবিএস|বিডিএস|বিবিএ|বিএসসি|বি\.?\s?ফার্ম|এলএলবি"
    r"|undergraduate|bachelor|honou?rs|\bHons\b|MBBS|\bB(?:DS|BA|BS|SS|FA)\b"
    r"|\bB\.?\s?(?:Sc|A|Pharm|Arch|Eng|Engg)\b|\bLL\.?B\b",
    re.IGNORECASE,
)


def is_postgraduate_only(title: str) -> bool:
    return bool(_POSTGRAD_RE.search(title or "")) and not _UNDERGRAD_RE.search(title or "")


# A Bangla letter running straight into a Latin one ("শ্রেণifying"); the reverse is normal ("PDFটি").
# Or any letter of a script our notices never use: Greek to Arabic, the other Indic scripts (not the
# shared danda), Thai to Tibetan, Kana, CJK, Hangul; and the "unreadable character" mark.
_MIXED_RE = re.compile(
    r"[\u0980-\u09e3][A-Za-z\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u024f]"
    r"|[\u0370-\u06ff\u0900-\u0963\u0966-\u097f\u0a00-\u0fff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\ufffd]"
)


def has_mixed_letters(text: str | None) -> bool:
    """True when AI-written Bangla has foreign letters inside its words (a known small-model fault)."""
    return bool(_MIXED_RE.search(text or ""))


# Notices no admission candidate acts on, whatever else their title says.
_OFFICE_RE = re.compile(
    r"নিয়োগ|দরপত্র|টেন্ডার|অনাপত্তি|পদোন্নতি|শ্রান্তি|নিলাম|কোটেশন|\b(?:e-?)?tender|\bNOC\b|recruitment|vacancy"
    r"|\bquotation|\bauction|job circular|(?:office|leave) order",
    re.IGNORECASE,
)
MIN_HEADING_CHARS = 20
TITLE_ONLY = "title only"  # documents.error of a heading left out by its title, never opened


def is_office_notice(title: str) -> bool:
    return bool(_OFFICE_RE.search(normalize(title)))


def matches_any(text: str, keywords: list[str]) -> bool:
    t = normalize(text)
    return any(normalize(k) in t for k in keywords)


def bn_date(d: date) -> str:
    return f"{to_bn_digits(d.day)} {BN_MONTHS[d.month - 1]} {to_bn_digits(d.year)}"


_BN_LETTER = "\u0980-\u09ff"
_ORDINAL_RE = re.compile(rf"(\d+)\s*(?:শে|ই|লা|রা|ঠা|তম|th|st|nd|rd)(?![a-z{_BN_LETTER}])")
_RANGE_SEP = r"\s*[-\u2013\u2014]\s*"
_SEPS = r"[\s,.\-/(')]*"  # what may sit between a date and an adjacent year
_NO_DIGIT_SEP_BEFORE = r"(?<!\d)(?<!\d[-/.:])"  # not inside a longer number / dotted chain / time
_NO_DIGIT_SEP_AFTER = r"(?![-/.]\d)(?!\d)"
_TIME_AFTER = r"(?:[:.]\d\d|\s*(?:am|pm|a\.m|p\.m)(?![a-z])|\s*(?:টা|টায়|ঘটিকা))"
_BAD = -1  # a malformed digit run (3 or 5+ digits) next to the date: never accept


def _month_names(month: int) -> list[str]:
    en = EN_MONTHS[month - 1]
    names = {en, en[:3]}
    if month == 9:
        names.add("sept")
    names |= {normalize(v) for v in BN_MONTH_VARIANTS[month]}
    return sorted(names, key=len, reverse=True)


_ANY_MONTH = "|".join(re.escape(n) for m in range(1, 13) for n in _month_names(m))
_MONTH_AHEAD = re.compile(rf"\s*(?:{_ANY_MONTH})")


def _day_alt(day: int) -> str:
    """The day, or a day range ("20-25") that ends or starts on it; never part of a longer number
    (so a session label such as 2026-27 is not read as a range ending on the 27th)."""
    d = rf"0?{day}"
    pre = _NO_DIGIT_SEP_BEFORE
    return rf"(?:{pre}{d}(?!\d)|{pre}\d{{1,2}}{_RANGE_SEP}{d}(?!\d)|{pre}{d}{_RANGE_SEP}\d{{1,2}}(?!\d))"


def _year_after(t: str, pos: int) -> int | None:
    """Year-like token right after `pos`: its value, None if there is none, _BAD if malformed."""
    m = re.compile(rf"{_SEPS}(\d+)").match(t, pos)
    if not m:
        return None
    run, rest = m.group(1), t[m.end() :]
    if len(run) == 4:
        return int(run)
    if len(run) == 2:
        if re.match(_TIME_AFTER, rest) or _MONTH_AHEAD.match(rest):
            return None  # a time of day or the day of a following date
        return 2000 + int(run)
    return None if len(run) == 1 else _BAD


def _before(t: str, pos: int) -> tuple[str, int]:
    """What sits right before `pos`: ("year", y), ("day", n), ("bad", 0) or ("none", 0)."""
    m = re.search(rf"(\d+){_SEPS}$", t[:pos])
    if not m:
        return "none", 0
    run = m.group(1)
    if len(run) == 4:
        return "year", int(run)
    return ("day", int(run)) if len(run) <= 2 else ("bad", 0)


def _prepare(text: str) -> str:
    return _ORDINAL_RE.sub(r"\1", normalize(text))


def date_reading(d: date, text: str) -> str | None:
    """How `text` writes the date `d`: "year" (a year is stated and equals d.year), "yearless"
    (no year-like token adjacent, so it cannot contradict d) or None (not written / contradicted).

    Bangladesh convention: numeric dates are day-month-year (2-digit years mean 20YY). Numbers are
    matched on digit boundaries (``4 Jan`` is not in ``24 Jan``).
    """
    t = _prepare(text)
    day, mm, yyyy, yy = d.day, d.month, d.year, d.year % 100
    pre, post = _NO_DIGIT_SEP_BEFORE, _NO_DIGIT_SEP_AFTER
    sep = r"\s*[-/.]\s*"
    numeric = rf"{pre}0?{day}{sep}0?{mm}{sep}(?:{yyyy}|{yy:02d}){post}"
    iso = rf"{pre}{yyyy}-{mm:02d}-{day:02d}{post}"
    if re.search(numeric, t) or re.search(iso, t):
        return "year"

    names = "|".join(re.escape(n) for n in _month_names(mm))
    # Latin names must end the word; Bangla names may take a case suffix (জানুয়ারিতে) but not
    # run into another word (মে vs মেধা).
    month = rf"(?:{names})(?:তে|র|ের)?(?![a-z{_BN_LETTER}])"
    found: set[str] = set()

    def judge(years: list[int | None]) -> None:
        stated = [y for y in years if y is not None]
        if _BAD in stated or any(y != yyyy for y in stated):
            return
        found.add("year" if stated else "yearless")

    # Day-first is the primary reading: "24 January 2027".
    for m in re.finditer(rf"{_day_alt(day)}(?:\s*of)?\s*{month}", t):
        kind, val = _before(t, m.start())
        before = val if kind == "year" else (_BAD if kind == "bad" else None)
        judge([before, _year_after(t, m.end())])
    # Month-first ("January 24, 2027") only when the month is not already someone's day-first
    # month, the day is not a time of day, and it does not run into another month.
    for m in re.finditer(rf"(?<![a-z{_BN_LETTER}]){month}\s*(?:the\s*)?{_day_alt(day)}", t):
        kind, val = _before(t, m.start())
        rest = t[m.end() :]
        if kind in ("day", "bad") or re.match(_TIME_AFTER, rest) or _MONTH_AHEAD.match(rest):
            continue
        judge([val if kind == "year" else None, _year_after(t, m.end())])
    if "year" in found:
        return "year"
    return "yearless" if found else None


def date_mentioned(d: date, text: str) -> bool:
    return date_reading(d, text) is not None


_TRACKING_PARAMS = frozenset({"fbclid", "gclid"})


def canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    kept = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
    ]
    query = urlencode(kept, doseq=True)
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/") or "/", query, ""))


def content_hash(url: str, title: str) -> str:
    # _plain, not normalize: stored hashes were made this way, and a new one would make old notices news.
    return hashlib.sha256(f"{canonical_url(url)}\n{_plain(title)}".encode()).hexdigest()


def html_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def strip_nul(s: str) -> str:
    """PostgreSQL text columns reject NUL characters; strip them from anything scraped."""
    return s.replace("\x00", "")
