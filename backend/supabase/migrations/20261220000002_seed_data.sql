-- GatePool Sample Seed Data

insert into public.gates (college_id, gate_name) values
    ('campus-01', 'Main Gate'),
    ('campus-01', 'Hostel Gate 2'),
    ('campus-01', 'North Campus Gate')
on conflict (college_id, gate_name) do nothing;

insert into public.restaurants (name, location, minimum_order) values
    ('Spice Junction', 'MG Road', 199.00),
    ('Campus Bowl Co.', 'University Enclave', 149.00),
    ('Midnight Slice', 'Tech Park Lane', 249.00)
on conflict (name, location) do nothing;

insert into public.menu_items (restaurant_id, name, price, available)
select r.id, v.item_name, v.price, true
from (
    values
        ('Spice Junction', 'Paneer Butter Masala Bowl', 180.00),
        ('Spice Junction', 'Chicken Biryani', 220.00),
        ('Spice Junction', 'Butter Naan (2 pcs)', 70.00),
        ('Spice Junction', 'Masala Chaas', 45.00),
        ('Campus Bowl Co.', 'Peri Peri Chicken Rice Bowl', 195.00),
        ('Campus Bowl Co.', 'Crispy Tofu Teriyaki Bowl', 175.00),
        ('Campus Bowl Co.', 'Loaded Nachos', 130.00),
        ('Campus Bowl Co.', 'Iced Lemon Tea', 60.00),
        ('Midnight Slice', 'Margherita Pizza (Medium)', 240.00),
        ('Midnight Slice', 'Pepperoni Feast Pizza (Medium)', 310.00),
        ('Midnight Slice', 'Garlic Breadsticks', 110.00),
        ('Midnight Slice', 'Choco Lava Cake', 95.00)
) as v(restaurant_name, item_name, price)
join public.restaurants r on r.name = v.restaurant_name
on conflict (restaurant_id, name) do nothing;
