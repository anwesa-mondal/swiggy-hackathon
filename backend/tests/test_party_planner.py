from datetime import time
from decimal import Decimal
from uuid import uuid4

from app.services.party_planner import Requirements, plan


def menu(name, category, price, restaurant):
    return dict(
        id=uuid4(),
        name=name,
        tags=[category],
        price=Decimal(price),
        restaurant_id=restaurant,
        restaurant_name="Demo",
        minimum_order=0,
        opens=time.min,
        closes=time.min,
        timezone="UTC",
        eta=25,
        diet="vegetarian",
        allergens=[],
        servings=1,
        image=None,
        rating=Decimal("4.5"),
        delivery=Decimal(20),
        packaging=Decimal(5),
        tax_rate=Decimal("0.05"),
        coupon_min=Decimal(100),
        discount=Decimal(10),
    )


def test_impossible_budget_uses_joint_restaurant_coupon_and_fees():
    rid = uuid4()
    rows = [menu("A", "rice", "50", rid), menu("B", "pasta", "50", rid)]
    req = Requirements(
        people=2, budget=100, categories=[{"name": "rice", "portions_per_guest": 0.5}, {"name": "pasta", "portions_per_guest": 0.5}]
    )
    result = plan(req, rows, {}, 100)
    assert not result["carts"]
    assert result["minimum_feasible"] == Decimal("119.50")
    assert result["shortfall"] == Decimal("19.50")


def test_locked_items_preserve_dietary_constraints_and_servings():
    row = menu("A", "rice", "50", uuid4())
    req = Requirements(
        people=2, budget=500, categories=[{"name": "rice"}], allergies=["soy"]
    )
    assert not plan(req, [row], {"rice": {"id": str(row["id"]), "quantity": 1}}, 10)[
        "carts"
    ]
    row["allergens"] = ["soy"]
    assert not plan(req, [row], {}, 10)["carts"]


def test_missing_budget_and_distinct_modes():
    req = Requirements(people=1, categories=[{"name": "rice"}])
    rows = [menu(str(i), "rice", str(i), uuid4()) for i in (30, 45, 60)]
    assert "budget" in plan(req, rows, {}, 10)["question"]
    req.budget = Decimal(200)
    carts = plan(req, rows, {}, 10)["carts"]
    assert len({cart["total"] for cart in carts.values()}) == 3

def test_party_with_cake_budget_and_manual_pizza_edits():
    rid = uuid4()
    pizza = dict(menu("Pizza", "pizza", "250", rid), servings=3)
    cake = dict(menu("Cake", "cake", "500", rid), servings=6)
    req = Requirements(people=5, budget=2000, categories=[{"name": "pizza", "budget": 1500}, {"name": "cake", "budget": 500}])
    def cart(quantity=None):
        selected = {"pizza": {"id": str(pizza["id"]), "quantity": quantity, "allow_smaller": True}} if quantity else {}
        return plan(req, [pizza, cake], selected, 100)["carts"]
    assert [i["quantity"] for i in cart()["balanced"]["groups"][0]["items"]] == [2, 1]
    assert cart(3)["balanced"]["total"] > cart()["balanced"]["total"]
    assert cart(1)["balanced"]["groups"][0]["items"][0]["quantity"] == 1
    assert not cart(7)
