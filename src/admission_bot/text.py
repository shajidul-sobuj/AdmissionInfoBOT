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


def date_text_variants(d: date) -> list[str]:
    """Ways an official notice may write this date, already normalized (ASCII digits, lowercase)."""
    dd, mm, yyyy, yy = d.day, d.month, d.year, d.year % 100
    out: set[str] = set()
    for day in {f"{dd}", f"{dd:02d}"}:
        for mon in {f"{mm}", f"{mm:02d}"}:
            for sep in "-/.":
                out.add(f"{day}{sep}{mon}{sep}{yyyy}")
                out.add(f"{day}{sep}{mon}{sep}{yy:02d}")
        out.add(f"{yyyy}-{mm:02d}-{dd:02d}")
        en = EN_MONTHS[mm - 1]
        for month_name in {en, en[:3]}:
            out.add(f"{day} {month_name}")
            out.add(f"{month_name} {day}")
        for bn in BN_MONTH_VARIANTS[mm]:
            out.add(normalize(f"{day} {bn}"))
            out.add(normalize(f"{day} ই {bn}"))
    return sorted(out)


def date_mentioned(d: date, text: str) -> bool:
    t = normalize(text)
    t_compact = re.sub(r"\s*([-/.])\s*", r"\1", t)
    # Bangla ordinal suffixes ("২৪শে", "২২ তারিখ") -> strip after digits
    t_compact = re.sub(r"(\d+)\s*(?:শে|ই|লা|রা|ঠা|তম|th|st|nd|rd)\b", r"\1", t_compact)
    return any(v in t_compact for v in date_text_variants(d))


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
