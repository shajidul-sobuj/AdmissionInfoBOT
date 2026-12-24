"""Tiny HTTP front door for hosting the workers on a web platform (Render free tier).

An outside scheduler (cron-job.org) calls it:
  GET  /healthz                              -> 200 "ok"; keeps the free instance awake. 503 if the
                                                current cycle has run far too long (so the host restarts).
  POST /run  (Authorization: Bearer <RUN_SECRET>) -> 202 and one worker cycle starts in the background;
                                                 409 if a cycle is still running.
Nothing is kept on the instance's disk: all state lives in the database.
"""

import hmac
import logging
import re
import threading
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import IO

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from admission_bot.config import Settings
from admission_bot.db.models import AppSetting
from admission_bot.db.session import make_engine

log = logging.getLogger(__name__)

# One worker cycle at a time across every host (Render, GitHub, a laptop), via a lease row in `settings`.
# A lease, not a session lock: it expires by itself if the host dies, whatever the connection pooler does.
LEASE_KEY = "worker_cycle_lease"
LEASE_TTL = timedelta(minutes=45)  # a normal cycle takes 5-12 min; GitHub's job timeout is 25
STUCK_AFTER = timedelta(minutes=40)  # /healthz turns 503 so the host restarts a hung process

_TOKEN_RE = re.compile(r"bot\d+:[A-Za-z0-9_-]+")


class _RedactTokens(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        if _TOKEN_RE.search(msg):
            record.msg, record.args = _TOKEN_RE.sub("bot<redacted>", msg), None
        return True


def configure_logging(stream: IO[str] | None = None) -> None:
    """INFO logs to stdout without secrets: httpx request lines (Telegram URLs carry the bot token)
    are dropped, and any `bot<id>:<token>` left in a message is masked."""
    logging.basicConfig(
        level=logging.INFO, stream=stream, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    for handler in logging.getLogger().handlers:
        handler.addFilter(_RedactTokens())


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def acquire_cycle_lease(factory: Callable[[], Session], now: datetime) -> str | None:
    """Take the cycle lease if it is free or expired. Returns its token, or None if someone holds it."""
    token = uuid.uuid4().hex
    value = {"token": token, "until": (now + LEASE_TTL).isoformat()}
    with factory() as s:
        try:
            row = s.get(AppSetting, LEASE_KEY, with_for_update=True)
            if row is None:
                s.add(AppSetting(key=LEASE_KEY, value=value))
            else:
                held = row.value or {}
                until = held.get("until")
                if until and _aware(datetime.fromisoformat(until)) > now:
                    s.rollback()
                    return None
                row.value = value
            s.commit()
        except IntegrityError:  # another host inserted the row first
            s.rollback()
            return None
    return token


def release_cycle_lease(factory: Callable[[], Session], token: str) -> None:
    """Free the lease, but only if it is still ours (an expired lease may have been taken over)."""
    with factory() as s:
        row = s.get(AppSetting, LEASE_KEY, with_for_update=True)
        if row is not None and (row.value or {}).get("token") == token:
            s.delete(row)
            s.commit()
        else:
            s.rollback()


def run_cycle_exclusive(
    runner: Callable[[], object],
    *,
    settings: Settings | None = None,
    session_factory: Callable[[], Session] | None = None,
) -> bool:
    """Run `runner` unless another host holds the cycle lease. Returns whether it ran."""
    engine = None
    factory = session_factory
    if factory is None:
        engine = make_engine((settings or Settings()).database_url)
        factory = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        token = acquire_cycle_lease(factory, datetime.now(UTC))
        if token is None:
            log.info("another worker cycle holds the lease; skipping")
            return False
        try:
            runner()
        finally:
            try:
                release_cycle_lease(factory, token)
            except Exception:  # noqa: BLE001 - the lease expires on its own
                log.exception("could not release the cycle lease; it expires in %s", LEASE_TTL)
        return True
    finally:
        if engine is not None:
            engine.dispose()


class RunGate:
    """Runs `job` in a background thread, at most one at a time in this process."""

    def __init__(self, job: Callable[[], object]) -> None:
        self._job = job
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._started: float | None = None

    def start(self) -> bool:
        if not self._lock.acquire(blocking=False):
            return False
        self._started = time.monotonic()
        self._thread = threading.Thread(target=self._run, name="worker-cycle", daemon=True)
        self._thread.start()
        return True

    def running_for(self) -> timedelta | None:
        started = self._started
        return None if started is None else timedelta(seconds=time.monotonic() - started)

    def join(self, timeout: float | None = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self) -> None:
        try:
            self._job()
        except Exception:
            log.exception("worker cycle failed")
        finally:
            self._started = None
            self._lock.release()


def make_server(
    host: str,
    port: int,
    *,
    secret: str,
    start_run: Callable[[], bool],
    healthy: Callable[[], bool] = lambda: True,
) -> ThreadingHTTPServer:
    expected = f"Bearer {secret}".encode()

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, code: int, body: str) -> None:
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802 - http.server naming
            if self.path == "/healthz":
                if healthy():
                    self._reply(200, "ok")
                else:
                    self._reply(503, "worker cycle stuck")
            elif self.path == "/run":
                self._reply(405, "use POST")
            else:
                self._reply(404, "not found")

        def do_HEAD(self) -> None:  # noqa: N802
            self.send_response(200 if self.path == "/healthz" and healthy() else 404)
            self.end_headers()

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/run":
                self._reply(404, "not found")
                return
            if not secret:
                self._reply(503, "RUN_SECRET is not set")
                return
            given = self.headers.get("Authorization", "").encode()
            if not hmac.compare_digest(given, expected):
                self._reply(401, "unauthorized")
                return
            if start_run():
                self._reply(202, "started")
            else:
                self._reply(409, "already running")

        def log_message(self, format: str, *args: object) -> None:
            # One line per request, never headers (the Authorization header must not be logged).
            # Malformed requests can arrive here before `command`/`path` are set.
            log.info(
                "%s %s -> %s",
                getattr(self, "command", "?"),
                getattr(self, "path", "?"),
                args[1] if len(args) > 1 else "",
            )

    return ThreadingHTTPServer((host, port), Handler)
