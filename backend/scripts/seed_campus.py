"""Provision an approved college domain, its service area and demonstration menus."""

import argparse
from uuid import UUID

from app.services.campus_db import connection


def seed(db, college, domain, operator=None):
    db.execute(
        """insert into campus.colleges values (%s,%s,5,2,20) on conflict(id) do nothing""",
        (college, domain.lower()),
    )
    actual = db.execute(
        "select email_domain from campus.colleges where id=%s", (college,)
    ).fetchone()
    if actual["email_domain"] != domain.lower():
        raise ValueError("College already has a different verified domain")
    db.execute(
        "insert into public.gates(college_id,gate_name) values (%s,'Main Gate') on conflict do nothing",
        (college,),
    )
    menus = {
        "Wok Studio": [
            ("Veg Hakka Noodles", 129, ["Chinese", "noodles"], 2, ["wheat", "soy"]),
            ("Chilli Potato", 149, ["Chinese", "snacks"], 2, ["soy"]),
        ],
        "Campus Kitchen": [
            (
                "Alfredo Pasta",
                169,
                ["pasta", "white sauce pasta"],
                2,
                ["milk", "wheat"],
            ),
            ("Veg Fried Rice", 139, ["Chinese", "rice"], 2, ["soy"]),
            (
                "Chocolate Fudge Cake",
                399,
                ["chocolate cake", "cake"],
                6,
                ["milk", "wheat"],
            ),
        ],
        "Bake Corner": [
            (
                "Chocolate Truffle Cake",
                449,
                ["chocolate cake", "cake"],
                6,
                ["milk", "wheat"],
            ),
            ("Iced Tea", 49, ["drinks"], 1, []),
        ],
    }
    for index, (name, items) in enumerate(menus.items()):
        rid = db.execute(
            """insert into public.restaurants(name,location,minimum_order) values (%s,%s,0)
            on conflict(name,location) do update set name=excluded.name returning id""",
            (name, college),
        ).fetchone()["id"]
        db.execute(
            """insert into campus.coverage values (%s,%s,25,10,0.05,350,25,%s,'00:00','00:00','Asia/Kolkata')
            on conflict do nothing""",
            (college, rid, 20 + index * 5),
        )
        if operator:
            db.execute(
                "insert into campus.operators values (%s,%s) on conflict do nothing",
                (operator, rid),
            )
        for title, price, tags, size, allergens in items:
            item = db.execute(
                """insert into public.menu_items(restaurant_id,name,price) values (%s,%s,%s)
                on conflict(restaurant_id,name) do update set name=excluded.name returning id""",
                (rid, title, price),
            ).fetchone()["id"]
            db.execute(
                """insert into campus.food(item,tags,diet,allergens,servings,rating) values (%s,%s,'vegetarian',%s,%s,%s)
                       on conflict do nothing""",
                (item, tags, allergens, size, 4.2 + index / 10),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--college", required=True)
    parser.add_argument("--domain", required=True)
    parser.add_argument(
        "--operator",
        type=UUID,
        help="Existing restaurant operator's Supabase user UUID",
    )
    args = parser.parse_args()
    with connection() as db:
        seed(db, args.college, args.domain, args.operator)
