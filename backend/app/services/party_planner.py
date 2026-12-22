from datetime import datetime, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP
from itertools import product
from math import ceil, prod
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import BaseModel, Field, AwareDatetime


class Category(BaseModel):
    name: str = Field(min_length=1)
    optional: bool = False
    budget: Decimal | None = Field(default=None, gt=0)
    portions_per_guest: Decimal | None = Field(default=None, gt=0)


class Requirements(BaseModel):
    people: int | None = Field(default=None, gt=0)
    budget: Decimal | None = Field(default=None, gt=0)
    per_person_budget: Decimal | None = Field(default=None, gt=0)
    occasion: str | None = None
    categories: list[Category] = Field(default_factory=list, max_length=12)
    diet: str | None = None
    allergies: list[str] = []
    gate: UUID | None = None
    deliver_by: AwareDatetime | None = None
    multiple_restaurants: bool = True
    appetite: str = "moderate"


def money(value):
    return Decimal(value).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)


def catalogue(db, college):
    return db.execute(
        """select m.id,m.name,m.price,m.restaurant_id,r.name as restaurant_name,r.minimum_order,
        f.tags,f.rating,f.diet,f.allergens,f.servings,f.image,c.delivery,c.packaging,c.tax_rate,c.coupon_min,
        c.discount,c.eta,c.opens,c.closes,c.timezone from campus.coverage c join public.restaurants r on r.id=c.restaurant
        join public.menu_items m on m.restaurant_id=r.id join campus.food f on f.item=m.id where c.college=%s and m.available
        order by m.id""",
        (college,),
    ).fetchall()


def available(item, req, clock):
    local = clock.astimezone(ZoneInfo(item["timezone"])).time()
    start, end = item["opens"], item["closes"]
    if start != end and not (
        start <= local < end if start < end else local >= start or local < end
    ):
        return False
    if req.deliver_by and clock + timedelta(minutes=item["eta"]) > req.deliver_by:
        return False
    if req.diet and item["diet"].casefold() != req.diet.casefold():
        return False
    return not set(a.casefold() for a in req.allergies).intersection(
        a.casefold() for a in item["allergens"]
    )


def quote(lines, budget, people):
    groups = {}
    for row, qty, category in lines:
        rid = str(row["restaurant_id"])
        g = groups.setdefault(
            rid,
            {
                "restaurant": rid,
                "name": row["restaurant_name"],
                "items": [],
                "subtotal": Decimal(0),
                "eta": row["eta"],
            },
        )
        g["items"].append(
            {
                "id": str(row["id"]),
                "name": row["name"],
                "quantity": qty,
                "servings": row["servings"],
                "price": row["price"],
                "category": category,
            }
        )
        g["subtotal"] += row["price"] * qty
    for group in groups.values():
        row = next(
            r for r, _, _ in lines if str(r["restaurant_id"]) == group["restaurant"]
        )
        sub = group["subtotal"]
        if sub < row["minimum_order"]:
            return None
        discount = min(sub, row["discount"]) if sub >= row["coupon_min"] else Decimal(0)
        tax = money((sub - discount) * row["tax_rate"])
        group.update(
            delivery=row["delivery"],
            packaging=row["packaging"],
            discount=discount,
            tax=tax,
            total=sub - discount + tax + row["delivery"] + row["packaging"],
        )
    total = sum(g["total"] for g in groups.values())
    etas = [g["eta"] for g in groups.values()]
    return {
        "groups": list(groups.values()),
        "total": total,
        "remaining": budget - total,
        "per_person": money(total / people),
        "rating": sum(r["rating"] for r, _, _ in lines) / len(lines),
        "eta": max(etas),
        "arrival_spread": max(etas) - min(etas),
    }


def plan(req, rows, selection, limit, clock=None):
    budget = req.budget or (
        req.per_person_budget * req.people
        if req.per_person_budget and req.people
        else None
    )
    missing = [
        k
        for k, v in (
            ("people", req.people),
            ("budget", budget),
            ("food categories", req.categories),
        )
        if not v
    ]
    if missing:
        return {"question": "Please specify " + ", ".join(missing) + "."}
    if len({c.name.casefold() for c in req.categories}) != len(req.categories):
        raise HTTPException(422, "Duplicate categories")
    clock = clock or datetime.now(timezone.utc)
    rows = [r for r in rows if available(r, req, clock)]
    sections = {}
    choices = []
    for category in req.categories:
        key = category.name.casefold()
        pool = [
            r
            for r in rows
            if key in [t.casefold() for t in r["tags"]] or key in r["name"].casefold()
        ]
        serving_target = req.people * (category.portions_per_guest or Decimal(1))
        opts = [
            (r, max(1, ceil(serving_target / r["servings"])), category.name)
            for r in pool
        ]
        sections[category.name] = [
            {
                "id": str(r["id"]),
                "name": r["name"],
                "restaurant": r["restaurant_name"],
                "price": r["price"],
                "quantity": q,
                "rating": r["rating"],
                "servings": r["servings"],
                "image": r["image"],
                "eta": r["eta"],
            }
            for r, q, _ in opts
        ]
        selected = selection.get(category.name)
        if selected:
            opts = [
                (r, selected.get("quantity") or q, k)
                for r, q, k in opts
                if str(r["id"]) == selected["id"]
                and (selected.get("allow_smaller") or (selected.get("quantity") or q) >= q)
            ]
        if category.budget is not None:
            opts = [line for line in opts if line[0]["price"] * line[1] <= category.budget]
        choices.append(opts + ([None] if category.optional and not selected else []))
    if prod(map(len, choices)) > limit:
        raise HTTPException(
            422,
            "Too many combinations. Narrow the requested categories or lock an item.",
        )
    ranked = {mode: [] for mode in ("value", "balanced", "premium")}
    minimum = None
    for combo in product(*choices):
        lines = [line for line in combo if line]
        if not lines or (
            not req.multiple_restaurants
            and len({r["restaurant_id"] for r, _, _ in lines}) > 1
        ):
            continue
        bill = quote(lines, budget, req.people)
        if bill is None:
            continue
        total, rating = bill["total"], bill["rating"]
        minimum = total if minimum is None else min(minimum, total)
        if total > budget:
            continue
        for mode, score in {
            "value": (total, -rating),
            "balanced": (
                -len(lines),
                total / budget - rating / 5,
                bill["arrival_spread"],
                bill["eta"],
            ),
            "premium": (-rating, -len(lines), total),
        }.items():
            signature = tuple((str(r["id"]), q, k) for r, q, k in lines)
            ranked[mode].append((score, signature, bill))
            ranked[mode].sort(key=lambda option: option[:2])
            del ranked[mode][len(ranked) :]
    used = set()
    winners = {}
    for mode in ("value", "premium", "balanced"):
        if ranked[mode]:
            ranked_cart = next(
                (v for v in ranked[mode] if v[1] not in used), ranked[mode][0]
            )
            used.add(ranked_cart[1])
            winners[mode] = ranked_cart[2]
    result = {
        "sections": sections,
        "carts": winners,
        "minimum_feasible": minimum,
        "budget": budget,
        "appetite": req.appetite,
    }
    if winners:
        result["allocation"] = {
            i["category"]: i["price"] * i["quantity"]
            for g in winners["balanced"]["groups"]
            for i in g["items"]
        }
        result["net_charges"] = winners["balanced"]["total"] - sum(
            result["allocation"].values()
        )
    elif minimum is not None:
        result.update(
            shortfall=minimum - budget,
            suggestion="Increase the budget or remove a category.",
        )
    else:
        result["suggestion"] = (
            "Change the requested categories, portions or delivery window."
        )
    return result
