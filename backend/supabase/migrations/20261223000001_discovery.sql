create table campus.preferences (
    account uuid primary key references auth.users on delete cascade,
    gate uuid not null references public.gates
);
create table campus.prompts (
    college text references campus.colleges, prompt text not null, requirements jsonb not null,
    primary key(college,prompt)
);
create table campus.photo (
    restaurant uuid primary key references public.restaurants, image text not null,
    alt text not null, source text not null, credit text not null, license text not null
);
