from datetime import UTC, datetime, timedelta

from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from admission_bot.config import Settings
from admission_bot.db.models import Base, Post, WorkerRun
from admission_bot.db.session import make_engine
from admission_bot.workers import WORKER_NAMES, run_all, run_worker

T0 = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)


def make_factory(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path}/workers.db")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


def test_worker_exception_marks_failed_alerts_and_next_worker_runs(tmp_path):
    factory = make_factory(tmp_path)
    called: list[str] = []

    def boom():
        called.append("collector")
        raise RuntimeError("collector exploded")

    def ok(name: str):
        def _fn():
            called.append(name)
            return {"ok": 1}

        return _fn

    fns = {
        "health": ok("health"),
        "collector": boom,
        "analyst": ok("analyst"),
        "editor": ok("editor"),
        "reminder": ok("reminder"),
        "publisher": ok("publisher"),
        "cleanup": ok("cleanup"),
    }
    runs = run_all(dry_run=False, session_factory=factory, now=T0, worker_fns=fns)

    assert called == list(WORKER_NAMES)
    assert [r.worker for r in runs] == list(WORKER_NAMES)
    assert runs[0].status == "success"  # health
    assert runs[1].status == "failed"
    assert runs[1].finished_at is not None
    assert any("collector exploded" in e for e in runs[1].errors)
    assert all(r.status == "success" for r in runs[2:])

    with factory() as s:
        alerts = s.scalars(select(Post).where(Post.kind == "alert")).all()
        assert len(alerts) == 1
        assert "collector" in alerts[0].text
        assert alerts[0].status == "scheduled"


def test_second_failure_within_6h_creates_no_second_alert(tmp_path):
    factory = make_factory(tmp_path)

    def boom():
        raise ValueError("db blip")

    r1 = run_worker("analyst", boom, factory, dry_run=False, now=T0)
    r2 = run_worker("analyst", boom, factory, dry_run=False, now=T0 + timedelta(hours=2))
    assert r1.status == "failed" and r2.status == "failed"

    with factory() as s:
        assert len(s.scalars(select(Post).where(Post.kind == "alert")).all()) == 1

    # After 6 hours, a new failure creates a second alert.
    r3 = run_worker("analyst", boom, factory, dry_run=False, now=T0 + timedelta(hours=6, minutes=1))
    assert r3.status == "failed"
    with factory() as s:
        assert len(s.scalars(select(Post).where(Post.kind == "alert")).all()) == 2


def test_quota_exhausted_stats_marks_partial_and_alerts_once(tmp_path):
    factory = make_factory(tmp_path)

    def quota_fn():
        return {"processed": 2, "analyzed": 2, "quota_exhausted": True}

    r1 = run_worker("analyst", quota_fn, factory, dry_run=False, now=T0)
    assert r1.status == "partial" and r1.stats["quota_exhausted"] is True

    r2 = run_worker("analyst", quota_fn, factory, dry_run=False, now=T0 + timedelta(hours=1))
    assert r2.status == "partial"

    with factory() as s:
        alerts = s.scalars(select(Post).where(Post.kind == "alert")).all()
        assert len(alerts) == 1
        assert "সীমা শেষ" in alerts[0].text


def test_non_quota_failures_in_stats_mark_partial_without_worker_alert(tmp_path):
    factory = make_factory(tmp_path)
    run = run_worker(
        "collector",
        lambda: {"sources_ok": 3, "sources_failed": 1, "new_documents": 0},
        factory,
        dry_run=False,
        now=T0,
    )
    assert run.status == "partial"
    with factory() as s:
        assert s.scalars(select(Post).where(Post.kind == "alert")).all() == []
        saved = s.scalars(select(WorkerRun)).one()
        assert saved.status == "partial" and saved.stats["sources_failed"] == 1


def test_worker_error_redacts_secrets(tmp_path):
    factory = make_factory(tmp_path)
    cfg = Settings(
        _env_file=None,
        telegram_bot_token=SecretStr("12345:SUPER_SECRET_BOT_KEY"),
        gemini_api_key=SecretStr("AIzaSUPER_SECRET_GEMINI"),
    )

    def leaky():
        raise RuntimeError("failed with 12345:SUPER_SECRET_BOT_KEY and AIzaSUPER_SECRET_GEMINI")

    run = run_worker("publisher", leaky, factory, dry_run=False, now=T0, settings=cfg)
    assert run.status == "failed"
    assert "SUPER_SECRET" not in " ".join(run.errors)
    with factory() as s:
        alert = s.scalars(select(Post).where(Post.kind == "alert")).one()
        assert "SUPER_SECRET" not in alert.text
    assert isinstance(s, Session)


def test_partial_channel_unavailable_marks_partial_and_alerts_once(tmp_path):
    from telegram.error import Forbidden

    from admission_bot.publish.publisher import publish
    from admission_bot.publish.telegram import FakeTelegram

    factory = make_factory(tmp_path)
    cfg = Settings(_env_file=None)
    with factory() as s:
        s.add(Post(kind="new_notice", text="hi", status="scheduled", scheduled_for=T0))
        s.commit()

    class ForbiddenTelegram(FakeTelegram):
        def send_channel(self, text: str, links=None) -> int:
            raise Forbidden("bot kicked")

    def run_pub():
        with factory() as s:
            return publish(s, ForbiddenTelegram(), cfg, T0, dry_run=False)

    r1 = run_worker("publisher", run_pub, factory, dry_run=False, now=T0, settings=cfg)
    assert r1.status == "partial" and r1.stats.get("channel_unavailable") == 1
    with factory() as s:
        posts = s.scalars(select(Post).where(Post.kind == "new_notice")).all()
        assert posts[0].status == "scheduled"
        alerts = s.scalars(select(Post).where(Post.kind == "alert")).all()
        assert len(alerts) == 1

    # Second partial run within 6h does not duplicate the alert.
    run_worker("publisher", run_pub, factory, dry_run=False, now=T0 + timedelta(hours=1), settings=cfg)
    with factory() as s:
        assert len(s.scalars(select(Post).where(Post.kind == "alert")).all()) == 1


def test_run_all_marks_stale_running_worker_runs_failed(tmp_path):
    factory = make_factory(tmp_path)
    with factory() as s:
        stale = WorkerRun(
            worker="collector", started_at=T0 - timedelta(minutes=45), status="running", stats={}, errors=[]
        )
        fresh = WorkerRun(
            worker="analyst", started_at=T0 - timedelta(minutes=5), status="running", stats={}, errors=[]
        )
        s.add_all([stale, fresh])
        s.commit()
        stale_id, fresh_id = stale.id, fresh.id

    noop = {name: (lambda: {}) for name in WORKER_NAMES}
    run_all(dry_run=False, session_factory=factory, now=T0, worker_fns=noop)

    with factory() as s:
        r_stale = s.get(WorkerRun, stale_id)
        r_fresh = s.get(WorkerRun, fresh_id)
        assert r_stale.status == "failed" and r_stale.finished_at is not None
        assert any("killed / timed out" in e for e in r_stale.errors)
        assert r_fresh.status == "running"


def _recording_fns(called: list[str], raise_for: str | None = None):
    def make(name: str):
        def _fn():
            called.append(name)
            if name == raise_for:
                raise RuntimeError(f"{name} exploded")
            return {"ok": 1}

        return _fn

    return {name: make(name) for name in WORKER_NAMES}


def _set(factory, key: str, value) -> None:
    from admission_bot.db.models import AppSetting

    with factory() as s:
        s.add(AppSetting(key=key, value=value))
        s.commit()


def test_health_runs_first(tmp_path):
    factory = make_factory(tmp_path)
    called: list[str] = []
    run_all(session_factory=factory, now=T0, worker_fns=_recording_fns(called))
    assert WORKER_NAMES[0] == "health"
    assert called == list(WORKER_NAMES)


def test_disabled_publisher_is_skipped_and_posts_stay_scheduled(tmp_path):
    factory = make_factory(tmp_path)
    _set(factory, "agent:publisher:enabled", False)
    with factory() as s:
        s.add(Post(kind="new_notice", text="x", status="scheduled"))
        s.commit()
    called: list[str] = []
    runs = run_all(session_factory=factory, now=T0, worker_fns=_recording_fns(called))
    assert "publisher" not in called
    pub = next(r for r in runs if r.worker == "publisher")
    assert pub.status == "skipped" and pub.stats == {"disabled": True}
    with factory() as s:
        assert s.scalars(select(Post).where(Post.kind == "new_notice")).one().status == "scheduled"
        assert s.scalars(select(Post).where(Post.kind == "alert")).all() == []


def test_health_cannot_be_disabled(tmp_path):
    factory = make_factory(tmp_path)
    _set(factory, "agent:health:enabled", False)
    called: list[str] = []
    run_all(session_factory=factory, now=T0, worker_fns=_recording_fns(called))
    assert called[0] == "health"


def test_failing_health_does_not_block_other_agents(tmp_path):
    factory = make_factory(tmp_path)
    called: list[str] = []
    runs = run_all(session_factory=factory, now=T0, worker_fns=_recording_fns(called, raise_for="health"))
    assert runs[0].status == "failed"
    assert called == list(WORKER_NAMES)


def test_a_dry_run_is_marked_so_the_dashboard_can_tell(tmp_path):
    session_factory = make_factory(tmp_path)
    dry = run_worker("publisher", lambda: {"channel_sent": 0}, session_factory, dry_run=True)
    real = run_worker("publisher", lambda: {"channel_sent": 0}, session_factory)
    assert dry.stats == {"channel_sent": 0, "dry_run": True}
    assert real.stats == {"channel_sent": 0}
