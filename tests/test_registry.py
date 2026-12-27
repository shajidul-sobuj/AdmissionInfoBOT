from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from admission_bot.collect.parsers import _passes_keywords
from admission_bot.db.models import INSTITUTION_CATEGORIES, SOURCE_KINDS, Institution, Source
from admission_bot.registry.loader import DEFAULT_SEED, resolve_institution, seed_registry


@pytest.fixture
def seeded(db: Session) -> Session:
    seed_registry(db)
    return db


def _counts(db: Session) -> tuple[int, int]:
    return (
        db.scalar(select(func.count()).select_from(Institution)),
        db.scalar(select(func.count()).select_from(Source)),
    )


def test_seed_idempotent(db: Session) -> None:
    first = seed_registry(db)
    counts = _counts(db)
    second = seed_registry(db)
    assert _counts(db) == counts
    assert first.institutions_created == counts[0] and first.sources_created == counts[1]
    assert second.institutions_created == 0 and second.sources_created == 0
    assert second.institutions_updated == counts[0] and second.sources_updated == counts[1]


def test_seed_covers_spec_institutions(seeded: Session) -> None:
    slugs = set(seeded.scalars(select(Institution.slug)))
    expected = {"du", "ru", "cu", "ju", "buet", "ckruet", "sust", "gst", "agri", "nu", "medical",
                "nursing", "bup", "iu", "jnu", "ku", "other"}  # fmt: skip
    assert expected <= slugs


def test_seed_values_valid_and_linked(seeded: Session) -> None:
    for inst in seeded.scalars(select(Institution)):
        assert inst.category in INSTITUTION_CATEGORIES
    sources = list(seeded.scalars(select(Source)))
    assert len({s.url for s in sources}) == len(sources)
    for s in sources:
        assert s.kind in SOURCE_KINDS and 1 <= s.tier <= 3
    nu = seeded.scalar(select(Source).where(Source.url == "https://www.nu.ac.bd/admission-notice.php"))
    assert nu is not None and nu.institution is not None and nu.institution.slug == "nu"
    assert seeded.scalar(select(Source).where(Source.kind == "rss")) is not None


def test_seed_preserves_runtime_state(seeded: Session) -> None:
    src = seeded.scalar(select(Source).where(Source.kind == "rss"))
    src.baseline_done = True
    src.fail_count = 2
    seeded.commit()
    seed_registry(seeded)
    seeded.refresh(src)
    assert src.baseline_done is True and src.fail_count == 2


def test_seed_missing_institution_raises(db: Session, tmp_path: Path) -> None:
    bad = tmp_path / "seed.yaml"
    bad.write_text(
        "institutions: []\nsources:\n"
        "  - {name: x, url: 'https://x.test/', kind: rss, trust_tier: 2, institution: nope}\n"
    )
    with pytest.raises(ValueError, match="nope"):
        seed_registry(db, bad)


def test_default_seed_exists() -> None:
    assert DEFAULT_SEED.is_file()


def test_resolve_alias_word_boundary(seeded: Session) -> None:
    assert resolve_institution(seeded, "CUET admission").slug == "ckruet"
    assert resolve_institution(seeded, "CU admission").slug == "cu"


def test_resolve_bangla(seeded: Session) -> None:
    assert resolve_institution(seeded, "ঢাবির ক ইউনিট").slug == "du"


def test_resolve_in_longer_text_and_full_names(seeded: Session) -> None:
    assert resolve_institution(seeded, "Jagannath University admission 2026-27").slug == "jnu"
    assert resolve_institution(seeded, "খুলনা বিশ্ববিদ্যালয়ের ভর্তি বিজ্ঞপ্তি").slug == "ku"
    assert resolve_institution(seeded, "University of Dhaka").slug == "du"


def test_resolve_longest_alias_wins(seeded: Session) -> None:
    # "Islamic University of Technology"-style overlap: longer alias beats shorter one.
    assert resolve_institution(seeded, "Bangladesh University of Professionals").slug == "bup"
    assert resolve_institution(seeded, "জাতীয় বিশ্ববিদ্যালয়").slug == "nu"


def test_resolve_tie_is_deterministic(db: Session) -> None:
    db.add_all(
        [
            Institution(
                slug="b-inst",
                name_bn="ব",
                name_en="B",
                category="other",
                aliases=["Foo Uni"],
                popularity_tier=2,
            ),
            Institution(
                slug="a-inst",
                name_bn="অ",
                name_en="A",
                category="other",
                aliases=["Foo Uni"],
                popularity_tier=2,
            ),
            Institution(
                slug="t1-inst",
                name_bn="ট",
                name_en="T",
                category="other",
                aliases=["Foo Uni"],
                popularity_tier=1,
            ),
        ]
    )
    db.commit()
    assert resolve_institution(db, "foo uni").slug == "t1-inst"


def test_resolve_unknown_returns_none(seeded: Session) -> None:
    assert resolve_institution(seeded, "Hogwarts") is None
    assert resolve_institution(seeded, "") is None


def test_resolve_never_matches_other(seeded: Session) -> None:
    assert resolve_institution(seeded, "DU admission, other units").slug == "du"
    assert resolve_institution(seeded, "অন্যান্য বিশ্ববিদ্যালয়ের ভর্তি") is None
    assert resolve_institution(seeded, "other") is None


def test_resolve_generic_medical_words_do_not_outrank(seeded: Session) -> None:
    assert resolve_institution(seeded, "CU medical centre notice").slug == "cu"
    assert resolve_institution(seeded, "ঢাবি মেডিকেল সেন্টার").slug == "du"
    assert resolve_institution(seeded, "এমবিবিএস ভর্তি পরীক্ষার ফল").slug == "medical"


def test_seed_retires_a_source_but_never_switches_one_back_on(db: Session, tmp_path: Path) -> None:
    def seed(extra: str) -> Source:
        p = tmp_path / "s.yaml"
        row = f"{{name: X, url: 'https://x.ac.bd', kind: html, trust_tier: 1{extra}}}"
        p.write_text(f"institutions: []\nsources:\n  - {row}\n", encoding="utf-8")
        seed_registry(db, p)
        return db.scalars(select(Source).where(Source.url == "https://x.ac.bd")).one()

    assert seed("").enabled is True
    assert seed(", enabled: false").enabled is False
    assert seed("").enabled is False


def _passes(seeded: Session, slug: str, title: str) -> bool:
    inst = seeded.scalar(select(Institution).where(Institution.slug == slug))
    src = seeded.scalars(select(Source).where(Source.institution_id == inst.id)).one()
    return _passes_keywords(title, src.parser_config)


@pytest.mark.parametrize("slug", ["buet", "mist"])
@pytest.mark.parametrize(
    "line",
    ["Admit card download has started", "Application deadline extended", "প্রবেশপত্র ডাউনলোড শুরু",
     "আবেদনের সময়সীমা বৃদ্ধি", "Result of admission test"],
)  # fmt: skip
def test_portal_filters_keep_real_news(seeded: Session, slug: str, line: str) -> None:
    assert _passes(seeded, slug, line)


@pytest.mark.parametrize(
    ("slug", "title", "keep"),
    [
        ("bou", "Time extension for admission of BA/BSS Program, 3 Years (January - June, Batch 2027)", True),
        ("bou", "List of Eligible Applicants for Written Admission Test of B.Sc in CSE Program", True),
        ("bou", "Finally Selected Applicant List for Admission of MBA (Bangla) Program (12th Batch)", False),
        ("bou", "Time extension for admission of CLP Program, Term 271", False),
        ("bou", "Extended Admission Time Notice of MA and MSS Program (Last Part: 1 Year)", False),
        ("bou", "এমবিএ (বাংলা মাধ্যম) প্রোগ্রামের ১২তম ব্যাচের মৌখিক পরীক্ষা", False),
        ("aaub", "২০২৬-২০২৭ শিক্ষাবর্ষে ১ম বর্ষ স্নাতক শ্রেণিতে ভর্তি বিজ্ঞপ্তি", True),
        ("aaub", "২০২৬-২০২৭ শিক্ষাবর্ষে স্নাতকোত্তর শ্রেণিতে ভর্তি বিজ্ঞপ্তি", False),
        ("aaub", "২০২৬-২৭ শিক্ষাবর্ষে মাস্টার্স প্রোগ্রামে ভর্তি পরীক্ষার ফলাফল", False),
        ("bmu", "Admission Notice (Undergraduate Program) ›", True),
        ("bmu", "Admission Notice (Master's Program) ›", False),
    ],
)
def test_postgraduate_notices_stay_out_of_the_undergraduate_timeline(seeded, slug, title, keep) -> None:
    assert _passes(seeded, slug, title) is keep


def test_name_matches_however_the_bangla_letter_is_encoded(seeded):
    """Newspapers write য় as one code point, our list as two."""
    name = "ইসলামী বিশ্ববিদ্যালয়".replace("\u09af\u09bc", "\u09df")
    assert "\u09df" in name
    assert resolve_institution(seeded, name).slug == "iu"
