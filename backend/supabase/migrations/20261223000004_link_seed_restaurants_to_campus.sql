-- Link original seeded restaurants (Spice Junction, Campus Bowl Co., Midnight Slice) to campus-01

insert into campus.coverage
select
    'campus-01', r.id, 25, 10, 0.05, 350, 25, 25, '00:00', '00:00', 'Asia/Kolkata'
from public.restaurants r
where r.name in ('Spice Junction', 'Campus Bowl Co.', 'Midnight Slice')
on conflict do nothing;

insert into campus.food (item, tags, diet, allergens, servings, rating)
select
    m.id,
    case
        when m.name ilike '%biryani%' then array['Indian', 'biryani']
        when m.name ilike '%paneer%' or m.name ilike '%naan%' then array['Indian', 'vegetarian']
        when m.name ilike '%pizza%' or m.name ilike '%garlic%' then array['Italian', 'pizza']
        when m.name ilike '%bowl%' or m.name ilike '%nachos%' then array['bowls', 'snacks']
        when m.name ilike '%tea%' or m.name ilike '%chaas%' then array['drinks']
        else array['popular']
    end,
    case
        when m.name ilike '%chicken%' or m.name ilike '%pepperoni%' then 'non-vegetarian'
        else 'vegetarian'
    end,
    array[]::text[],
    1,
    4.4
from public.menu_items m
join public.restaurants r on r.id = m.restaurant_id
where r.name in ('Spice Junction', 'Campus Bowl Co.', 'Midnight Slice')
on conflict do nothing;
