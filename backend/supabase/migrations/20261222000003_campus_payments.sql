create table campus.meal_payments (
    commitment uuid primary key references campus.locks, amount numeric(10,2) not null,
    status text not null check(status in ('paid','refunded')), created timestamptz not null default now()
);
create table campus.exceptions (
    commitment uuid primary key references campus.locks, verified_by uuid not null references auth.users,
    reason text not null, created timestamptz not null default now()
);
create table campus.group_payments (
    id uuid primary key default gen_random_uuid(), group_id uuid references public.group_orders,
    account uuid references auth.users, amount numeric(10,2) not null, fees jsonb not null, unique(group_id,account)
);
