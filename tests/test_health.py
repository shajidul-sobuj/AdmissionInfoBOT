import pytest
from sqlalchemy.exc import IntegrityError

from admission_bot.db.models import ServiceHealth, WorkerRun


def test_service_health_model_roundtrip(db):
    db.add(ServiceHealth(service="telegram", status="ok", latency_ms=120))
    db.commit()
    row = db.get(ServiceHealth, "telegram")
    assert (row.status, row.latency_ms, row.detail) == ("ok", 120, None)
    assert row.checked_at is not None
    db.add(WorkerRun(worker="publisher", status="skipped", stats={}, errors=[]))
    db.commit()
    db.add(ServiceHealth(service="groq", status="bad"))
    with pytest.raises(IntegrityError):
        db.commit()


# --- health checks ---------------------------------------------------------------------------------
from datetime import UTC, datetime  # noqa: E402

import httpx  # noqa: E402
import respx  # noqa: E402

from admission_bot.config import Settings  # noqa: E402
from admission_bot.maintain.health import record_health, run_health_checks  # noqa: E402
from admission_bot.storage import Storage  # noqa: E402

NOW = datetime(2026, 12, 24, 6, 0, tzinfo=UTC)
TG = "https://api.telegram.org/bot123:SECRETTOKEN"
GEMINI = "https://generativelanguage.googleapis.com/v1beta/models"


def _settings(**kw) -> Settings:
    base = {
        "telegram_bot_token": "123:SECRETTOKEN",
        "telegram_channel_id": "@testchan",
        "gemini_api_key": "GEMINIKEY",
        "gemini_model": "gemini-flash-latest",
        "gemini_fallback_model": "gemini-flash-lite-latest",
        "groq_api_key": "GROQKEY",
    }
    base.update(kw)
    return Settings(_env_file=None, **base)


def _mock_all(m, member_status="administrator", can_post=True, gemini_status=200):
    m.get(f"{GEMINI}/gemini-flash-latest").mock(return_value=httpx.Response(gemini_status, json={}))
    m.get(f"{GEMINI}/gemini-flash-lite-latest").mock(return_value=httpx.Response(200, json={}))
    m.get("https://api.groq.com/openai/v1/models").mock(return_value=httpx.Response(200, json={"data": []}))
    m.get(f"{TG}/getMe").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": {"id": 999, "username": "ailpostbot"}})
    )
    member = {"status": member_status}
    if member_status == "administrator":
        member["can_post_messages"] = can_post
    m.get(f"{TG}/getChatMember").mock(return_value=httpx.Response(200, json={"ok": True, "result": member}))


def _run(db, settings, storage):
    with httpx.Client() as client:
        return run_health_checks(db, settings, client, storage, NOW)


def _rows(db):
    return {r.service: r for r in db.query(ServiceHealth).all()}


def test_all_ok(db, tmp_path):
    with respx.mock as m:
        _mock_all(m)
        out = _run(db, _settings(), Storage(local_dir=tmp_path))
    assert out["results"] == {
        "gemini": "ok", "gemini-lite": "ok", "groq": "ok", "telegram": "ok",
        "channel": "ok", "database": "ok", "storage": "ok",
    }  # fmt: skip
    assert _rows(db)["telegram"].detail == "@ailpostbot"


def test_channel_not_admin_is_down(db, tmp_path):
    with respx.mock as m:
        _mock_all(m, member_status="member")
        out = _run(db, _settings(), Storage(local_dir=tmp_path))
    assert out["results"]["channel"] == "down" and out["results"]["telegram"] == "ok"
    assert "অ্যাডমিন নয়" in _rows(db)["channel"].detail


def test_channel_admin_without_post_right_is_degraded(db, tmp_path):
    with respx.mock as m:
        _mock_all(m, can_post=False)
        out = _run(db, _settings(), Storage(local_dir=tmp_path))
    assert out["results"]["channel"] == "degraded"


def test_gemini_429_is_degraded_and_key_not_in_detail(db, tmp_path):
    with respx.mock as m:
        _mock_all(m, gemini_status=429)
        out = _run(db, _settings(), Storage(local_dir=tmp_path))
    assert out["results"]["gemini"] == "degraded"
    for row in _rows(db).values():
        for secret in ("GEMINIKEY", "GROQKEY", "SECRETTOKEN"):
            assert secret not in (row.detail or "")


def test_missing_groq_key_is_unknown(db, tmp_path):
    with respx.mock as m:
        _mock_all(m)
        out = _run(db, _settings(groq_api_key=None), Storage(local_dir=tmp_path))
    assert out["results"]["groq"] == "unknown"


def test_one_check_raising_does_not_stop_others(db, tmp_path):
    class Broken(Storage):
        def ping(self) -> None:
            raise RuntimeError("boom")

    with respx.mock as m:
        _mock_all(m)
        out = _run(db, _settings(), Broken(local_dir=tmp_path))
    assert out["results"]["storage"] == "down" and out["results"]["telegram"] == "ok"


def test_telegram_down_makes_channel_unknown(db, tmp_path):
    with respx.mock(assert_all_called=False) as m:
        _mock_all(m)
        m.get(f"{TG}/getMe").mock(return_value=httpx.Response(401, json={"ok": False}))
        out = _run(db, _settings(), Storage(local_dir=tmp_path))
    assert out["results"]["telegram"] == "down" and out["results"]["channel"] == "unknown"


def test_record_health_upserts(db):
    record_health(db, "groq", "ok", now=NOW)
    record_health(db, "groq", "degraded", "কোটা শেষ", now=NOW)
    db.commit()
    rows = db.query(ServiceHealth).filter_by(service="groq").all()
    assert len(rows) == 1 and rows[0].status == "degraded"


def test_usage_result_reports_share_of_free_limit():
    from admission_bot.maintain.health import usage_result

    r = usage_result("storage", used_bytes=50_590_086, limit_mb=1024, extra="77 ফাইল")
    assert r.status == "ok"
    assert r.detail == "48 MB / 1024 MB (5%) · 77 ফাইল"


def test_usage_result_warns_near_and_at_the_limit():
    from admission_bot.maintain.health import usage_result

    mb = 1024 * 1024
    assert usage_result("database", used_bytes=399 * mb, limit_mb=500).status == "ok"
    assert usage_result("database", used_bytes=400 * mb, limit_mb=500).status == "degraded"
    assert usage_result("database", used_bytes=475 * mb, limit_mb=500).status == "down"


def test_usage_limits_come_from_settings(monkeypatch):
    monkeypatch.setenv("STORAGE_LIMIT_MB", "2048")
    monkeypatch.setenv("DB_LIMIT_MB", "8192")
    from admission_bot.config import Settings

    s = Settings(_env_file=None)
    assert (s.storage_limit_mb, s.db_limit_mb) == (2048, 8192)
    fields = Settings.model_fields
    assert (fields["storage_limit_mb"].default, fields["db_limit_mb"].default) == (1024, 500)
