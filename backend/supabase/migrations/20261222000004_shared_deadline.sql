-- Existing group APIs and PostgREST writes both honour converted carts' timers.
create function campus.check_shared_deadline() returns trigger
language plpgsql security definer set search_path='' as $$
declare gid uuid;
begin
    if tg_op='DELETE' then gid:=old.group_order_id; else gid:=new.group_order_id; end if;
    if exists(select 1 from campus.shared s join public.group_orders g on g.id=s.id
              where s.id=gid and (g.deadline<=clock_timestamp() or g.status<>'open')) then
        raise exception 'Shared cart has closed' using errcode='23514';
    end if;
    if tg_op='DELETE' then return old; end if;
    return new;
end $$;
create trigger shared_cart_deadline before insert or update or delete on public.cart_items
for each row execute function campus.check_shared_deadline();
create trigger shared_join_deadline before insert on public.group_members
for each row execute function campus.check_shared_deadline();
