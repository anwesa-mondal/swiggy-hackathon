-- GatePool Group Order Payment & Financial Settlement Schema

-- 1. Support participant confirmation status on group_members (default 'confirmed' for backwards compatibility)
alter table public.group_members
    add column if not exists confirmation_status text not null default 'confirmed'
    check (confirmation_status in ('confirmed', 'unconfirmed', 'cancelled'));

-- 2. Cancellation dues ledger (unpaid penalties from previous orders)
create table if not exists public.cancellation_dues (
    id uuid primary key default gen_random_uuid(),
    student_id uuid not null references auth.users (id) on delete cascade,
    source_group_order_id uuid references public.group_orders (id) on delete set null,
    amount numeric(10, 2) not null check (amount >= 0),
    reason text,
    status text not null default 'outstanding'
        check (status in ('outstanding', 'settled', 'waived')),
    settled_payment_id uuid,
    created_at timestamptz not null default now(),
    settled_at timestamptz
);

create index if not exists idx_cancellation_dues_student_status
    on public.cancellation_dues (student_id, status);

-- 3. Group discounts (allocated per participant at closure)
create table if not exists public.group_discounts (
    id uuid primary key default gen_random_uuid(),
    group_order_id uuid not null references public.group_orders (id) on delete cascade,
    student_id uuid not null references auth.users (id) on delete cascade,
    discount_amount numeric(10, 2) not null default 0 check (discount_amount >= 0),
    created_at timestamptz not null default now(),
    unique (group_order_id, student_id)
);

-- 4. Consolidated payments (one per confirmed participant per group order)
create table if not exists public.payments (
    id uuid primary key default gen_random_uuid(),
    group_order_id uuid not null references public.group_orders (id) on delete cascade,
    student_id uuid not null references auth.users (id) on delete cascade,
    food_subtotal numeric(10, 2) not null default 0 check (food_subtotal >= 0),
    delivery_charge numeric(10, 2) not null default 0 check (delivery_charge >= 0),
    discount_amount numeric(10, 2) not null default 0 check (discount_amount >= 0),
    outstanding_dues numeric(10, 2) not null default 0 check (outstanding_dues >= 0),
    final_amount numeric(10, 2) not null default 0 check (final_amount >= 0),
    payment_status text not null default 'pending'
        check (payment_status in ('pending', 'processing', 'paid', 'failed', 'expired', 'refunded')),
    payment_provider_reference text unique,
    payment_deadline timestamptz not null,
    created_at timestamptz not null default now(),
    paid_at timestamptz,
    unique (group_order_id, student_id)
);

create index if not exists idx_payments_student_created
    on public.payments (student_id, created_at desc);

create index if not exists idx_payments_group_status
    on public.payments (group_order_id, payment_status);

-- 5. Immutable financial transaction ledger
create table if not exists public.payment_transactions (
    id uuid primary key default gen_random_uuid(),
    payment_id uuid not null references public.payments (id) on delete cascade,
    student_id uuid not null references auth.users (id) on delete cascade,
    event_type text not null,
    status text not null,
    amount numeric(10, 2) not null check (amount >= 0),
    provider_reference text,
    idempotency_key text unique,
    created_at timestamptz not null default now()
);

create index if not exists idx_payment_transactions_payment_id
    on public.payment_transactions (payment_id, created_at);

-- ============================================================================
-- Row Level Security (RLS)
-- ============================================================================

alter table public.cancellation_dues enable row level security;
alter table public.group_discounts enable row level security;
alter table public.payments enable row level security;
alter table public.payment_transactions enable row level security;

create policy "cancellation_dues_select_own_or_admin"
    on public.cancellation_dues for select to authenticated
    using (student_id = auth.uid() or public.is_admin_user());

create policy "cancellation_dues_update_own_or_admin"
    on public.cancellation_dues for update to authenticated
    using (student_id = auth.uid() or public.is_admin_user());

create policy "group_discounts_select_participant_or_admin"
    on public.group_discounts for select to authenticated
    using (public.is_admin_user() or public.is_group_participant(group_order_id));

create policy "payments_select_participant_or_admin"
    on public.payments for select to authenticated
    using (
        student_id = auth.uid()
        or public.is_admin_user()
        or public.is_group_participant(group_order_id)
    );

create policy "payments_insert_creator_or_admin"
    on public.payments for insert to authenticated
    with check (
        public.is_admin_user()
        or exists (
            select 1 from public.group_orders g
            where g.id = group_order_id and g.creator_id = auth.uid()
        )
    );

create policy "payments_update_owner_creator_or_admin"
    on public.payments for update to authenticated
    using (
        student_id = auth.uid()
        or public.is_admin_user()
        or exists (
            select 1 from public.group_orders g
            where g.id = group_order_id and g.creator_id = auth.uid()
        )
    );

create policy "payment_transactions_select_own_or_admin"
    on public.payment_transactions for select to authenticated
    using (student_id = auth.uid() or public.is_admin_user());

create policy "payment_transactions_insert_authenticated"
    on public.payment_transactions for insert to authenticated
    with check (auth.uid() is not null);

-- Realtime
alter publication supabase_realtime add table public.payments;
