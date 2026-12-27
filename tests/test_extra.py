"""Motivation, tips and practice questions that keep the channel active."""

import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from admission_bot.config import Settings
from admission_bot.db.models import AdmissionCycle, AppSetting, ExtraPost, Institution, Post, TimelineEvent
from admission_bot.extra.posts import DEFAULT_EXTRA, seed_extra
from admission_bot.publish.publisher import publish
from admission_bot.publish.telegram import FakeTelegram
from admission_bot.remind.reminder import remind

DHAKA = ZoneInfo("Asia/Dhaka")
SETTINGS = Settings(_env_file=None, channel_name="Test", telegram_channel_id="@test")


def at(day: int, hour: int) -> datetime:
    return datetime(2027, 1, day, hour, 10, tzinfo=DHAKA)


def add(db: Session, kind="motivation", fits="any", status="approved", **kw) -> ExtraPost:
    row = ExtraPost(
        kind=kind, fits=fits, status=status, text=f"{kind}-{fits}-{db.query(ExtraPost).count()}", **kw
    )
    db.add(row)
    db.commit()
    return row


def exam(db: Session, day: date, **kw) -> None:
    inst = Institution(slug=f"i{day}", name_bn="ক", name_en="A", category="public")
    db.add(inst)
    db.flush()
    cycle = AdmissionCycle(institution_id=inst.id, session="2026-27", active=True)
    db.add(cycle)
    db.flush()
    db.add(
        TimelineEvent(
            **{"cycle_id": cycle.id, "event_type": "exam", "date": day, "verification": "official", **kw}
        )
    )
    db.commit()


def run(db: Session, now: datetime, **kw) -> list[str]:
    before = set(db.scalars(select(Post.id)))
    remind(db, SETTINGS, now, **kw)
    return [p.text for p in db.scalars(select(Post).where(Post.kind == "extra")) if p.id not in before]


def test_off_season_one_a_day_in_the_afternoon_with_footer(db: Session):
    first, second = add(db), add(db)
    assert run(db, at(5, 16)) == []
    assert run(db, at(5, 17)) == [f'{first.text}\n\n🎓 <a href="https://t.me/test">Test</a>']
    assert first.used_at is not None
    assert run(db, at(5, 20)) == []
    assert run(db, at(6, 18))[0].startswith(second.text)
    assert run(db, at(7, 18)) == []  # nothing is ever sent twice
    post = db.scalar(select(Post).where(Post.kind == "extra"))
    assert (post.status, post.priority_level, post.decided_by) == ("scheduled", "low", "auto")


def test_only_approved_posts_go_out(db: Session):
    add(db, status="draft"), add(db, status="off")
    assert run(db, at(5, 18)) == []


@pytest.mark.parametrize(("key", "value"), [("paused", True), ("extra_posts", False)])
def test_switches_stop_it(db: Session, key: str, value: bool):
    add(db)
    db.add(AppSetting(key=key, value=value))
    db.commit()
    assert run(db, at(5, 18)) == []


def test_dry_run_uses_nothing_up(db: Session):
    row = add(db)
    assert run(db, at(5, 18), dry_run=True) == []
    assert row.used_at is None


def test_season_every_third_night(db: Session):
    exam(db, date(2027, 1, 25))
    [add(db, fits="season") for _ in range(3)]
    add(db, fits="off_season")
    assert run(db, at(5, 18)) == []
    assert len(run(db, at(5, 21))) == 1
    assert run(db, at(6, 21)) == run(db, at(7, 22)) == []
    assert len(run(db, at(8, 21))) == 1


@pytest.mark.parametrize(
    "event",
    [
        {"day": date(2027, 3, 25)},  # far away
        {"day": date(2027, 1, 4)},  # over
        {"day": date(2027, 1, 20), "verification": "unverified"},
        {"day": date(2027, 1, 20), "event_type": "result"},
    ],
)
def test_these_events_do_not_make_a_season(db: Session, event: dict):
    exam(db, **event)
    add(db, fits="off_season")
    assert len(run(db, at(5, 17))) == 1


def test_an_open_date_range_is_season(db: Session):
    exam(db, date(2027, 1, 1), event_type="application_deadline", end_date=date(2027, 1, 10))
    add(db, fits="off_season")
    assert run(db, at(5, 22)) == []


def test_urgent_notice_day_is_skipped_in_season(db: Session):
    exam(db, date(2027, 1, 25))
    add(db)
    db.add(Post(kind="new_notice", text="x", status="posted", priority_level="urgent", posted_at=at(5, 12)))
    db.commit()
    assert run(db, at(5, 21)) == []
    assert len(run(db, at(6, 21))) == 1


def test_exam_eve_post_only_the_night_before_and_first(db: Session):
    eve = add(db, fits="exam_eve")
    other = add(db)
    exam(db, date(2027, 1, 9))
    assert run(db, at(5, 21))[0].startswith(other.text)
    assert run(db, at(8, 21))[0].startswith(eve.text)


def test_off_season_takes_the_kinds_in_turn(db: Session):
    for kind in ("motivation", "motivation", "tip", "tip", "question", "question"):
        add(db, kind=kind)
    sent = [run(db, at(d, 18))[0].split("-")[0] for d in range(5, 11)]
    assert sorted(sent[:3]) == sorted(sent[3:]) == ["motivation", "question", "tip"]


def test_nothing_is_used_up_late_at_night(db: Session):
    row = add(db)
    assert run(db, at(5, 23)) == [] and row.used_at is None


def test_a_post_left_from_yesterday_is_not_sent(db: Session):
    class Tg:
        sent: list[str] = []

        def send_channel(self, text: str, links=None) -> int:
            self.sent.append(text)
            return 1

    add(db), run(db, at(5, 22))
    publish(db, Tg(), SETTINGS, at(6, 9))
    assert Tg.sent == [] and db.scalar(select(Post.status)) == "expired"
    add(db), run(db, at(6, 18))
    publish(db, Tg(), SETTINGS, at(6, 18) + timedelta(minutes=5))
    assert len(Tg.sent) == 1


def test_seed_adds_drafts_once_and_keeps_the_admins_edits(db: Session):
    assert seed_extra(db) == 60
    row = db.scalar(select(ExtraPost).where(ExtraPost.key == "m01"))
    assert row.status == "draft"
    row.text, row.status = "edited", "approved"
    db.commit()
    assert seed_extra(db) == 0
    assert (row.text, row.status) == ("edited", "approved")


def test_the_60_posts_are_clean_telegram_html():
    rows = yaml.safe_load(DEFAULT_EXTRA.read_text(encoding="utf-8"))
    assert len({r["key"] for r in rows}) == len({r["text"] for r in rows}) == 60
    for r in rows:
        tags = re.findall(r"<(/?)([^>]+)>", r["text"])
        assert {t for _, t in tags} <= {"b", "i", "tg-spoiler"}, r["key"]
        assert [t for c, t in tags if not c] == [t for c, t in tags if c], r["key"]
        assert len(r["text"]) < 1000
        assert ("<tg-spoiler>" in r["text"]) == (r["kind"] == "question")


def test_nothing_is_used_up_when_the_day_is_full(db: Session):
    row = add(db)
    for i in range(SETTINGS.posts_per_day):
        db.add(
            Post(kind="new_notice", text="x", status="posted", posted_at=at(5, 9), telegram_message_id=i + 1)
        )
    db.commit()
    assert run(db, at(5, 18)) == [] and row.used_at is None


def test_an_unsent_post_can_be_used_again(db: Session):
    row = add(db)
    (sent,) = run(db, at(5, 22))
    publish(db, FakeTelegram(), SETTINGS, at(6, 9))
    assert row.used_at is None
    assert run(db, at(6, 18)) == [sent]
