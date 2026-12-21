create table campus.shared (
    id uuid primary key references public.group_orders on delete cascade, session uuid not null references campus.sessions,
    restaurant uuid not null references public.restaurants, college text not null references campus.colleges,
    unique(session,restaurant)
);
create function public.campus_group_visible(gid uuid) returns boolean
language sql stable security definer set search_path='' as $$
    select not exists(select 1 from campus.shared where id=gid)
    or exists(select 1 from campus.shared s join campus.colleges c on c.id=s.college
    join auth.users u on u.id=auth.uid() and lower(split_part(u.email,'@',2))=c.email_domain
    where s.id=gid and u.email_confirmed_at is not null)
$$;
create policy campus_group on public.group_orders as restrictive for all to authenticated
using(public.campus_group_visible(id)) with check(public.campus_group_visible(id));
do $$
declare tbl text;
begin
    foreach tbl in array array['group_members','cart_items','contributions'] loop
        execute format('create policy campus_group on public.%I as restrictive for all to authenticated
            using(public.campus_group_visible(group_order_id)) with check(public.campus_group_visible(group_order_id))',tbl);
    end loop;
end $$;
