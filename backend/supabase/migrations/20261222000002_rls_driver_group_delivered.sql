-- Allow assigned delivery person or admin to mark group_orders as 'delivered' upon delivery completion

create policy "group_orders_update_assigned_driver_or_admin"
    on public.group_orders for update to authenticated
    using (
        public.is_admin_user()
        or exists (
            select 1 from public.deliveries d
            join public.delivery_persons dp on dp.id = d.delivery_person_id
            where d.group_order_id = group_orders.id
              and dp.user_id = auth.uid()
        )
    )
    with check (
        public.is_admin_user()
        or status = 'delivered'
    );
