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
            name="DU",
            url="https://www.du.ac.bd/n",
            kind="html",
            tier=1,
            institution_id=du.id,
            baseline_done=True,
        )
    )
    db.add(
        Source(
            name="NSU",
            url="https://www.northsouth.edu/n",
            kind="html",
            tier=1,
            institution_id=nsu.id,
            baseline_done=True,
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
                    event_type="exam",
                    unit="Ka",
                    date=date(2027, 2, 1),
                    evidence="Exam 1 February 2027",
                    display_bn="ভর্তি পরীক্ষা",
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
                    event_type="exam",
                    unit="Ka",
                    date=date(2027, 2, 10),
                    evidence="Exam 10 February 2027",
                    display_bn="ভর্তি পরীক্ষা",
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
    assert "আগে:" in posts[1].text and "এখন:" in posts[1].text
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
                    event_type="exam",
                    unit="",
                    date=date(2027, 2, 1),
                    evidence="Exam 1 February 2027",
                    display_bn="ভর্তি পরীক্ষা",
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
                    event_type="exam",
                    unit="",
                    date=date(2027, 2, 12),
                    evidence="Exam 12 February 2027",
                    display_bn="ভর্তি পরীক্ষা",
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
                    event_type="exam",
                    unit="",
                    date=date(2027, 2, 15),
                    evidence="Exam 15 February 2027",
                    display_bn="ভর্তি পরীক্ষা",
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
                    event_type="application_start",
                    unit="",
                    date=date(2027, 1, 24),
                    evidence="Application starts 24 January 2027",
                    display_bn="আবেদন শুরু",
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
                    event_type="application_deadline",
                    unit="",
                    date=date(2027, 1, 24),
                    end_date=date(2027, 1, 25),
                    time_text="রাত ১১:৫৯",
                    evidence="Last date 24 January 2027",
                    display_bn="আবেদনের শেষ তারিখ",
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
                event_type="exam",
                unit="",
                date=date(2027, 2, 1),
                evidence="Phase 1 exam 1 February 2027",
                display_bn="১ম ধাপ পরীক্ষা",
            ),
            ExtractedFact(
                event_type="exam",
                unit="",
                date=date(2027, 2, 8),
                evidence="Phase 2 exam 8 February 2027",
                display_bn="২য় ধাপ পরীক্ষা",
            ),
        ]
    )
    add_analyzed(world, res)
    edit(world, settings, NOW)
    events = world.scalars(select(TimelineEvent).order_by(TimelineEvent.date)).all()
    assert [e.date for e in events] == [date(2027, 2, 1), date(2027, 2, 8)]
    post = world.scalars(select(Post)).one()
    assert post.kind == "new_notice"


def test_bad_extraction_isolated_and_second_doc_still_posted(world, settings):
    d1, ex1 = add_analyzed(world, make_result())
    ex1.raw = {"foo": 1}
    world.commit()
    d2, ex2 = add_analyzed(world, make_result())

    stats = edit(world, settings, NOW)
    world.refresh(d1), world.refresh(ex1), world.refresh(d2), world.refresh(ex2)

    assert stats["errors"] == 1
    assert stats["posts_scheduled"] == 1
    assert d1.status == "needs_review" and d1.error and "ValidationError" in d1.error
    assert ex1.edited_at is not None
    assert ex2.edited_at is not None

    post = world.scalars(select(Post)).one()
    assert post.document_id == d2.id and post.status == "scheduled"

    # Second run processes nothing new (does not stall on the bad doc).
    stats2 = edit(world, settings, NOW)
    assert stats2["processed"] == 0 and stats2["errors"] == 0


def test_render_error_rolls_back_only_failing_doc_savepoint(world, settings, monkeypatch):
    from admission_bot.edit import editor as editor_mod

    d1, ex1 = add_analyzed(world, make_result(title_bn="BOOM"))
    d2, ex2 = add_analyzed(
        world,
        make_result(
            title_bn="OK",
            facts=[
                ExtractedFact(
                    event_type="exam",
                    unit="Kha",
                    date=date(2027, 2, 5),
                    evidence="Exam 5 February 2027",
                    display_bn="ভর্তি পরীক্ষা",
                )
            ],
        ),
    )

    real_render = editor_mod.render_post

    def flaky_render(*args, **kwargs):
        if kwargs.get("title_bn") == "BOOM":
            raise RuntimeError("render exploded")
        return real_render(*args, **kwargs)

    monkeypatch.setattr(editor_mod, "render_post", flaky_render)

    stats = edit(world, settings, NOW)
    world.refresh(d1), world.refresh(ex1), world.refresh(d2), world.refresh(ex2)

    assert stats["errors"] == 1 and stats["events_created"] == 1 and stats["posts_scheduled"] == 1
    assert d1.status == "needs_review" and "render exploded" in (d1.error or "")
    assert ex1.edited_at is not None
    # Savepoint rolled back doc 1's TimelineEvent/Unit; only doc 2's rows exist.
    events = world.scalars(select(TimelineEvent)).all()
    assert len(events) == 1 and events[0].document_id == d2.id
    assert len(world.scalars(select(Post)).all()) == 1


def test_auto_post_requires_at_least_one_fact(world, settings):
    add_analyzed(world, make_result(facts=[]))
    stats = edit(world, settings, NOW)
    assert stats["posts_scheduled"] == 0 and stats["posts_pending"] == 1
    post = world.scalars(select(Post)).one()
    assert post.status == "pending_approval" and post.scheduled_for is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"summary_bn": "বিস্তারিত দেখুন evil.com সাইটে"},
        {"summary_bn": "ভিজিট করুন https://phish.example.org/apply"},
        {"title_bn": "ভর্তি তথ্য @scam_channel"},
        {"summary_bn": "যোগাযোগ করুন ০১৭১২-৩৪৫৬৭৮ নম্বরে"},
        {"summary_bn": "হেল্পলাইন +880 1712-345678"},
        {"summary_bn": "নম্বর 1234567890 কল করুন"},
        {
            "facts": [
                ExtractedFact(
                    event_type="exam",
                    unit="",
                    date=date(2027, 2, 1),
                    evidence="Exam 1 February 2027",
                    display_bn="পরীক্ষা t.me/fake",
                )
            ]
        },
        {
            "facts": [
                ExtractedFact(
                    event_type="exam",
                    unit="",
                    date=date(2027, 2, 1),
                    time_text="কল ০১৮১১২২৩৩৪৪",
                    evidence="Exam 1 February 2027",
                    display_bn="ভর্তি পরীক্ষা",
                )
            ]
        },
    ],
)
def test_unsafe_text_routes_to_pending_with_summary_unsafe(world, settings, overrides):
    doc, _ = add_analyzed(world, make_result(**overrides))
    stats = edit(world, settings, NOW)
    world.refresh(doc)
    assert stats["posts_scheduled"] == 0 and stats["posts_pending"] == 1
    assert doc.public is False
    post = world.scalars(select(Post)).one()
    assert post.status == "pending_approval" and "summary_unsafe" in (post.reason or "")


def test_t2_confirmed_auto_post_omits_summary_bn(world, settings):
    secret_summary = "সংবাদমাধ্যমের নিজস্ব বিশ্লেষণ বাক্য"
    add_analyzed(
        world,
        make_result(summary_bn=secret_summary, links=Links()),
        source_name="News",
        publishable=True,
        confirmed_official=True,
    )
    stats = edit(world, settings, NOW)
    assert stats["posts_scheduled"] == 1
    post = world.scalars(select(Post)).one()
    assert post.status == "scheduled"
    assert secret_summary not in post.text
    assert "২৪ জানুয়ারি ২০২৭" in post.text


def test_cycle_link_overwrite_requires_t1_newer_no_conflict_and_not_admin(world, settings):
    du = world.scalar(select(Institution).where(Institution.slug == "du"))
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == du.id))

    # 1. Empty link -> auto-applied even from T2 confirmed.
    t1_time = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    add_analyzed(
        world,
        make_result(links=Links(apply="https://admission.du.ac.bd/v1")),
        source_name="News",
        publishable=True,
        confirmed_official=True,
        published_at=t1_time,
    )
    edit(world, settings, NOW)
    world.refresh(cycle)
    assert cycle.apply_url == "https://admission.du.ac.bd/v1"
    v1_verified = cycle.verified_at

    # 2. T2 confirmed cannot overwrite existing link -> pending Change, live value & verified_at untouched.
    t2_time = datetime(2026, 12, 21, 10, 0, tzinfo=UTC)
    add_analyzed(
        world,
        make_result(links=Links(apply="https://admission.du.ac.bd/v2-t2")),
        source_name="News",
        publishable=True,
        confirmed_official=True,
        published_at=t2_time,
    )
    edit(world, settings, NOW + (t2_time - t1_time))
    world.refresh(cycle)
    assert cycle.apply_url == "https://admission.du.ac.bd/v1" and cycle.verified_at == v1_verified
    assert world.scalar(
        select(Change).where(
            Change.field == "apply_url",
            Change.new_value == "https://admission.du.ac.bd/v2-t2",
            Change.status == "pending",
        )
    )

    # 3. T1 with missing published_at cannot overwrite -> pending Change.
    add_analyzed(
        world,
        make_result(links=Links(apply="https://admission.du.ac.bd/v2-nodate")),
        published_at=None,
    )
    edit(world, settings, NOW)
    world.refresh(cycle)
    assert cycle.apply_url == "https://admission.du.ac.bd/v1"
    assert world.scalar(
        select(Change).where(
            Change.field == "apply_url",
            Change.new_value == "https://admission.du.ac.bd/v2-nodate",
            Change.status == "pending",
        )
    )

    # 4. Newer T1 with no conflicts and non-admin last change -> auto-applied!
    t3_time = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
    add_analyzed(
        world,
        make_result(links=Links(apply="https://admission.du.ac.bd/v3-t1")),
        published_at=t3_time,
    )
    edit(world, settings, NOW)
    world.refresh(cycle)
    assert cycle.apply_url == "https://admission.du.ac.bd/v3-t1"

    # 5. Admin-decided link cannot be overwritten even by newer T1.
    cycle.apply_url = "https://admission.du.ac.bd/admin-url"
    world.add(
        Change(
            entity="admission_cycle", entity_id=cycle.id, cycle_id=cycle.id, field="apply_url",
            old_value="https://admission.du.ac.bd/v3-t1", new_value="https://admission.du.ac.bd/admin-url",
            status="applied", decided_by="telegram",
        )
    )  # fmt: skip
    world.commit()
    t4_time = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
    add_analyzed(
        world,
        make_result(links=Links(apply="https://admission.du.ac.bd/v4-after-admin")),
        published_at=t4_time,
    )
    edit(world, settings, NOW)
    world.refresh(cycle)
    assert cycle.apply_url == "https://admission.du.ac.bd/admin-url"
    assert world.scalar(
        select(Change).where(
            Change.field == "apply_url",
            Change.new_value == "https://admission.du.ac.bd/v4-after-admin",
            Change.status == "pending",
        )
    )


def test_cycle_link_overwrite_blocked_when_doc_has_conflict_reasons(world, settings):
    du = world.scalar(select(Institution).where(Institution.slug == "du"))
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == du.id))
    d1, _ = add_analyzed(
        world,
        make_result(links=Links(apply="https://admission.du.ac.bd/v1")),
        published_at=datetime(2026, 12, 20, 10, 0, tzinfo=UTC),
    )
    edit(world, settings, NOW)
    world.add(
        TimelineEvent(
            cycle_id=cycle.id, event_type="exam", date=date(2027, 2, 1),
            display_bn="পরীক্ষা", verification="admin_approved",
        )
    )  # fmt: skip
    world.commit()

    add_analyzed(
        world,
        make_result(
            facts=[
                ExtractedFact(
                    event_type="exam",
                    unit="",
                    date=date(2027, 2, 9),
                    evidence="Exam 9 February 2027",
                    display_bn="পরীক্ষা",
                )
            ],
            links=Links(apply="https://admission.du.ac.bd/v2-conflict"),
        ),
        published_at=datetime(2026, 12, 22, 10, 0, tzinfo=UTC),
    )
    edit(world, settings, NOW)
    world.refresh(cycle)
    assert cycle.apply_url == "https://admission.du.ac.bd/v1"
    assert world.scalar(
        select(Change).where(
            Change.field == "apply_url",
            Change.new_value == "https://admission.du.ac.bd/v2-conflict",
            Change.status == "pending",
        )
    )


def test_admin_approved_lock_blocks_undated_and_supersedes_newer_official(world, settings):
    du = world.scalar(select(Institution).where(Institution.slug == "du"))
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == du.id))
    admin_ev = TimelineEvent(
        cycle_id=cycle.id, event_type="exam", date=date(2027, 2, 1),
        display_bn="ভর্তি পরীক্ষা", verification="admin_approved",
    )  # fmt: skip
    # A later official row with higher id must not hide the admin_approved lock.
    other_ev = TimelineEvent(
        cycle_id=cycle.id, event_type="exam", date=date(2027, 2, 5),
        display_bn="ভর্তি পরীক্ষা", verification="official",
    )  # fmt: skip
    world.add_all([admin_ev, other_ev])
    world.commit()

    # Undated fact must also trigger admin_approved_conflict and create NO new event.
    add_analyzed(
        world,
        make_result(
            facts=[
                ExtractedFact(
                    event_type="exam",
                    unit="",
                    date=None,
                    evidence="Exam date to be announced",
                    display_bn="ভর্তি পরীক্ষা",
                )
            ]
        ),
        published_at=datetime(2026, 12, 22, 10, 0, tzinfo=UTC),
    )
    # Different dated fact must also hit admin_approved_conflict despite higher-id official row.
    add_analyzed(
        world,
        make_result(
            facts=[
                ExtractedFact(
                    event_type="exam",
                    unit="",
                    date=date(2027, 2, 10),
                    evidence="Exam 10 February 2027",
                    display_bn="ভর্তি পরীক্ষা",
                )
            ]
        ),
        published_at=datetime(2026, 12, 23, 10, 0, tzinfo=UTC),
    )
    edit(world, settings, NOW)
    assert len(world.scalars(select(TimelineEvent)).all()) == 2
    posts = world.scalars(select(Post).order_by(Post.id)).all()
    assert len(posts) == 2
    assert all(
        p.status == "pending_approval" and "admin_approved_conflict" in (p.reason or "") for p in posts
    )
    pending = world.scalars(select(Change).where(Change.status == "pending", Change.field == "date")).all()
    assert len(pending) == 2 and all(c.entity_id == admin_ev.id for c in pending)


@pytest.mark.parametrize(
    "t1,t2",
    [
        (None, datetime(2026, 12, 22, 10, 0, tzinfo=UTC)),
        (datetime(2026, 12, 22, 10, 0, tzinfo=UTC), None),
        (None, None),
        (datetime(2026, 12, 22, 10, 0, tzinfo=UTC), datetime(2026, 12, 22, 10, 0, tzinfo=UTC)),
    ],
)
def test_recency_unknown_fails_closed(world, settings, t1, t2):
    add_analyzed(
        world,
        make_result(
            facts=[
                ExtractedFact(
                    event_type="exam",
                    unit="",
                    date=date(2027, 2, 1),
                    evidence="Exam 1 February 2027",
                    display_bn="ভর্তি পরীক্ষা",
                )
            ]
        ),
        published_at=t1,
    )
    edit(world, settings, NOW)

    d2, _ = add_analyzed(
        world,
        make_result(
            facts=[
                ExtractedFact(
                    event_type="exam",
                    unit="",
                    date=date(2027, 2, 10),
                    evidence="Exam 10 February 2027",
                    display_bn="ভর্তি পরীক্ষা",
                )
            ]
        ),
        published_at=t2,
    )
    stats = edit(world, settings, NOW)
    ev = world.scalars(select(TimelineEvent)).one()
    assert ev.date == date(2027, 2, 1)  # untouched!
    assert stats["posts_scheduled"] == 0 and stats["posts_pending"] == 1
    ch = world.scalars(
        select(Change).where(Change.status == "pending", Change.field == "date", Change.document_id == d2.id)
    ).one()
    assert (ch.old_value, ch.new_value) == ("2027-02-01", "2027-02-10")
    post = world.scalars(select(Post).where(Post.document_id == d2.id)).one()
    assert post.status == "pending_approval" and "recency_unknown" in (post.reason or "")


@pytest.mark.parametrize(
    "fact_kw",
    [
        {"unit": "ক t.me/fake"},  # unit is model text too
        {"display_bn": "কল ০১৭১২​৩৪৫৬৭৮"},  # zero-width space inside a phone number
        {"display_bn": "ভর্তি example．com"},  # fullwidth dot
        {"display_bn": "কল 017—1234—5678"},  # em-dash separators
    ],
)
def test_unsafe_text_resists_unit_and_lookalike_bypass(world, settings, fact_kw):
    base = {"event_type": "exam", "unit": "", "date": date(2027, 2, 1),
            "evidence": "Exam 1 February 2027", "display_bn": "ভর্তি পরীক্ষা"}  # fmt: skip
    doc, _ = add_analyzed(world, make_result(facts=[ExtractedFact(**{**base, **fact_kw})]))
    edit(world, settings, NOW)
    post = world.scalars(select(Post)).one()
    assert post.status == "pending_approval" and "summary_unsafe" in (post.reason or "")


def test_rejected_link_change_keeps_post_pending(world, settings):
    t1_time = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    add_analyzed(
        world, make_result(links=Links(apply="https://admission.du.ac.bd/v1")),
        publishable=True, published_at=t1_time,
    )  # fmt: skip
    edit(world, settings, NOW)
    world.execute(Post.__table__.delete())
    # T2-confirmed doc tries to replace the live link: change is queued, so its post must not auto-publish.
    add_analyzed(
        world,
        make_result(
            links=Links(apply="https://admission.du.ac.bd/v2-t2"),
            facts=[ExtractedFact(event_type="exam", unit="", date=date(2027, 2, 1),
                                 evidence="Exam 1 February 2027", display_bn="ভর্তি পরীক্ষা")],
        ),
        source_name="News", publishable=True, confirmed_official=True,
        published_at=datetime(2026, 12, 21, 10, 0, tzinfo=UTC),
    )  # fmt: skip
    edit(world, settings, NOW)
    post = world.scalars(select(Post)).one()
    assert post.status == "pending_approval" and "link_conflict" in (post.reason or "")


def test_multi_instance_merit_lists_create_two_events_no_date_change(world, settings):
    d1, _ = add_analyzed(
        world,
        make_result(
            title_bn="১ম মেধাতালিকা প্রকাশ",
            facts=[
                ExtractedFact(
                    event_type="merit_list",
                    unit="Ka",
                    date=date(2027, 1, 10),
                    evidence="1st merit list 10 January 2027",
                    display_bn="১ম মেধাতালিকা",
                )
            ],
        ),
        published_at=datetime(2026, 12, 20, 10, 0, tzinfo=UTC),
    )
    edit(world, settings, NOW)

    d2, _ = add_analyzed(
        world,
        make_result(
            title_bn="২য় মেধাতালিকা প্রকাশ",
            facts=[
                ExtractedFact(
                    event_type="merit_list",
                    unit="Ka",
                    date=date(2027, 1, 20),
                    evidence="2nd merit list 20 January 2027",
                    display_bn="২য় মেধাতালিকা",
                )
            ],
        ),
        published_at=datetime(2026, 12, 22, 10, 0, tzinfo=UTC),
    )
    edit(world, settings, NOW)

    events = world.scalars(select(TimelineEvent).order_by(TimelineEvent.date)).all()
    assert [(e.date, e.document_id) for e in events] == [
        (date(2027, 1, 10), d1.id),
        (date(2027, 1, 20), d2.id),
    ]
    posts = world.scalars(select(Post).order_by(Post.id)).all()
    assert len(posts) == 2
    assert all(p.kind == "new_notice" and p.status == "scheduled" for p in posts)


def test_date_change_from_t2_originated_event_goes_to_date_change_review(world, settings):
    # Original official event came from a T2-confirmed doc; newer T1 doc has a different date.
    add_analyzed(
        world,
        make_result(
            facts=[
                ExtractedFact(
                    event_type="exam",
                    unit="Ka",
                    date=date(2027, 2, 1),
                    evidence="Exam 1 February 2027",
                    display_bn="ভর্তি পরীক্ষা",
                )
            ],
            links=Links(),
        ),
        source_name="News",
        publishable=True,
        confirmed_official=True,
        published_at=datetime(2026, 12, 20, 10, 0, tzinfo=UTC),
    )
    edit(world, settings, NOW)

    d2, _ = add_analyzed(
        world,
        make_result(
            facts=[
                ExtractedFact(
                    event_type="exam",
                    unit="Ka",
                    date=date(2027, 2, 10),
                    evidence="Exam 10 February 2027",
                    display_bn="ভর্তি পরীক্ষা",
                )
            ],
            links=Links(),
        ),
        published_at=datetime(2026, 12, 22, 10, 0, tzinfo=UTC),
    )
    edit(world, settings, NOW)
    ev = world.scalars(select(TimelineEvent)).one()
    assert ev.date == date(2027, 2, 1)  # not auto-overwritten
    post = world.scalars(select(Post).where(Post.document_id == d2.id)).one()
    assert post.status == "pending_approval" and "date_change_review" in (post.reason or "")


def test_duplicate_circular_with_fee_not_reposted(world, settings):
    res = make_result(fee_bn="আবেদন ফি ১০৫০ টাকা")
    add_analyzed(world, res)
    edit(world, settings, NOW)

    add_analyzed(world, res)
    stats = edit(world, settings, NOW)
    assert stats["posts_scheduled"] == 0 and stats["posts_pending"] == 0
    assert len(world.scalars(select(Post)).all()) == 1
    assert len(world.scalars(select(Change).where(Change.field == "application_fee_bn")).all()) == 1


@pytest.mark.parametrize(
    "display",
    [
        "কল 017 - - - 1234 5678",  # long separator run
        "ভর্তি evil。com",  # ideographic full stop
        "ভর্তি evil.c­om",  # soft hyphen (Cf) inside the domain
        "ফোন +880 2 9661920",  # landline with country code
        "হেল্পলাইন 09612-345678",
        "কল 017+1234+5678",
        "ভর্তি evil.c\u3164om",  # Hangul filler (default-ignorable)
        "সাল ২০২৭ ০১৭১২৩৪৫৬৭৮",  # year right before the number
        "কল 017\n1234\t5678",  # newline / tab separators
        "০১৭১১১১১১১১ ০১৮২২২২২২২২",  # two numbers back to back
        "কল 01-71-2345-678",  # date-looking prefix
        "কল 01.71.2345.678",
        "কল 0\u20e317\u20e31234\u20e35678",  # keycap marks after digits
        "হেল্পলাইন 09612345678, 09612345679",  # adjacent hotlines
    ],
)
def test_unsafe_text_separator_runs_and_dot_lookalikes(world, settings, display):
    fact = ExtractedFact(event_type="exam", unit="", date=date(2027, 2, 1),
                         evidence="Exam 1 February 2027", display_bn=display)  # fmt: skip
    add_analyzed(world, make_result(facts=[fact]))
    edit(world, settings, NOW)
    post = world.scalars(select(Post)).one()
    assert post.status == "pending_approval" and "summary_unsafe" in (post.reason or "")


def test_two_dates_in_prose_are_not_a_phone_number():
    from admission_bot.edit.editor import _text_is_unsafe

    for text in (
        "আবেদন ১৫ জানুয়ারি ২০২৭ থেকে ১৬ জানুয়ারি ২০২৭, ১০/০১/২০২৭ - ২৫/০১/২০২৭",
        "১৩/০১/২০২৭ - ১৪/০১/২০২৭ সকাল ১০টা",
        "হেল্পলাইন ২৪/৭ খোলা",
    ):
        assert not _text_is_unsafe(text), text


def test_post_details_leave_out_eligibility():
    from admission_bot.analyze.schema import ExtractionResult
    from admission_bot.edit.editor import _post_details

    r = ExtractionResult(
        is_admission_notice=True, title_bn="t", summary_bn="s", confidence=0.9,
        fee_bn="৮০০ টাকা", eligibility_bn="মূল সনদ আনতে হবে", exam_pattern_bn="১০০ MCQ",
    )  # fmt: skip
    labels = [label for label, _ in _post_details(r)]
    assert labels == ["🔎 <u>ভর্তি পরীক্ষার নিয়ম ও মানবণ্টন</u>", "💳 ফি"]


def test_trusted_url_keeps_official_and_portal_links_only():
    from admission_bot.db.models import Institution
    from admission_bot.edit.editor import _trusted_url

    du = Institution(
        slug="du",
        name_bn="ঢাকা বিশ্ববিদ্যালয়",
        name_en="DU",
        category="public",
        official_url="https://www.du.ac.bd",
        confirm_hosts=["admission.eis.du.ac.bd"],
    )
    assert _trusted_url("https://admission.du.ac.bd/x", du)
    assert _trusted_url("https://dgme.teletalk.com.bd/mbbs", du)
    assert _trusted_url("https://dgme.gov.bd/n", None)
    bad_urls = ["https://evilgov.bd/x", "https://x.gov.bd.evil.com/", "ftp://du.ac.bd/x", "http://[x", ""]
    for bad in [*bad_urls, None, "https://du-ac-bd.com/"]:
        assert _trusted_url(bad, du) is None


def test_post_splits_checked_information_by_unit(world, settings):
    du = world.scalar(select(Institution).where(Institution.slug == "du"))
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == du.id))
    cycle.facts_url = "https://du.ac.bd/circular.pdf"
    cycle.eligibility_bn = "বিজ্ঞান (A): ৮.০০; মানবিক (B): ৭.৫০"
    cycle.eligibility_rules = {
        "version": 1,
        "source_text": cycle.eligibility_bn,
        "units": [
            {"label": "বিজ্ঞান (A)", "unit_codes": ["A"], "total": 8.0},
            {"label": "মানবিক (B)", "unit_codes": ["B"], "total": 7.5},
        ],
    }
    a, b = Unit(cycle_id=cycle.id, code="A", name_bn="বিজ্ঞান"), Unit(cycle_id=cycle.id, code="B")
    world.add_all([a, b])
    world.flush()

    def exam(unit, day, verification="admin_approved"):
        ev = TimelineEvent(
            cycle_id=cycle.id, unit_id=unit.id, event_type="exam", date=day, verification=verification
        )
        world.add(ev)
        world.flush()
        return ev

    exam(a, date(2027, 2, 1))
    exam(a, date(2026, 12, 1))  # over
    exam(b, date(2027, 2, 9), "unverified")
    moving = exam(b, date(2027, 2, 5))
    world.add(
        Change(
            entity="timeline_event", entity_id=moving.id, cycle_id=cycle.id,
            field="date", new_value="2027-02-06", status="pending",
        )
    )  # fmt: skip
    fact = make_result().facts[0].model_copy(update={"unit": ""})
    add_analyzed(world, make_result(facts=[fact]))
    edit(world, settings, NOW)

    text = world.scalars(select(Post)).one().text
    assert "🔹 <b>A ইউনিট (বিজ্ঞান)</b>\n✅ যোগ্যতা: মোট GPA ৮.০০\n🗓 পরীক্ষা: ১ ফেব্রুয়ারি ২০২৭\n" in text
    assert "🔹 <b>B ইউনিট</b>\n✅ যোগ্যতা: মোট GPA ৭.৫০\n" in text
    assert text.count("🗓 পরীক্ষা") == 1  # over, unchecked and about-to-change dates are left out


@pytest.mark.parametrize("written", ["Unit B", "বি ইউনিট", "B"])
def test_a_unit_written_another_way_is_not_created_again(world, settings, written):
    du = world.scalar(select(Institution).where(Institution.slug == "du"))
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == du.id))
    world.add(Unit(cycle_id=cycle.id, code="B", name_bn="মানবিক"))
    world.commit()
    fact = make_result().facts[0].model_copy(update={"unit": written})
    add_analyzed(world, make_result(facts=[fact]))
    edit(world, settings, NOW)
    assert world.scalars(select(Unit.code)).all() == ["B"]


@pytest.mark.parametrize("stored", ["Unit A and D", "ক গ্রুপ", "Unit B"])
def test_a_unit_stored_under_an_older_name_is_still_found(world, settings, stored):
    du = world.scalar(select(Institution).where(Institution.slug == "du"))
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == du.id))
    world.add(Unit(cycle_id=cycle.id, code=stored, name_bn=stored))
    world.commit()
    fact = make_result().facts[0].model_copy(update={"unit": stored})
    add_analyzed(world, make_result(facts=[fact]))
    edit(world, settings, NOW)
    assert world.scalars(select(Unit.code)).all() == [stored]


def test_a_bare_word_is_not_taken_for_the_whole_admission(world, settings):
    fact = make_result().facts[0].model_copy(update={"unit": "Unit"})
    add_analyzed(world, make_result(facts=[fact]))
    edit(world, settings, NOW)
    assert world.scalars(select(TimelineEvent.unit_key)).all() != [0]


def _requested(world, res, **kw):
    doc, ex = add_analyzed(world, res, publishable=False, validation_problems=["admin_requested"], **kw)
    doc.requested_at = NOW
    world.commit()
    return doc, ex


def test_a_requested_notice_that_is_not_about_admission_becomes_a_post_to_approve(world, settings):
    res = make_result(
        is_admission_notice=False,
        audience="current_students",
        title_bn="প্রথম বর্ষের ক্লাস শুরু ১০ জানুয়ারি",
        summary_bn="নতুন শিক্ষার্থীদের ক্লাস শুরু হবে।",
        facts=[
            ExtractedFact(
                event_type="exam", date=date(2027, 1, 10), evidence="10 January 2027", display_bn="ক্লাস শুরু"
            )
        ],
        links=Links(),
    )
    doc, ex = _requested(world, res)
    edit(world, settings, NOW)
    [post] = world.scalars(select(Post)).all()
    assert post.status == "pending_approval" and "admin_requested" in post.reason
    headline = post.text.split("\n")[0]
    assert "প্রথম বর্ষের ক্লাস শুরু" in headline and "ভর্তি পরীক্ষা" not in post.text
    assert doc.url in post.text and ex.edited_at is not None
    assert world.scalars(select(TimelineEvent)).all() == []  # not an admission date: kept out of the calendar


def test_a_requested_notice_is_posted_even_when_its_dates_are_known(world, settings):
    add_analyzed(world, make_result())
    edit(world, settings, NOW)
    _requested(world, make_result(title_bn="আবার একই তারিখ"))
    edit(world, settings, NOW)
    assert [p.status for p in world.scalars(select(Post).order_by(Post.id))] == [
        "scheduled",
        "pending_approval",
    ]


def test_a_requested_notice_without_an_ai_title_uses_its_own(world, settings):
    doc, _ = _requested(world, make_result(is_admission_notice=False, title_bn=" ", summary_bn="", facts=[]))
    doc.title = "Class start notice"
    world.commit()
    edit(world, settings, NOW)
    assert "Class start notice" in world.scalars(select(Post)).one().text


def test_a_requested_news_story_links_to_the_story_itself(world, settings):
    paper = world.scalar(select(Source).where(Source.tier == 2))
    paper.name = "আজকের পত্রিকা (RSS) — খবরের তালিকা"
    res = make_result(
        is_admission_notice=False, audience="other", facts=[], links=Links(), official_notice_url=None,
        title_bn="ঢাবিতে ভর্তির প্রস্তুতি: শেষ সময়ে করণীয়", summary_bn="শেষ ১৫ দিন পুরোনো পড়া ঝালিয়ে নাও।",
    )  # fmt: skip
    inst = world.scalar(select(Institution).where(Institution.slug == "du"))
    inst.aliases = ["ঢাবি"]
    source_name = paper.name
    world.commit()
    doc, _ = _requested(world, res, source_name=source_name)
    edit(world, settings, NOW)
    text = world.scalars(select(Post)).one().text
    assert f'📰 পুরো লেখা: <a href="{doc.url}">আজকের পত্রিকা</a>' in text
    assert text.startswith("📌 <b>ঢাবিতে ভর্তির প্রস্তুতি")  # the name is in the title already


def test_a_story_the_bot_picked_itself_does_not_link_to_the_paper(world, settings):
    paper = world.scalar(select(Source).where(Source.tier == 2))
    add_analyzed(world, make_result(), source_name=paper.name, publishable=False)
    edit(world, settings, NOW)
    assert "📰" not in world.scalars(select(Post)).one().text


def test_stored_facts_without_an_official_notice_behind_them_stay_out_of_posts(world, settings):
    du = world.scalar(select(Institution).where(Institution.slug == "du"))
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == du.id))
    cycle.negative_marking_bn, cycle.exam_pattern_bn = "নেই (লিখিত প্রধান)", "MCQ ২৪ + লিখিত ৪৮"
    exam = make_result().facts[0].model_copy(update={"event_type": "exam", "unit": ""})
    add_analyzed(world, make_result(facts=[exam]))
    edit(world, settings, NOW)
    text = world.scalars(select(Post)).one().text
    assert "নেগেটিভ" not in text and "লিখিত ৪৮" not in text
