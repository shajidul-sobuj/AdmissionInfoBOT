from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from admission_bot.analyze.schema import ExtractedFact, ExtractionResult
from admission_bot.config import Settings
from admission_bot.db.models import (
    AdmissionCycle,
    AppSetting,
    Change,
    Document,
    Extraction,
    Institution,
    Post,
    Source,
    TimelineEvent,
)
from admission_bot.remind.reminder import remind

DHAKA = ZoneInfo("Asia/Dhaka")
# 2027-01-23 20:00 Asia/Dhaka == 2027-01-23 14:00 UTC
DHAKA_20 = datetime(2027, 1, 23, 20, 0, tzinfo=DHAKA)
TODAY = date(2027, 1, 23)


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, digest_hour=20, approval_realert_hours=2, approval_expire_days=7)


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
    c_du = AdmissionCycle(institution_id=du.id, session="2026-27", active=True)
    c_nsu = AdmissionCycle(institution_id=nsu.id, session="2026-27", active=True)
    db.add_all([c_du, c_nsu])
    db.flush()
    db.add(Source(name="DU", url="https://www.du.ac.bd/n", kind="html", tier=1, institution_id=du.id))
    db.add(Source(name="NSU", url="https://www.northsouth.edu/n", kind="html", tier=1, institution_id=nsu.id))
    db.commit()
    return db


def test_reminder_created_once_for_exam_tomorrow_and_not_unverified(world: Session, settings: Settings):
    du = world.scalar(select(Institution).where(Institution.slug == "du"))
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == du.id))
    tomorrow = TODAY + timedelta(days=1)

    ev_exam = TimelineEvent(
        cycle_id=cycle.id, event_type="exam", date=tomorrow, time_text="সকাল ১০টা",
        display_bn="ভর্তি পরীক্ষা", verification="official",
    )  # fmt: skip
    ev_deadline = TimelineEvent(
        cycle_id=cycle.id, event_type="application_deadline", date=tomorrow,
        display_bn="আবেদনের শেষ তারিখ", verification="admin_approved",
    )  # fmt: skip
    ev_unverified = TimelineEvent(
        cycle_id=cycle.id, event_type="result", date=tomorrow,
        display_bn="ফলাফল", verification="unverified",
    )  # fmt: skip
    ev_wrong_type = TimelineEvent(
        cycle_id=cycle.id, event_type="application_start", date=tomorrow,
        display_bn="আবেদন শুরু", verification="official",
    )  # fmt: skip
    ev_far = TimelineEvent(
        cycle_id=cycle.id, event_type="exam", date=TODAY + timedelta(days=3),
        display_bn="দূরের পরীক্ষা", verification="official",
    )  # fmt: skip
    ev_past = TimelineEvent(
        cycle_id=cycle.id, event_type="admit_card", date=TODAY - timedelta(days=1),
        display_bn="পুরনো প্রবেশপত্র", verification="official",
    )  # fmt: skip
    world.add_all([ev_exam, ev_deadline, ev_unverified, ev_wrong_type, ev_far, ev_past])
    world.commit()

    stats = remind(world, settings, DHAKA_20)
    assert stats["reminders_created"] == 2

    posts = world.scalars(select(Post).where(Post.kind == "reminder").order_by(Post.id)).all()
    assert len(posts) == 2
    assert {p.timeline_event_id for p in posts} == {ev_exam.id, ev_deadline.id}
    assert all(p.status == "scheduled" and p.scheduled_for is not None for p in posts)
    assert any("২৪ জানুয়ারি ২০২৭" in p.text and "সকাল ১০টা" in p.text for p in posts)
    assert world.get(AppSetting, f"reminded:{ev_exam.id}:{ev_exam.date.isoformat()}") is not None
    assert world.get(AppSetting, f"reminded:{ev_unverified.id}:{ev_unverified.date.isoformat()}") is None

    # Running again creates no duplicate reminders.
    stats2 = remind(world, settings, DHAKA_20 + timedelta(minutes=30))
    assert stats2["reminders_created"] == 0
    assert len(world.scalars(select(Post).where(Post.kind == "reminder")).all()) == 2


def test_digest_created_at_20_dhaka_with_3_low_posts_and_not_again_same_day(
    world: Session, settings: Settings
):
    nsu = world.scalar(select(Institution).where(Institution.slug == "nsu"))
    src = world.scalar(select(Source).where(Source.name == "NSU"))
    low_posts: list[Post] = []
    for i in range(3):
        doc = Document(
            source_id=src.id, institution_id=nsu.id, url=f"https://www.northsouth.edu/n/{i}",
            title=f"এনএসইউ বিজ্ঞপ্তি {i + 1}", content_hash=f"{i}" * 64, tier=1, status="analyzed",
        )  # fmt: skip
        world.add(doc)
        world.flush()
        p = Post(
            kind="new_notice", text=f"🟢 <b>এনএসইউ</b> বিজ্ঞপ্তি {i + 1}", status="scheduled",
            priority_level="low", scheduled_for=None, document_id=doc.id, decided_by="auto",
        )  # fmt: skip
        world.add(p)
        low_posts.append(p)
    # An unapproved low-priority post must NEVER be included in the digest.
    p_pending = Post(
        kind="new_notice", text="অননুমোদিত পোস্ট", status="pending_approval",
        priority_level="low", scheduled_for=None, reason="unconfirmed_t2",
        created_at=DHAKA_20.astimezone(UTC) - timedelta(hours=1),
    )  # fmt: skip
    world.add(p_pending)
    world.commit()

    # Before 20:00 Dhaka (19:30): no digest yet.
    stats_early = remind(world, settings, datetime(2027, 1, 23, 19, 30, tzinfo=DHAKA))
    assert stats_early["digest_created"] == 0
    assert world.scalars(select(Post).where(Post.kind == "digest")).all() == []

    # At 20:00 Dhaka: one digest combining the 3 low posts.
    stats = remind(world, settings, DHAKA_20)
    assert stats["digest_created"] == 1 and stats["digest_items"] == 3

    digest = world.scalars(select(Post).where(Post.kind == "digest")).one()
    assert digest.status == "scheduled" and digest.scheduled_for is not None
    assert "২৩ জানুয়ারি ২০২৭" in digest.text
    assert "এনএসইউ বিজ্ঞপ্তি 1" in digest.text and "এনএসইউ বিজ্ঞপ্তি 3" in digest.text
    assert "অননুমোদিত পোস্ট" not in digest.text

    for p in low_posts:
        world.refresh(p)
        assert p.status == "posted" and p.decided_by == "digest" and p.telegram_message_id is None
    world.refresh(p_pending)
    assert p_pending.status == "pending_approval"

    # Even if another low post arrives at 20:20, no second digest on the same day.
    world.add(
        Post(
            kind="new_notice", text="আরেকটি বিজ্ঞপ্তি", status="scheduled",
            priority_level="low", scheduled_for=None,
        )
    )
    world.commit()
    stats_again = remind(world, settings, datetime(2027, 1, 23, 20, 30, tzinfo=DHAKA))
    assert stats_again["digest_created"] == 0
    assert len(world.scalars(select(Post).where(Post.kind == "digest")).all()) == 1


def test_digest_skipped_when_no_low_posts(world: Session, settings: Settings):
    stats = remind(world, settings, DHAKA_20)
    assert stats["digest_created"] == 0
    assert world.scalars(select(Post).where(Post.kind == "digest")).all() == []


def test_urgent_pending_3h_old_creates_one_realert(world: Session, settings: Settings):
    now_utc = DHAKA_20.astimezone(UTC)
    p_urgent_old = Post(
        kind="new_notice", text="জরুরি পোস্ট", status="pending_approval", priority_level="urgent",
        reason="unconfirmed_t2", created_at=now_utc - timedelta(hours=3),
    )  # fmt: skip
    p_urgent_fresh = Post(
        kind="new_notice", text="নতুন জরুরি", status="pending_approval", priority_level="urgent",
        reason="unconfirmed_t2", created_at=now_utc - timedelta(hours=1),
    )  # fmt: skip
    p_normal_old = Post(
        kind="new_notice", text="সাধারণ পোস্ট", status="pending_approval", priority_level="normal",
        reason="unconfirmed_t2", created_at=now_utc - timedelta(hours=5),
    )  # fmt: skip
    world.add_all([p_urgent_old, p_urgent_fresh, p_normal_old])
    world.commit()

    stats = remind(world, settings, DHAKA_20)
    assert stats["realerts_created"] == 1
    alert = world.scalars(select(Post).where(Post.kind == "alert")).one()
    assert alert.status == "scheduled" and alert.scheduled_for is not None
    assert str(p_urgent_old.id) in alert.text
    assert world.get(AppSetting, f"realerted:{p_urgent_old.id}") is not None
    assert world.get(AppSetting, f"realerted:{p_urgent_fresh.id}") is None
    assert world.get(AppSetting, f"realerted:{p_normal_old.id}") is None

    # Never auto-published; second run does not re-alert p_urgent_old again.
    world.refresh(p_urgent_old)
    assert p_urgent_old.status == "pending_approval"
    stats2 = remind(world, settings, DHAKA_20 + timedelta(minutes=30))
    assert stats2["realerts_created"] == 0
    assert len(world.scalars(select(Post).where(Post.kind == "alert")).all()) == 1


def test_pending_8_days_old_expires_without_realert(world: Session, settings: Settings):
    now_utc = DHAKA_20.astimezone(UTC)
    p_old = Post(
        kind="new_notice", text="পুরনো অনুমোদন", status="pending_approval", priority_level="urgent",
        reason="unconfirmed_t2", created_at=now_utc - timedelta(days=8),
    )  # fmt: skip
    p_recent = Post(
        kind="new_notice", text="সাম্প্রতিক", status="pending_approval", priority_level="normal",
        reason="unconfirmed_t2", created_at=now_utc - timedelta(days=3),
    )  # fmt: skip
    world.add_all([p_old, p_recent])
    world.commit()

    stats = remind(world, settings, DHAKA_20)
    world.refresh(p_old), world.refresh(p_recent)
    assert stats["expired"] == 1 and stats["realerts_created"] == 0
    assert p_old.status == "expired"
    assert p_recent.status == "pending_approval"
    assert world.scalars(select(Post).where(Post.kind == "alert")).all() == []


def test_pending_expires_when_event_date_passed(world: Session, settings: Settings):
    du = world.scalar(select(Institution).where(Institution.slug == "du"))
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == du.id))
    src = world.scalar(select(Source).where(Source.name == "DU"))
    now_utc = DHAKA_20.astimezone(UTC)

    ev_past = TimelineEvent(
        cycle_id=cycle.id, event_type="exam", date=TODAY - timedelta(days=1),
        display_bn="অতীত পরীক্ষা", verification="official",
    )  # fmt: skip
    ev_future = TimelineEvent(
        cycle_id=cycle.id, event_type="exam", date=TODAY + timedelta(days=5),
        display_bn="ভবিষ্যৎ পরীক্ষা", verification="official",
    )  # fmt: skip
    world.add_all([ev_past, ev_future])
    world.flush()

    # Case 1: linked via timeline_event_id
    p_past_ev = Post(
        kind="new_notice", text="past-ev", status="pending_approval", priority_level="normal",
        timeline_event_id=ev_past.id, created_at=now_utc - timedelta(hours=1),
    )  # fmt: skip
    p_future_ev = Post(
        kind="new_notice", text="future-ev", status="pending_approval", priority_level="normal",
        timeline_event_id=ev_future.id, created_at=now_utc - timedelta(hours=1),
    )  # fmt: skip

    # Case 2: unpublishable extraction (no timeline_event_id, past fact date only in Extraction.raw)
    doc = Document(
        source_id=src.id, institution_id=du.id, url="https://www.du.ac.bd/n/past",
        title="পুরনো বিজ্ঞপ্তি", content_hash="z" * 64, tier=1, status="analyzed",
    )  # fmt: skip
    world.add(doc)
    world.flush()
    res = ExtractionResult(
        is_admission_notice=True,
        title_bn="পুরনো বিজ্ঞপ্তি",
        summary_bn="সারাংশ",
        facts=[
            ExtractedFact(
                event_type="exam", date=TODAY - timedelta(days=1),
                evidence="Exam 22 Jan 2027", display_bn="পরীক্ষা",
            )
        ],
        confidence=0.9,
    )
    world.add(
        Extraction(
            document_id=doc.id, provider="gemini", model="m",
            raw=res.model_dump(mode="json"), publishable=False,
        )
    )
    p_past_raw = Post(
        kind="new_notice", text="past-raw", status="pending_approval", priority_level="normal",
        document_id=doc.id, created_at=now_utc - timedelta(hours=1),
    )  # fmt: skip
    world.add_all([p_past_ev, p_future_ev, p_past_raw])
    world.commit()

    stats = remind(world, settings, DHAKA_20)
    world.refresh(p_past_ev), world.refresh(p_future_ev), world.refresh(p_past_raw)
    assert stats["expired"] == 2
    assert p_past_ev.status == "expired"
    assert p_past_raw.status == "expired"
    assert p_future_ev.status == "pending_approval"


def test_reminder_skipped_when_event_has_pending_date_change(world: Session, settings: Settings):
    du = world.scalar(select(Institution).where(Institution.slug == "du"))
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == du.id))
    ev = TimelineEvent(
        cycle_id=cycle.id, event_type="exam", date=TODAY + timedelta(days=1),
        display_bn="ভর্তি পরীক্ষা", verification="official",
    )  # fmt: skip
    world.add(ev)
    world.flush()
    world.add(
        Change(
            entity="timeline_event", entity_id=ev.id, cycle_id=cycle.id, field="date",
            old_value=ev.date.isoformat(), new_value=(TODAY + timedelta(days=5)).isoformat(),
            status="pending",
        )
    )  # fmt: skip
    world.commit()

    stats = remind(world, settings, DHAKA_20)
    assert stats["reminders_created"] == 0
    assert world.scalars(select(Post).where(Post.kind == "reminder")).all() == []


def test_extended_deadline_gets_new_reminder(world: Session, settings: Settings):
    du = world.scalar(select(Institution).where(Institution.slug == "du"))
    cycle = world.scalar(select(AdmissionCycle).where(AdmissionCycle.institution_id == du.id))
    ev = TimelineEvent(
        cycle_id=cycle.id, event_type="application_deadline", date=date(2027, 1, 24),
        display_bn="আবেদনের শেষ তারিখ", verification="official",
    )  # fmt: skip
    world.add(ev)
    world.commit()

    assert remind(world, settings, datetime(2027, 1, 23, 20, 0, tzinfo=DHAKA))["reminders_created"] == 1

    # Deadline extended from 24 Jan to 31 Jan -> gets a second reminder on 30 Jan.
    ev.date = date(2027, 1, 31)
    world.commit()
    assert remind(world, settings, datetime(2027, 1, 30, 20, 0, tzinfo=DHAKA))["reminders_created"] == 1
    assert len(world.scalars(select(Post).where(Post.kind == "reminder")).all()) == 2
