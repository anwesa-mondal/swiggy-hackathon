alter table campus.shared add column pay_until timestamptz, add column fee numeric(10,2),
    add column allocation text, add column reason text;
alter table campus.penalties drop constraint penalties_source_fkey,
    add column contribution uuid references public.contributions(id) check(contribution is null or contribution=source),
    add column lock_source uuid generated always as (case when contribution is null then source end) stored references campus.locks(id);

alter table public.group_orders add column timed boolean not null default false;
update public.group_orders set timed=true where id in (select id from campus.shared);
create function campus.mark_timed() returns trigger language plpgsql set search_path='' as $$
begin
    update public.group_orders set timed=true where id=new.id;
    return new;
end $$;
create trigger mark_timed after insert on campus.shared for each row execute function campus.mark_timed();

-- Only the transaction worker can change timed checkout state or contribution totals.
create policy timed_group_update on public.group_orders as restrictive for update to authenticated
using (not timed) with check (not timed);
create policy timed_contribution_insert on public.contributions as restrictive for insert to authenticated
with check (not exists(select 1 from public.group_orders where id=group_order_id and timed));
create policy timed_contribution_update on public.contributions as restrictive for update to authenticated
using (not exists(select 1 from public.group_orders where id=group_order_id and timed));
-- Existing group APIs and PostgREST writes both honour converted carts' timers.
create or replace function campus.check_shared_deadline() returns trigger
language plpgsql security definer set search_path='' as $$
declare gid uuid;
begin
    if tg_op='DELETE' then gid:=old.group_order_id; else gid:=new.group_order_id; end if;
    if tg_op='UPDATE' and old.group_order_id<>new.group_order_id then
        raise exception 'Cannot move between carts';
    end if;
    perform 1 from public.group_orders where id=gid for update;
    if exists(select 1 from campus.shared s join public.group_orders g on g.id=s.id
              where s.id=gid and (g.deadline<=clock_timestamp() or g.status<>'open')) then
        raise exception 'Shared cart has closed' using errcode='23514';
    end if;
    if tg_op='DELETE' then return old; end if;
    return new;
end $$;
