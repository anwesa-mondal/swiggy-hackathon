-- GatePool Delivery Management Schema, RLS Policies, and Realtime Publication

-- 1. Delivery personnel
create table if not exists public.delivery_persons (
    id uuid primary key default gen_random_uuid(),
    user_id uuid unique references auth.users (id) on delete set null,
    name text not null,
    phone text not null,
    college_id text not null,
    is_available boolean not null default true,
    is_active boolean not null default true,
    current_latitude double precision,
    current_longitude double precision,
    created_at timestamptz not null default now()
);

create index if not exists idx_delivery_persons_active_available
    on public.delivery_persons (is_active, is_available, college_id);

-- 2. Deliveries
create table if not exists public.deliveries (
    id uuid primary key default gen_random_uuid(),
    group_order_id uuid not null unique references public.group_orders (id) on delete cascade,
    delivery_person_id uuid references public.delivery_persons (id) on delete set null,
    pickup_location text not null,
    delivery_gate text not null,
    status text not null default 'unassigned'
        check (status in (
            'unassigned',
            'assigned',
            'accepted',
            'rejected',
            'picked_up',
            'out_for_delivery',
            'arrived_at_gate',
            'completed',
            'cancelled',
            'failed'
        )),
    assigned_at timestamptz,
    picked_up_at timestamptz,
    arrived_at timestamptz,
    completed_at timestamptz,
    estimated_delivery_time timestamptz,
    delivery_fee numeric(10, 2) not null default 0 check (delivery_fee >= 0),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_deliveries_person_status
    on public.deliveries (delivery_person_id, status);

-- 3. Delivery status history
create table if not exists public.delivery_status_history (
    id uuid primary key default gen_random_uuid(),
    delivery_id uuid not null references public.deliveries (id) on delete cascade,
    previous_status text,
    new_status text not null,
    changed_by uuid references auth.users (id) on delete set null,
    timestamp timestamptz not null default now(),
    notes text
);

create index if not exists idx_delivery_status_history_delivery_id
    on public.delivery_status_history (delivery_id, timestamp);

-- 4. Live delivery locations
create table if not exists public.delivery_locations (
    id uuid primary key default gen_random_uuid(),
    delivery_id uuid not null references public.deliveries (id) on delete cascade,
    delivery_person_id uuid not null references public.delivery_persons (id) on delete cascade,
    latitude double precision not null check (latitude >= -90 and latitude <= 90),
    longitude double precision not null check (longitude >= -180 and longitude <= 180),
    recorded_at timestamptz not null default now()
);

create index if not exists idx_delivery_locations_delivery_recorded
    on public.delivery_locations (delivery_id, recorded_at desc);

-- 5. Real-time & persistent notifications
create table if not exists public.notifications (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    delivery_id uuid references public.deliveries (id) on delete cascade,
    group_order_id uuid references public.group_orders (id) on delete cascade,
    title text not null,
    message text not null,
    type text not null,
    is_read boolean not null default false,
    dedupe_key text unique,
    created_at timestamptz not null default now()
);

create index if not exists idx_notifications_user_read_created
    on public.notifications (user_id, is_read, created_at desc);

-- 6. Individual parcel collection verification
create table if not exists public.delivery_parcels (
    id uuid primary key default gen_random_uuid(),
    delivery_id uuid not null references public.deliveries (id) on delete cascade,
    group_order_id uuid not null references public.group_orders (id) on delete cascade,
    student_id uuid not null references auth.users (id) on delete cascade,
    verification_code_hash text not null,
    code_expires_at timestamptz not null,
    failed_attempts integer not null default 0 check (failed_attempts >= 0),
    collection_status text not null default 'pending'
        check (collection_status in ('pending', 'collected')),
    collected_at timestamptz,
    verified_by uuid references auth.users (id) on delete set null,
    unique (delivery_id, student_id)
);

create index if not exists idx_delivery_parcels_delivery_id
    on public.delivery_parcels (delivery_id);

-- 7. Delivery charges
create table if not exists public.delivery_charges (
    id uuid primary key default gen_random_uuid(),
    delivery_id uuid not null unique references public.deliveries (id) on delete cascade,
    group_order_id uuid not null unique references public.group_orders (id) on delete cascade,
    total_delivery_fee numeric(10, 2) not null check (total_delivery_fee >= 0),
    allocation_method text not null check (allocation_method in ('equal', 'proportional')),
    created_at timestamptz not null default now()
);

-- ============================================================================
-- Row Level Security (RLS)
-- ============================================================================

alter table public.delivery_persons enable row level security;
alter table public.deliveries enable row level security;
alter table public.delivery_status_history enable row level security;
alter table public.delivery_locations enable row level security;
alter table public.notifications enable row level security;
alter table public.delivery_parcels enable row level security;
alter table public.delivery_charges enable row level security;

-- Helper predicates for RLS
create or replace function public.is_group_participant(gid uuid)
returns boolean
language sql
stable
security definer
as $$
    select exists (
        select 1 from public.group_orders g
        where g.id = gid and g.creator_id = auth.uid()
    ) or exists (
        select 1 from public.group_members gm
        where gm.group_order_id = gid and gm.student_id = auth.uid()
    );
$$;

create or replace function public.is_assigned_delivery_person(did uuid)
returns boolean
language sql
stable
security definer
as $$
    select exists (
        select 1 from public.deliveries d
        join public.delivery_persons dp on dp.id = d.delivery_person_id
        where d.id = did and dp.user_id = auth.uid()
    );
$$;

create or replace function public.is_admin_user()
returns boolean
language sql
stable
as $$
    select coalesce(
        (auth.jwt() -> 'app_metadata' ->> 'role') = 'admin',
        false
    );
$$;

-- delivery_persons policies
create policy "delivery_persons_select_authenticated"
    on public.delivery_persons for select to authenticated
    using (
        public.is_admin_user()
        or user_id = auth.uid()
        or exists (
            select 1 from public.deliveries d
            where d.delivery_person_id = delivery_persons.id
              and public.is_group_participant(d.group_order_id)
        )
    );

create policy "delivery_persons_insert_admin"
    on public.delivery_persons for insert to authenticated
    with check (public.is_admin_user());

create policy "delivery_persons_update_self_or_admin"
    on public.delivery_persons for update to authenticated
    using (public.is_admin_user() or user_id = auth.uid())
    with check (public.is_admin_user() or user_id = auth.uid());

-- deliveries policies
create policy "deliveries_select_authorized"
    on public.deliveries for select to authenticated
    using (
        public.is_admin_user()
        or public.is_group_participant(group_order_id)
        or public.is_assigned_delivery_person(id)
    );

create policy "deliveries_insert_creator_or_admin"
    on public.deliveries for insert to authenticated
    with check (
        public.is_admin_user()
        or exists (
            select 1 from public.group_orders g
            where g.id = group_order_id and g.creator_id = auth.uid()
        )
    );

create policy "deliveries_update_authorized"
    on public.deliveries for update to authenticated
    using (
        public.is_admin_user()
        or public.is_assigned_delivery_person(id)
        or exists (
            select 1 from public.group_orders g
            where g.id = group_order_id and g.creator_id = auth.uid()
        )
    );

-- delivery_status_history policies
create policy "delivery_history_select_authorized"
    on public.delivery_status_history for select to authenticated
    using (
        public.is_admin_user()
        or public.is_assigned_delivery_person(delivery_id)
        or exists (
            select 1 from public.deliveries d
            where d.id = delivery_id and public.is_group_participant(d.group_order_id)
        )
    );

create policy "delivery_history_insert_authenticated"
    on public.delivery_status_history for insert to authenticated
    with check (auth.uid() is not null);

-- delivery_locations policies
create policy "delivery_locations_select_authorized"
    on public.delivery_locations for select to authenticated
    using (
        public.is_admin_user()
        or public.is_assigned_delivery_person(delivery_id)
        or exists (
            select 1 from public.deliveries d
            where d.id = delivery_id and public.is_group_participant(d.group_order_id)
        )
    );

create policy "delivery_locations_insert_assigned_person"
    on public.delivery_locations for insert to authenticated
    with check (public.is_assigned_delivery_person(delivery_id));

-- notifications policies
create policy "notifications_select_own"
    on public.notifications for select to authenticated
    using (user_id = auth.uid());

create policy "notifications_insert_authenticated"
    on public.notifications for insert to authenticated
    with check (auth.uid() is not null);

create policy "notifications_update_own"
    on public.notifications for update to authenticated
    using (user_id = auth.uid())
    with check (user_id = auth.uid());

-- delivery_parcels policies
create policy "delivery_parcels_select_authorized"
    on public.delivery_parcels for select to authenticated
    using (
        public.is_admin_user()
        or student_id = auth.uid()
        or public.is_assigned_delivery_person(delivery_id)
    );

create policy "delivery_parcels_insert_creator_or_admin"
    on public.delivery_parcels for insert to authenticated
    with check (
        public.is_admin_user()
        or exists (
            select 1 from public.group_orders g
            where g.id = group_order_id and g.creator_id = auth.uid()
        )
    );

create policy "delivery_parcels_update_authorized"
    on public.delivery_parcels for update to authenticated
    using (
        public.is_admin_user()
        or student_id = auth.uid()
        or public.is_assigned_delivery_person(delivery_id)
    );

-- delivery_charges policies
create policy "delivery_charges_select_authorized"
    on public.delivery_charges for select to authenticated
    using (
        public.is_admin_user()
        or public.is_group_participant(group_order_id)
        or public.is_assigned_delivery_person(delivery_id)
    );

create policy "delivery_charges_insert_creator_or_admin"
    on public.delivery_charges for insert to authenticated
    with check (
        public.is_admin_user()
        or exists (
            select 1 from public.group_orders g
            where g.id = group_order_id and g.creator_id = auth.uid()
        )
    );

create policy "delivery_charges_update_creator_or_admin"
    on public.delivery_charges for update to authenticated
    using (
        public.is_admin_user()
        or exists (
            select 1 from public.group_orders g
            where g.id = group_order_id and g.creator_id = auth.uid()
        )
    );

-- Realtime publication
alter publication supabase_realtime
    add table public.deliveries, public.delivery_locations, public.notifications, public.delivery_parcels;
