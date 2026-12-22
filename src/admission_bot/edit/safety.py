"""Unsafe-text filter shared between Editor and Reminder rendering."""

import re
import unicodedata

from admission_bot.text import to_ascii_digits

_URL_OR_DOMAIN_RE = re.compile(
    r"(?:https?|ftp|tg)://|mailto:|www\."
    r"|(?<![A-Za-z0-9._%+-])[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\.[A-Za-z]{2,}(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_HANDLE_RE = re.compile(r"@[A-Za-z0-9_]+")
_PHONE_TEN_RE = re.compile(r"(?<!\d)\d{10,}(?!\d)")
# Searched inside each digit segment (digits joined across any non-letter separators).
_MOBILE_RE = re.compile(r"(?:880)?0?1[3-9]\d{8}|880\d{6,}")
_HOTLINE_RE = re.compile(r"0\d{9,10}")  # landline / 096xx hotlines
_NUM_DATE_RE = re.compile(  # only plausible day/month/year with one repeated separator
    r"(?<![\d/.\-])(?:0?[1-9]|[12]\d|3[01])([/.\-])(?:0?[1-9]|1[0-2])\1(?:20)?\d{2}(?![/.\-]?\d)"
)
_DOT_LOOKALIKES = str.maketrans({"\u3002": ".", "\uff0e": ".", "\uff61": "."})
_EXTRA_IGNORABLE = (
    ("\u034f", "\u034f"), ("\u115f", "\u1160"), ("\u17b4", "\u17b5"), ("\u180b", "\u180f"),
    ("\u3164", "\u3164"), ("\ufe00", "\ufe0f"), ("\uffa0", "\uffa0"), ("\U000e0000", "\U000e0fff"),
)  # fmt: skip


def _ignorable(c: str) -> bool:
    return unicodedata.category(c) == "Cf" or any(lo <= c <= hi for lo, hi in _EXTRA_IGNORABLE)


def _canon(value: str) -> str:
    """NFKC, map IDNA dot look-alikes to '.', drop default-ignorable (invisible) characters."""
    value = unicodedata.normalize("NFKC", value).translate(_DOT_LOOKALIKES)
    return "".join(c for c in value if not _ignorable(c))


def _phone_segments(value: str) -> list[str]:
    """Digit runs joined across any non-letter separators (spaces, newlines, punctuation, '+', marks
    not attached to letters). Letters (L/M) end a segment, so numbers in normal prose don't merge.
    Numeric dates are removed first so date ranges are not read as phone numbers."""
    text = _NUM_DATE_RE.sub(" x ", to_ascii_digits(value))
    segments, cur = [], []
    prev_letter = False
    for c in text:
        cat = unicodedata.category(c)[0]
        if c.isdigit():
            cur.append(c)
            prev_letter = False
        elif cat == "L" or (
            cat == "M" and prev_letter
        ):  # a mark ends a segment only when it sits on a letter
            if cur:
                segments.append("".join(cur))
            cur = []
            prev_letter = True
        elif cat != "M":
            prev_letter = False
    if cur:
        segments.append("".join(cur))
    return segments


def _text_is_unsafe(value: str | None) -> bool:
    if not value:
        return False
    for form in (value, _canon(value)):  # check raw and canonical: what is published is the raw text
        if _URL_OR_DOMAIN_RE.search(form) or _HANDLE_RE.search(form):
            return True
        if _PHONE_TEN_RE.search(to_ascii_digits(form)):
            return True
    # Phone numbers: separators of any kind or length are ignored.
    return any(_MOBILE_RE.search(seg) or _HOTLINE_RE.search(seg) for seg in _phone_segments(_canon(value)))
