from datetime import date

import pytest

from admission_bot.analyze.evidence import check_evidence
from admission_bot.analyze.schema import ExtractedFact
from admission_bot.text import date_mentioned


def fact(evidence: str, d: date | None = date(2027, 1, 24), end: date | None = None) -> ExtractedFact:
    return ExtractedFact(event_type="exam", date=d, end_date=end, evidence=evidence, display_bn="পরীক্ষা")


def doc_with(snippet: str) -> str:
    return f"বিজ্ঞপ্তি\n\nভর্তি পরীক্ষা   {snippet}  অনুষ্ঠিত হবে।\nউপাচার্য ২০২৭"


@pytest.mark.parametrize(
    "snippet",
    [
        "২৪ জানুয়ারী ২০২৭",
        "২৪ জানুয়ারি ২০২৭",
        "24-01-2027",
        "24-01-27",
        "24.01.2027",
        "২৪/০১/২০২৭",
        "২৪শে জানুয়ারি",
        "২৪শে জানুয়ারি, ২০২৭",
        "24 Jan 2027",
        "24th January 2027",
        "January 24, 2027",
        "2027-01-24",
    ],
)
def test_accepted_spellings(snippet):
    assert check_evidence(fact(snippet), doc_with(snippet)) == []


def test_date_not_in_evidence():
    snippet = "২৪ জানুয়ারি ২০২৭"
    assert check_evidence(fact(snippet, date(2027, 1, 25)), doc_with(snippet)) == ["date_not_in_evidence"]


def test_evidence_not_in_document():
    probs = check_evidence(fact("২৪ জানুয়ারি ২০২৭"), "ভর্তি পরীক্ষা ২৫ জানুয়ারি ২০২৭")
    assert "evidence_not_in_document" in probs


def test_evidence_matches_after_normalization():
    doc = "ভর্তি  পরীক্ষা\n২৪   JANUARY 2027"
    assert check_evidence(fact("ভর্তি পরীক্ষা 24 january 2027"), doc) == []


def test_date_elsewhere_in_document_is_not_enough():
    doc = "আবেদন শেষ ২৪ জানুয়ারি ২০২৭। পরীক্ষা ৩০ জানুয়ারি ২০২৭।"
    assert check_evidence(fact("পরীক্ষা ৩০ জানুয়ারি ২০২৭"), doc) == ["date_not_in_evidence"]


def test_end_date_must_be_in_evidence():
    snippet = "২৪ জানুয়ারি ২০২৭"
    f = fact(snippet, date(2027, 1, 24), date(2027, 1, 28))
    assert check_evidence(f, doc_with(snippet)) == ["date_not_in_evidence"]


def test_undated_fact_needs_only_evidence():
    assert check_evidence(fact("ভর্তি পরীক্ষা", None), doc_with("x")) == []


def test_empty_evidence_rejected():
    assert check_evidence(fact("  ", None), "anything") == ["evidence_not_in_document"]


# SEC5: boundary / year safety of text.date_mentioned
@pytest.mark.parametrize(
    ("d", "text"),
    [
        (date(2027, 1, 4), "24 Jan 2027"),
        (date(2027, 1, 4), "24 January"),
        (date(2027, 1, 4), "২৪ জানুয়ারি ২০২৭"),
        (date(2027, 1, 4), "২৪ জানুয়ারী"),
        (date(2027, 1, 4), "24-01-2027"),
        (date(2027, 1, 2), "১২/০১/২০২৭"),
        (date(2027, 1, 24), "24 Jan 2026"),
        (date(2027, 1, 24), "২৪ জানুয়ারি ২০২৬"),
        (date(2027, 1, 24), "24/01/2026"),
        (date(2027, 1, 24), "24-01-26"),
        (date(2027, 1, 24), "2026-01-24"),
        (date(2027, 1, 24), "January 24, 2026"),
        (date(2027, 1, 24), "24 Jan 20277"),
        (date(2027, 5, 5), "৫ মেধা তালিকা"),
        (date(2027, 1, 24), "01/24/2027"),  # never month-first
    ],
)
def test_date_mentioned_rejects_lookalikes(d, text):
    assert not date_mentioned(d, text)


@pytest.mark.parametrize(
    ("d", "text"),
    [
        (date(2027, 1, 4), "4 Jan 2027"),
        (date(2027, 1, 4), "৪ জানুয়ারি ২০২৭"),
        (date(2027, 1, 2), "২/০১/২০২৭"),
        (date(2027, 1, 12), "১২/০১/২০২৭"),
        (date(2027, 1, 24), "24 January"),  # no year stated -> cannot contradict
        (date(2027, 1, 24), "২৪ জানুয়ারিতে"),
        (date(2027, 5, 5), "৫ মে ২০২৭"),
    ],
)
def test_date_mentioned_accepts(d, text):
    assert date_mentioned(d, text)


def test_date_range_evidence_supports_both_ends():
    snippet = "২০-২৫ জানুয়ারি ২০২৭"
    f = fact(snippet, date(2027, 1, 20), date(2027, 1, 25))
    assert check_evidence(f, doc_with(snippet)) == []
    assert check_evidence(fact(snippet, date(2027, 1, 5)), doc_with(snippet)) == ["date_not_in_evidence"]
    assert check_evidence(fact(snippet, date(2027, 1, 2)), doc_with(snippet)) == ["date_not_in_evidence"]


@pytest.mark.parametrize(
    ("snippet", "doc", "d"),
    [
        ("2/1/2027", "পরীক্ষা 12/1/2027 তারিখে", date(2027, 1, 2)),
        ("2 Jan", "exam 12 Jan 2027", date(2027, 1, 2)),
        ("4 Jan", "exam 24 Jan 2027", date(2027, 1, 4)),
        ("জানুয়ারি ২০২৭", "২৪ জানুয়ারি ২০২৭৫", date(2027, 1, 24)),
        ("24 January", "exam 24 January 2026", date(2027, 1, 24)),  # year omitted by the snippet
        ("24 January", "exam 24 January 2026 and later 2027", date(2027, 1, 24)),
    ],
)
def test_truncated_evidence_rejected(snippet, doc, d):
    assert check_evidence(fact(snippet, d), doc) != []


def test_partial_token_evidence_not_in_document():
    assert check_evidence(fact("4 Jan", date(2027, 1, 4)), "exam 24 Jan 2027") == ["evidence_not_in_document"]
    assert check_evidence(fact("24 Janu", date(2027, 1, 24)), "exam 24 January 2027") == [
        "evidence_not_in_document"
    ]


def test_yearless_evidence_needs_year_in_document():
    assert check_evidence(fact("24 January"), "exam 24 January. Session 2026") == ["year_not_in_document"]
    assert check_evidence(fact("২৪ জানুয়ারি"), "পরীক্ষা ২৪ জানুয়ারি। বর্ষ ২০২৭") == []
    assert check_evidence(fact("24 January"), "exam 24 January. Session 20277") == ["year_not_in_document"]


@pytest.mark.parametrize(
    "text",
    [
        "24 Jan 26",
        "24 January, 26",
        "২৪ জানুয়ারি ২৬",
        "24 Jan '26",
        "24 Jan (2026)",
        "2026 24 January",
        "3 January 24 February",
        "February 3, 24 January 2026",
        "2026-27 January",
        "1-24-01-2027",
        "01712-24-01-27",
        "24.01.2027.5",
        "10:24 January",
    ],
)
def test_lookalikes_do_not_support_jan_24_2027(text):
    assert not date_mentioned(date(2027, 1, 24), text)


@pytest.mark.parametrize(
    ("d", "text"),
    [
        (date(2027, 1, 10), "24 January 10:00"),
        (date(2027, 1, 10), "২৪ জানুয়ারি ১০টা"),
        (date(2027, 1, 10), "24 January 10 am"),
        (date(2027, 1, 27), "2026-27 January"),
        (date(2027, 1, 24), "3 January 24 February"),
    ],
)
def test_misread_day_rejected(d, text):
    assert not date_mentioned(d, text)


@pytest.mark.parametrize(
    "text",
    ["24 Jan 27", "24 January, 27", "২৪ জানুয়ারি ২৭", "24 Jan '27", "2027 24 January", "24/01/27 - 28/01/27"],
)
def test_two_digit_and_adjacent_years_accepted(text):
    assert date_mentioned(date(2027, 1, 24), text)


def test_two_digit_year_mismatch_rejected():
    assert not date_mentioned(date(2027, 1, 24), "24 Jan 26")
    assert check_evidence(fact("24 Jan 27"), "exam 24 Jan 27") == []
    assert check_evidence(fact("24 Jan 26"), "exam 24 Jan 26") == ["date_not_in_evidence"]


def test_january_is_read_however_its_letter_is_encoded():
    text = "২০২৭ সালের ১৬ জানুয়ারি রাত ১১টা ৫৯ মিনিট পর্যন্ত".replace("\u09af\u09bc", "\u09df")
    assert "\u09df" in text
    fact = ExtractedFact(
        event_type="application_deadline", date=date(2027, 1, 16), evidence=text, display_bn="শেষ তারিখ"
    )
    assert check_evidence(fact, f"আবেদন চলবে {text}।") == []
