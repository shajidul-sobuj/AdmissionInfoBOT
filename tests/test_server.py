import threading
from collections.abc import Callable, Generator
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from admission_bot.server import RunGate, make_server

SECRET = "s3cret-token"


@pytest.fixture
def serve() -> Generator[Callable[..., str]]:
    servers = []

    def start(
        *, secret: str = SECRET, start_run: Callable[[], bool] = lambda: True, healthy=lambda: True
    ) -> str:
        srv = make_server("127.0.0.1", 0, secret=secret, start_run=start_run, healthy=healthy)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        return f"http://127.0.0.1:{srv.server_address[1]}"

    yield start
    for srv in servers:
        srv.shutdown()
        srv.server_close()


def test_healthz_is_open(serve):
    r = httpx.get(serve() + "/healthz")
    assert r.status_code == 200 and r.text == "ok"


def test_run_starts_with_correct_bearer(serve):
    calls = []
    base = serve(start_run=lambda: calls.append(1) or True)
    r = httpx.post(base + "/run", headers={"Authorization": f"Bearer {SECRET}"})
    assert r.status_code == 202
    assert calls == [1]


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": SECRET}])
def test_run_rejects_missing_or_wrong_secret(serve, headers):
    calls = []
    base = serve(start_run=lambda: calls.append(1) or True)
    assert httpx.post(base + "/run", headers=headers).status_code == 401
    assert calls == []


def test_run_refuses_when_server_has_no_secret(serve):
    calls = []
    base = serve(secret="", start_run=lambda: calls.append(1) or True)
    r = httpx.post(base + "/run", headers={"Authorization": "Bearer anything"})
    assert r.status_code == 503
    assert calls == []


def test_run_reports_conflict_when_already_running(serve):
    base = serve(start_run=lambda: False)
    r = httpx.post(base + "/run", headers={"Authorization": f"Bearer {SECRET}"})
    assert r.status_code == 409


def test_get_run_is_not_allowed_and_unknown_paths_404(serve):
    base = serve()
    assert httpx.get(base + "/run").status_code == 405
    assert httpx.get(base + "/nope").status_code == 404


def test_run_gate_allows_one_run_at_a_time():
    release = threading.Event()
    started = threading.Event()
    runs = []

    def job():
        runs.append(1)
        started.set()
        release.wait(5)

    gate = RunGate(job)
    assert gate.start() is True
    assert started.wait(5)
    assert gate.start() is False  # still running
    release.set()
    gate.join(5)
    assert gate.start() is True  # free again
    gate.join(5)
    assert runs == [1, 1]


def test_run_gate_survives_a_failing_job():
    def boom():
        raise RuntimeError("x")

    gate = RunGate(boom)
    assert gate.start() is True
    gate.join(5)
    assert gate.start() is True
    gate.join(5)


def _factory(tmp_path):
    from sqlalchemy.orm import sessionmaker

    from admission_bot.db.models import Base
    from admission_bot.db.session import make_engine

    engine = make_engine(f"sqlite:///{tmp_path}/lease.db")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)


def test_lease_is_exclusive_until_released(tmp_path):
    from admission_bot.server import acquire_cycle_lease, release_cycle_lease

    f = _factory(tmp_path)
    now = datetime(2027, 1, 1, tzinfo=UTC)
    token = acquire_cycle_lease(f, now)
    assert token
    assert acquire_cycle_lease(f, now + timedelta(minutes=5)) is None
    release_cycle_lease(f, token)
    assert acquire_cycle_lease(f, now + timedelta(minutes=6))


def test_lease_expires_after_a_crash(tmp_path):
    from admission_bot.server import LEASE_TTL, acquire_cycle_lease

    f = _factory(tmp_path)
    now = datetime(2027, 1, 1, tzinfo=UTC)
    assert acquire_cycle_lease(f, now)  # never released: the host died
    assert acquire_cycle_lease(f, now + LEASE_TTL - timedelta(seconds=1)) is None
    assert acquire_cycle_lease(f, now + LEASE_TTL + timedelta(seconds=1))


def test_release_does_not_free_someone_elses_lease(tmp_path):
    from admission_bot.server import LEASE_TTL, acquire_cycle_lease, release_cycle_lease

    f = _factory(tmp_path)
    now = datetime(2027, 1, 1, tzinfo=UTC)
    stale = acquire_cycle_lease(f, now)
    fresh = acquire_cycle_lease(f, now + LEASE_TTL + timedelta(minutes=1))
    assert stale and fresh
    release_cycle_lease(f, stale)  # the slow old run finishing late
    assert acquire_cycle_lease(f, now + LEASE_TTL + timedelta(minutes=2)) is None


def test_run_cycle_exclusive_skips_while_leased_and_releases_on_error(tmp_path):
    from admission_bot.server import acquire_cycle_lease, run_cycle_exclusive

    f = _factory(tmp_path)
    calls = []

    def boom():
        calls.append(1)
        raise RuntimeError("x")

    with pytest.raises(RuntimeError):
        run_cycle_exclusive(boom, session_factory=f)
    assert run_cycle_exclusive(lambda: calls.append(2), session_factory=f) is True
    held = acquire_cycle_lease(f, datetime.now(UTC))
    assert held
    assert run_cycle_exclusive(lambda: calls.append(3), session_factory=f) is False
    assert calls == [1, 2]


def test_healthz_reports_a_stuck_cycle(serve):
    base = serve(healthy=lambda: False)
    r = httpx.get(base + "/healthz")
    assert r.status_code == 503


def test_run_gate_reports_how_long_it_has_been_running():
    release = threading.Event()
    gate = RunGate(lambda: release.wait(5))
    assert gate.running_for() is None
    gate.start()
    assert gate.running_for() is not None and gate.running_for() >= timedelta(0)
    release.set()
    gate.join(5)
    assert gate.running_for() is None


def test_logging_hides_telegram_token(caplog_stream):
    import logging

    stream = caplog_stream
    logging.getLogger("httpx").info("HTTP Request: GET https://api.telegram.org/bot123:FAKE-tok_en/getMe")
    logging.getLogger("admission_bot.x").warning("failed https://api.telegram.org/bot123:FAKE-tok_en/send")
    out = stream.getvalue()
    assert "FAKE-tok_en" not in out
    assert "bot<redacted>" in out
    assert "getMe" not in out  # httpx request lines are not logged at all


@pytest.fixture
def caplog_stream():
    import io
    import logging

    from admission_bot.server import configure_logging

    root = logging.getLogger()
    saved = (root.handlers[:], root.level, logging.getLogger("httpx").level)
    root.handlers = []
    stream = io.StringIO()
    configure_logging(stream=stream)
    yield stream
    root.handlers, root.level = saved[0], saved[1]
    logging.getLogger("httpx").setLevel(saved[2])
