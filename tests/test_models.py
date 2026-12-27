import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError

from admission_bot.db.models import (
    AdmissionCycle,
    Base,
    Document,
    Institution,
    Post,
    Source,
    TimelineEvent,
    Unit,
)

ROOT = Path(__file__).resolve().parent.parent


def test_create_all_sqlite(db):
    tables = set(inspect(db.get_bind()).get_table_names())
    assert tables == {
        "institutions", "admission_cycles", "units", "timeline_events", "documents", "changes",
        "sources", "extractions", "posts", "worker_runs", "settings", "admins", "event_documents",
        "service_health", "announcements", "extra_posts",
    }  # fmt: skip


@pytest.fixture
def cycle(db):
    inst = Institution(slug="du", name_bn="ঢাবি", name_en="DU", category="public")
    db.add(inst)
    db.flush()
    c = AdmissionCycle(institution_id=inst.id, session="2026-27")
    db.add(c)
    db.flush()
    return c


def _event(cycle, unit_id=None, d=date(2027, 1, 24), etype="exam"):
    return TimelineEvent(cycle_id=cycle.id, unit_id=unit_id, event_type=etype, date=d)


def test_timeline_event_unique_key(db, cycle):
    unit = Unit(cycle_id=cycle.id, code="C")
    db.add(unit)
    db.flush()
    db.add(_event(cycle, unit.id))
    db.add(_event(cycle, unit.id, etype="result"))  # different type: fine
    db.flush()
    db.add(_event(cycle, unit.id))
    with pytest.raises(IntegrityError):
        db.flush()


def test_timeline_event_unique_with_null_unit(db, cycle):
    db.add(_event(cycle, None))
    db.flush()
    db.add(_event(cycle, None))
    with pytest.raises(IntegrityError):
        db.flush()


def test_timeline_event_undated_deduped(db, cycle):
    e = _event(cycle, None, d=None)
    db.add(e)
    db.flush()
    assert e.key_date == date(1900, 1, 1)
    db.add(_event(cycle, None, d=None))
    with pytest.raises(IntegrityError):
        db.flush()


def test_document_hash_unique(db):
    src = Source(name="s", url="https://x.ac.bd", kind="html", tier=1)
    db.add(src)
    db.flush()
    db.add(Document(source_id=src.id, url="https://x.ac.bd/1", title="a", content_hash="h", tier=1))
    db.flush()
    db.add(Document(source_id=src.id, url="https://x.ac.bd/2", title="b", content_hash="h", tier=1))
    with pytest.raises(IntegrityError):
        db.flush()


def test_post_status_check(db):
    p = Post(kind="manual", text="t", status="sending")
    db.add(p)
    db.flush()
    db.add(Post(kind="manual", text="t", status="bogus"))
    with pytest.raises(IntegrityError):
        db.flush()


def test_defaults(db):
    src = Source(name="s", url="https://x.ac.bd", kind="html", tier=1)
    db.add(src)
    db.flush()
    doc = Document(source_id=src.id, url="u", title="t", content_hash="h", tier=1)
    post = Post(kind="manual", text="t", status="scheduled")
    db.add_all([doc, post])
    db.flush()
    assert src.baseline_done is False and doc.baseline is False and doc.status == "new"
    assert post.priority_level == "normal"


def test_migration_matches_models(tmp_path):
    db_file = tmp_path / "mig.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_file}"}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, env=env, check=True)
    engine = create_engine(f"sqlite:///{db_file}")
    migrated = set(inspect(engine).get_table_names()) - {"alembic_version"}
    assert migrated == set(Base.metadata.tables)
    for name, table in Base.metadata.tables.items():
        cols = {c["name"]: c["nullable"] for c in inspect(engine).get_columns(name)}
        assert cols == {c.name: c.nullable for c in table.columns}, name


def test_postgres_rls_sql(monkeypatch):
    import importlib.util

    spec = importlib.util.spec_from_file_location("mig0001", ROOT / "alembic/versions/0001_initial.py")
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    sql: list[str] = []
    monkeypatch.setattr(mig.op, "execute", lambda s: sql.append(str(s)), raising=False)
    mig._postgres_rls()
    joined = "\n".join(sql).lower()
    assert "using (true)" not in joined
    assert "alter table public.alembic_version enable row level security" in joined
    assert "revoke all on public.alembic_version from anon, authenticated" in joined
    changes_grant = next(s for s in sql if s.startswith("grant select") and "public.changes" in s)
    assert "decided_by" not in changes_grant and "new_value" in changes_grant
    assert "revoke select on public.changes from anon, authenticated" in sql
    assert any("public.documents" in s and "using (public)" in s for s in sql)
    docs_grant = next(s for s in sql if s.startswith("grant select") and "public.documents" in s)
    assert "text" not in docs_grant.replace("storage_path", "") and "content_hash" not in docs_grant
    assert any("public.institutions" in s and "using (active)" in s for s in sql)
    assert any("public.timeline_events" in s and "'official'" in s and "c.active" in s for s in sql)
    assert any("public.units" in s and "c.active" in s and "i.active" in s for s in sql)
    assert any("public.timeline_events" in s and "i.active" in s for s in sql)
    assert any(
        "public.changes" in s and "status = 'applied'" in s and "c.active" in s and "i.active" in s
        for s in sql
    )
    assert any("public.admission_cycles" in s and "public.institutions" in s and "i.active" in s for s in sql)
    assert any("changes.cycle_id" in s for s in sql)


def test_make_engine_disables_prepared_statements_for_postgres(monkeypatch):
    from admission_bot.db import session as session_mod

    calls: list[tuple[str, dict]] = []

    class DummyEngine:
        dialect = type("D", (), {"name": "postgresql"})()

    def fake_create_engine(url, **kwargs):
        calls.append((url, kwargs))
        return DummyEngine()

    monkeypatch.setattr(session_mod, "create_engine", fake_create_engine)
    session_mod.make_engine("postgresql://user:pass@pooler.supabase.com:6543/postgres")
    assert calls[0][0].startswith("postgresql+psycopg://")
    assert calls[0][1]["connect_args"] == {"prepare_threshold": None}


def test_migration_0003_admin_rpc_sql(monkeypatch):
    """Verify migration 0003 SQL definitions and grants.

    PL/pgSQL is skipped on SQLite and verified on Supabase by the owner.
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location("mig0003", ROOT / "alembic/versions/0003_admin_rpc.py")
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    assert mig.revision == "0003" and mig.down_revision == "0002"

    sql: list[str] = []
    monkeypatch.setattr(mig.op, "execute", lambda s: sql.append(str(s)), raising=False)
    mig._create_rpc()
    joined = "\n".join(sql).lower()

    for fn in ("admin_decide_post", "admin_decide_change", "admin_set_setting"):
        create_stmt = next(s.lower() for s in sql if f"function public.{fn}(" in s.lower())
        assert "security definer" in create_stmt
        assert "set search_path = public" in create_stmt
        assert "if not public.is_admin() then" in create_stmt
        assert "raise exception 'forbidden'" in create_stmt
        assert f"revoke all on function public.{fn}(" in joined
        assert "from public, anon" in joined
        assert f"grant execute on function public.{fn}(" in joined

    # Service-role-only bot_decide_post for Telegram webhook (Step 4).
    bot_stmt = next(s.lower() for s in sql if "function public.bot_decide_post(" in s.lower())
    assert "security definer" in bot_stmt and "set search_path = public" in bot_stmt
    assert "is_admin()" not in bot_stmt
    assert "revoke all on function public.bot_decide_post(" in joined
    assert "from public, anon, authenticated" in joined
    assert "to service_role" in joined

    # Key semantics in admin_decide_post and admin_decide_change.
    post_fn = next(s.lower() for s in sql if "function public.admin_decide_post(" in s.lower())
    assert "pending_approval" in post_fn and "scheduled_for = now()" in post_fn
    assert "set public = true" in post_fn

    change_fn = next(s.lower() for s in sql if "function public.admin_decide_change(" in s.lower())
    assert "status = 'applied'" in change_fn
    assert "key_date = coalesce(" in change_fn
    assert "verification = 'admin_approved'" in change_fn
    for col in (
        "application_fee_bn", "eligibility_bn", "exam_pattern_bn",
        "apply_url", "admit_url", "result_url",
    ):  # fmt: skip
        assert col in change_fn

    setting_fn = next(s.lower() for s in sql if "function public.admin_set_setting(" in s.lower())
    assert "on conflict (key) do update" in setting_fn

    drop_sql: list[str] = []
    monkeypatch.setattr(mig.op, "execute", lambda s: drop_sql.append(str(s)), raising=False)
    mig._drop_rpc()
    drop_joined = "\n".join(drop_sql).lower()
    for fn in ("admin_decide_post", "bot_decide_post", "admin_decide_change", "admin_set_setting"):
        assert f"drop function if exists public.{fn}(" in drop_joined


def test_migration_0004_admin_feed_sql(monkeypatch):
    """Activity feed and new-notice count are admin-only security definer functions (column grants on
    documents hide status/baseline/updated_at from `authenticated`, so a security_invoker view fails)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("mig0004", ROOT / "alembic/versions/0004_control_panel.py")
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    sql: list[str] = []
    monkeypatch.setattr(mig.op, "execute", lambda s: sql.append(str(s)), raising=False)
    mig._create_pg_objects()
    joined = "\n".join(sql).lower()
    assert "create view" not in joined
    for fn in ("admin_activity_feed", "admin_new_notice_count", "admin_documents_page", "admin_document"):
        stmt = next(s.lower() for s in sql if f"function public.{fn}(" in s.lower() and "create" in s.lower())
        assert "security definer" in stmt and "set search_path = public" in stmt
        assert "if not public.is_admin() then" in stmt and "raise exception 'forbidden'" in stmt
        assert f"revoke all on function public.{fn}(" in joined
        assert f"grant execute on function public.{fn}(" in joined
    feed = next(s.lower() for s in sql if "function public.admin_activity_feed(" in s.lower())
    assert "d.status in ('needs_review', 'error') and not d.baseline" in feed
    assert "offset" in feed
    assert "alter table public.service_health enable row level security" in joined


def test_migration_0005_admin_changes_page_sql(monkeypatch):
    """changes.decided_by is column-hidden from `authenticated` (0001 public grants), so the Changes page
    reads through an admin-only security definer function."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("mig0005", ROOT / "alembic/versions/0005_admin_changes.py")
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    assert mig.down_revision == "0004"
    sql: list[str] = []
    monkeypatch.setattr(mig.op, "execute", lambda s: sql.append(str(s)), raising=False)
    mig._create_pg_objects()
    joined = "\n".join(sql).lower()
    stmt = next(s.lower() for s in sql if "function public.admin_changes_page(" in s.lower())
    assert "security definer" in stmt and "set search_path = public" in stmt
    assert "if not public.is_admin() then" in stmt and "raise exception 'forbidden'" in stmt
    assert "decided_by" in stmt and "admission_cycles" in stmt and "offset" in stmt
    sig = "public.admin_changes_page(text, integer, integer)"
    assert f"revoke all on function {sig} from public, anon" in joined
    assert f"grant execute on function {sig} to authenticated" in joined


def test_migration_0006_public_recent_posts_sql(monkeypatch):
    """The public site reads recent posted updates through a narrow security definer function that
    exposes only the post text and posted_at (no ids, no admin/telegram fields)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("mig0006", ROOT / "alembic/versions/0006_public_posts.py")
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    assert mig.down_revision == "0005"
    sql: list[str] = []
    monkeypatch.setattr(mig.op, "execute", lambda s: sql.append(str(s)), raising=False)
    mig._create_pg_objects()
    joined = "\n".join(sql).lower()
    stmt = next(s.lower() for s in sql if "function public.public_recent_posts(" in s.lower())
    assert "returns table(text text, posted_at timestamptz)" in stmt
    assert "security definer" in stmt and "set search_path = public" in stmt
    assert "status = 'posted'" in stmt and "kind in ('new_notice', 'correction')" in stmt
    assert "order by p.posted_at desc" in stmt and "limit 50" in stmt
    for hidden in ("telegram", "admin_message", "decided_by", "document_id", "reason"):
        assert hidden not in stmt
    sig = "public.public_recent_posts()"
    assert f"revoke execute on function {sig} from public" in joined
    assert f"grant execute on function {sig} to anon, authenticated" in joined
    sql.clear()
    monkeypatch.setattr(
        mig.op, "get_bind", lambda: type("B", (), {"dialect": type("D", (), {"name": "postgresql"})})()
    )
    mig.downgrade()
    assert sql == [f"drop function if exists {sig}"]


def test_migration_0007_app_control_sql(monkeypatch):
    """The public sees live notices only, and only the settings row meant for it."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("mig0007", ROOT / "alembic/versions/0007_app_control.py")
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    assert mig.revision == "0007" and mig.down_revision == "0006"

    sql: list[str] = []
    monkeypatch.setattr(mig.op, "execute", lambda s: sql.append(str(s)), raising=False)
    mig._create_pg_objects()
    read = next(s for s in sql if "public_read" in s)
    assert "to anon" in read and "active and starts_at <= now()" in read and "ends_at > now()" in read
    anon = [s for s in sql if s.startswith("grant") and s.endswith("to anon")]
    assert len(anon) == 1 and anon[0].startswith("grant select (")
    config = next(s for s in sql if "function public.public_app_config()" in s and "create" in s)
    assert "where key = 'public_app'" in config and "set search_path = public" in config
    storage = next(s for s in sql if "storage.objects" in s)
    assert storage.count("bucket_id = 'app-images' and public.is_admin()") == 2


def test_migration_0008_extra_posts_are_for_admins_only(monkeypatch):
    import importlib.util

    spec = importlib.util.spec_from_file_location("mig0008", ROOT / "alembic/versions/0008_extra_posts.py")
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    assert mig.revision == "0008" and mig.down_revision == "0007"

    sql: list[str] = []
    monkeypatch.setattr(mig.op, "execute", lambda s: sql.append(str(s)), raising=False)
    mig._create_pg_objects()
    assert sql[0] == "alter table public.extra_posts enable row level security"
    assert any("using (public.is_admin()) with check (public.is_admin())" in s for s in sql)
    assert "revoke all on public.extra_posts from anon, authenticated" in sql
    assert not any("to anon" in s for s in sql)


def test_migration_0009_the_public_function_returns_buttons_and_goes_back(monkeypatch):
    import importlib.util

    spec = importlib.util.spec_from_file_location("mig0009", ROOT / "alembic/versions/0009_post_buttons.py")
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    assert mig.revision == "0009" and mig.down_revision == "0008"

    sql: list[str] = []
    monkeypatch.setattr(mig.op, "execute", lambda s: sql.append(str(s)), raising=False)
    mig._replace_function(mig.PUBLIC_RECENT_POSTS)
    sig = "public.public_recent_posts()"
    assert sql[0] == f"drop function if exists {sig}"
    assert "posted_at timestamptz, buttons jsonb)" in sql[1]
    assert "select p.text, p.posted_at, p.buttons" in sql[1]
    assert "p.status = 'posted'" in sql[1] and "security definer" in sql[1]
    assert sql[2:] == [
        f"revoke execute on function {sig} from public",
        f"grant execute on function {sig} to anon, authenticated",
    ]
    assert "buttons" not in mig.OLD_RECENT_POSTS and "p.posted_at\n" in mig.OLD_RECENT_POSTS


def test_migration_0010_left_out_sql(monkeypatch):
    import importlib.util

    spec = importlib.util.spec_from_file_location("mig0010", ROOT / "alembic/versions/0010_left_out.py")
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    sql: list[str] = []
    monkeypatch.setattr(mig.op, "execute", lambda s: sql.append(str(s).lower()), raising=False)
    mig._create_functions()
    joined = "\n".join(sql)
    for fn in ("admin_left_out_page", "admin_request_post"):
        stmt = next(s for s in sql if f"function public.{fn}(" in s and "create" in s)
        assert "security definer" in stmt and "set search_path = public" in stmt
        assert "if not public.is_admin() then" in stmt
        assert f"grant execute on function public.{fn}(" in joined
    assert "revoke all on function public.bot_request_post(bigint) from public, anon, authenticated" in joined
    assert "grant execute on function public.bot_request_post(bigint) to service_role" in joined
