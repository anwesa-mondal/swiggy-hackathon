import os
import re
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("BASE_URL", "http://127.0.0.1:8000")
STUDENT_TOKEN = os.getenv("STUDENT_TOKEN")
STUDENT2_TOKEN = os.getenv("STUDENT2_TOKEN")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN")
DRIVER_TOKEN = os.getenv("DRIVER_TOKEN")
COLLEGE_ID = os.getenv("COLLEGE_ID", "campus-01")

if not STUDENT_TOKEN:
    raise SystemExit("Set STUDENT_TOKEN first.")


def call(method: str, path: str, token: str, expected=(200,), **kwargs):
    res = requests.request(
        method,
        BASE_URL + path,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
        timeout=60,
        **kwargs,
    )
    if res.status_code not in expected:
        raise RuntimeError(f"{method} {path} failed ({res.status_code}): {res.text}")
    return res.json() if res.text else None


def extract_parcel_otp(token: str, group_id: str) -> str | None:
    notifs = call("GET", "/api/v1/notifications", token)
    for n in notifs:
        if n.get("type") == "parcel_otp" and n.get("group_order_id") == group_id:
            match = re.search(r"(\d{6})", n.get("message", ""))
            if match:
                return match.group(1)
    return None


def main() -> None:
    print("\n========== MULTI-ORDER GROUP SIMULATION ==========\n")

    gates = call("GET", f"/api/v1/gates?college_id={COLLEGE_ID}", STUDENT_TOKEN)
    restaurants = call("GET", "/api/v1/restaurants", STUDENT_TOKEN)
    restaurant = restaurants[0]
    menu = call("GET", f"/api/v1/restaurants/{restaurant['id']}/menu", STUDENT_TOKEN)
    available = [m for m in menu if m.get("available")]
    if len(available) < 2:
        raise SystemExit("Need at least 2 available menu items to simulate multiple orders.")

    item_1, item_2 = available[0], available[1]
    deadline = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()

    # 1. Student 1 creates the group and adds item_1 (qty 2)
    group = call(
        "POST",
        "/api/v1/groups",
        STUDENT_TOKEN,
        expected=(201,),
        json={
            "restaurant_id": restaurant["id"],
            "delivery_gate": gates[0]["gate_name"],
            "deadline": deadline,
        },
    )
    group_id = group["id"]
    print(f"[1] Group created: {group_id} ({restaurant['name']} -> {gates[0]['gate_name']})")

    c1 = call(
        "POST",
        "/api/v1/cart/items",
        STUDENT_TOKEN,
        expected=(201,),
        json={"group_order_id": group_id, "menu_item_id": item_1["id"], "quantity": 2},
    )
    print(f"[2] Student 1 added 2x {item_1['name']} (INR {float(item_1['price']) * 2:.2f})")

    # 2. Student 2 joins and adds item_2 (qty 1) — or Student 1 adds a 2nd item if STUDENT2_TOKEN omitted
    if STUDENT2_TOKEN:
        call("POST", f"/api/v1/groups/{group_id}/join", STUDENT2_TOKEN)
        call(
            "POST",
            "/api/v1/cart/items",
            STUDENT2_TOKEN,
            expected=(201,),
            json={"group_order_id": group_id, "menu_item_id": item_2["id"], "quantity": 1},
        )
        print(f"[3] Student 2 joined & added 1x {item_2['name']} (INR {float(item_2['price']):.2f})")
    else:
        call(
            "POST",
            "/api/v1/cart/items",
            STUDENT_TOKEN,
            expected=(201,),
            json={"group_order_id": group_id, "menu_item_id": item_2["id"], "quantity": 1},
        )
        print(f"[3] Student 1 added 2nd order item: 1x {item_2['name']} (set STUDENT2_TOKEN for 2-student split)")

    shared_cart = call("GET", f"/api/v1/cart/{group_id}", STUDENT_TOKEN)
    print(f"[4] Shared cart now has {len(shared_cart)} line items")

    # 3. Checkout & initiate consolidated payments
    checkout = call("POST", f"/api/v1/groups/{group_id}/checkout", STUDENT_TOKEN)
    delivery_id = checkout["delivery_id"]
    print(f"[5] Checked out group -> delivery_id={delivery_id}, total=INR {checkout['total_amount']}")

    init_pay = call("POST", f"/api/v1/payments/groups/{group_id}/initiate", STUDENT_TOKEN)
    print("[6] Consolidated payment requests:")
    for p in init_pay["payments"]:
        print(
            f"    student={p['student_id']} | food={p['food_subtotal']} "
            f"+ delivery={p['delivery_charge']} - discount={p['discount_amount']} "
            f"+ dues={p['outstanding_dues']} = FINAL INR {p['final_amount']}"
        )

    # 4. Each student ensures profile exists and verifies their own consolidated payment
    student_tokens_by_id = {}
    s1_profile = call(
        "PUT",
        "/api/v1/students/me",
        STUDENT_TOKEN,
        json={"name": "Student One", "college_id": COLLEGE_ID, "hostel": "Hostel 1"},
    )
    student_tokens_by_id[s1_profile["id"]] = STUDENT_TOKEN
    if STUDENT2_TOKEN:
        s2_profile = call(
            "PUT",
            "/api/v1/students/me",
            STUDENT2_TOKEN,
            json={"name": "Student Two", "college_id": COLLEGE_ID, "hostel": "Hostel 2"},
        )
        student_tokens_by_id[s2_profile["id"]] = STUDENT2_TOKEN

    for p in init_pay["payments"]:
        tok = student_tokens_by_id.get(p["student_id"], STUDENT_TOKEN)
        verified = call("POST", f"/api/v1/payments/{p['id']}/verify", tok)
        print(f"[7] Verified payment {p['id']} -> {verified['payment_status']}")

    charges = call("GET", f"/api/v1/groups/{group_id}/charges", STUDENT_TOKEN)
    print(
        f"[8] Delivery charges ({charges['allocation_method']}): "
        f"total=INR {charges['total_delivery_fee']}"
    )

    # 5. Optional Admin + Driver delivery & multi-parcel OTP verification
    if ADMIN_TOKEN and DRIVER_TOKEN:
        active_statuses = {"assigned", "accepted", "picked_up", "out_for_delivery", "arrived_at_gate"}
        existing = call("GET", "/api/v1/delivery-persons/me/deliveries", DRIVER_TOKEN)
        for d in existing:
            if d["id"] != delivery_id and d["status"] in active_statuses:
                call(
                    "PATCH",
                    f"/api/v1/deliveries/{d['id']}/status",
                    ADMIN_TOKEN,
                    json={"status": "cancelled", "notes": "Cleanup prior simulation"},
                )

        deliv = call("GET", f"/api/v1/groups/{group_id}/delivery", STUDENT_TOKEN)
        if deliv["status"] == "unassigned":
            drivers = call("GET", "/api/v1/delivery-persons", ADMIN_TOKEN)
            call(
                "POST",
                f"/api/v1/deliveries/{delivery_id}/assign",
                ADMIN_TOKEN,
                json={"delivery_person_id": drivers[0]["id"]},
            )
            print(f"[9] Admin assigned driver {drivers[0]['name']}")

        call("POST", f"/api/v1/deliveries/{delivery_id}/accept", DRIVER_TOKEN)
        call("PATCH", f"/api/v1/deliveries/{delivery_id}/status", DRIVER_TOKEN, json={"status": "picked_up"})
        call("PATCH", f"/api/v1/deliveries/{delivery_id}/status", DRIVER_TOKEN, json={"status": "out_for_delivery"})
        call(
            "POST",
            f"/api/v1/deliveries/{delivery_id}/location",
            DRIVER_TOKEN,
            json={"latitude": 12.9716, "longitude": 77.5946},
        )
        call("PATCH", f"/api/v1/deliveries/{delivery_id}/status", DRIVER_TOKEN, json={"status": "arrived_at_gate"})
        print("[10] Driver arrived at gate")

        parcels = call("GET", f"/api/v1/deliveries/{delivery_id}/parcels", DRIVER_TOKEN)
        for parcel in parcels:
            tok = student_tokens_by_id.get(parcel["student_id"], STUDENT_TOKEN)
            otp = extract_parcel_otp(tok, group_id)
            if otp:
                verified_parcel = call(
                    "POST",
                    f"/api/v1/deliveries/{delivery_id}/parcels/{parcel['id']}/verify",
                    DRIVER_TOKEN,
                    json={"code": otp},
                )
                print(
                    f"[11] Verified parcel {parcel['id']} (student={parcel['student_id']}) "
                    f"-> {verified_parcel['collection_status']}"
                )

        final_deliv = call("GET", f"/api/v1/groups/{group_id}/delivery", STUDENT_TOKEN)
        print(f"[12] Final delivery status: {final_deliv['status']}")
    else:
        print("[SKIP] Set ADMIN_TOKEN and DRIVER_TOKEN to simulate full driver delivery & multi-parcel OTPs.")

    print("\n========== SIMULATION COMPLETE ==========\n")


if __name__ == "__main__":
    main()
