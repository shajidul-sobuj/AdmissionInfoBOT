from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from pydantic import SecretStr
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, StreamObject
from sqlalchemy import select
from sqlalchemy.orm import Session
from telegram import InlineKeyboardMarkup, LinkPreviewOptions
from telegram.constants import ParseMode
from telegram.error import BadRequest, TimedOut

from admission_bot.config import Settings
from admission_bot.db.models import (
    AdmissionCycle,
    Document,
    EventDocument,
    Extraction,
    Institution,
    Post,
    Source,
    TimelineEvent,
    Unit,
)
from admission_bot.edit.compose import LAST_DAY_PHRASE
from admission_bot.publish.publisher import publish
from admission_bot.publish.telegram import FakeTelegram, TelegramClient

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None, posts_per_hour=8, posts_per_day=100)


def add_post(
    db: Session,
    *,
    kind: str = "new_notice",
    text: str = "ভর্তি বিজ্ঞপ্তি",
    status: str = "scheduled",
    priority_level: str = "normal",
    scheduled_for: datetime | None = NOW,
    posted_at: datetime | None = None,
    telegram_message_id: int | None = None,
    admin_message_id: int | None = None,
    reason: str | None = None,
    decided_by: str | None = None,
) -> Post:
    post = Post(
        kind=kind,
        text=text,
        status=status,
        priority_level=priority_level,
        scheduled_for=scheduled_for,
        posted_at=posted_at,
        telegram_message_id=telegram_message_id,
        admin_message_id=admin_message_id,
        reason=reason,
        decided_by=decided_by,
    )
    db.add(post)
    db.commit()
    return post


def test_due_posts_sent_and_marked(db: Session, settings: Settings):
    # Normal older post, urgent newer post, future post, and null scheduled_for (digest) post.
    p_normal = add_post(
        db, text="normal-old", priority_level="normal", scheduled_for=NOW - timedelta(minutes=10)
    )
    p_urgent = add_post(
        db, text="urgent-new", priority_level="urgent", scheduled_for=NOW - timedelta(minutes=1)
    )
    p_future = add_post(db, text="future", priority_level="urgent", scheduled_for=NOW + timedelta(minutes=5))
    p_digest_item = add_post(db, text="low-digest", priority_level="low", scheduled_for=None)

    tg = FakeTelegram()
    stats = publish(db, tg, settings, NOW, dry_run=False)

    for p in (p_normal, p_urgent, p_future, p_digest_item):
        db.refresh(p)

    # Urgent sent first, then normal; future and null scheduled_for untouched.
    assert tg.channel_messages == ["urgent-new", "normal-old"]
    assert stats["channel_sent"] == 2 and stats["failed"] == 0
    assert p_urgent.status == "posted" and p_urgent.telegram_message_id == 1
    assert p_urgent.posted_at is not None
    assert p_normal.status == "posted" and p_normal.telegram_message_id == 2
    assert p_normal.posted_at is not None
    assert p_future.status == "scheduled" and p_future.telegram_message_id is None
    assert p_digest_item.status == "scheduled" and p_digest_item.telegram_message_id is None


def test_hourly_cap_8(db: Session, settings: Settings):
    posts = [add_post(db, text=f"post-{i}", scheduled_for=NOW - timedelta(minutes=10 - i)) for i in range(10)]
    tg = FakeTelegram()
    stats = publish(db, tg, settings, NOW, dry_run=False)

    for p in posts:
        db.refresh(p)
    sent = [p for p in posts if p.status == "posted"]
    remaining = [p for p in posts if p.status == "scheduled"]
    assert len(sent) == 8 and len(remaining) == 2
    assert len(tg.channel_messages) == 8
    assert stats["channel_sent"] == 8

    # Calling publish again within the same hour sends 0 more.
    stats2 = publish(db, tg, settings, NOW + timedelta(minutes=30), dry_run=False)
    assert stats2["channel_sent"] == 0
    assert len(tg.channel_messages) == 8

    # Once the hour rolls over, the remaining 2 are sent.
    stats3 = publish(db, tg, settings, NOW + timedelta(hours=1, minutes=1), dry_run=False)
    assert stats3["channel_sent"] == 2
    assert len(tg.channel_messages) == 10


def test_digest_subposts_and_old_posts_do_not_consume_hourly_cap(db: Session, settings: Settings):
    # 5 absorbed digest sub-posts (no telegram_message_id) + 2 old posts (>1h ago) + 1 recent channel post.
    for i in range(5):
        add_post(
            db, text=f"sub-{i}", status="posted", priority_level="low", scheduled_for=None,
            posted_at=NOW - timedelta(minutes=10), telegram_message_id=None, decided_by="digest",
        )  # fmt: skip
    for i in range(2):
        add_post(
            db, text=f"old-{i}", status="posted", scheduled_for=NOW - timedelta(hours=2),
            posted_at=NOW - timedelta(hours=2), telegram_message_id=100 + i,
        )  # fmt: skip
    add_post(
        db,
        text="recent-digest",
        kind="digest",
        status="posted",
        scheduled_for=NOW - timedelta(minutes=10),
        posted_at=NOW - timedelta(minutes=10),
        telegram_message_id=200,
    )
    due = [add_post(db, text=f"due-{i}", scheduled_for=NOW) for i in range(9)]

    tg = FakeTelegram()
    stats = publish(db, tg, settings, NOW, dry_run=False)
    assert stats["channel_sent"] == 7  # 8 - 1 = 7 slots left
    assert sum(1 for p in due if (db.refresh(p) or True) and p.status == "scheduled") == 2


def test_pending_sent_to_admin_once(db: Session, settings: Settings):
    p = add_post(
        db,
        text="<b>ঢাবি ভর্তি</b>",
        status="pending_approval",
        scheduled_for=None,
        reason="unconfirmed_t2, <bad>",
    )
    tg = FakeTelegram()
    stats = publish(db, tg, settings, NOW, dry_run=False)
    db.refresh(p)

    assert tg.channel_messages == []
    assert len(tg.admin_messages) == 1
    body, buttons = tg.admin_messages[0]
    assert "<b>ঢাবি ভর্তি</b>" in body
    assert "অফিসিয়াল সাইটে মেলেনি" in body and "&lt;bad&gt;" in body
    assert buttons == [
        ("✅ Approve", f"ap:{p.id}"),
        ("✏️ Edit", f"ed:{p.id}"),
        ("❌ Reject", f"rj:{p.id}"),
    ]
    assert p.status == "pending_approval"  # never auto-published
    assert p.admin_message_id == 1
    assert stats["pending_notified"] == 1

    # Second run does not notify admin again.
    stats2 = publish(db, tg, settings, NOW + timedelta(minutes=5), dry_run=False)
    assert len(tg.admin_messages) == 1
    assert stats2["pending_notified"] == 0


def test_alert_goes_to_admin_not_channel(db: Session, settings: Settings):
    alert = add_post(
        db,
        kind="alert",
        text="⚠️ Source failed 3 times",
        status="scheduled",
        priority_level="urgent",
        scheduled_for=NOW,
        reason="source_failure",
    )
    due = add_post(db, text="channel-post", scheduled_for=NOW)
    tg = FakeTelegram()
    stats = publish(db, tg, settings, NOW, dry_run=False)
    db.refresh(alert), db.refresh(due)

    assert tg.channel_messages == ["channel-post"]
    assert len(tg.admin_messages) == 1
    assert tg.admin_messages[0] == ("⚠️ Source failed 3 times", None)
    assert alert.status == "posted" and alert.admin_message_id is not None
    assert alert.telegram_message_id is None
    assert stats["alerts_sent"] == 1 and stats["channel_sent"] == 1


def test_send_error_marks_failed(db: Session, settings: Settings):
    p1 = add_post(db, text="boom-post", scheduled_for=NOW - timedelta(minutes=2))
    p2 = add_post(db, text="ok-post", scheduled_for=NOW - timedelta(minutes=1))

    class FlakyTelegram(FakeTelegram):
        def send_channel(self, text: str) -> int:
            if text == "boom-post":
                raise BadRequest("Telegram 400 Bad Request")
            return super().send_channel(text)

    tg = FlakyTelegram()
    stats = publish(db, tg, settings, NOW, dry_run=False)
    db.refresh(p1), db.refresh(p2)

    assert p1.status == "failed" and "Bad Request" in (p1.error or "") and p1.posted_at is None
    assert p2.status == "posted" and p2.telegram_message_id == 1
    assert stats["failed"] == 1 and stats["channel_sent"] == 1


def test_dry_run_changes_nothing(db: Session, settings: Settings, capsys):
    p_due = add_post(db, text="due-post", scheduled_for=NOW)
    p_alert = add_post(db, kind="alert", text="alert-text", status="scheduled", scheduled_for=NOW)
    p_pending = add_post(
        db, text="pending-text", status="pending_approval", scheduled_for=None, reason="paused"
    )

    tg = FakeTelegram()
    stats = publish(db, tg, settings, NOW, dry_run=True)

    for p in (p_due, p_alert, p_pending):
        db.refresh(p)

    assert tg.channel_messages == [] and tg.admin_messages == []
    assert p_due.status == "scheduled" and p_due.telegram_message_id is None and p_due.posted_at is None
    assert p_alert.status == "scheduled" and p_alert.admin_message_id is None
    assert p_pending.status == "pending_approval" and p_pending.admin_message_id is None
    assert stats["channel_sent"] == 0 and stats["alerts_sent"] == 0 and stats["pending_notified"] == 0
    captured = capsys.readouterr().out
    assert "due-post" in captured and "alert-text" in captured and "pending-text" in captured


def test_non_utc_now_respects_schedule(db: Session, settings: Settings):
    # Post scheduled at 10:00 UTC; now is 15:59 Asia/Dhaka (= 09:59 UTC) -> not due yet!
    p = add_post(db, text="scheduled-10utc", scheduled_for=NOW)
    dhaka = ZoneInfo("Asia/Dhaka")
    before_dhaka = (NOW - timedelta(minutes=1)).astimezone(dhaka)

    tg = FakeTelegram()
    stats = publish(db, tg, settings, before_dhaka, dry_run=False)
    db.refresh(p)
    assert stats["channel_sent"] == 0 and p.status == "scheduled"

    # At 16:00 Asia/Dhaka (= 10:00 UTC) -> now due!
    stats2 = publish(db, tg, settings, NOW.astimezone(dhaka), dry_run=False)
    db.refresh(p)
    assert stats2["channel_sent"] == 1 and p.status == "posted"


def test_telegram_client_uses_html_and_disabled_link_preview():
    sent: list[dict] = []

    class StubBot:
        async def send_message(self, **kwargs):
            sent.append(kwargs)
            return SimpleNamespace(message_id=len(sent) + 10)

    cfg = Settings(
        _env_file=None,
        telegram_bot_token=SecretStr("123:fake-token"),
        telegram_channel_id="@test_channel",
        telegram_admin_user_id=99999,
    )
    client = TelegramClient(cfg, bot=StubBot())
    mid1 = client.send_channel("<b>hello</b>")
    mid2 = client.send_admin("review", buttons=[("✅ Approve", "ap:7"), ("❌ Reject", "rj:7")])

    assert (mid1, mid2) == (11, 12)
    assert sent[0]["chat_id"] == "@test_channel"
    assert sent[0]["parse_mode"] == ParseMode.HTML
    assert sent[0]["link_preview_options"] == LinkPreviewOptions(is_disabled=True)
    assert sent[0]["reply_markup"] is None

    assert sent[1]["chat_id"] == 99999
    assert sent[1]["parse_mode"] == ParseMode.HTML
    assert sent[1]["link_preview_options"] == LinkPreviewOptions(is_disabled=True)
    markup = sent[1]["reply_markup"]
    assert isinstance(markup, InlineKeyboardMarkup)
    assert [(b.text, b.callback_data) for b in markup.inline_keyboard[0]] == [
        ("✅ Approve", "ap:7"),
        ("❌ Reject", "rj:7"),
    ]
    assert len(select(Post).selected_columns) > 0  # sanity


def test_long_pending_post_trimmed_for_admin_within_4096(db: Session, settings: Settings):
    add_post(
        db,
        text="<b>" + ("ক" * 4080) + "</b>",
        status="pending_approval",
        scheduled_for=None,
        reason="summary_unsafe",
    )
    tg = FakeTelegram()
    publish(db, tg, settings, NOW, dry_run=False)
    assert len(tg.admin_messages) == 1
    body, _ = tg.admin_messages[0]
    assert len(body) <= 4096
    assert "সন্দেহজনক লিংক" in body


def test_send_error_redacts_bot_token(db: Session):
    cfg = Settings(_env_file=None, telegram_bot_token=SecretStr("987654:SECRET_TOKEN_ABC"))
    p = add_post(db, text="x", scheduled_for=NOW)

    class LeakyTelegram(FakeTelegram):
        def send_channel(self, text: str) -> int:
            raise RuntimeError("POST https://api.telegram.org/bot987654:SECRET_TOKEN_ABC/sendMessage failed")

    publish(db, LeakyTelegram(), cfg, NOW, dry_run=False)
    db.refresh(p)
    assert p.status == "scheduled"  # transient error: kept for the next run
    assert "SECRET_TOKEN_ABC" not in (p.error or "")
    assert "REDACTED" in (p.error or "")


def test_transient_send_error_keeps_post_scheduled_and_stops(db: Session, settings: Settings):
    from telegram.error import NetworkError

    p1 = add_post(db, text="urgent", scheduled_for=NOW - timedelta(minutes=2))
    p2 = add_post(db, text="next", scheduled_for=NOW - timedelta(minutes=1))

    class DownTelegram(FakeTelegram):
        def send_channel(self, text: str) -> int:
            raise NetworkError("connection reset")

    stats = publish(db, DownTelegram(), settings, NOW, dry_run=False)
    db.refresh(p1), db.refresh(p2)
    assert p1.status == "scheduled" and "connection reset" in (p1.error or "")
    assert p2.status == "scheduled" and stats["channel_sent"] == 0 and stats["retry_later"] == 1
    stats = publish(db, FakeTelegram(), settings, NOW, dry_run=False)  # next run: channel back
    db.refresh(p1)
    assert p1.status == "posted" and stats["channel_sent"] == 2


def test_paused_holds_channel_posts_but_sends_alerts(db: Session, settings: Settings):
    from admission_bot.db.models import AppSetting

    db.add(AppSetting(key="paused", value=True))
    p = add_post(db, text="channel", scheduled_for=NOW - timedelta(minutes=1))
    a = add_post(db, kind="alert", text="alert", scheduled_for=NOW - timedelta(minutes=1))
    tg = FakeTelegram()
    stats = publish(db, tg, settings, NOW, dry_run=False)
    db.refresh(p), db.refresh(a)
    assert p.status == "scheduled" and tg.channel_messages == [] and stats["paused"] is True
    assert a.status == "posted"


def test_calendar_post_from_yesterday_expires_without_sending(db: Session, settings: Settings):
    stale = add_post(db, kind="reminder", text="stale", scheduled_for=NOW - timedelta(days=1))
    add_post(db, kind="reminder", text="fresh")
    tg = FakeTelegram()
    publish(db, tg, settings, NOW)
    db.refresh(stale)
    assert stale.status == "expired" and tg.channel_messages == ["fresh"]


def event_post(db: Session, event_type: str, day, **kw) -> Post:
    inst = Institution(slug=f"i-{event_type}", name_bn="ঢাবি", name_en="DU", category="public")
    db.add(inst)
    db.flush()
    cycle = AdmissionCycle(institution_id=inst.id, session="2026-27", active=True)
    db.add(cycle)
    db.flush()
    ev = TimelineEvent(cycle_id=cycle.id, event_type=event_type, date=day, verification="official")
    db.add(ev)
    db.flush()
    post = add_post(db, text=event_type, **kw)
    post.timeline_event_id = ev.id
    db.commit()
    return post


def test_at_night_only_results_and_last_day_news_go_out(db: Session, settings: Settings):
    night = datetime(2026, 12, 22, 19, 0, tzinfo=UTC)  # 01:00 on the 23rd in Dhaka
    event_post(db, "result", night.date())
    event_post(db, "application_deadline", night.date() + timedelta(days=1))
    event_post(db, "exam", night.date() + timedelta(days=5))
    add_post(db, text="plain")
    tg = FakeTelegram()
    stats = publish(db, tg, settings, night)
    assert sorted(tg.channel_messages) == ["application_deadline", "result"]
    assert stats["waiting_for_morning"] == 2
    publish(db, tg, settings, night + timedelta(hours=6))  # 07:00
    assert sorted(tg.channel_messages[2:]) == ["exam", "plain"]


def test_daily_limit_holds_news_but_not_results_or_the_calendar(db: Session):
    settings = Settings(_env_file=None, posts_per_day=2)
    add_post(db, text="yesterday", status="posted", posted_at=NOW - timedelta(days=1), telegram_message_id=1)
    add_post(db, text="earlier", status="posted", posted_at=NOW - timedelta(hours=2), telegram_message_id=2)
    add_post(db, text="first")
    second = add_post(db, text="second")
    add_post(db, kind="reminder", text="calendar")
    event_post(db, "result", NOW.date())
    tg = FakeTelegram()
    publish(db, tg, settings, NOW)
    assert sorted(tg.channel_messages) == ["calendar", "first", "result"]
    db.refresh(second)
    assert second.status == "scheduled"
    publish(db, tg, settings, NOW + timedelta(hours=21))  # 07:00 next morning
    assert tg.channel_messages[-1] == "second"


def test_a_channel_post_has_no_buttons_even_if_some_were_stored(db: Session, settings: Settings):
    sent: list[dict] = []

    class StubBot:
        async def send_message(self, **kwargs):
            sent.append(kwargs)
            return SimpleNamespace(message_id=1)

    add_post(db).buttons = [["বিস্তারিত দেখো", "https://b.test/"]]
    db.commit()
    cfg = settings.model_copy(
        update={"telegram_bot_token": SecretStr("123:fake-token"), "telegram_channel_id": "@test_channel"}
    )
    publish(db, TelegramClient(cfg, bot=StubBot()), settings, NOW)
    assert [m["reply_markup"] for m in sent] == [None]


@pytest.mark.parametrize(
    "exc",
    [
        "forbidden",
        "chat_not_found",
        "missing_config",
    ],
)
def test_chat_level_errors_mark_channel_unavailable(db: Session, settings: Settings, exc: str):
    from telegram.error import Forbidden

    p1 = add_post(db, text="first", scheduled_for=NOW - timedelta(minutes=2))
    p2 = add_post(db, text="second", scheduled_for=NOW - timedelta(minutes=1))

    class BrokenChatTelegram(FakeTelegram):
        def send_channel(self, text: str) -> int:
            if exc == "forbidden":
                raise Forbidden("Forbidden: bot was kicked from the channel chat")
            if exc == "chat_not_found":
                raise BadRequest("Chat not found")
            raise RuntimeError("TELEGRAM_CHANNEL_ID is not configured")

    stats = publish(db, BrokenChatTelegram(), settings, NOW, dry_run=False)
    db.refresh(p1), db.refresh(p2)
    assert p1.status == "scheduled" and p2.status == "scheduled"
    assert stats["channel_unavailable"] == 1 and stats["channel_sent"] == 0 and stats["failed"] == 0


def test_at_most_once_sending_state_and_interrupted_recovery(db: Session, settings: Settings):
    # Pre-existing interrupted 'sending' post becomes 'failed' at start of publish().
    p_stuck = add_post(db, text="stuck", status="sending", scheduled_for=NOW - timedelta(minutes=5))
    p_ok = add_post(db, text="fresh", status="scheduled", scheduled_for=NOW)
    seen_status_during_send: list[str] = []

    class ObservingTelegram(FakeTelegram):
        def send_channel(self, text: str) -> int:
            with Session(db.get_bind()) as s2:
                seen_status_during_send.append(s2.get(Post, p_ok.id).status)
            return super().send_channel(text)

    stats = publish(db, ObservingTelegram(), settings, NOW, dry_run=False)
    db.refresh(p_stuck), db.refresh(p_ok)
    assert seen_status_during_send == ["sending"]
    assert p_stuck.status == "failed"
    assert "interrupted during send" in (p_stuck.error or "")
    assert p_ok.status == "posted" and stats["channel_sent"] == 1 and stats["failed"] == 1


def test_timed_out_send_is_not_resent(db: Session, settings: Settings):
    from telegram.error import TimedOut

    p = add_post(db, text="t", scheduled_for=NOW - timedelta(minutes=1))

    class SlowTelegram(FakeTelegram):
        def send_channel(self, text: str) -> int:
            raise TimedOut()

    publish(db, SlowTelegram(), settings, NOW, dry_run=False)
    db.refresh(p)
    assert p.status == "failed" and "may have been delivered" in (p.error or "")
    tg = FakeTelegram()
    publish(db, tg, settings, NOW, dry_run=False)
    assert tg.channel_messages == []


LAST_DAY_TEXT = f"📌 <b>রাবির {LAST_DAY_PHRASE}</b>"


def test_last_day_news_ignores_the_daily_limit_and_quiet_hours(db: Session):
    settings = Settings(_env_file=None, posts_per_day=1)
    add_post(db, text="earlier", status="posted", posted_at=NOW - timedelta(hours=2), telegram_message_id=2)
    add_post(db, text=LAST_DAY_TEXT).created_at = NOW
    night = NOW + timedelta(hours=7, minutes=30)  # 23:30 in Dhaka
    late = add_post(db, text=LAST_DAY_TEXT + "2", scheduled_for=night)
    late.created_at = night
    db.commit()
    tg = FakeTelegram()
    publish(db, tg, settings, NOW)
    publish(db, tg, settings, night)
    assert tg.channel_messages == [LAST_DAY_TEXT, LAST_DAY_TEXT + "2"]


def test_last_day_news_is_never_sent_on_a_later_day(db: Session, settings: Settings):
    # Approved the next morning: scheduled_for is new, the text still says "today".
    post = add_post(db, text=LAST_DAY_TEXT, scheduled_for=NOW + timedelta(days=1))
    post.created_at = NOW
    db.commit()
    tg = FakeTelegram()
    publish(db, tg, settings, NOW + timedelta(days=1))
    assert tg.channel_messages == [] and post.status == "expired" and post.error


def test_urgent_news_and_date_changes_ignore_the_daily_limit(db: Session):
    settings = Settings(_env_file=None, posts_per_day=1)
    for i, kind in enumerate(["reminder", "digest", "date_change"]):  # these use up nothing
        posted = NOW - timedelta(hours=2)
        add_post(db, kind=kind, status="posted", posted_at=posted, telegram_message_id=i + 1)
    add_post(db, text="news")
    add_post(db, text="held")
    add_post(db, text="postponed", kind="date_change")
    add_post(db, text="admit card", priority_level="urgent")
    tg = FakeTelegram()
    publish(db, tg, settings, NOW)
    assert sorted(tg.channel_messages) == ["admit card", "news", "postponed"]


# --- the official PDF goes under the post ---


def make_pdf(*pages: str) -> bytes:
    writer = PdfWriter()
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    for text in pages:
        page = writer.add_blank_page(width=595, height=842)
        if text:
            page[NameObject("/Resources")] = DictionaryObject(
                {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
            )
            stream = StreamObject()
            stream.set_data(f"BT /F1 10 Tf 20 800 Td ({text}) Tj ET".encode())
            page[NameObject("/Contents")] = writer._add_object(stream)
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


CIRCULAR = "Admission circular, apply by 10 January 2027"
ROLLS = " ".join(str(210000 + i) for i in range(40))


class FakeStorage:
    def __init__(self, data: bytes | Exception | None = None):
        self.data = make_pdf(CIRCULAR) if data is None else data

    def get(self, key: str) -> bytes:
        if isinstance(self.data, Exception):
            raise self.data
        return self.data


def pdf_post(
    db: Session,
    *,
    event_type: str = "application_deadline",
    tier: int = 1,
    path="1/a.pdf",
    title: str = "ভর্তি বিজ্ঞপ্তি: ২০২৬/২৭",
    read_as: tuple[str, ...] | None = ("application_deadline",),
    transcript: str | None = None,
    **kw,
):
    inst = Institution(slug="kuet", name_bn="খুলনা প্রকৌশল", name_en="KUET", category="engineering")
    db.add(inst)
    db.flush()
    cycle = AdmissionCycle(institution_id=inst.id, session="2026-27")
    source = Source(name="KUET", url="https://kuet.ac.bd", kind="html", tier=1)
    db.add_all([cycle, source])
    db.flush()
    doc = Document(
        source_id=source.id,
        institution_id=inst.id,
        url="https://kuet.ac.bd/notice.pdf",
        title=title,
        content_hash="a" * 64,
        storage_path=path,
        tier=tier,
        status="analyzed",
    )
    event = TimelineEvent(
        cycle_id=cycle.id, event_type=event_type, date=date(2027, 1, 10), verification="official"
    )
    db.add_all([doc, event])
    db.flush()
    if read_as is not None:
        raw = {"facts": [{"event_type": t} for t in read_as], "transcript": transcript}
        scanned = transcript is not None
        db.add(Extraction(document_id=doc.id, provider="fake", model="fake", raw=raw, scanned=scanned))
    post = add_post(db, **kw)
    post.document_id, post.timeline_event_id = doc.id, event.id
    db.commit()
    return post


def test_the_official_pdf_is_sent_as_a_reply_to_its_post(db: Session, settings: Settings):
    post = pdf_post(db)
    tg = FakeTelegram()
    stats = publish(db, tg, settings, NOW, storage=FakeStorage())
    db.refresh(post)
    assert post.status == "posted" and stats["files_sent"] == 1
    [(data, filename, caption, reply_to)] = tg.channel_files
    assert data == make_pdf(CIRCULAR) and reply_to == post.telegram_message_id
    assert filename == "ভর্তি বিজ্ঞপ্তি ২০২৬-২৭.pdf"
    assert "মূল বিজ্ঞপ্তি" in caption


@pytest.mark.parametrize(
    "case",
    [
        {"event_type": "result"},  # lists of people stay on the university's own site
        {"event_type": "merit_list"},
        {"event_type": "waiting_list"},
        {"event_type": "seat_plan"},
        {"read_as": ("application_deadline", "merit_list")},  # read in the notice, never saved as an event
        {"read_as": ()},
        {"read_as": None},  # nobody knows what is in it
        {"title": "ভর্তি পরীক্ষার জন্য যোগ্য প্রার্থীদের তালিকা"},
        {"title": "Eligible Candidates for the Admission Test"},
        {"tier": 2},  # a newspaper's file is not the official notice
        {"path": None},
        {"kind": "reminder"},
    ],
)
def test_no_file_is_sent_for(db: Session, settings: Settings, case):
    post = pdf_post(db, **case)
    tg = FakeTelegram()
    publish(db, tg, settings, NOW, storage=FakeStorage())
    db.refresh(post)
    assert post.status == "posted" and tg.channel_files == []


@pytest.mark.parametrize("own", [True, False])
def test_a_document_that_also_announced_a_result_is_not_attached(db: Session, settings: Settings, own):
    post = pdf_post(db)
    first = db.get(TimelineEvent, post.timeline_event_id)
    result = TimelineEvent(
        cycle_id=first.cycle_id, event_type="result", date=date(2027, 1, 20), verification="official"
    )
    db.add(result)
    db.flush()
    if own:  # the editor links an event to the document that created it this way
        result.document_id = post.document_id
    else:
        db.add(EventDocument(timeline_event_id=result.id, document_id=post.document_id))
    db.commit()
    tg = FakeTelegram()
    publish(db, tg, settings, NOW, storage=FakeStorage())
    assert tg.channel_files == []


@pytest.mark.parametrize("data", [OSError("storage is down"), b"<html>not a pdf</html>"])
def test_a_file_problem_never_touches_the_post(db: Session, settings: Settings, data):
    post = pdf_post(db)
    tg = FakeTelegram()
    stats = publish(db, tg, settings, NOW, storage=FakeStorage(data))
    db.refresh(post)
    assert post.status == "posted" and post.error is None
    assert stats["channel_sent"] == 1 and stats["files_failed"] == 1 and tg.channel_files == []


def test_a_failed_upload_is_not_tried_again(db: Session, settings: Settings):
    post = pdf_post(db)

    class NoUploads(FakeTelegram):
        def send_channel_file(self, *args) -> int:
            raise TimedOut("slow")

    assert publish(db, NoUploads(), settings, NOW, storage=FakeStorage())["files_failed"] == 1
    db.refresh(post)
    assert post.status == "posted"
    again = FakeTelegram()
    publish(db, again, settings, NOW + timedelta(minutes=30), storage=FakeStorage())
    assert again.channel_messages == [] and again.channel_files == []


def test_client_sends_a_quiet_document_under_the_post():
    sent = {}

    class StubBot:
        async def send_document(self, **kw):
            sent.update(kw)
            return SimpleNamespace(message_id=21)

    client = TelegramClient(Settings(_env_file=None, telegram_channel_id="@test_channel"), bot=StubBot())
    assert client.send_channel_file(b"%PDF", "notice.pdf", "caption", 7) == 21
    assert (sent["chat_id"], sent["document"], sent["filename"]) == ("@test_channel", b"%PDF", "notice.pdf")
    assert sent["disable_notification"] is True
    assert sent["reply_parameters"].message_id == 7
    assert sent["reply_parameters"].allow_sending_without_reply is True


def test_files_wait_until_every_post_is_out(db: Session, settings: Settings):
    pdf_post(db, text="first", priority_level="urgent")
    add_post(db, text="second")
    order = []

    class Ordered(FakeTelegram):
        def send_channel(self, text: str) -> int:
            order.append(text)
            return super().send_channel(text)

        def send_channel_file(self, *args) -> int:
            order.append("file")
            return super().send_channel_file(*args)

    publish(db, Ordered(), settings, NOW, storage=FakeStorage())
    assert order == ["first", "second", "file"]


def test_an_error_while_choosing_the_file_does_not_escape(db: Session, settings: Settings, monkeypatch):
    post = pdf_post(db)

    def broken(*args):
        raise OSError("database went away")

    monkeypatch.setattr("admission_bot.publish.publisher._official_file", broken)
    assert publish(db, FakeTelegram(), settings, NOW, storage=FakeStorage())["files_failed"] == 1
    db.refresh(post)
    assert post.status == "posted"


def test_the_storage_key_never_reaches_the_log(db: Session, caplog):
    cfg = Settings(_env_file=None, posts_per_day=100, supabase_service_key="sb_secret_value\n")
    pdf_post(db)
    broken = FakeStorage(ValueError("Illegal header value b'Bearer sb_secret_value\\n'"))
    publish(db, FakeTelegram(), cfg, NOW, storage=broken)
    assert "Illegal header" in caplog.text and "sb_secret_value" not in caplog.text


@pytest.mark.parametrize(
    ("pages", "transcript", "sent"),
    [
        ([CIRCULAR] * 5, None, 1),
        ([CIRCULAR] * 5 + ["Names on a page the bot never read"], None, 0),
        ([CIRCULAR, ROLLS], None, 0),
        ([""], None, 0),  # no text and never read as a scan
        ([CIRCULAR, ""], None, 0),  # the second page is a picture nobody has read
        ([CIRCULAR, ROLLS], "ভর্তি বিজ্ঞপ্তি", 0),  # the AI left the list out of its transcript
        ([""] * 7, "ভর্তি বিজ্ঞপ্তি", 1),  # a scan is read by the AI as a whole
        ([""], "রোল: " + ROLLS, 0),
        ([""] * 6 + [CIRCULAR], "ভর্তি বিজ্ঞপ্তি", 1),
    ],
)
def test_only_a_fully_read_pdf_without_a_roll_list_is_sent(
    db: Session, settings: Settings, pages, transcript, sent
):
    pdf_post(db, transcript=transcript)
    tg = FakeTelegram()
    stats = publish(db, tg, settings, NOW, storage=FakeStorage(make_pdf(*pages)))
    assert len(tg.channel_files) == sent and stats.get("files_failed", 0) == 0


def test_every_reason_code_has_the_same_words_in_the_bot_and_the_dashboard():
    import re
    from pathlib import Path

    from admission_bot.publish.publisher import REASON_LABELS

    root = Path(__file__).parents[1]
    block = (root / "dashboard/lib/format.ts").read_text().split("const REASON_LABELS")[1].split("};")[0]
    assert dict(re.findall(r'(\w+): "([^"]+)"', block)) == REASON_LABELS
    checks = (root / "src/admission_bot/analyze/evidence.py").read_text()
    codes = set(re.findall(r'"(\w+_(?:not_)?in_(?:evidence|document))"', checks))
    editor = (root / "src/admission_bot/edit/editor.py").read_text()
    codes |= set(re.findall(r'"(\w+_conflict|recency_unknown)"', editor))
    assert len(codes) >= 8 and codes <= set(REASON_LABELS)


def test_every_left_out_reason_has_the_same_words_in_the_bot_and_the_dashboard():
    import re
    from pathlib import Path

    from admission_bot.publish.report import DROP_LABELS

    source = (Path(__file__).parents[1] / "dashboard/lib/format.ts").read_text()
    block = source.split("const DROP_LABELS")[1].split("};")[0]
    assert dict(re.findall(r'"([^"]+)": "([^"]+)"', block)) == DROP_LABELS


def dated_post(db: Session, dated: list[dict], *, stored: list[tuple[str, date]] = (), **raw):
    """A post whose notice said `dated`, in a database that holds only the `stored` dates."""
    post = pdf_post(db, path=None, read_as=None)
    doc = db.get(Document, post.document_id)
    event = db.get(TimelineEvent, post.timeline_event_id)
    cycle_id = event.cycle_id
    post.timeline_event_id = None
    db.flush()
    db.delete(event)
    db.add_all(
        TimelineEvent(cycle_id=cycle_id, event_type=t, date=d, verification="official") for t, d in stored
    )
    body = {
        "is_admission_notice": True,
        "audience": "undergraduate",
        "session": "2026-27",
        "title_bn": "ভর্তি বিজ্ঞপ্তি",
        "summary_bn": "",
        "confidence": 0.95,
        "facts": [{"evidence": "", "display_bn": "", **f} for f in dated],
    }
    db.add(Extraction(document_id=doc.id, provider="fake", model="fake", raw=body | raw, scanned=True))
    db.commit()
    return post


def test_dates_a_post_gave_but_the_database_lacks_are_told_to_the_admin(db: Session, settings: Settings):
    post = dated_post(
        db,
        [
            {"event_type": "application_deadline", "date": "2027-01-13"},
            {"event_type": "exam", "date": "2027-01-23", "unit": "গ্রুপ ‘ক’ ও ‘খ’"},
            {"event_type": "result", "date": "2027-02-04"},
        ],
        stored=[("application_deadline", date(2027, 1, 8)), ("exam", date(2027, 1, 23))],
    )
    tg = FakeTelegram()
    stats = publish(db, tg, settings, NOW)
    db.refresh(post)
    assert post.status == "posted" and stats["alerts_sent"] == 1
    [(text, buttons)] = tg.admin_messages
    assert f"#{post.id}" in text and buttons is None
    assert "আবেদনের শেষ" in text and "১৩ জানুয়ারি ২০২৭ (এখন আছে ৮ জানুয়ারি ২০২৭)" in text
    assert "৪ ফেব্রুয়ারি ২০২৭" in text
    assert "২৩ জানুয়ারি" not in text  # that one is stored


@pytest.mark.parametrize(
    "facts, raw",
    [
        ([{"event_type": "exam", "date": "2027-01-23"}], {}),  # stored
        ([{"event_type": "result", "date": "2026-12-01"}], {}),  # already over
        ([{"event_type": "result", "date": None}], {}),  # no date to store
        ([{"event_type": "result", "date": "2027-02-04"}], {"audience": "postgraduate"}),  # left out
        ([{"event_type": "result", "date": "2027-02-04"}], {"session": "2025-26"}),  # no such session here
        ([], {"facts": "unreadable"}),
    ],
)
def test_no_word_to_the_admin_when_no_date_is_missing(db: Session, settings: Settings, facts, raw):
    post = dated_post(db, facts, stored=[("exam", date(2027, 1, 23))], **raw)
    tg = FakeTelegram()
    publish(db, tg, settings, NOW)
    db.refresh(post)
    assert post.status == "posted" and tg.admin_messages == []


def test_an_application_window_stored_as_two_dates_is_not_missing(db: Session, settings: Settings):
    window = {"date": "2027-01-01", "end_date": "2027-01-13"}
    dated_post(
        db,
        [{"event_type": "application_start", **window}, {"event_type": "application_deadline", **window}],
        stored=[("application_start", date(2027, 1, 1)), ("application_deadline", date(2027, 1, 13))],
    )
    tg = FakeTelegram()
    publish(db, tg, settings, NOW)
    assert tg.admin_messages == []


@pytest.mark.parametrize("unit, told", [("", False), ("Unit A", False), ("বি ইউনিট", True)])
def test_a_date_stored_for_one_unit(db: Session, settings: Settings, unit: str, told: bool):
    dated_post(db, [{"event_type": "exam", "date": "2027-01-23", "unit": unit}])
    cycle = db.scalar(select(AdmissionCycle))
    units = [Unit(cycle_id=cycle.id, code=c, name_bn=c) for c in "AB"]
    db.add_all(units)
    db.flush()
    db.add(
        TimelineEvent(
            cycle_id=cycle.id, unit_id=units[0].id, event_type="exam", date=date(2027, 1, 23),
            verification="official",
        )
    )  # fmt: skip
    db.commit()
    tg = FakeTelegram()
    publish(db, tg, settings, NOW)
    assert bool(tg.admin_messages) is told


def test_missing_dates_of_one_notice_are_told_once(db: Session, settings: Settings):
    first = dated_post(db, [{"event_type": "result", "date": "2027-02-04", "unit": "<A&B>"}])
    second = add_post(db, text="again")
    second.document_id = first.document_id
    db.commit()
    tg = FakeTelegram()
    publish(db, tg, settings, NOW)
    publish(db, tg, settings, NOW + timedelta(minutes=30))
    assert len(tg.channel_messages) == 2 and len(tg.admin_messages) == 1
    assert "<A&B>" not in tg.admin_messages[0][0]


def test_a_failing_date_check_holds_nothing_up(db: Session, settings: Settings, monkeypatch):
    first, second = add_post(db, text="one"), add_post(db, text="two")
    add_post(db, kind="alert", text="alert")

    def broken(*_):
        raise RuntimeError("database went away")

    monkeypatch.setattr("admission_bot.publish.publisher.unsaved_dates", broken)
    tg = FakeTelegram()
    publish(db, tg, settings, NOW)
    db.refresh(first), db.refresh(second)
    assert first.status == second.status == "posted"
    assert [m[0] for m in tg.admin_messages] == ["alert"]


def test_a_longer_period_than_the_stored_one_counts_as_missing(db: Session, settings: Settings):
    dated_post(
        db,
        [{"event_type": "exam", "date": "2027-01-23", "end_date": "2027-01-25"}],
        stored=[("exam", date(2027, 1, 23))],
    )
    tg = FakeTelegram()
    publish(db, tg, settings, NOW)
    assert len(tg.admin_messages) == 1 and "২৫ জানুয়ারি" in tg.admin_messages[0][0]
