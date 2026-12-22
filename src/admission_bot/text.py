"""Bangla/English text helpers: digit normalization, date formatting, admission keyword matching."""

import hashlib
import re
from datetime import date
from urllib.parse import urlsplit, urlunsplit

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


def normalize(s: str) -> str:
    """Lowercase, ASCII digits, unified whitespace, unified Bangla ya-phola forms."""
    s = to_ascii_digits(s).replace("‌", "").replace("‍", "")
    s = s.replace("য়", "য়")  # decomposed -> precomposed
    return re.sub(r"\s+", " ", s).strip().lower()


def looks_admission_related(text: str) -> bool:
    return bool(_ADMISSION_RE.search(text or ""))


def matches_any(text: str, keywords: list[str]) -> bool:
    t = normalize(text)
    return any(normalize(k) in t for k in keywords)


def bn_date(d: date) -> str:
    return f"{to_bn_digits(d.day)} {BN_MONTHS[d.month - 1]} {to_bn_digits(d.year)}"


_BN_LETTER = "\u0980-\u09ff"
_ORDINAL_RE = re.compile(rf"(\d+)\s*(?:শে|ই|লা|রা|ঠা|তম|th|st|nd|rd)(?![a-z{_BN_LETTER}])")
_SEP = r"\s*[-/.]\s*"
_RANGE_SEP = r"\s*[-\u2013\u2014]\s*"
_YEAR_AFTER = r"(?:\s*,?\s*(\d{4})(?!\d))?(?!\s*,?\s*\d{5})"


def _day_alt(day: int) -> str:
    """The day, or a day range ("20-25") that ends or starts on it; never a longer number."""
    d = rf"0?{day}"
    return (
        rf"(?:(?<!\d){d}(?!\d)|(?<!\d)\d{{1,2}}{_RANGE_SEP}{d}(?!\d)|(?<!\d){d}{_RANGE_SEP}\d{{1,2}}(?!\d))"
    )


def _month_names(month: int) -> list[str]:
    en = EN_MONTHS[month - 1]
    names = {en, en[:3]}
    if month == 9:
        names.add("sept")
    names |= {normalize(v) for v in BN_MONTH_VARIANTS[month]}
    return sorted(names, key=len, reverse=True)


def _prepare(text: str) -> str:
    t = normalize(text)
    t = re.sub(r"\s*([-/.])\s*", r"\1", t)
    return _ORDINAL_RE.sub(r"\1", t)


def date_mentioned(d: date, text: str) -> bool:
    """True if `text` writes the date `d` (Bangladesh convention: numeric dates are day-month-year).

    Numbers are matched on digit boundaries (``4 Jan`` is not in ``24 Jan``), and when the text
    states a year it must equal ``d.year`` (2-digit years mean 20YY). A year-less "24 January"
    cannot contradict ``d`` and is accepted.
    """
    t = _prepare(text)
    day, mm, yyyy, yy = d.day, d.month, d.year, d.year % 100
    dd, mon = rf"0?{day}", rf"0?{mm}"
    numeric = rf"(?<!\d){dd}[-/.]{mon}[-/.](?:{yyyy}|{yy:02d})(?!\d)"
    iso = rf"(?<!\d){yyyy}-{mm:02d}-{day:02d}(?!\d)"
    if re.search(numeric, t) or re.search(iso, t):
        return True
    names = "|".join(re.escape(n) for n in _month_names(mm))
    # Latin names must end the word; Bangla names may take a case suffix (জানুয়ারিতে) but not
    # run into another word (মে vs মেধা).
    month = rf"(?:{names})(?:তে|র|ের)?(?![a-z{_BN_LETTER}])"
    day_first = rf"{_day_alt(day)}(?:\s*of)?\s*(?<![a-z]){month}{_YEAR_AFTER}"
    month_first = rf"(?<![a-z{_BN_LETTER}]){month}\s*(?:the\s*)?{_day_alt(day)}{_YEAR_AFTER}"
    return any(
        m.group(1) is None or int(m.group(1)) == yyyy
        for pattern in (day_first, month_first)
        for m in re.finditer(pattern, t)
    )


def canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    return urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/") or "/", parts.query, "")
    )


def content_hash(url: str, title: str) -> str:
    return hashlib.sha256(f"{canonical_url(url)}\n{normalize(title)}".encode()).hexdigest()


def html_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def strip_nul(s: str) -> str:
    """PostgreSQL text columns reject NUL characters; strip them from anything scraped."""
    return s.replace("\x00", "")
