-- Admin users table so ADMIN_USER_IDS from .env work seamlessly with Postgres RLS

create table if not exists public.admin_users (
    user_id uuid primary key references auth.users (id) on delete cascade,
    created_at timestamptz not null default now()
);

alter table public.admin_users enable row level security;

create policy "admin_users_select_self"
    on public.admin_users for select to authenticated
    using (user_id = auth.uid());

create or replace function public.is_admin_user()
returns boolean
language sql
stable
security definer
as $$
    select coalesce(
        (auth.jwt() -> 'app_metadata' ->> 'role') = 'admin',
        false
    ) or exists (
        select 1 from public.admin_users au
        where au.user_id = auth.uid()
    );
$$;
