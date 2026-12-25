"""Admin control of the public web app: notices/ads, app settings for the public site, image bucket.

Public readers get only live notices (switched on and inside their dates) and the one settings row meant
for them. Writing goes through is_admin(), like everything else in the dashboard.

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

ID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
TS = sa.DateTime(timezone=True)

PUBLIC_COLS = "id, kind, place, title, body, link_url, link_label, image_url, repeat, starts_at, ends_at"

APP_CONFIG = """
create or replace function public.public_app_config()
returns jsonb
language sql
stable
security definer
set search_path = public
as $$
    select value from public.settings where key = 'public_app'
$$;
"""

# The storage schema exists on Supabase only.
STORAGE = """
do $$
begin
    if to_regclass('storage.buckets') is null then
        return;
    end if;
    insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
    values ('app-images', 'app-images', true, 2097152,
            array['image/png', 'image/jpeg', 'image/webp', 'image/gif'])
    on conflict (id) do nothing;
    drop policy if exists app_images_admin on storage.objects;
    create policy app_images_admin on storage.objects for all to authenticated
        using (bucket_id = 'app-images' and public.is_admin())
        with check (bucket_id = 'app-images' and public.is_admin());
end
$$;
"""


def _create_pg_objects() -> None:
    op.execute("alter table public.announcements enable row level security")
    op.execute(
        "create policy admin_all on public.announcements for all to authenticated "
        "using (public.is_admin()) with check (public.is_admin())"
    )
    op.execute(
        "create policy public_read on public.announcements for select to anon "
        "using (active and starts_at <= now() and (ends_at is null or ends_at > now()))"
    )
    op.execute("revoke all on public.announcements from anon, authenticated")
    op.execute(f"grant select ({PUBLIC_COLS}) on public.announcements to anon")
    op.execute("grant select, insert, update, delete on public.announcements to authenticated")
    op.execute("grant usage on sequence public.announcements_id_seq to authenticated")
    op.execute(APP_CONFIG)
    op.execute("revoke execute on function public.public_app_config() from public")
    op.execute("grant execute on function public.public_app_config() to anon, authenticated")
    op.execute(STORAGE)


def upgrade() -> None:
    op.create_table(
        "announcements",
        sa.Column("id", ID, primary_key=True, autoincrement=True),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("place", sa.String(8), nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("body", sa.Text),
        sa.Column("link_url", sa.Text),
        sa.Column("link_label", sa.Text),
        sa.Column("image_url", sa.Text),
        sa.Column("repeat", sa.String(8), server_default="once", nullable=False),
        sa.Column("active", sa.Boolean, server_default=sa.true(), nullable=False),
        sa.Column("starts_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("ends_at", TS),
        sa.Column("created_at", TS, server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", TS, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("kind IN ('notice', 'ad')", name="ck_announcement_kind"),
        sa.CheckConstraint("place IN ('popup', 'heading')", name="ck_announcement_place"),
        sa.CheckConstraint("repeat IN ('once', 'daily')", name="ck_announcement_repeat"),
        sa.CheckConstraint("length(title) BETWEEN 1 AND 120", name="ck_announcement_title"),
        sa.CheckConstraint("length(body) <= 1000", name="ck_announcement_body"),
        sa.CheckConstraint("length(link_label) <= 40", name="ck_announcement_link_label"),
        sa.CheckConstraint(
            "link_url LIKE 'https://%' OR link_url LIKE 'http://%' "
            "OR (link_url LIKE '/%' AND link_url NOT LIKE '//%')",
            name="ck_announcement_link_url",
        ),
        sa.CheckConstraint("image_url LIKE 'https://%'", name="ck_announcement_image_url"),
        sa.CheckConstraint("ends_at > starts_at", name="ck_announcement_dates"),
    )
    if op.get_bind().dialect.name == "postgresql":
        _create_pg_objects()


def downgrade() -> None:
    # The image bucket stays: its files cannot be brought back.
    if op.get_bind().dialect.name == "postgresql":
        op.execute("drop function if exists public.public_app_config()")
    op.drop_table("announcements")
