create table campus.dish_photo (
    item uuid primary key references public.menu_items, alt text not null,
    source text not null, credit text not null, license text not null
);
