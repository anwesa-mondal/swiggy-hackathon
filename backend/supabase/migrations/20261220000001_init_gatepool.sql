-- GatePool Initial Schema, RLS Policies, and Realtime Publication

create extension if not exists pgcrypto;

create table if not exists public.students (
    id uuid primary key references auth.users (id) on delete cascade,
    name text not null,
    college_id text not null,
    hostel text,
    created_at timestamptz not null default now()
);

create table if not exists public.gates (
    id uuid primary key default gen_random_uuid(),
    college_id text not null,
    gate_name text not null,
    unique (college_id, gate_name)
);

create table if not exists public.restaurants (
    id uuid primary key default gen_random_uuid(),
    name text not null,
    location text not null,
    minimum_order numeric(10, 2) not null default 0 check (minimum_order >= 0),
    created_at timestamptz not null default now(),
    unique (name, location)
);

create table if not exists public.menu_items (
    id uuid primary key default gen_random_uuid(),
    restaurant_id uuid not null references public.restaurants (id) on delete cascade,
    name text not null,
    price numeric(10, 2) not null check (price >= 0),
    available boolean not null default true,
    created_at timestamptz not null default now(),
    unique (restaurant_id, name)
);

create index if not exists idx_menu_items_restaurant_id
    on public.menu_items (restaurant_id);

create table if not exists public.group_orders (
    id uuid primary key default gen_random_uuid(),
    creator_id uuid not null references auth.users (id) on delete cascade,
    restaurant_id uuid not null references public.restaurants (id) on delete restrict,
    delivery_gate text not null,
    deadline timestamptz not null,
    status text not null default 'open'
        check (status in ('open', 'locked', 'ordered', 'delivered', 'cancelled')),
    created_at timestamptz not null default now()
);

create index if not exists idx_group_orders_status_deadline
    on public.group_orders (status, deadline);

create table if not exists public.group_members (
    id uuid primary key default gen_random_uuid(),
    group_order_id uuid not null references public.group_orders (id) on delete cascade,
    student_id uuid not null references auth.users (id) on delete cascade,
    joined_at timestamptz not null default now(),
    unique (group_order_id, student_id)
);

create index if not exists idx_group_members_group_order_id
    on public.group_members (group_order_id);

create table if not exists public.cart_items (
    id uuid primary key default gen_random_uuid(),
    group_order_id uuid not null references public.group_orders (id) on delete cascade,
    student_id uuid not null references auth.users (id) on delete cascade,
    menu_item_id uuid not null references public.menu_items (id) on delete restrict,
    quantity integer not null check (quantity >= 1 and quantity <= 20),
    created_at timestamptz not null default now()
);

create index if not exists idx_cart_items_group_order_id
    on public.cart_items (group_order_id);

create table if not exists public.contributions (
    id uuid primary key default gen_random_uuid(),
    group_order_id uuid not null references public.group_orders (id) on delete cascade,
    student_id uuid not null references auth.users (id) on delete cascade,
    amount numeric(10, 2) not null check (amount >= 0),
    payment_status text not null default 'pending'
        check (payment_status in ('pending', 'paid', 'failed', 'refunded')),
    updated_at timestamptz not null default now(),
    unique (group_order_id, student_id)
);

-- Row Level Security (RLS)
alter table public.students enable row level security;
alter table public.gates enable row level security;
alter table public.restaurants enable row level security;
alter table public.menu_items enable row level security;
alter table public.group_orders enable row level security;
alter table public.group_members enable row level security;
alter table public.cart_items enable row level security;
alter table public.contributions enable row level security;

create policy "students_select_authenticated"
    on public.students for select to authenticated using (true);

create policy "students_insert_own"
    on public.students for insert to authenticated with check (auth.uid() = id);

create policy "students_update_own"
    on public.students for update to authenticated
    using (auth.uid() = id) with check (auth.uid() = id);

create policy "gates_select_all"
    on public.gates for select to anon, authenticated using (true);

create policy "restaurants_select_all"
    on public.restaurants for select to anon, authenticated using (true);

create policy "menu_items_select_all"
    on public.menu_items for select to anon, authenticated using (true);

create policy "group_orders_select_authenticated"
    on public.group_orders for select to authenticated using (true);

create policy "group_orders_insert_creator"
    on public.group_orders for insert to authenticated with check (auth.uid() = creator_id);

create policy "group_orders_update_creator"
    on public.group_orders for update to authenticated
    using (auth.uid() = creator_id) with check (auth.uid() = creator_id);

create policy "group_members_select_authenticated"
    on public.group_members for select to authenticated using (true);

create policy "group_members_insert_self"
    on public.group_members for insert to authenticated with check (auth.uid() = student_id);

create policy "group_members_delete_self"
    on public.group_members for delete to authenticated using (auth.uid() = student_id);

create policy "cart_items_select_authenticated"
    on public.cart_items for select to authenticated using (true);

create policy "cart_items_insert_own_open_group"
    on public.cart_items for insert to authenticated
    with check (
        auth.uid() = student_id
        and exists (
            select 1 from public.group_orders g
            where g.id = group_order_id and g.status = 'open'
        )
    );

create policy "cart_items_update_own_open_group"
    on public.cart_items for update to authenticated
    using (auth.uid() = student_id)
    with check (
        auth.uid() = student_id
        and exists (
            select 1 from public.group_orders g
            where g.id = group_order_id and g.status = 'open'
        )
    );

create policy "cart_items_delete_own_open_group"
    on public.cart_items for delete to authenticated
    using (
        auth.uid() = student_id
        and exists (
            select 1 from public.group_orders g
            where g.id = group_order_id and g.status = 'open'
        )
    );

create policy "contributions_select_authenticated"
    on public.contributions for select to authenticated using (true);

create policy "contributions_insert_self_or_creator"
    on public.contributions for insert to authenticated
    with check (
        auth.uid() = student_id
        or exists (
            select 1 from public.group_orders g
            where g.id = group_order_id and g.creator_id = auth.uid()
        )
    );

create policy "contributions_update_self_or_creator"
    on public.contributions for update to authenticated
    using (
        auth.uid() = student_id
        or exists (
            select 1 from public.group_orders g
            where g.id = group_order_id and g.creator_id = auth.uid()
        )
    );

-- Realtime
alter publication supabase_realtime
    add table public.group_orders, public.group_members, public.cart_items, public.contributions;
