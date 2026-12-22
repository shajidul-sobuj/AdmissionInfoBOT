"""Admin RPC functions for dashboard & Telegram webhook (PostgreSQL only).

Revision ID: 0003
Revises: 0002

PL/pgSQL bodies are skipped on SQLite; live execution is verified on Supabase by the owner.
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _create_rpc() -> None:
    op.execute(
        """
        create or replace function public.admin_decide_post(
            p_id bigint,
            p_decision text,
            p_text text default null,
            p_actor text default null
        ) returns text
        language plpgsql
        security definer
        set search_path = public
        as $$
        declare
            v_status text;
            v_doc_id bigint;
            v_actor text;
        begin
            if not public.is_admin() then
                raise exception 'forbidden';
            end if;
            if p_decision is null or p_decision not in ('approve', 'reject') then
                raise exception 'invalid decision: %', coalesce(p_decision, '<null>');
            end if;

            select status, document_id into v_status, v_doc_id
            from public.posts
            where id = p_id
            for update;
            if not found then
                raise exception 'post not found: %', p_id;
            end if;
            if v_status <> 'pending_approval' then
                return v_status;
            end if;

            v_actor := coalesce(nullif(btrim(p_actor), ''), 'dashboard');
            if p_decision = 'approve' then
                if p_text is not null and (btrim(p_text) = '' or char_length(p_text) > 4096) then
                    raise exception 'invalid post text length';
                end if;
                update public.posts
                set text = coalesce(p_text, text),
                    status = 'scheduled',
                    scheduled_for = now(),
                    decided_by = v_actor,
                    error = null,
                    updated_at = now()
                where id = p_id;
                if v_doc_id is not null then
                    update public.documents
                    set public = true,
                        updated_at = now()
                    where id = v_doc_id;
                end if;
                return 'scheduled';
            end if;

            update public.posts
            set status = 'rejected',
                decided_by = v_actor,
                updated_at = now()
            where id = p_id;
            return 'rejected';
        end;
        $$;
        """
    )
    op.execute(
        "revoke all on function public.admin_decide_post(bigint, text, text, text) from public, anon"
    )
    op.execute(
        "grant execute on function public.admin_decide_post(bigint, text, text, text) to authenticated"
    )

    # Service-role-only mirror for the Telegram admin webhook (Plan 2 Step 4), where auth.uid() is null.
    op.execute(
        """
        create or replace function public.bot_decide_post(
            p_id bigint,
            p_decision text,
            p_text text default null,
            p_actor text default null
        ) returns text
        language plpgsql
        security definer
        set search_path = public
        as $$
        declare
            v_status text;
            v_doc_id bigint;
            v_actor text;
        begin
            if p_decision is null or p_decision not in ('approve', 'reject') then
                raise exception 'invalid decision: %', coalesce(p_decision, '<null>');
            end if;

            select status, document_id into v_status, v_doc_id
            from public.posts
            where id = p_id
            for update;
            if not found then
                raise exception 'post not found: %', p_id;
            end if;
            if v_status <> 'pending_approval' then
                return v_status;
            end if;

            v_actor := coalesce(nullif(btrim(p_actor), ''), 'telegram');
            if p_decision = 'approve' then
                if p_text is not null and (btrim(p_text) = '' or char_length(p_text) > 4096) then
                    raise exception 'invalid post text length';
                end if;
                update public.posts
                set text = coalesce(p_text, text),
                    status = 'scheduled',
                    scheduled_for = now(),
                    decided_by = v_actor,
                    error = null,
                    updated_at = now()
                where id = p_id;
                if v_doc_id is not null then
                    update public.documents
                    set public = true,
                        updated_at = now()
                    where id = v_doc_id;
                end if;
                return 'scheduled';
            end if;

            update public.posts
            set status = 'rejected',
                decided_by = v_actor,
                updated_at = now()
            where id = p_id;
            return 'rejected';
        end;
        $$;
        """
    )
    op.execute(
        "revoke all on function public.bot_decide_post(bigint, text, text, text) "
        "from public, anon, authenticated"
    )
    op.execute(
        "grant execute on function public.bot_decide_post(bigint, text, text, text) to service_role"
    )

    op.execute(
        """
        create or replace function public.admin_decide_change(
            p_id bigint,
            p_decision text,
            p_actor text default null
        ) returns text
        language plpgsql
        security definer
        set search_path = public
        as $$
        declare
            v_ch public.changes%rowtype;
            v_actor text;
            v_old_doc_id bigint;
            v_new_date date;
        begin
            if not public.is_admin() then
                raise exception 'forbidden';
            end if;
            if p_decision is null or p_decision not in ('approve', 'reject') then
                raise exception 'invalid decision: %', coalesce(p_decision, '<null>');
            end if;

            select * into v_ch
            from public.changes
            where id = p_id
            for update;
            if not found then
                raise exception 'change not found: %', p_id;
            end if;
            if v_ch.status <> 'pending' then
                return v_ch.status;
            end if;

            v_actor := coalesce(nullif(btrim(p_actor), ''), 'dashboard');
            if p_decision = 'reject' then
                update public.changes
                set status = 'rejected',
                    decided_by = v_actor
                where id = p_id;
                return 'rejected';
            end if;

            if v_ch.entity_id is null then
                raise exception 'change % has no entity_id', p_id;
            end if;

            if v_ch.entity = 'timeline_event' then
                select document_id into v_old_doc_id
                from public.timeline_events
                where id = v_ch.entity_id
                for update;
                if not found then
                    raise exception 'timeline_event not found: %', v_ch.entity_id;
                end if;

                if v_ch.field = 'date' then
                    v_new_date := case
                        when v_ch.new_value is null or btrim(v_ch.new_value) = '' then null
                        else v_ch.new_value::date
                    end;
                    update public.timeline_events
                    set date = v_new_date,
                        key_date = coalesce(v_new_date, date '1900-01-01'),
                        verification = 'admin_approved',
                        document_id = coalesce(v_ch.document_id, document_id),
                        updated_at = now()
                    where id = v_ch.entity_id;
                    if v_old_doc_id is not null and v_ch.document_id is not null
                       and v_old_doc_id <> v_ch.document_id then
                        insert into public.event_documents (timeline_event_id, document_id)
                        values (v_ch.entity_id, v_old_doc_id)
                        on conflict do nothing;
                    end if;
                elsif v_ch.field = 'end_date' then
                    v_new_date := case
                        when v_ch.new_value is null or btrim(v_ch.new_value) = '' then null
                        else v_ch.new_value::date
                    end;
                    update public.timeline_events
                    set end_date = v_new_date,
                        verification = 'admin_approved',
                        document_id = coalesce(v_ch.document_id, document_id),
                        updated_at = now()
                    where id = v_ch.entity_id;
                    if v_old_doc_id is not null and v_ch.document_id is not null
                       and v_old_doc_id <> v_ch.document_id then
                        insert into public.event_documents (timeline_event_id, document_id)
                        values (v_ch.entity_id, v_old_doc_id)
                        on conflict do nothing;
                    end if;
                elsif v_ch.field = 'time_text' then
                    update public.timeline_events
                    set time_text = v_ch.new_value,
                        verification = 'admin_approved',
                        updated_at = now()
                    where id = v_ch.entity_id;
                elsif v_ch.field = 'display_bn' then
                    update public.timeline_events
                    set display_bn = v_ch.new_value,
                        verification = 'admin_approved',
                        updated_at = now()
                    where id = v_ch.entity_id;
                else
                    raise exception 'unknown timeline_event field: %', v_ch.field;
                end if;
            elsif v_ch.entity = 'admission_cycle' then
                perform 1 from public.admission_cycles where id = v_ch.entity_id for update;
                if not found then
                    raise exception 'admission_cycle not found: %', v_ch.entity_id;
                end if;

                if v_ch.field = 'apply_url' then
                    update public.admission_cycles
                    set apply_url = v_ch.new_value, verified_at = now(), updated_at = now()
                    where id = v_ch.entity_id;
                elsif v_ch.field = 'admit_url' then
                    update public.admission_cycles
                    set admit_url = v_ch.new_value, verified_at = now(), updated_at = now()
                    where id = v_ch.entity_id;
                elsif v_ch.field = 'result_url' then
                    update public.admission_cycles
                    set result_url = v_ch.new_value, verified_at = now(), updated_at = now()
                    where id = v_ch.entity_id;
                elsif v_ch.field = 'application_fee_bn' then
                    update public.admission_cycles
                    set application_fee_bn = v_ch.new_value, verified_at = now(), updated_at = now()
                    where id = v_ch.entity_id;
                elsif v_ch.field = 'eligibility_bn' then
                    update public.admission_cycles
                    set eligibility_bn = v_ch.new_value, verified_at = now(), updated_at = now()
                    where id = v_ch.entity_id;
                elsif v_ch.field = 'exam_pattern_bn' then
                    update public.admission_cycles
                    set exam_pattern_bn = v_ch.new_value, verified_at = now(), updated_at = now()
                    where id = v_ch.entity_id;
                elsif v_ch.field = 'negative_marking_bn' then
                    update public.admission_cycles
                    set negative_marking_bn = v_ch.new_value, verified_at = now(), updated_at = now()
                    where id = v_ch.entity_id;
                elsif v_ch.field = 'second_time_bn' then
                    update public.admission_cycles
                    set second_time_bn = v_ch.new_value, verified_at = now(), updated_at = now()
                    where id = v_ch.entity_id;
                elsif v_ch.field = 'exam_centers_bn' then
                    update public.admission_cycles
                    set exam_centers_bn = v_ch.new_value, verified_at = now(), updated_at = now()
                    where id = v_ch.entity_id;
                elsif v_ch.field = 'status' then
                    update public.admission_cycles
                    set status = v_ch.new_value, verified_at = now(), updated_at = now()
                    where id = v_ch.entity_id;
                else
                    raise exception 'unknown admission_cycle field: %', v_ch.field;
                end if;
            elsif v_ch.entity = 'cycle' and v_ch.field = 'cycle' then
                update public.admission_cycles
                set active = true,
                    verified_at = now(),
                    updated_at = now()
                where id = v_ch.entity_id;
                if not found then
                    raise exception 'admission_cycle not found: %', v_ch.entity_id;
                end if;
            else
                raise exception 'unknown change target: %.%', v_ch.entity, v_ch.field;
            end if;

            if v_ch.document_id is not null then
                update public.documents
                set public = true,
                    updated_at = now()
                where id = v_ch.document_id;
            end if;

            update public.changes
            set status = 'applied',
                decided_by = v_actor
            where id = p_id;
            return 'applied';
        end;
        $$;
        """
    )
    op.execute("revoke all on function public.admin_decide_change(bigint, text, text) from public, anon")
    op.execute(
        "grant execute on function public.admin_decide_change(bigint, text, text) to authenticated"
    )

    op.execute(
        """
        create or replace function public.admin_set_setting(
            p_key text,
            p_value jsonb
        ) returns void
        language plpgsql
        security definer
        set search_path = public
        as $$
        begin
            if not public.is_admin() then
                raise exception 'forbidden';
            end if;
            if p_key is null or btrim(p_key) = '' then
                raise exception 'invalid setting key';
            end if;
            insert into public.settings (key, value, updated_at)
            values (p_key, p_value, now())
            on conflict (key) do update
            set value = excluded.value,
                updated_at = now();
        end;
        $$;
        """
    )
    op.execute("revoke all on function public.admin_set_setting(text, jsonb) from public, anon")
    op.execute("grant execute on function public.admin_set_setting(text, jsonb) to authenticated")


def _drop_rpc() -> None:
    op.execute("drop function if exists public.admin_set_setting(text, jsonb)")
    op.execute("drop function if exists public.admin_decide_change(bigint, text, text)")
    op.execute("drop function if exists public.bot_decide_post(bigint, text, text, text)")
    op.execute("drop function if exists public.admin_decide_post(bigint, text, text, text)")


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        _create_rpc()


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        _drop_rpc()
