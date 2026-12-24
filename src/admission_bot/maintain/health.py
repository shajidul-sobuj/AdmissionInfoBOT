"""Health agent: cheap checks of every external service, stored in `service_health`.

No check spends AI generation quota (model metadata / list-models only). Each check has its own
short timeout and one failing check never stops the others. Error text is redacted of secrets.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from admission_bot.config import Settings
from admission_bot.db.models import ServiceHealth
from admission_bot.storage import Storage

CHECK_TIMEOUT = 5.0
GEMINI_MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models"
GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"
NOT_ADMIN = "বট চ্যানেলের অ্যাডমিন নয়"


@dataclass
class CheckResult:
    service: str
    status: str
    detail: str | None = None
    latency_ms: int | None = None


def record_health(
    session: Session,
    service: str,
    status: str,
    detail: str | None = None,
    latency_ms: int | None = None,
    now: datetime | None = None,
) -> None:
    """Upsert the latest result for `service` (caller commits)."""
    row = session.get(ServiceHealth, service)
    if row is None:
        row = ServiceHealth(service=service)
        session.add(row)
    row.status, row.detail, row.latency_ms = status, detail, latency_ms
    row.checked_at = now or datetime.now(UTC)
    session.flush()


USAGE_WARN, USAGE_FULL = 0.80, 0.95
MB = 1024 * 1024


def usage_result(service: str, used_bytes: int, limit_mb: int, extra: str | None = None) -> CheckResult:
    """How full a free-plan quota is: ok below 80%, degraded from 80%, down from 95%."""
    share = used_bytes / (limit_mb * MB)
    status = "down" if share >= USAGE_FULL else "degraded" if share >= USAGE_WARN else "ok"
    detail = f"{round(used_bytes / MB)} MB / {limit_mb} MB ({round(share * 100)}%)"
    return CheckResult(service, status, f"{detail} · {extra}" if extra else detail)


def _secret(value: Any) -> str | None:
    return value.get_secret_value() if value is not None else None


def _redact(msg: str, settings: Settings) -> str:
    for field in (
        settings.telegram_bot_token,
        settings.gemini_api_key,
        settings.groq_api_key,
        settings.supabase_service_key,
    ):
        val = _secret(field)
        if val:
            msg = msg.replace(val, "<REDACTED>")
    return msg[:300]


def _http_status(service: str, resp: httpx.Response, ok_detail: str | None = None) -> CheckResult:
    code = resp.status_code
    if code == 200:
        return CheckResult(service, "ok", ok_detail)
    if code == 429:
        return CheckResult(service, "degraded", "কোটা শেষ (429)")
    if code in (500, 502, 503, 504):
        return CheckResult(service, "degraded", f"সার্ভার ব্যস্ত ({code})")
    return CheckResult(service, "down", f"HTTP {code}")


def _timed(service: str, fn: Callable[[], CheckResult], settings: Settings) -> CheckResult:
    start = time.monotonic()
    try:
        result = fn()
    except Exception as e:  # noqa: BLE001 - a failed check is a result, never a crash
        result = CheckResult(service, "down", _redact(f"{type(e).__name__}: {e}", settings))
    result.latency_ms = int((time.monotonic() - start) * 1000)
    return result


def run_health_checks(
    session: Session, settings: Settings, client: httpx.Client, storage: Storage, now: datetime
) -> dict[str, Any]:
    gemini_key = _secret(settings.gemini_api_key)
    groq_key = _secret(settings.groq_api_key)
    tg_token = _secret(settings.telegram_bot_token)
    results: list[CheckResult] = []

    def gemini(service: str, model: str | None) -> CheckResult:
        if not gemini_key or not model:
            return CheckResult(service, "unknown", "কী সেট নেই")
        resp = client.get(
            f"{GEMINI_MODELS_URL}/{model}", headers={"x-goog-api-key": gemini_key}, timeout=CHECK_TIMEOUT
        )
        return _http_status(service, resp, model)

    def groq() -> CheckResult:
        if not groq_key:
            return CheckResult("groq", "unknown", "কী সেট নেই")
        resp = client.get(
            GROQ_MODELS_URL, headers={"Authorization": f"Bearer {groq_key}"}, timeout=CHECK_TIMEOUT
        )
        return _http_status("groq", resp, settings.groq_model)

    bot: dict[str, Any] = {}

    def telegram() -> CheckResult:
        if not tg_token:
            return CheckResult("telegram", "unknown", "টোকেন সেট নেই")
        resp = client.get(f"https://api.telegram.org/bot{tg_token}/getMe", timeout=CHECK_TIMEOUT)
        data = resp.json() if resp.status_code == 200 else {}
        if not data.get("ok"):
            return CheckResult("telegram", "down", f"HTTP {resp.status_code}")
        bot.update(data["result"])
        return CheckResult("telegram", "ok", f"@{bot.get('username')}")

    def channel() -> CheckResult:
        if not bot or not settings.telegram_channel_id:
            return CheckResult("channel", "unknown", "চেক করা যায়নি")
        resp = client.get(
            f"https://api.telegram.org/bot{tg_token}/getChatMember",
            params={"chat_id": settings.telegram_channel_id, "user_id": bot["id"]},
            timeout=CHECK_TIMEOUT,
        )
        data = resp.json() if resp.status_code == 200 else {}
        member = data.get("result") or {}
        status = member.get("status")
        if status == "creator" or (status == "administrator" and member.get("can_post_messages")):
            return CheckResult("channel", "ok", settings.telegram_channel_id)
        if status == "administrator":
            return CheckResult("channel", "degraded", "পোস্ট করার অনুমতি নেই")
        return CheckResult("channel", "down", NOT_ADMIN)

    postgres = session.get_bind().dialect.name == "postgresql"

    def database() -> CheckResult:
        session.execute(text("select 1"))
        if not postgres:
            return CheckResult("database", "ok")
        used = session.execute(text("select pg_database_size(current_database())")).scalar_one()
        return usage_result("database", int(used), settings.db_limit_mb)

    def storage_check() -> CheckResult:
        storage.ping()
        if not (postgres and storage.remote):
            return CheckResult("storage", "ok", storage.bucket if storage.remote else "local")
        files, used = session.execute(
            text(
                "select count(*), coalesce(sum((metadata->>'size')::bigint), 0) "
                "from storage.objects where bucket_id = :bucket"
            ),
            {"bucket": storage.bucket},
        ).one()
        return usage_result("storage", int(used), settings.storage_limit_mb, f"{files} ফাইল")

    checks: list[tuple[str, Callable[[], CheckResult]]] = [
        ("gemini", lambda: gemini("gemini", settings.gemini_model)),
        ("gemini-lite", lambda: gemini("gemini-lite", settings.gemini_fallback_model)),
        ("groq", groq),
        ("telegram", telegram),
        ("channel", channel),
        ("database", database),
        ("storage", storage_check),
    ]
    for service, fn in checks:
        results.append(_timed(service, fn, settings))

    for r in results:
        record_health(session, r.service, r.status, r.detail, r.latency_ms, now=now)
    session.commit()
    counts = {s: sum(r.status == s for r in results) for s in ("ok", "degraded", "down")}
    return {**counts, "results": {r.service: r.status for r in results}}
