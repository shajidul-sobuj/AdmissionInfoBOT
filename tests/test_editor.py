from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from admission_bot.analyze.schema import ExtractedFact, ExtractionResult, Links
from admission_bot.config import Settings
from admission_bot.db.models import (
    AdmissionCycle,
    AppSetting,
    Change,
    Document,
    EventDocument,
    Extraction,
    Institution,
    Post,
    Source,
    TimelineEvent,
    Unit,
)
from admission_bot.edit.editor import edit

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None)


@pytest.fixture
def world(db: Session):
    du = Institution(
        slug="du", name_bn="ঢাকা বিশ্ববিদ্যালয়", name_en="University of Dhaka", short="DU",
        category="public", aliases=["DU"], official_url="https://www.du.ac.bd", popularity_tier=1,
    )  # fmt: skip
    nsu = Institution(
        slug="nsu", name_bn="নর্থ সাউথ বিশ্ববিদ্যালয়", name_en="North South University", short="NSU",
        category="private", aliases=["NSU"], official_url="https://www.northsouth.edu", popularity_tier=2,
    )  # fmt: skip
    other = Institution(slug="other", name_bn="অন্যান্য", name_en="Other", category="other", aliases=[])
    db.add_all([du, nsu, other])
    db.flush()
    db.add(AdmissionCycle(institution_id=du.id, session="2026-27", active=True))
    db.add(AdmissionCycle(institution_id=nsu.id, session="2026-27", active=True))
    db.add(
        Source(
            name="DU", url="https://www.du.ac.bd/n", kind="html", tier=1,
            institution_id=du.id, baseline_done=True,
        )
    )
    db.add(
        Source(
            name="NSU", url="https://www.northsouth.edu/n", kind="html", tier=1,
            institution_id=nsu.id, baseline_done=True,
        )
    )
    db.add(Source(name="News", url="https://news.example.com/", kind="rss", tier=2, baseline_done=True))
    db.commit()
    return db


def make_result(**kw) -> ExtractionResult:
    base = dict(
        is_admission_notice=True,
        institution_name="University of Dhaka",
        session="2026-27",
        title_bn="ঢাবি ভর্তি বিজ্ঞপ্তি ২০২৬-২৭",
        summary_bn="অনলাইনে আবেদন গ্রহণ চলছে।",
        facts=[
            ExtractedFact(
                event_type="application_deadline",
                unit="Ka",
                date=date(2027, 1, 24),
                evidence="Last date 24 January 2027",
                display_bn="আবেদনের শেষ তারিখ",
            )
        ],
        links=Links(apply="https://admission.du.ac.bd/apply"),
        confidence=0.95,
    )
    base.update(kw)
    return ExtractionResult(**base)


def add_analyzed(
    db: Session,
    res: ExtractionResult,
    *,
    source_name: str = "DU",
    inst_slug: str | None = "du",
    publishable: bool = True,
    confirmed_official: bool = False,
    evidence_problems: list[str] | None = None,
    validation_problems: list[str] | None = None,
    scanned: bool = False,
    baseline: bool = False,
    published_at: datetime | None = None,
    confidence: float | None = None,
) -> tuple[Document, Extraction]:
    src = db.scalar(select(Source).where(Source.name == source_name))
    inst = db.scalar(select(Institution).where(Institution.slug == inst_slug)) if inst_slug else None
    last_id = db.scalar(select(Document.id).order_by(Document.id.desc())) or 0
    url = f"{src.url}/doc-{last_id + 1}"
    doc = Document(
        source_id=src.id,
        institution_id=inst.id if inst else None,
        url=url,
        title=res.title_bn,
        published_at=published_at,
        content_hash=url[-60:].ljust(64, "x"),
        text="notice text",
        tier=src.tier,
        status="analyzed",
        baseline=baseline,
    )
    db.add(doc)
    db.flush()
    ex = Extraction(
        document_id=doc.id,
        provider="gemini",
        model="gemini-flash",
        raw=res.model_dump(mode="json"),
        evidence_problems=evidence_problems or [],
        validation_problems=validation_problems or [],
        confidence=Decimal(str(round(res.confidence if confidence is None else confidence, 2))),
        publishable=publishable,
        scanned=scanned,
        confirmed_official=confirmed_official,
    )
    db.add(ex)
    db.commit()
    return doc, ex


def test_publishable_creates_scheduled_post(world, settings):
    doc, ex = add_analyzed(world, make_result())
    stats = edit(world, settings, NOW)
    world.refresh(doc), world.refresh(ex)

    assert stats["posts_scheduled"] == 1 and stats["events_created"] == 1
    assert ex.edited_at is not None and doc.public is True

    unit = world.scalars(select(Unit)).one()
    assert unit.code == "Ka"
    ev = world.scalars(select(TimelineEvent)).one()
    assert (ev.event_type, ev.date, ev.verification, ev.unit_id, ev.document_id) == (
        "application_deadline", date(2027, 1, 24), "official", unit.id, doc.id,
    )  # fmt: skip
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == doc.institution_id))
    assert cycle.apply_url == "https://admission.du.ac.bd/apply"

    post = world.scalars(select(Post)).one()
    assert post.kind == "new_notice"
    assert post.status == "scheduled"
    assert post.scheduled_for is not None
    assert post.decided_by == "auto"
    assert post.document_id == doc.id and post.timeline_event_id == ev.id
    assert "২৪ জানুয়ারি ২০২৭" in post.text

    applied = world.scalars(select(Change).where(Change.status == "applied")).all()
    assert any(c.field == "apply_url" and c.decided_by == "auto" for c in applied)
    assert any(c.entity == "timeline_event" and c.decided_by == "auto" for c in applied)

    # Idempotent on re-run.
    stats2 = edit(world, settings, NOW)
    assert stats2["processed"] == 0
    assert len(world.scalars(select(Post)).all()) == 1


def test_unpublishable_creates_pending_with_reason(world, settings):
    doc, _ = add_analyzed(
        world,
        make_result(),
        source_name="News",
        publishable=False,
        evidence_problems=["date_not_in_evidence"],
        validation_problems=["stale_date"],
    )
    stats = edit(world, settings, NOW)
    assert stats["posts_pending"] == 1 and stats["posts_scheduled"] == 0
    assert world.scalars(select(TimelineEvent)).all() == []
    assert world.scalars(select(Unit)).all() == []

    post = world.scalars(select(Post)).one()
    assert post.status == "pending_approval"
    assert post.scheduled_for is None
    assert post.document_id == doc.id
    assert "date_not_in_evidence" in (post.reason or "")
    assert "stale_date" in (post.reason or "")
    assert "unconfirmed_t2" in (post.reason or "")


def test_baseline_creates_no_posts(world, settings):
    # Case 1: Document.baseline=True (as Collector/Analyst mark it, with validation_problems=["baseline"]).
    add_analyzed(
        world,
        make_result(),
        publishable=False,
        validation_problems=["baseline"],
        baseline=True,
    )
    # Case 2: Source.baseline_done=False.
    nsu_src = world.scalar(select(Source).where(Source.name == "NSU"))
    nsu_src.baseline_done = False
    world.commit()
    add_analyzed(
        world,
        make_result(institution_name="North South University", links=Links()),
        source_name="NSU",
        inst_slug="nsu",
        publishable=True,
        baseline=False,
    )
    stats = edit(world, settings, NOW)
    world.refresh(nsu_src)
    assert world.scalars(select(Post)).all() == []
    assert stats["baseline_skipped"] == 2
    assert nsu_src.baseline_done is True
    # Clean T1 baseline docs still populate TimelineEvent profiles silently.
    assert len(world.scalars(select(TimelineEvent)).all()) == 2


def test_newer_official_date_supersedes_and_posts_date_change(world, settings):
    d1, _ = add_analyzed(
        world,
        make_result(
            facts=[
                ExtractedFact(
                    event_type="exam", unit="Ka", date=date(2027, 2, 1),
                    evidence="Exam 1 February 2027", display_bn="ভর্তি পরীক্ষা",
                )
            ]
        ),
        published_at=datetime(2026, 12, 20, 10, 0, tzinfo=UTC),
    )
    edit(world, settings, NOW)

    d2, _ = add_analyzed(
        world,
        make_result(
            title_bn="পরীক্ষার তারিখ পরিবর্তন",
            facts=[
                ExtractedFact(
                    event_type="exam", unit="Ka", date=date(2027, 2, 10),
                    evidence="Exam 10 February 2027", display_bn="ভর্তি পরীক্ষা",
                )
            ],
        ),
        published_at=datetime(2026, 12, 22, 10, 0, tzinfo=UTC),
    )
    stats = edit(world, settings, NOW)
    assert stats["events_updated"] == 1 and stats["posts_scheduled"] == 1

    ev = world.scalars(select(TimelineEvent)).one()
    assert ev.date == date(2027, 2, 10) and ev.document_id == d2.id and ev.verification == "official"

    ch = world.scalars(
        select(Change).where(
            Change.entity == "timeline_event", Change.field == "date", Change.document_id == d2.id
        )
    ).one()
    assert (ch.status, ch.decided_by, ch.old_value, ch.new_value, ch.document_id) == (
        "applied", "auto", "2027-02-01", "2027-02-10", d2.id,
    )  # fmt: skip

    posts = world.scalars(select(Post).order_by(Post.id)).all()
    assert len(posts) == 2
    assert posts[1].kind == "date_change" and posts[1].status == "scheduled"
    assert "পুরনো → নতুন" in posts[1].text
    assert "১ ফেব্রুয়ারি ২০২৭" in posts[1].text and "১০ ফেব্রুয়ারি ২০২৭" in posts[1].text
    # Old doc kept in corroboration table.
    assert world.get(EventDocument, (ev.id, d1.id)) is not None


def test_fee_change_always_pending(world, settings):
    doc, _ = add_analyzed(
        world,
        make_result(
            fee_bn="আবেদন ফি ১০৫০ টাকা",
            eligibility_bn="ন্যূনতম জিপিএ ৮.০০",
            exam_pattern_bn="এমসিকিউ ৬০ + লিখিত ৪০",
        ),
    )
    edit(world, settings, NOW)
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == doc.institution_id))
    assert cycle.application_fee_bn is None
    assert cycle.eligibility_bn is None
    assert cycle.exam_pattern_bn is None

    pending = world.scalars(select(Change).where(Change.status == "pending")).all()
    by_field = {c.field: c for c in pending}
    assert set(by_field) == {"application_fee_bn", "eligibility_bn", "exam_pattern_bn"}
    assert by_field["application_fee_bn"].new_value == "আবেদন ফি ১০৫০ টাকা"


def test_t2_conflict_with_official_is_pending(world, settings):
    add_analyzed(
        world,
        make_result(
            facts=[
                ExtractedFact(
                    event_type="exam", unit="", date=date(2027, 2, 1),
                    evidence="Exam 1 February 2027", display_bn="ভর্তি পরীক্ষা",
                )
            ]
        ),
    )
    edit(world, settings, NOW)

    # T2 news (even if marked publishable / confirmed) cannot auto-change an official date.
    d2, _ = add_analyzed(
        world,
        make_result(
            facts=[
                ExtractedFact(
                    event_type="exam", unit="", date=date(2027, 2, 12),
                    evidence="Exam 12 February 2027", display_bn="ভর্তি পরীক্ষা",
                )
            ]
        ),
        source_name="News",
        publishable=True,
        confirmed_official=True,
    )
    stats = edit(world, settings, NOW)
    ev = world.scalars(select(TimelineEvent)).one()
    assert ev.date == date(2027, 2, 1)  # unchanged
    ch = world.scalars(select(Change).where(Change.status == "pending", Change.field == "date")).one()
    assert (ch.old_value, ch.new_value, ch.document_id) == ("2027-02-01", "2027-02-12", d2.id)
    assert stats["posts_scheduled"] == 0
    posts = world.scalars(select(Post).order_by(Post.id)).all()
    assert len(posts) == 2 and posts[1].status == "pending_approval"


def test_admin_approved_value_never_auto_changed(world, settings):
    du = world.scalar(select(Institution).where(Institution.slug == "du"))
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == du.id))
    ev = TimelineEvent(
        cycle_id=cycle.id, event_type="exam", date=date(2027, 2, 1),
        display_bn="ভর্তি পরীক্ষা", verification="admin_approved",
    )  # fmt: skip
    world.add(ev)
    world.commit()

    d_new, _ = add_analyzed(
        world,
        make_result(
            facts=[
                ExtractedFact(
                    event_type="exam", unit="", date=date(2027, 2, 15),
                    evidence="Exam 15 February 2027", display_bn="ভর্তি পরীক্ষা",
                )
            ]
        ),
    )
    stats = edit(world, settings, NOW)
    world.refresh(ev)
    assert ev.date == date(2027, 2, 1) and ev.verification == "admin_approved"
    ch = world.scalars(select(Change).where(Change.status == "pending", Change.field == "date")).one()
    assert (ch.old_value, ch.new_value, ch.document_id) == ("2027-02-01", "2027-02-15", d_new.id)
    assert stats["posts_scheduled"] == 0
    post = world.scalars(select(Post)).one()
    assert post.status == "pending_approval"


def test_low_priority_goes_to_digest_slot(world, settings):
    # Private university -> low priority -> scheduled_for=None (Ruling R5).
    add_analyzed(
        world,
        make_result(
            institution_name="North South University",
            facts=[
                ExtractedFact(
                    event_type="application_start", unit="", date=date(2027, 1, 24),
                    evidence="Application starts 24 January 2027", display_bn="আবেদন শুরু",
                )
            ],
            links=Links(),
        ),
        source_name="NSU",
        inst_slug="nsu",
    )
    edit(world, settings, NOW)
    post = world.scalars(select(Post)).one()
    assert post.status == "scheduled"
    assert post.priority_level == "low"
    assert post.scheduled_for is None


def test_paused_blocks_auto(world, settings):
    world.add(AppSetting(key="paused", value=True))
    world.commit()
    add_analyzed(world, make_result())
    stats = edit(world, settings, NOW)
    assert stats["posts_scheduled"] == 0 and stats["posts_pending"] == 1
    post = world.scalars(select(Post)).one()
    assert post.status == "pending_approval"
    assert post.scheduled_for is None
    assert "paused" in (post.reason or "")


def test_duplicate_event_links_corroboration_and_creates_no_post(world, settings):
    add_analyzed(world, make_result())
    edit(world, settings, NOW)
    ev = world.scalars(select(TimelineEvent)).one()

    d2, _ = add_analyzed(world, make_result())
    stats = edit(world, settings, NOW)
    assert stats["events_corroborated"] == 1
    assert stats["posts_scheduled"] == 0 and stats["posts_pending"] == 0
    assert len(world.scalars(select(Post)).all()) == 1
    assert world.get(EventDocument, (ev.id, d2.id)) is not None


def test_official_fact_upgrades_unverified_event(world, settings):
    du = world.scalar(select(Institution).where(Institution.slug == "du"))
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == du.id))
    news_src = world.scalar(select(Source).where(Source.name == "News"))
    old_doc = Document(
        source_id=news_src.id, institution_id=du.id, url="https://news.example.com/old",
        title="old", content_hash="a" * 64, tier=2, status="analyzed",
    )  # fmt: skip
    world.add(old_doc)
    world.flush()
    ev = TimelineEvent(
        cycle_id=cycle.id, event_type="application_deadline", date=date(2027, 1, 24),
        display_bn="পুরনো লেখা", time_text=None, verification="unverified", document_id=old_doc.id,
    )  # fmt: skip
    world.add(ev)
    world.commit()

    new_doc, _ = add_analyzed(
        world,
        make_result(
            facts=[
                ExtractedFact(
                    event_type="application_deadline", unit="", date=date(2027, 1, 24),
                    end_date=date(2027, 1, 25), time_text="রাত ১১:৫৯",
                    evidence="Last date 24 January 2027", display_bn="আবেদনের শেষ তারিখ",
                )
            ]
        ),
    )
    stats = edit(world, settings, NOW)
    world.refresh(ev)
    assert stats["events_upgraded"] == 1 and stats["posts_scheduled"] == 1
    assert ev.verification == "official"
    assert ev.document_id == new_doc.id
    assert ev.display_bn == "আবেদনের শেষ তারিখ"
    assert ev.end_date == date(2027, 1, 25)
    assert ev.time_text == "রাত ১১:৫৯"
    assert world.get(EventDocument, (ev.id, old_doc.id)) is not None


def test_two_dates_same_event_type_in_same_notice_are_not_date_change(world, settings):
    res = make_result(
        facts=[
            ExtractedFact(
                event_type="exam", unit="", date=date(2027, 2, 1),
                evidence="Phase 1 exam 1 February 2027", display_bn="১ম ধাপ পরীক্ষা",
            ),
            ExtractedFact(
                event_type="exam", unit="", date=date(2027, 2, 8),
                evidence="Phase 2 exam 8 February 2027", display_bn="২য় ধাপ পরীক্ষা",
            ),
        ]
    )
    add_analyzed(world, res)
    edit(world, settings, NOW)
    events = world.scalars(select(TimelineEvent).order_by(TimelineEvent.date)).all()
    assert [e.date for e in events] == [date(2027, 2, 1), date(2027, 2, 8)]
    post = world.scalars(select(Post)).one()
    assert post.kind == "new_notice"
