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
