
import os
import math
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

if not STUDENT_TOKEN:
    raise SystemExit("Set STUDENT_TOKEN first.")

session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {STUDENT_TOKEN}",
    "Accept": "application/json"
})

passed = 0
failed = 0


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

        if response.status_code in expected:
            passed += 1
            print(f"[PASS] {name} ({response.status_code})")
            try:
                return response.json()
            except ValueError:
                return response.text
        else:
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
