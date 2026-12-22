create schema campus;
revoke all on schema campus from public, anon, authenticated;
create table campus.colleges (
    id text primary key, email_domain text not null unique,
    payment_minutes integer not null check(payment_minutes > 0),
    replacement_minutes integer not null check(replacement_minutes > 0),
    penalty numeric(10,2) not null check(penalty >= 0)
);
create table campus.coverage (
    college text references campus.colleges, restaurant uuid references public.restaurants,
    delivery numeric(10,2) not null check(delivery>=0), packaging numeric(10,2) not null check(packaging>=0),
    tax_rate numeric not null check(tax_rate>=0), coupon_min numeric not null check(coupon_min>=0),
    discount numeric not null check(discount>=0), eta integer not null check(eta>0),
    opens time not null, closes time not null, timezone text not null, primary key(college,restaurant)
);
create table campus.operators (account uuid references auth.users, restaurant uuid references public.restaurants, primary key(account,restaurant));
create table campus.food (item uuid primary key references public.menu_items, tags text[] not null,
    diet text not null, allergens text[] not null, servings numeric not null check(servings>0),
    rating numeric not null check(rating between 0 and 5), image text);
create table campus.pools (id uuid primary key default gen_random_uuid(), college text not null references campus.colleges,
    gate uuid not null references public.gates, cuisine text not null, dishes text[] not null, diet text not null,
    budget numeric not null, starts timestamptz not null, ends timestamptz not null,
    unique(college,gate,cuisine,dishes,diet,budget,starts,ends));
create table campus.members (pool uuid references campus.pools, account uuid references auth.users,
    quantity integer not null, primary key(pool,account));
create table campus.bids (id uuid primary key default gen_random_uuid(), pool uuid not null references campus.pools,
    restaurant uuid not null references public.restaurants, meal jsonb not null, tiers jsonb not null,
    capacity integer not null, deadline timestamptz not null, status text not null default 'open',
    price numeric, pay_until timestamptz);
create table campus.locks (id uuid primary key default gen_random_uuid(), bid uuid not null references campus.bids,
    pool uuid not null references campus.pools, account uuid not null references auth.users, quantity integer not null,
    maximum numeric not null, status text not null, created timestamptz default now());
create unique index one_active on campus.locks(pool,account) where status in ('locked','waiting','payable','paid');
create table campus.penalties (source uuid primary key references campus.locks, account uuid not null references auth.users,
    amount numeric not null, settled uuid);
create table campus.events (id bigint generated always as identity primary key,college text not null,
    account uuid, kind text not null, bid uuid, detail jsonb not null default '{}');
create table campus.sessions (id uuid primary key default gen_random_uuid(),college text not null,account uuid not null references auth.users,
    requirements jsonb not null default '{}',messages jsonb not null default '[]', selection jsonb not null default '{}');
create table campus.orders (id uuid primary key default gen_random_uuid(),account uuid, session uuid unique references campus.sessions,
    bid uuid unique references campus.bids, bill jsonb not null);
create table campus.children (id uuid primary key default gen_random_uuid(), parent uuid not null references campus.orders,
    restaurant uuid not null references public.restaurants, bill jsonb not null,status text not null default 'confirmed');
