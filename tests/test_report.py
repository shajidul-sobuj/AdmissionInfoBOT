import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session, sessionmaker

from admission_bot.config import Settings
from admission_bot.db.models import (
    AdmissionCycle,
    Base,
    Change,
    Document,
    ExtraPost,
    Institution,
    Post,
    ServiceHealth,
    Source,
    WorkerRun,
)
from admission_bot.db.session import make_engine
from admission_bot.publish.report import build_left_out, build_report
from admission_bot.publish.telegram import FakeTelegram
from admission_bot.workers import WORKER_NAMES, run_all

NOW = datetime(2026, 12, 28, 4, 10, tzinfo=UTC)  # 10:10 in Dhaka
SETTINGS = Settings(_env_file=None)


def runs(**stats) -> list[WorkerRun]:
    base = {"collector": {"sources_ok": 49, "sources_failed": 0, "new_documents": 0}}
    out = []
    for name in WORKER_NAMES:
        value = stats.get(name, base.get(name, {}))
        failed = isinstance(value, str)
        out.append(
            WorkerRun(
                worker=name,
                status="failed" if failed else "success",
                stats={} if failed else value,
                errors=[value] if failed else [],
            )
        )
    return out


def report(db: Session, now: datetime = NOW, **stats):
    return build_report(db, runs(**stats), SETTINGS, now)


def test_a_quiet_check_says_all_is_well_and_makes_no_sound(db: Session):
    text, silent = report(db)
    assert "✅ সব ঠিক আছে" in text and "২৮ ডিসেম্বর ২০২৬, সকাল ১০:১০" in text
    assert "৪৯টি সাইট দেখা হয়েছে, ৪৯টি ঠিক" in text
    assert "নতুন নোটিশ: ০টি" in text
    assert silent is True


def test_a_failing_website_is_named_with_a_plain_reason(db: Session):
    db.add_all(
        [
            Source(
                name="JU <portal>",
                url="https://a",
                kind="html",
                tier=1,
                fail_count=3,
                last_error="HTTP 403 for https://a",
            ),
            Source(
                name="GST",
                url="https://b",
                kind="html",
                tier=1,
                fail_count=1,
                last_error="ConnectTimeout: timed out",
            ),
            Source(name="Fine", url="https://c", kind="html", tier=1),
            Source(name="Off", url="https://d", kind="html", tier=1, fail_count=9, enabled=False),
        ]
    )
    db.commit()
    text, silent = report(db, collector={"sources_ok": 47, "sources_failed": 2, "new_documents": 0})
    assert "৪৯টি সাইট দেখা হয়েছে, ৪৭টি ঠিক, ২টিতে সমস্যা" in text
    assert "JU &lt;portal&gt;: সাইট বটকে ঢুকতে দেয়নি (403)" in text
    assert "GST: সাইট সাড়া দেয়নি" in text
    assert "Fine" not in text and "Off" not in text
    assert silent is True  # a couple of sites are always down


def test_new_notices_sent_posts_and_both_queues_are_listed(db: Session):
    inst = Institution(slug="ku", name_bn="খুলনা বিশ্ববিদ্যালয়", name_en="KU", category="public")
    source = Source(name="KU", url="https://ku", kind="html", tier=1)
    db.add_all([inst, source])
    db.flush()
    cycle = AdmissionCycle(institution_id=inst.id, session="2026-27")
    db.add(cycle)
    db.flush()

    def doc(title, created, **kw):
        return Document(
            source_id=source.id,
            url=f"https://ku/{title}",
            title=title,
            content_hash=title.ljust(64, "x"),
            tier=1,
            created_at=created,
            **kw,
        )

    def post(text, status, **kw):
        kind = kw.pop("kind", "new_notice")
        return Post(kind=kind, text=f"📌 <b>{text}</b>\n\nবাকি লেখা", status=status, **kw)

    db.add_all(
        [
            doc("new-notice", NOW + timedelta(minutes=1)),
            doc("old-notice", NOW - timedelta(hours=1)),
            doc("backlog", NOW - timedelta(days=1), baseline=True, status="fetched"),
            post("এখন গেছে", "posted", posted_at=NOW, telegram_message_id=5),
            post("আগে গেছে", "posted", posted_at=NOW - timedelta(hours=1), telegram_message_id=4),
            post("সারিতে আছে", "scheduled", scheduled_for=NOW),
            post("অনুমোদন চাই", "pending_approval"),
            post("ভেতরের সতর্কতা", "scheduled", kind="alert", scheduled_for=NOW),
            Change(entity="cycle", cycle_id=cycle.id, field="fee", new_value="1", status="pending"),
            ExtraPost(kind="motivation", text="x"),
        ]
    )
    db.commit()
    text, _ = report(db, collector={"sources_ok": 49, "sources_failed": 0, "new_documents": 1})
    assert "নতুন নোটিশ: ১টি" in text and "new-notice" in text and "old-notice" not in text
    assert "চ্যানেলে গেছে: ১টি" in text and "এখন গেছে" in text and "আগে গেছে" not in text
    assert "পোস্টের সারিতে: ১টি" in text and "সারিতে আছে" in text and "সতর্কতা" not in text
    assert "আপনার অনুমোদনের অপেক্ষায়: ১টি" in text and "অনুমোদন চাই" in text
    assert "তথ্য বদল: ১টি" in text and "মোটিভেশন ও টিপস: ১টি" in text
    assert "বাকি লেখা" not in text


@pytest.mark.parametrize(
    "stats",
    [
        {"analyst": "RuntimeError: exploded"},
        {"publisher": {"failed": 1}},
        {"collector": {"sources_ok": 33, "sources_failed": 16, "new_documents": 0}},
    ],
)
def test_a_real_problem_rings_except_at_night(db: Session, stats):
    text, silent = report(db, **stats)
    assert "⚠️" in text and "সব ঠিক আছে" not in text and silent is False
    assert report(db, datetime(2026, 12, 28, 21, 10, tzinfo=UTC), **stats)[1] is True  # 3:10 at night


def test_a_service_that_is_down_is_named(db: Session):
    db.add_all(
        [ServiceHealth(service="telegram", status="down"), ServiceHealth(service="gemini", status="ok")]
    )
    db.commit()
    text, silent = report(db)
    assert "টেলিগ্রাম: বন্ধ" in text and silent is False


def test_agents_switched_off_or_a_paused_bot_are_said(db: Session):
    all_runs = runs(publisher={"paused": True})
    all_runs[1].status = "skipped"
    text, _ = build_report(db, all_runs, SETTINGS, NOW)
    assert "বট থামানো আছে" in text and "সাইট দেখা বন্ধ আছে" in text


def test_a_long_report_stays_within_telegrams_limit(db: Session):
    for i in range(60):
        db.add(Post(kind="new_notice", text=f"<b>{i} {'ক' * 900}</b>", status="scheduled", scheduled_for=NOW))
        db.add(Post(kind="new_notice", text=f"<b>{i} {'<&' * 400}</b>", status="pending_approval"))
    db.commit()
    text, _ = report(db)
    assert len(text) <= 4096 and "আরও" in text


# --- wired into the cycle ---


def cycle(tmp_path, tg, **kw):
    engine = make_engine(f"sqlite:///{tmp_path}/r.db")
    Base.metadata.create_all(engine)
    fns = {name: dict for name in WORKER_NAMES}
    return run_all(
        settings=SETTINGS,
        session_factory=sessionmaker(bind=engine, expire_on_commit=False),
        now=NOW,
        worker_fns=fns,
        tg=tg,
        **kw,
    )


def test_every_cycle_ends_with_one_report(tmp_path):
    tg = FakeTelegram()
    cycle(tmp_path, tg)
    [(text, buttons)] = tg.admin_messages
    assert "বট রিপোর্ট" in text and buttons is None and tg.silent_admin == [True]


def test_a_dry_run_sends_no_report(tmp_path):
    tg = FakeTelegram()
    cycle(tmp_path, tg, dry_run=True)
    assert tg.admin_messages == []


def test_a_report_that_cannot_be_sent_never_breaks_the_cycle(tmp_path):
    class Down(FakeTelegram):
        def send_admin(self, *args, **kw) -> int:
            raise OSError("reset by peer")

    assert len(cycle(tmp_path, Down())) == len(WORKER_NAMES)


def test_a_used_up_ai_limit_is_a_note_but_a_channel_without_rights_is_a_problem(db: Session):
    db.add(ServiceHealth(service="gemini", status="degraded", detail="কোটা শেষ (429)"))
    db.commit()
    text, silent = report(db)
    assert "✅ বড় কোনো সমস্যা নেই" in text and "ℹ️ Gemini AI: কোটা শেষ (429)" in text and silent is True
    db.add(ServiceHealth(service="channel", status="degraded", detail="পোস্ট করার অনুমতি নেই"))
    db.commit()
    text, silent = report(db)
    assert "⚠️" in text and "চ্যানেল: পোস্ট করার অনুমতি নেই" in text and silent is False


@pytest.mark.parametrize(
    ("stats", "said", "rings"),
    [
        ({"analyst": {"processed": 3, "needs_review": 1, "retry_later": 2}}, "৩টি নোটিশ AI পড়তে পারেনি", True),
        ({"editor": {"processed": 3, "errors": 3}}, "৩টি নোটিশের তথ্য লেখা যায়নি", True),
        ({"publisher": {"retry_later": 1}}, "চ্যানেলে পাঠানো যায়নি, পরের বার আবার চেষ্টা হবে", True),
        ({"collector": {"sources_ok": 6, "deadline_hit": True}}, "সময় শেষ, সব সাইট দেখা হয়নি", False),
        ({"publisher": {"files_failed": 1}}, "১টি PDF পাঠানো যায়নি", False),
    ],
)
def test_work_that_did_not_get_done_is_never_called_fine(db: Session, stats, said, rings):
    text, silent = report(db, **stats)
    assert said in text and "সব ঠিক আছে" not in text and silent is not rings


def test_an_unexplained_partial_run_is_never_called_fine(db: Session):
    all_runs = runs()
    all_runs[3].status = "partial"
    text, _ = build_report(db, all_runs, SETTINGS, NOW)
    assert "তথ্য মেলানো ও লেখা: পুরো কাজ হয়নি" in text and "সব ঠিক আছে" not in text


def test_notices_that_could_not_be_read_are_not_counted_as_checked(db: Session):
    text, _ = report(db, analyst={"processed": 5, "irrelevant": 1, "needs_review": 1, "retry_later": 2})
    assert "যাচাই হয়েছে: ২টি নোটিশ (ভর্তির বাইরে বলে বাদ ১টি)" in text


def test_a_check_that_was_killed_is_told_by_the_next_one(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path}/r.db")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as s:
        s.add(WorkerRun(worker="collector", status="running", started_at=NOW - timedelta(hours=1)))
        s.commit()
    tg = FakeTelegram()
    fns = {name: dict for name in WORKER_NAMES}
    run_all(settings=SETTINGS, session_factory=factory, now=NOW, worker_fns=fns, tg=tg)
    assert "আগের বারের কাজ মাঝপথে থেমে গিয়েছিল" in tg.admin_messages[0][0]


# --- headings the bot left out ---


def _left(db: Session, n: int, **kw) -> list[Document]:
    source = Source(name="KU <x>", url="https://ku", kind="html", tier=1)
    db.add(source)
    db.flush()
    docs = []
    for i in range(n):
        base = dict(
            source_id=source.id, url=f"https://ku/{i}?a=1&b=2", title=f"heading {i} <b>", tier=1,
            content_hash=f"{i}".ljust(64, "x"), status="irrelevant", error="not an admission notice",
            updated_at=NOW + timedelta(minutes=1),
        )  # fmt: skip
        docs.append(Document(**(base | kw)))
    db.add_all(docs)
    db.commit()
    return docs


def test_left_out_headings_come_with_links_and_a_button_each(db: Session):
    docs = _left(db, 2)
    text, buttons = build_left_out(db, NOW)
    assert '<a href="https://ku/0?a=1&amp;b=2">heading 0 &lt;b&gt;</a>' in text
    assert "KU &lt;x&gt;" in text and "ভর্তির নোটিশ না" in text
    assert buttons == [("📝 ১", f"mk:{docs[0].id}"), ("📝 ২", f"mk:{docs[1].id}")]


def test_nothing_new_left_out_sends_nothing(db: Session):
    assert build_left_out(db, NOW) is None
    _left(db, 1, updated_at=NOW - timedelta(hours=1))
    assert build_left_out(db, NOW) is None


def test_the_old_backlog_is_not_listed_but_a_title_only_heading_is(db: Session):
    _left(db, 1, baseline=True)
    assert build_left_out(db, NOW) is None
    db.query(Document).update({"error": "title only", "updated_at": NOW})
    db.commit()
    assert "শিরোনামে ভর্তির কথা নেই" in build_left_out(db, NOW)[0]


def test_many_left_out_headings_fit_one_message_and_point_to_the_dashboard(db: Session):
    _left(db, 20, title="ক" * 290)
    text, buttons = build_left_out(db, NOW)
    visible = re.sub(r"<[^>]+>", "", text)  # Telegram counts the text without its tags
    assert len(buttons) == 8 and "আরও ১২টি" in text and len(visible) <= 4096


def test_a_requested_post_that_could_not_be_made_is_said(db: Session):
    _left(db, 1, status="error", requested_at=NOW - timedelta(hours=2), attempts=3)
    text, _ = report(db)
    assert "আপনার চাওয়া পোস্ট এখনো বানানো যায়নি" in text and "heading 0" in text


def test_the_left_out_list_follows_the_report(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path}/r.db")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as s:
        _left(s, 1)
    tg = FakeTelegram()
    fns = {name: dict for name in WORKER_NAMES}
    run_all(settings=SETTINGS, session_factory=factory, now=NOW, worker_fns=fns, tg=tg)
    assert [bool(b) for _, b in tg.admin_messages] == [False, True] and tg.silent_admin[1] is True


def test_a_left_out_heading_keeps_its_link_when_the_address_is_long_or_has_spaces(db: Session):
    slug = "%E0%A6%AD" * 60
    _left(db, 1, url=f"https://ku/{slug}/notice 1.pdf")
    assert f'<a href="https://ku/{slug}/notice%201.pdf">' in build_left_out(db, NOW)[0]


def test_an_unsafe_address_is_not_linked(db: Session):
    _left(db, 1, url="javascript:alert(1)")
    assert "<a " not in build_left_out(db, NOW)[0]


@pytest.mark.parametrize(("hours", "said"), [(1, False), (5, True)])
def test_a_request_that_keeps_waiting_is_said(db: Session, hours, said):
    _left(db, 1, status="error", requested_at=NOW - timedelta(hours=hours), attempts=0)
    assert ("আপনার চাওয়া পোস্ট" in report(db)[0]) is said


def test_a_robot_check_is_said_in_plain_words():
    from admission_bot.publish.report import _site_error

    assert "রোবট" in _site_error("ChallengePage: robot check instead of the page: https://ku")
