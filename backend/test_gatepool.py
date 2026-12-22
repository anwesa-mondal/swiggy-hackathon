"""Universal GatePool test runner. Run from backend with uv run python test_gatepool.py.

With STUDENT_TOKEN configured, exercises the running API and checks its PostgreSQL
rows. Without a token, runs regression tests and a disposable PostgreSQL demo.
Use --local or --live to select explicitly. Live mode creates real demo orders.
"""

import argparse
import math
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import httpx
from dotenv import load_dotenv
import re
import requests
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:8000")
API_PREFIX = os.getenv("API_V1_PREFIX", "/api/v1")
STUDENT_TOKEN = os.getenv("STUDENT_TOKEN")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN")
DRIVER_TOKEN = os.getenv("DRIVER_TOKEN")
COLLEGE_ID = os.getenv("COLLEGE_ID", "campus-01")

ROOT = Path(__file__).resolve().parent


class LiveChecks:
    def __init__(self, client, db, student_token):
        self.client = client
        self.db = db
        self.student = student_token
        self.prefix = os.getenv("API_V1_PREFIX", "/api/v1")
        self.seen = set()
        self.routes = client.get("/openapi.json").raise_for_status().json()["paths"]
        self.failures = []
        self.skipped = []

    def call(self, method, path, token=None, **kwargs):
        url = self.prefix + path if path != "/health" else path
        response = self.client.request(
            method,
            url,
            headers={"Authorization": "Bearer " + (token or self.student)},
            **kwargs,

def test(name, method, path, expected=(200,), token=None, **kwargs):
    global passed, failed
    headers = dict(session.headers)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.request(
            method,
            BASE_URL + path,
            headers=headers,
            timeout=60,
            **kwargs
        )
        if not response.is_success:
            raise RuntimeError(
                f"{method} {url} returned {response.status_code}: {response.text[:350]}"
            )
        for route in self.routes:
            if re.fullmatch(re.sub(r"\{[^}]+\}", r"[^/]+", route), url):
                self.seen.add((method.lower(), route))
        print(f"  PASS {method} {url} [{response.status_code}]")
        return response.json() if response.content else None

    def verify(self, query, args, expected, label):
        value = self.db.execute(query, args).fetchone()
        if value is None or next(iter(value.values())) != expected:
            raise AssertionError("Database mismatch: " + label)
        print("  DB OK", label)

    def section(self, title, fn):
        print("\n" + title)
        try:
            fn()
        except Exception as exc:
            self.failures.append(title)
            print(f"  FAIL {type(exc).__name__}: {exc}")

    def skip(self, reason):
        self.skipped.append(reason)
        print("  SKIP", reason)

    def gatepool(self):
        self.call("GET", "/health")
        profile = self.call("GET", "/students/me")
        self.call(
            "PUT",
            "/students/me",
            json={k: profile[k] for k in ("name", "college_id", "hostel")},
        )
        self.verify(
            "select name from public.students where id=%s",
            (profile["id"],),
            profile["name"],
            "authenticated profile",
        )
        gates = self.call("GET", "/gates", params={"college_id": profile["college_id"]})
        restaurants = self.call("GET", "/restaurants")
        for restaurant in restaurants:
            menu = self.call("GET", f"/restaurants/{restaurant['id']}/menu")
            items = [
                i
                for i in menu
                if i["available"]
                and i["price"] > 0
                and i["price"] * 20 >= restaurant["minimum_order"]
            ]
            if items:
                break
        else:
            raise RuntimeError(
                "No available menu item can satisfy a restaurant minimum"
            )
        item = items[0]
        qty = max(1, math.ceil(restaurant["minimum_order"] / item["price"]))
        self.call(
            "POST",
            "/recommendations",
            json={
                "restaurant_id": restaurant["id"],
                "request": "Plan a meal",
                "budget": item["price"] * qty,
            },
        )
        group = self.call(
            "POST",
            "/groups",
            json={
                "restaurant_id": restaurant["id"],
                "delivery_gate": gates[0]["gate_name"],
                "deadline": (
                    datetime.now(timezone.utc) + timedelta(hours=1)
                ).isoformat(),
            },
        )
        gid = group["id"]
        path = "/groups/" + gid
        self.call("GET", "/groups")
        self.call("GET", path)
        self.call("POST", path + "/join")
        payload = {"group_order_id": gid, "menu_item_id": item["id"], "quantity": qty}
        line = self.call("POST", "/cart/items", json=payload)
        self.call("PATCH", "/cart/items/" + line["id"], json={"quantity": qty})
        self.call("DELETE", "/cart/items/" + line["id"])
        line = self.call("POST", "/cart/items", json=payload)
        self.call("GET", "/cart/" + gid)
        self.verify(
            "select quantity from public.cart_items where id=%s",
            (line["id"],),
            qty,
            "cart quantity",
        )
        self.call("GET", path + "/summary")
        self.call("POST", path + "/checkout")
        self.verify(
            "select status from public.group_orders where id=%s",
            (gid,),
            "ordered",
            "checked-out group",
        )
        delivery = self.call("GET", path + "/delivery")
        route = "/deliveries/" + delivery["id"]
        self.call("GET", route)
        self.call("GET", route + "/history")
        parcels = self.call("GET", route + "/parcels")
        self.call("GET", path + "/charges")
        admin = os.getenv("ADMIN_TOKEN")
        if admin:
            self.call("GET", "/delivery-persons", admin)
            self.call(
                "POST",
                route + "/charges/calculate",
                admin,
                json={"total_delivery_fee": delivery["delivery_fee"]},
            )
        for parcel in parcels:
            self.call("POST", route + "/parcels/" + parcel["id"] + "/regenerate-code")
        notices = self.call("GET", "/notifications")
        for notice in notices:
            if notice.get("group_order_id") == gid:
                self.call("PATCH", "/notifications/" + notice["id"] + "/read")
                break
        driver = os.getenv("DRIVER_TOKEN")
        if admin and driver:
            self.section(
                "Driver fulfilment",
                lambda: self.fulfil(route, delivery, parcels, profile, admin, driver),
            )
        else:
            self.skip("Driver fulfilment needs DRIVER_TOKEN and ADMIN_TOKEN")
        payment = self.call("GET", path + "/payment")
        self.call(
            "POST",
            path + "/payment",
            json={"accepted_total": payment["total"], "success": True},
        )
        self.verify(
            "select amount from campus.group_payments where group_id=%s and account=%s",
            (gid, profile["id"]),
            Decimal(str(payment["total"])),
            "mock contribution payment",
        )

    def fulfil(self, route, delivery, parcels, profile, admin, driver):
        from app.dependencies import get_current_user

        uid = str(get_current_user(driver).id)
        persons = self.call("GET", "/delivery-persons", admin)
        person = next((p for p in persons if p["user_id"] == uid), None)
        if not person:
            person = self.call(
                "POST",
                "/delivery-persons",
                admin,
                json={
                    "user_id": uid,
                    "name": "GatePool demo driver",
                    "phone": os.environ["DEMO_DRIVER_PHONE"],
                    "college_id": profile["college_id"],
                },
            )
        self.call(
            "PATCH",
            "/delivery-persons/me/availability",
            driver,
            json={"is_available": True},
        )
        self.call(
            "POST", route + "/assign", admin, json={"delivery_person_id": person["id"]}
        )
        self.call(
            "POST", route + "/reject", driver, json={"notes": "Demo reassignment"}
        )
        self.call(
            "POST", route + "/assign", admin, json={"delivery_person_id": person["id"]}
        )
        self.call("POST", route + "/accept", driver)
        self.call("GET", "/delivery-persons/me/deliveries", driver)
        self.call(
            "POST", route + "/location", driver, json={"latitude": 0, "longitude": 0}
        )
        self.call("GET", route + "/location")
        for status in ("picked_up", "out_for_delivery", "arrived_at_gate"):
            self.call("PATCH", route + "/status", driver, json={"status": status})
        for parcel in parcels:
            notices = self.call("GET", "/notifications")
            notice = next(
                n
                for n in notices
                if n.get("delivery_id") == delivery["id"] and n["type"] == "parcel_otp"
            )
            code = re.search(r"\b\d{4,12}\b", notice["message"]).group()
            self.call(
                "POST",
                route + "/parcels/" + parcel["id"] + "/verify",
                driver,
                json={"code": code},
            )
        self.verify(
            "select status from public.deliveries where id=%s",
            (delivery["id"],),
            "completed",
            "completed delivery",
        )

    def campus(self):
        from app.dependencies import get_current_user
        from app.services.campus_db import student

        user = get_current_user(self.student)
        account, college = student(user, self.db)
        gate = self.call("GET", "/gates", params={"college_id": college["id"]})[0]
        available = self.db.execute(
            """select m.*,f.tags,f.diet,r.minimum_order,c.* from campus.coverage c
            join public.restaurants r on r.id=c.restaurant join public.menu_items m on m.restaurant_id=r.id
            join campus.food f on f.item=m.id where c.college=%s and m.available and m.price>0 and cardinality(f.tags)>0
            order by r.minimum_order,m.price limit 1""",
            (college["id"],),
        ).fetchone()
        if not available:
            raise RuntimeError(
                "Run scripts.seed_campus for the verified email domain first"
            )
        budget = (
            max(available["price"], available["minimum_order"])
            + available["packaging"]
            + available["delivery"]
        )
        budget = math.ceil(budget * (1 + available["tax_rate"]))
        category = available["tags"][0]
        start = datetime.now(timezone.utc) + timedelta(hours=2)
        pool = self.call(
            "POST",
            "/campus-bids/pools",
            json={
                "gate": gate["id"],
                "cuisine": category,
                "dishes": [available["name"]],
                "diet": available["diet"],
                "budget": budget,
                "starts": start.isoformat(),
                "ends": (start + timedelta(minutes=30)).isoformat(),
                "quantity": 1,
            },
        )
        poolpath = "/campus-bids/pools/" + pool["id"]
        self.call("GET", "/campus-bids/pools")
        self.verify(
            "select quantity from campus.members where pool=%s and account=%s",
            (pool["id"], account),
            1,
            "campus pool membership",
        )

        def auction():
            token = os.getenv("RESTAURANT_TOKEN")
            if not token:
                self.skip("Restaurant bid and payment need RESTAURANT_TOKEN")
                return
            operator = get_current_user(token)
            rid = self.db.execute(
                """select o.restaurant from campus.operators o join campus.coverage c on c.restaurant=o.restaurant
                where c.college=%s and o.account=%s limit 1""",
                (college["id"], operator.id),
            ).fetchone()["restaurant"]
            self.call("GET", "/campus-bids/restaurant/demand", token)
            closes = datetime.now(timezone.utc) + timedelta(
                seconds=int(os.getenv("DEMO_LOCK_SECONDS", "20"))
            )
            bid = self.call(
                "POST",
                poolpath + "/offers",
                token,
                json={
                    "restaurant": str(rid),
                    "capacity": 1,
                    "deadline": closes.isoformat(),
                    "tiers": [{"minimum": 1, "price": str(available["price"])}],
                    "meal": {
                        "name": available["name"],
                        "description": "Demo meal",
                        "images": [],
                        "portions": ["1 serving"],
                        "dietary_information": available["diet"],
                        "original_price": str(available["price"]),
                        "included_charges": {},
                        "preparation_minutes": 1,
                        "delivery": start.isoformat(),
                    },
                },
            )
            self.call("GET", poolpath + "/offers")
            path = "/campus-bids/offers/" + bid["id"]
            self.call("GET", path + "/invite")
            terms = {
                "quantity": 1,
                "maximum": str(available["price"]),
                "accept_terms": True,
            }
            self.call("POST", path + "/lock", json=terms)
            self.call("POST", path + "/cancel")
            lock = self.call("POST", path + "/lock", json=terms)
            self.call("GET", "/campus-bids/me")
            print(
                "  Waiting for the restaurant deadline", closes.isoformat(), flush=True
            )
            time.sleep(
                max(0, (closes - datetime.now(timezone.utc)).total_seconds()) + 0.2
            )
            self.call("POST", path + "/pay")
            self.verify(
                "select amount from campus.meal_payments where commitment=%s",
                (lock["id"],),
                available["price"],
                "paid frozen bid price",
            )
            self.call("GET", "/campus-bids/events")
            self.call("GET", "/campus-bids/restaurant/orders", token)

        self.section("Campus Bids restaurant and payment", auction)
        self.call("DELETE", poolpath + "/membership")
        self.section("Chat to Cart", lambda: self.party(available, budget, gate, start))

    def party(self, item, budget, gate, start):
        session = self.call(
            "POST",
            "/chat-to-cart/sessions",
            json={
                "people": 1,
                "budget": budget,
                "categories": [{"name": item["tags"][0]}],
                "gate": gate["id"],
            },
        )
        sid = session["id"]
        path = "/chat-to-cart/sessions/" + sid
        self.call("GET", path)
        if os.getenv("GEMINI_API_KEY"):
            self.call(
                "POST",
                path + "/messages",
                json={"text": "Keep my plan and budget. There is still one guest."},
            )
        else:
            self.skip("Conversational edit needs GEMINI_API_KEY")
        bill = self.call("GET", path + "/review")
        choice = bill["groups"][0]["items"][0]
        self.call("GET", path + "/swaps", params={"category": choice["category"]})
        self.call(
            "POST",
            path + "/selection",
            json={"category": choice["category"], "item": choice["id"]},
        )
        self.call(
            "POST",
            path + "/share",
            json={
                "mode": "balanced",
                "gate": gate["id"],
                "deadline": start.isoformat(),
            },
        )
        self.call("GET", path + "/shared-review")
        bill = self.call("GET", path + "/review")
        quantities = {
            i["id"]: i["quantity"] for group in bill["groups"] for i in group["items"]
        }
        order = self.call(
            "POST",
            path + "/checkout",
            json={
                "mode": "balanced",
                "accepted_total": bill["payable"],
                "item_quantities": quantities,
                "success": True,
            },
        )
        self.verify(
            "select count(*) from campus.children where parent=%s",
            (order["id"],),
            len(bill["groups"]),
            "restaurant child orders",
        )
        self.call("GET", path + "/tracking")


def main():
    os.chdir(ROOT)
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--live", action="store_true")
    modes.add_argument("--local", action="store_true")
    parser.add_argument(
        "--pg-bin", help="PostgreSQL bin directory for local verification"
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail if any live OpenAPI operation was not exercised",
    )
    args = parser.parse_args()
    if args.local or not (args.live or os.getenv("STUDENT_TOKEN")):
        binary = args.pg_bin or os.getenv("PG_BIN") or shutil.which("initdb")
        if not binary and os.name == "nt":
            root = Path(os.getenv("ProgramFiles", "C:/Program Files")) / "PostgreSQL"
            binary = next(
                iter(sorted(root.glob("*/bin/initdb.exe"), reverse=True)), None
            )
        if not binary:
            parser.error(
                "Local demo needs PostgreSQL binaries. Set --pg-bin or PG_BIN."
            )
        folder = Path(binary)
        if folder.is_file():
            folder = folder.parent
        env = {
            **os.environ,
            "GEMINI_API_KEY": "YOUR_GEMINI_API_KEY",
            "REDIS_URL": "redis://127.0.0.1:1/0?socket_connect_timeout=0.1",
        }
        regress = subprocess.run(
            [sys.executable, "-m", "pytest", "tests", "-q"], env=env
        )
        demo = subprocess.run(
            [sys.executable, "-m", "scripts.demo_campus", "--pg-bin", str(folder)],
            env=env,
        )
        return int(bool(regress.returncode or demo.returncode))
    if not os.getenv("STUDENT_TOKEN"):
        parser.error("--live needs STUDENT_TOKEN for a verified demo student")
    from app.services.campus_db import connection

    with httpx.Client(
        base_url=os.getenv("BASE_URL", "http://127.0.0.1:8000"), timeout=60
    ) as client, connection() as db:
        db.autocommit = True
        checks = LiveChecks(client, db, os.environ["STUDENT_TOKEN"])
        checks.section("GatePool", checks.gatepool)
        checks.section("Campus discovery and cart planning", checks.campus)
        declared = {
            (m, p)
            for p, ops in checks.routes.items()
            for m in ops
            if m in {"get", "post", "patch", "put", "delete"}
        }
        missing = sorted(declared - checks.seen)
        print(
            f"\n{len(checks.seen)} live operations passed. Failed sections: {checks.failures}."
        )
        for method, path in missing:
            print("  UNVERIFIED", method.upper(), path)
        return int(bool(checks.failures or (args.strict and missing)))


if __name__ == "__main__":
    raise SystemExit(main())
            failed += 1
            print(f"[FAIL] {name} ({response.status_code})")
            print(response.text[:1000])
            return None

    except requests.RequestException as error:
        failed += 1
        print(f"[FAIL] {name}: {error}")
        return None


print("\n========== GATEPOOL API TESTS ==========\n")

# 1. Health
test("API health", "GET", "/health")

# 2. Student profile
profile = test("Student profile", "GET", "/api/v1/students/me")

# 3. Gates
gates = test(
    "Get campus gates",
    "GET",
    f"/api/v1/gates?college_id={COLLEGE_ID}"
)

if not gates or not isinstance(gates, list):
    raise SystemExit("Cannot continue: no gates returned.")

gate = gates[0].get("gate_name")
if not gate:
    raise SystemExit("Gate response has no gate_name field.")

print("Selected gate:", gate)

# 4. Restaurants
restaurants = test("Get restaurants", "GET", "/api/v1/restaurants")

if not restaurants or not isinstance(restaurants, list):
    raise SystemExit("Cannot continue: no restaurants returned.")

restaurant = restaurants[0]
restaurant_id = restaurant["id"]
minimum_order = float(restaurant["minimum_order"])

print("Selected restaurant:", restaurant["name"])

# 5. Menu
menu = test(
    "Get restaurant menu",
    "GET",
    f"/api/v1/restaurants/{restaurant_id}/menu"
)

if not menu or not isinstance(menu, list):
    raise SystemExit("Cannot continue: menu is empty.")

available_items = [item for item in menu if item.get("available")]

if not available_items:
    raise SystemExit("No available menu items.")

# Choose an item and quantity that meets the minimum order.
item = available_items[0]
price = float(item["price"])
quantity = max(1, math.ceil(minimum_order / price))

print(f"Selected item: {item['name']}")
print(f"Quantity: {quantity}")
print(f"Expected subtotal: ₹{price * quantity}")

# 6. Create group
deadline = (
    datetime.now(timezone.utc) + timedelta(hours=2)
).isoformat()

group = test(
    "Create group",
    "POST",
    "/api/v1/groups",
    expected=(201,),
    json={
        "restaurant_id": restaurant_id,
        "delivery_gate": gate,
        "deadline": deadline
    }
)

if not isinstance(group, dict) or not group.get("id"):
    raise SystemExit("Cannot continue: group creation failed.")

group_id = group["id"]
print("Group ID:", group_id)

# 7. Add cart item
cart_item = test(
    "Add cart item",
    "POST",
    "/api/v1/cart/items",
    expected=(201,),
    json={
        "group_order_id": group_id,
        "menu_item_id": item["id"],
        "quantity": quantity
    }
)

# 8. Verify cart
cart = test(
    "Get group cart",
    "GET",
    f"/api/v1/cart/{group_id}"
)

if isinstance(cart, list):
    matching = [
        x for x in cart
        if x.get("menu_item_id") == item["id"]
    ]
    if matching and matching[0].get("quantity") == quantity:
        passed += 1
        print("[PASS] Cart item and quantity verified")
    else:
        failed += 1
        print("[FAIL] Cart contents do not match")
else:
    failed += 1
    print("[FAIL] Could not verify cart contents")

# 9. Checkout
checkout = test(
    "Checkout group",
    "POST",
    f"/api/v1/groups/{group_id}/checkout",
    expected=(200,),
    data=""
)

if isinstance(checkout, dict):
    print("\nCheckout response:")
    for key in (
        "status",
        "total_amount",
        "minimum_order",
        "meets_minimum_order",
        "delivery_id",
        "delivery_status"
    ):
        if key in checkout:
            print(f"  {key}: {checkout[key]}")

# 10. Verify group after checkout
test(
    "Get group after checkout",
    "GET",
    f"/api/v1/groups/{group_id}"
)

delivery_id = checkout.get("delivery_id") if isinstance(checkout, dict) else None

# 11. Consolidated Payment & Settlement Flow
init_pay = test(
    "Initiate consolidated group payments",
    "POST",
    f"/api/v1/payments/groups/{group_id}/initiate",
    expected=(200,)
)

# Verify idempotency on repeated initiate
init_pay_2 = test(
    "Initiate payments again (idempotent)",
    "POST",
    f"/api/v1/payments/groups/{group_id}/initiate",
    expected=(200,)
)
if (
    isinstance(init_pay, dict)
    and isinstance(init_pay_2, dict)
    and len(init_pay.get("payments", [])) == len(init_pay_2.get("payments", []))
):
    passed += 1
    print("[PASS] Payment initiation is idempotent")
else:
    failed += 1
    print("[FAIL] Payment initiation count mismatch")

checkout_summary = test(
    "Get group checkout summary",
    "GET",
    f"/api/v1/groups/{group_id}/checkout-summary"
)

payment_id = None
if isinstance(init_pay, dict) and init_pay.get("payments"):
    payment_id = init_pay["payments"][0]["id"]
    test("Get payment detail", "GET", f"/api/v1/payments/{payment_id}")

    verified = test(
        "Verify consolidated payment",
        "POST",
        f"/api/v1/payments/{payment_id}/verify",
        expected=(200,)
    )
    if isinstance(verified, dict) and verified.get("payment_status") == "paid":
        passed += 1
        print(f"[PASS] Payment {payment_id} settled as paid (amount: ₹{verified.get('final_amount')})")
    else:
        failed += 1
        print("[FAIL] Payment was not marked paid")

test("Get student payment history", "GET", "/api/v1/students/me/payment-history")
test("Get student outstanding dues", "GET", "/api/v1/students/me/outstanding-dues")

# 12. Group Delivery, Charges, Parcels & Notifications
group_delivery = test("Get group delivery", "GET", f"/api/v1/groups/{group_id}/delivery")
if isinstance(group_delivery, dict) and not delivery_id:
    delivery_id = group_delivery.get("id")

test("Get group delivery charges", "GET", f"/api/v1/groups/{group_id}/charges")

if delivery_id:
    test("Get delivery status history", "GET", f"/api/v1/deliveries/{delivery_id}/history")
    parcels = test("Get delivery parcels (no OTP leaked)", "GET", f"/api/v1/deliveries/{delivery_id}/parcels")
    if isinstance(parcels, list) and all("verification_code_hash" not in p for p in parcels):
        passed += 1
        print(f"[PASS] Parcel list returned {len(parcels)} parcel(s) without exposing OTP hashes")
    else:
        failed += 1
        print("[FAIL] Parcel list invalid or exposed hash")

notifs = test("Get student notifications", "GET", "/api/v1/notifications")
parcel_otp = None
if isinstance(notifs, list):
    for n in notifs:
        if n.get("type") == "parcel_otp" and n.get("group_order_id") == group_id:
            match = re.search(r"(\d{6})", n.get("message", ""))
            if match:
                parcel_otp = match.group(1)
                break
    if notifs:
        test("Mark first notification read", "PATCH", f"/api/v1/notifications/{notifs[0]['id']}/read")

# 13. Admin delivery-person list & assignment (optional)
active_statuses = {"assigned", "accepted", "picked_up", "out_for_delivery", "arrived_at_gate"}
if ADMIN_TOKEN and DRIVER_TOKEN:
    # Free up stale active test deliveries on the driver from prior runs
    existing_driver_deliveries = requests.get(
        BASE_URL + "/api/v1/delivery-persons/me/deliveries",
        headers={"Authorization": f"Bearer {DRIVER_TOKEN}", "Accept": "application/json"},
        timeout=60,
    )
    if existing_driver_deliveries.status_code == 200:
        for old_d in existing_driver_deliveries.json():
            if old_d.get("id") != delivery_id and old_d.get("status") in active_statuses:
                requests.patch(
                    BASE_URL + f"/api/v1/deliveries/{old_d['id']}/status",
                    headers={"Authorization": f"Bearer {ADMIN_TOKEN}", "Accept": "application/json"},
                    json={"status": "cancelled", "notes": "Cleanup stale test delivery"},
                    timeout=60,
                )

if ADMIN_TOKEN:
    drivers = test(
        "Admin list delivery persons",
        "GET",
        "/api/v1/delivery-persons",
        token=ADMIN_TOKEN
    )
    if (
        delivery_id
        and isinstance(group_delivery, dict)
        and group_delivery.get("status") == "unassigned"
        and isinstance(drivers, list)
        and drivers
    ):
        test(
            "Admin assign delivery person",
            "POST",
            f"/api/v1/deliveries/{delivery_id}/assign",
            token=ADMIN_TOKEN,
            json={"delivery_person_id": drivers[0]["id"]}
        )
else:
    print("[SKIP] Admin test: ADMIN_TOKEN not provided")

# 15. Driver lifecycle, GPS tracking & parcel OTP verification (optional)
if DRIVER_TOKEN and delivery_id:
    test(
        "Driver list assigned deliveries",
        "GET",
        "/api/v1/delivery-persons/me/deliveries",
        token=DRIVER_TOKEN
    )
    test(
        "Driver accept delivery",
        "POST",
        f"/api/v1/deliveries/{delivery_id}/accept",
        token=DRIVER_TOKEN
    )
    test(
        "Driver mark picked_up",
        "PATCH",
        f"/api/v1/deliveries/{delivery_id}/status",
        token=DRIVER_TOKEN,
        json={"status": "picked_up"}
    )
    test(
        "Driver mark out_for_delivery",
        "PATCH",
        f"/api/v1/deliveries/{delivery_id}/status",
        token=DRIVER_TOKEN,
        json={"status": "out_for_delivery"}
    )
    test(
        "Driver submit GPS location",
        "POST",
        f"/api/v1/deliveries/{delivery_id}/location",
        token=DRIVER_TOKEN,
        json={"latitude": 12.9716, "longitude": 77.5946}
    )
    test(
        "Student fetch live delivery location",
        "GET",
        f"/api/v1/deliveries/{delivery_id}/location"
    )
    test(
        "Driver mark arrived_at_gate",
        "PATCH",
        f"/api/v1/deliveries/{delivery_id}/status",
        token=DRIVER_TOKEN,
        json={"status": "arrived_at_gate"}
    )
    if parcel_otp and isinstance(parcels, list) and parcels:
        test(
            "Driver verify student parcel OTP",
            "POST",
            f"/api/v1/deliveries/{delivery_id}/parcels/{parcels[0]['id']}/verify",
            token=DRIVER_TOKEN,
            json={"code": parcel_otp}
        )
else:
    print("[SKIP] Driver lifecycle test: DRIVER_TOKEN not provided")

print("\n========== TEST SUMMARY ==========")
print("Passed:", passed)
print("Failed:", failed)
print("==================================")
