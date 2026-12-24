from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from admission_bot.config import Settings
from admission_bot.db.models import AppSetting, Document, Post, Source
from admission_bot.maintain.cleanup import cleanup
from admission_bot.storage import Storage

NOW = datetime(2027, 3, 1, 6, 0, tzinfo=UTC)


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None)


def _doc(db: Session, storage: Storage, n: int, status: str, age_days: int) -> Document:
    src = db.query(Source).first()
    if src is None:
        src = Source(name="s", url="https://x.ac.bd/n", kind="html", tier=1)
        db.add(src)
        db.flush()
    key = f"1/{n}.pdf"
    storage.put(key, b"%PDF", "application/pdf")
    d = Document(
        source_id=src.id, url=f"https://x.ac.bd/{n}.pdf", title=f"d{n}", content_hash=f"h{n}",
        storage_path=key, tier=1, status=status, fetched_at=NOW - timedelta(days=age_days),
    )  # fmt: skip
    db.add(d)
    db.commit()
    return d


def test_cleanup_deletes_only_unneeded_files(db: Session, settings: Settings, tmp_path):
    storage = Storage(local_dir=tmp_path)
    old_irrelevant = _doc(db, storage, 1, "irrelevant", 10)
    new_irrelevant = _doc(db, storage, 2, "irrelevant", 2)
    unprocessed = _doc(db, storage, 3, "fetched", 400)
    old_no_event = _doc(db, storage, 4, "analyzed", 90)
    waiting = _doc(db, storage, 5, "analyzed", 90)
    db.add(Post(kind="new_notice", text="t", status="pending_approval", document_id=waiting.id))
    db.commit()

    stats = cleanup(db, storage, settings, NOW)
    for d in (old_irrelevant, new_irrelevant, unprocessed, old_no_event, waiting):
        db.refresh(d)
    assert old_irrelevant.storage_path is None and not (tmp_path / "1/1.pdf").exists()
    assert old_no_event.storage_path is None
    assert new_irrelevant.storage_path and unprocessed.storage_path and waiting.storage_path
    assert (tmp_path / "1/5.pdf").exists()
    assert stats["deleted"] == 2
    assert db.get(AppSetting, f"cleanup:{date(2027, 3, 1).isoformat()}") is not None
    assert cleanup(db, storage, settings, NOW).get("skipped_today") is True


def test_cleanup_dry_run_deletes_nothing(db: Session, settings: Settings, tmp_path):
    storage = Storage(local_dir=tmp_path)
    d = _doc(db, storage, 7, "irrelevant", 30)
    stats = cleanup(db, storage, settings, NOW, dry_run=True)
    db.refresh(d)
    assert stats["would_delete"] == 1 and d.storage_path and (tmp_path / "1/7.pdf").exists()
