
import os
import math
import requests
from datetime import datetime, timedelta, timezone

BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:8000")
STUDENT_TOKEN = os.getenv("STUDENT_TOKEN")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN")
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


def test(name, method, path, expected=(200,), **kwargs):
    global passed, failed
    try:
        response = requests.request(
            method,
            BASE_URL + path,
            headers=session.headers,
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

# 11. Inspect available delivery API routes
try:
    schema = requests.get(
        BASE_URL + "/openapi.json", timeout=20
    ).json()

    delivery_routes = [
        path for path in schema.get("paths", {})
        if "delivery" in path.lower()
        or "notification" in path.lower()
        or "parcel" in path.lower()
    ]

    print("\nAvailable delivery-related routes:")
    for path in delivery_routes:
        print(" ", path)

    passed += 1
    print("[PASS] OpenAPI delivery route discovery")
except Exception as error:
    failed += 1
    print("[FAIL] OpenAPI discovery:", error)

# 12. Admin delivery-person list (optional)
if ADMIN_TOKEN:
    try:
        response = requests.get(
            BASE_URL + "/api/v1/delivery-persons",
            headers={
                "Authorization": f"Bearer {ADMIN_TOKEN}",
                "Accept": "application/json"
            },
            timeout=20
        )

        if response.status_code == 200:
            passed += 1
            print("[PASS] Admin can list delivery persons")
        else:
            failed += 1
            print(
                "[FAIL] Admin delivery-person list:",
                response.status_code,
                response.text[:500]
            )
    except requests.RequestException as error:
        failed += 1
        print("[FAIL] Admin request:", error)
else:
    print("[SKIP] Admin test: ADMIN_TOKEN not provided")

print("\n========== TEST SUMMARY ==========")
print("Passed:", passed)
print("Failed:", failed)
print("==================================")
