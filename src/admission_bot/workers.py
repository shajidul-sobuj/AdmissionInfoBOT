"""Worker runner: isolated execution, WorkerRun recording, 6h-throttled admin alerts, and run_all."""

import logging
import os
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from admission_bot.analyze.analyst import analyze
from admission_bot.analyze.llm import FakeProvider, LLMRouter, build_router
from admission_bot.analyze.schema import ExtractionResult
from admission_bot.collect.collector import collect
from admission_bot.collect.http import make_http_client
from admission_bot.config import Settings
from admission_bot.db.models import AppSetting, Post, WorkerRun
from admission_bot.db.session import make_engine
from admission_bot.edit.editor import edit
from admission_bot.maintain.cleanup import cleanup
from admission_bot.maintain.health import run_health_checks
from admission_bot.publish.publisher import publish
from admission_bot.publish.report import WORKER_LABELS, build_left_out, build_report
from admission_bot.publish.telegram import FakeTelegram, Telegram, TelegramClient
from admission_bot.remind.reminder import remind
from admission_bot.storage import Storage
from admission_bot.text import html_escape, strip_nul

log = logging.getLogger(__name__)

WORKER_NAMES = ("health", "collector", "analyst", "editor", "reminder", "publisher", "cleanup")
ALERT_COOLDOWN = timedelta(hours=6)
STALE_RUN_TIMEOUT = timedelta(minutes=30)
_PARTIAL_COUNT_KEYS = (
    "sources_failed", "failed", "errors", "needs_review", "channel_unavailable", "retry_later",
)  # fmt: skip
_ALERT_PARTIAL_KEYS = ("channel_unavailable", "failed", "needs_review", "errors")
_BOT_TOKEN_RE = re.compile(r"bot\d+:[A-Za-z0-9_-]+")
_URL_PASS_RE = re.compile(r"://([^:@/\s]+):([^@/\s]+)@")


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _is_fake_mode() -> bool:
    return os.environ.get("ADMISSION_BOT_FAKE", "").strip().lower() in ("1", "true", "yes")


def _safe_error(exc: Exception, settings: Settings | None = None) -> str:
    msg = f"{type(exc).__name__}: {exc}"
    if settings is not None:
        for secret_field in (
            settings.telegram_bot_token,
            settings.gemini_api_key,
            settings.groq_api_key,
            settings.supabase_service_key,
        ):
            if secret_field is not None:
                val = secret_field.get_secret_value()
                if val:
                    msg = msg.replace(val, "<REDACTED>")
    msg = _BOT_TOKEN_RE.sub("bot<REDACTED>", msg)
    msg = _URL_PASS_RE.sub(r"://\1:<REDACTED>@", msg)
    return strip_nul(msg)[:500]


def _is_partial(stats: dict[str, Any]) -> bool:
    if stats.get("quota_exhausted"):
        return True
    return any(int(stats.get(k) or 0) > 0 for k in _PARTIAL_COUNT_KEYS)


def _maybe_queue_worker_alert(
    session: Session,
    *,
    worker: str,
    status: str,
    stats: dict[str, Any],
    errors: list[str],
    finished: datetime,
) -> bool:
    """Queue one admin alert per worker per 6 hours on failure, quota exhaustion, or partial errors."""
    is_quota = status == "partial" and bool(stats.get("quota_exhausted"))
    alert_keys = [k for k in _ALERT_PARTIAL_KEYS if int(stats.get(k) or 0) > 0] if status == "partial" else []
    if status != "failed" and not is_quota and not alert_keys:
        return False
    key = f"worker_alert:{worker}"
    row = session.get(AppSetting, key)
    if row is not None and isinstance(row.value, str):
        try:
            last_dt = _to_utc(datetime.fromisoformat(row.value))
            if finished - last_dt < ALERT_COOLDOWN:
                return False
        except ValueError:
            pass
    label = html_escape(f"{WORKER_LABELS.get(worker, worker)} ({worker})")
    if status == "failed":
        err_text = html_escape(errors[0]) if errors else "unknown error"
        text = f"🚨 <b>{label}: কাজ হয়নি</b>\n<code>{err_text}</code>"
        reason = f"worker_failure:{worker}"
    elif is_quota:
        text = "⚠️ <b>AI-এর আজকের সীমা শেষ</b>\nবাকি নোটিশ পরের বার পড়বে।"
        reason = f"worker_quota:{worker}"
    else:
        detail = ", ".join(f"{k}={stats[k]}" for k in alert_keys)
        text = f"⚠️ <b>{label}: পুরো কাজ হয়নি</b>\n<code>{html_escape(detail)}</code>"
        reason = f"worker_partial:{worker}"
    session.add(
        Post(
            kind="alert",
            text=text,
            status="scheduled",
            priority_level="urgent",
            reason=reason,
            scheduled_for=finished,
            decided_by="auto",
        )
    )
    if row is None:
        session.add(AppSetting(key=key, value=finished.isoformat()))
    else:
        row.value = finished.isoformat()
    return True


def agent_enabled(session: Session, name: str) -> bool:
    """Agents are on unless `settings['agent:<name>:enabled']` is false. `health` is always on."""
    if name == "health":
        return True
    row = session.get(AppSetting, f"agent:{name}:enabled")
    return row is None or row.value is not False


def _record_skipped(name: str, session_factory: Callable[[], Session], now: datetime) -> WorkerRun:
    with session_factory() as s:
        run = WorkerRun(
            worker=name,
            started_at=now,
            finished_at=now,
            status="skipped",
            stats={"disabled": True},
            errors=[],
        )
        s.add(run)
        s.commit()
        _ = (run.id, run.worker, run.started_at, run.finished_at, run.status, run.stats, run.errors)
        s.expunge(run)
        return run


def run_worker(
    name: str,
    fn: Callable[[], dict[str, Any]],
    session_factory: Callable[[], Session],
    dry_run: bool = False,
    *,
    now: datetime | None = None,
    settings: Settings | None = None,
) -> WorkerRun:
    """Run one worker in isolation, recording start/finish/status/stats/errors in `worker_runs`."""
    started = _to_utc(now or datetime.now(UTC))
    with session_factory() as s:
        run = WorkerRun(worker=name, started_at=started, status="running", stats={}, errors=[])
        s.add(run)
        s.commit()
        run_id = run.id

    status = "success"
    stats: dict[str, Any] = {}
    errors: list[str] = []
    try:
        stats = fn() or {}
        if dry_run:
            stats = {**stats, "dry_run": True}
        if _is_partial(stats):
            status = "partial"
    except Exception as e:  # noqa: BLE001 - never re-raise; isolate worker failures
        err = _safe_error(e, settings)
        log.error("worker %s failed: %s", name, err)
        status = "failed"
        stats = {}
        errors = [err]

    finished = _to_utc(now or datetime.now(UTC))
    with session_factory() as s:
        run = s.get(WorkerRun, run_id)
        assert run is not None
        run.finished_at = finished
        run.status = status
        run.stats = stats
        run.errors = errors
        if not dry_run:
            _maybe_queue_worker_alert(
                s, worker=name, status=status, stats=stats, errors=errors, finished=finished
            )
        s.commit()
        # Materialize attributes before closing session regardless of expire_on_commit.
        _ = (run.id, run.worker, run.started_at, run.finished_at, run.status, run.stats, run.errors)
        s.expunge(run)
        return run


class _RepeatingFakeProvider(FakeProvider):
    """FakeProvider that never runs out of items when ADMISSION_BOT_FAKE=1."""

    def __init__(self) -> None:
        super().__init__([], name="fake")

    def extract(self, text: str | None, pdf: bytes | None) -> ExtractionResult:
        self.calls += 1
        return ExtractionResult(
            is_admission_notice=False,
            title_bn="পরীক্ষামূলক বিজ্ঞপ্তি",
            summary_bn="পরীক্ষামূলক সারাংশ",
            facts=[],
            confidence=0.5,
        )


def _offline_http_client() -> httpx.Client:
    transport = httpx.MockTransport(lambda _req: httpx.Response(404, text="offline fake mode"))
    return httpx.Client(transport=transport)


def build_worker_fns(
    settings: Settings,
    session_factory: Callable[[], Session],
    *,
    now: datetime,
    dry_run: bool,
    fake: bool,
) -> dict[str, Callable[[], dict[str, Any]]]:
    """Construct the worker callables wired to DB, HTTP, LLM, storage, and Telegram."""
    today = now.astimezone(settings.tz).date()

    def _health() -> dict[str, Any]:
        if fake:
            return {"ok": 0, "degraded": 0, "down": 0, "fake": True}
        storage = Storage.from_settings(settings)
        with session_factory() as s, make_http_client(settings) as client:
            return run_health_checks(s, settings, client, storage, now)

    def _collector() -> dict[str, Any]:
        if fake:
            return {"sources_ok": 0, "sources_failed": 0, "new_documents": 0, "alerts": 0, "fake": True}
        storage = Storage.from_settings(settings)
        with session_factory() as s, make_http_client(settings) as client:
            return collect(s, client, storage, settings, now)

    def _analyst() -> dict[str, Any]:
        storage = Storage.from_settings(settings)
        router = (
            LLMRouter([_RepeatingFakeProvider()], settings.llm_max_calls_per_run)
            if fake
            else build_router(settings)
        )
        client_cm = _offline_http_client() if fake else make_http_client(settings)
        with session_factory() as s, client_cm as client:
            return analyze(s, router, storage, client, settings, today)

    def _editor() -> dict[str, Any]:
        with session_factory() as s:
            return edit(s, settings, now)

    def _reminder() -> dict[str, Any]:
        with session_factory() as s:
            return remind(s, settings, now, dry_run=dry_run)

    def _publisher() -> dict[str, Any]:
        tg = FakeTelegram() if fake else TelegramClient(settings)
        storage = None if fake else Storage.from_settings(settings)
        with session_factory() as s:
            return publish(s, tg, settings, now, dry_run=dry_run, storage=storage)

    def _cleanup() -> dict[str, Any]:
        if fake:
            return {"checked": 0, "deleted": 0, "fake": True}
        storage = Storage.from_settings(settings)
        with session_factory() as s:
            return cleanup(s, storage, settings, now, dry_run=dry_run)

    return {
        "collector": _collector,
        "analyst": _analyst,
        "editor": _editor,
        "reminder": _reminder,
        "publisher": _publisher,
        "cleanup": _cleanup,
        "health": _health,
    }


def run_one(
    name: str,
    dry_run: bool = False,
    *,
    settings: Settings | None = None,
    session_factory: Callable[[], Session] | None = None,
    now: datetime | None = None,
    worker_fns: dict[str, Callable[[], dict[str, Any]]] | None = None,
) -> WorkerRun:
    """Run a single named worker and record its WorkerRun."""
    if name not in WORKER_NAMES:
        raise ValueError(f"unknown worker: {name!r} (expected one of {', '.join(WORKER_NAMES)})")
    cfg = settings or Settings()
    owned_engine = make_engine(cfg.database_url) if session_factory is None else None
    factory = session_factory or sessionmaker(bind=owned_engine, expire_on_commit=False)
    try:
        run_now = _to_utc(now or datetime.now(UTC))
        fns = worker_fns or build_worker_fns(cfg, factory, now=run_now, dry_run=dry_run, fake=_is_fake_mode())
        return run_worker(name, fns[name], factory, dry_run=dry_run, now=now, settings=cfg)
    finally:
        if owned_engine is not None:
            owned_engine.dispose()


def _fail_stale_runs(session: Session, now_utc: datetime) -> int:
    """Mark WorkerRun rows stuck in 'running' for > 30 min as failed."""
    cutoff = now_utc - STALE_RUN_TIMEOUT
    running = session.scalars(
        select(WorkerRun).where(WorkerRun.status == "running").order_by(WorkerRun.id.asc())
    ).all()
    marked = 0
    for run in running:
        if run.started_at is not None and _to_utc(run.started_at) < cutoff:
            run.status = "failed"
            run.finished_at = now_utc
            run.errors = [*(run.errors or []), "killed / timed out"]
            marked += 1
    return marked


def _send_report(
    tg: Telegram,
    runs: list[WorkerRun],
    factory: Callable[[], Session],
    settings: Settings,
    started: datetime,
    killed: bool,
) -> None:
    """Tell the admin how this cycle went. The work is done by now, so a failure is only logged."""
    try:
        with factory() as s:
            text, silent = build_report(s, runs, settings, started, killed)
            left_out = build_left_out(s, started)
        tg.send_admin(text, silent=silent)
        if left_out:
            tg.send_admin(left_out[0], left_out[1], silent=True)
    except Exception as e:  # noqa: BLE001
        log.warning("cycle report not sent: %s", _safe_error(e, settings))


def run_all(
    dry_run: bool = False,
    *,
    settings: Settings | None = None,
    session_factory: Callable[[], Session] | None = None,
    now: datetime | None = None,
    worker_fns: dict[str, Callable[[], dict[str, Any]]] | None = None,
    tg: Telegram | None = None,
) -> list[WorkerRun]:
    """Run every agent in WORKER_NAMES order (health first); agents switched off are recorded as skipped.

    Ends with a report to the admin, through `tg` or, in a real cycle, the configured bot.
    """
    cfg = settings or Settings()
    owned_engine = make_engine(cfg.database_url) if session_factory is None else None
    factory = session_factory or sessionmaker(bind=owned_engine, expire_on_commit=False)
    try:
        run_now = _to_utc(now or datetime.now(UTC))
        with factory() as s:
            killed = _fail_stale_runs(s, run_now) > 0
            s.commit()
        fns = worker_fns or build_worker_fns(cfg, factory, now=run_now, dry_run=dry_run, fake=_is_fake_mode())
        runs: list[WorkerRun] = []
        for name in WORKER_NAMES:
            with factory() as s:
                enabled = agent_enabled(s, name)
            if enabled:
                runs.append(run_worker(name, fns[name], factory, dry_run=dry_run, now=now, settings=cfg))
            else:
                runs.append(_record_skipped(name, factory, run_now))
        if tg is None and worker_fns is None and cfg.telegram_enabled and not _is_fake_mode():
            tg = TelegramClient(cfg)
        if tg is not None and not dry_run:
            _send_report(tg, runs, factory, cfg, run_now, killed)
        return runs
    finally:
        if owned_engine is not None:
            owned_engine.dispose()
