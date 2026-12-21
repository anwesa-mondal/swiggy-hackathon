from concurrent.futures import ThreadPoolExecutor
import re
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.dependencies import get_current_user, get_user_db
from app.main import app
from app.services.delivery_assignment_service import assign_delivery
from app.services.delivery_charge_service import (
    allocate_fee_paise,
    calculate_and_allocate_charges,
)
from tests.test_api import FakeSupabase, _make_tables


def _user(uid: str, role: str | None = None):
    app_meta = {"role": role} if role else {}
    return SimpleNamespace(id=uid, app_metadata=app_meta, user_metadata={})


def _seed_checked_out_group(client, tables, active_user, creator="student-1", member="student-2"):
    active_user["user"] = _user(creator)
    g = client.post(
        "/api/v1/groups",
        json={
            "restaurant_id": "r1",
            "delivery_gate": "Main Gate",
            "deadline": "2026-12-21T22:00:00Z",
        },
    ).json()
    gid = g["id"]

    active_user["user"] = _user(member)
    client.post(f"/api/v1/groups/{gid}/join")
    client.post(
        "/api/v1/cart/items",
        json={"group_order_id": gid, "menu_item_id": "m2", "quantity": 1},
    )

    active_user["user"] = _user(creator)
    client.post(
        "/api/v1/cart/items",
        json={"group_order_id": gid, "menu_item_id": "m1", "quantity": 1},
    )
    checkout = client.post(f"/api/v1/groups/{gid}/checkout")
    assert checkout.status_code == 200
    return gid, checkout.json()["delivery_id"]


def test_create_delivery_person_requires_admin():
    tables = _make_tables()
    fake_db = FakeSupabase(tables)
    active_user = {"user": _user("student-1")}

    app.dependency_overrides[get_current_user] = lambda: active_user["user"]
    app.dependency_overrides[get_user_db] = lambda: fake_db

    try:
        with TestClient(app) as client:
            forbidden = client.post(
                "/api/v1/delivery-persons",
                json={
                    "user_id": "driver-1",
                    "name": "Ravi",
                    "phone": "9999999999",
                    "college_id": "campus-01",
                },
            )
            assert forbidden.status_code == 403

            active_user["user"] = _user("admin-1", role="admin")
            ok = client.post(
                "/api/v1/delivery-persons",
                json={
                    "user_id": "driver-1",
                    "name": "Ravi",
                    "phone": "9999999999",
                    "college_id": "campus-01",
                },
            )
            assert ok.status_code == 201
            assert ok.json()["name"] == "Ravi"

            listed = client.get("/api/v1/delivery-persons")
            assert listed.status_code == 200
            assert len(listed.json()) == 1
    finally:
        app.dependency_overrides.clear()


def test_unavailable_person_not_assigned_and_concurrent_workload_limit():
    tables = _make_tables()
    fake_db = FakeSupabase(tables)
    tables["delivery_persons"].append(
        {
            "id": "dp-unavail",
            "user_id": "u-unavail",
            "name": "Unavailable",
            "phone": "1111111111",
            "college_id": "campus-01",
            "is_available": False,
            "is_active": True,
        }
    )
    tables["delivery_persons"].append(
        {
            "id": "dp-1",
            "user_id": "driver-1",
            "name": "Ravi",
            "phone": "9999999999",
            "college_id": "campus-01",
            "is_available": True,
            "is_active": True,
        }
    )

    # Create 4 unassigned deliveries; default limit is 2
    for idx in range(4):
        tables["deliveries"].append(
            {
                "id": f"del-{idx}",
                "group_order_id": f"grp-{idx}",
                "delivery_person_id": None,
                "pickup_location": "Spice Junction",
                "delivery_gate": "Main Gate",
                "status": "unassigned",
                "delivery_fee": 60.0,
            }
        )
        tables["group_orders"].append(
            {"id": f"grp-{idx}", "creator_id": "student-1", "restaurant_id": "r1"}
        )

    def _try_assign(did: str):
        return assign_delivery(
            db=fake_db, delivery_id=did, actor_user_id="admin-1", is_auto=True
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_try_assign, [f"del-{i}" for i in range(4)]))

    assigned = [r for r in results if r["status"] == "assigned"]
    unassigned = [r for r in results if r["status"] == "unassigned"]
    assert len(assigned) == 2
    assert len(unassigned) == 2
    assert all(r["delivery_person_id"] == "dp-1" for r in assigned)


def test_accept_reject_status_transitions_and_history():
    tables = _make_tables()
    fake_db = FakeSupabase(tables)
    tables["delivery_persons"].append(
        {
            "id": "dp-1",
            "user_id": "driver-1",
            "name": "Ravi",
            "phone": "9999999999",
            "college_id": "campus-01",
            "is_available": True,
            "is_active": True,
        }
    )
    active_user = {"user": _user("student-1")}
    app.dependency_overrides[get_current_user] = lambda: active_user["user"]
    app.dependency_overrides[get_user_db] = lambda: fake_db

    try:
        with TestClient(app) as client:
            gid, did = _seed_checked_out_group(client, tables, active_user)

            # Student cannot accept or update status
            active_user["user"] = _user("student-1")
            assert client.post(f"/api/v1/deliveries/{did}/accept").status_code == 403
            assert (
                client.patch(
                    f"/api/v1/deliveries/{did}/status", json={"status": "picked_up"}
                ).status_code
                == 403
            )

            # Driver rejects -> admin reassigns -> driver accepts -> invalid skip rejected
            active_user["user"] = _user("driver-1")
            rej = client.post(
                f"/api/v1/deliveries/{did}/reject", json={"notes": "Flat tire"}
            )
            assert rej.status_code == 200
            assert rej.json()["status"] == "rejected"

            active_user["user"] = _user("admin-1", role="admin")
            reassigned = client.post(
                f"/api/v1/deliveries/{did}/assign",
                json={"delivery_person_id": "dp-1"},
            )
            assert reassigned.status_code == 200
            assert reassigned.json()["status"] == "assigned"

            active_user["user"] = _user("driver-1")
            assert client.post(f"/api/v1/deliveries/{did}/accept").status_code == 200

            # Invalid transition: accepted -> arrived_at_gate (skipping picked_up)
            bad = client.patch(
                f"/api/v1/deliveries/{did}/status",
                json={"status": "arrived_at_gate"},
            )
            assert bad.status_code == 400

            assert (
                client.patch(
                    f"/api/v1/deliveries/{did}/status", json={"status": "picked_up"}
                ).status_code
                == 200
            )
            assert (
                client.patch(
                    f"/api/v1/deliveries/{did}/status",
                    json={"status": "out_for_delivery"},
                ).status_code
                == 200
            )
            assert (
                client.patch(
                    f"/api/v1/deliveries/{did}/status",
                    json={"status": "arrived_at_gate"},
                ).status_code
                == 200
            )

            hist = client.get(f"/api/v1/deliveries/{did}/history")
            assert hist.status_code == 200
            statuses = [h["new_status"] for h in hist.json()]
            assert statuses == [
                "unassigned",
                "assigned",
                "rejected",
                "assigned",
                "accepted",
                "picked_up",
                "out_for_delivery",
                "arrived_at_gate",
            ]
    finally:
        app.dependency_overrides.clear()


def test_location_tracking_access_and_authorization():
    tables = _make_tables()
    fake_db = FakeSupabase(tables)
    tables["delivery_persons"].append(
        {
            "id": "dp-1",
            "user_id": "driver-1",
            "name": "Ravi",
            "phone": "9999999999",
            "college_id": "campus-01",
            "is_available": True,
            "is_active": True,
        }
    )
    active_user = {"user": _user("student-1")}
    app.dependency_overrides[get_current_user] = lambda: active_user["user"]
    app.dependency_overrides[get_user_db] = lambda: fake_db

    try:
        with TestClient(app) as client:
            gid, did = _seed_checked_out_group(client, tables, active_user)

            # Student cannot post location
            active_user["user"] = _user("student-1")
            assert (
                client.post(
                    f"/api/v1/deliveries/{did}/location",
                    json={"latitude": 12.9716, "longitude": 77.5946},
                ).status_code
                == 403
            )

            # Assigned driver posts location
            active_user["user"] = _user("driver-1")
            loc_res = client.post(
                f"/api/v1/deliveries/{did}/location",
                json={"latitude": 12.9716, "longitude": 77.5946},
            )
            assert loc_res.status_code == 200

            # Rate limit blocks immediate second update
            rate_limited = client.post(
                f"/api/v1/deliveries/{did}/location",
                json={"latitude": 12.9720, "longitude": 77.5950},
            )
            assert rate_limited.status_code == 400

            # Group member can read location
            active_user["user"] = _user("student-2")
            get_loc = client.get(f"/api/v1/deliveries/{did}/location")
            assert get_loc.status_code == 200
            assert get_loc.json()["latitude"] == 12.9716

            # Unrelated student is forbidden
            active_user["user"] = _user("stranger-99")
            assert client.get(f"/api/v1/deliveries/{did}/location").status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_parcel_otp_verification_replay_protection_and_auto_complete():
    tables = _make_tables()
    fake_db = FakeSupabase(tables)
    tables["delivery_persons"].append(
        {
            "id": "dp-1",
            "user_id": "driver-1",
            "name": "Ravi",
            "phone": "9999999999",
            "college_id": "campus-01",
            "is_available": True,
            "is_active": True,
        }
    )
    active_user = {"user": _user("student-1")}
    app.dependency_overrides[get_current_user] = lambda: active_user["user"]
    app.dependency_overrides[get_user_db] = lambda: fake_db

    try:
        with TestClient(app) as client:
            gid, did = _seed_checked_out_group(client, tables, active_user)

            # Advance delivery to arrived_at_gate
            active_user["user"] = _user("driver-1")
            client.post(f"/api/v1/deliveries/{did}/accept")
            client.patch(f"/api/v1/deliveries/{did}/status", json={"status": "picked_up"})
            client.patch(
                f"/api/v1/deliveries/{did}/status", json={"status": "out_for_delivery"}
            )
            client.patch(
                f"/api/v1/deliveries/{did}/status", json={"status": "arrived_at_gate"}
            )

            # Parcels endpoint does NOT expose OTPs
            parcels = client.get(f"/api/v1/deliveries/{did}/parcels").json()
            assert len(parcels) == 2
            assert all("verification_code_hash" not in p for p in parcels)

            # Extract each student's private OTP from their notifications
            otp_by_student = {}
            for sid in ("student-1", "student-2"):
                active_user["user"] = _user(sid)
                notifs = client.get("/api/v1/notifications").json()
                otp_notifs = [n for n in notifs if n["type"] == "parcel_otp"]
                assert len(otp_notifs) == 1
                match = re.search(r"(\d{6})", otp_notifs[0]["message"])
                assert match
                otp_by_student[sid] = match.group(1)

            # Driver tries student-1's OTP on student-2's parcel -> rejected
            active_user["user"] = _user("driver-1")
            p1 = next(p for p in parcels if p["student_id"] == "student-1")
            p2 = next(p for p in parcels if p["student_id"] == "student-2")

            wrong = client.post(
                f"/api/v1/deliveries/{did}/parcels/{p2['id']}/verify",
                json={"code": otp_by_student["student-1"]},
            )
            assert wrong.status_code == 400

            # Verify p1 with correct OTP
            v1 = client.post(
                f"/api/v1/deliveries/{did}/parcels/{p1['id']}/verify",
                json={"code": otp_by_student["student-1"]},
            )
            assert v1.status_code == 200
            assert v1.json()["collection_status"] == "collected"

            # Duplicate/replay collection blocked
            dup = client.post(
                f"/api/v1/deliveries/{did}/parcels/{p1['id']}/verify",
                json={"code": otp_by_student["student-1"]},
            )
            assert dup.status_code == 400

            # Verify p2 -> delivery automatically becomes completed
            v2 = client.post(
                f"/api/v1/deliveries/{did}/parcels/{p2['id']}/verify",
                json={"code": otp_by_student["student-2"]},
            )
            assert v2.status_code == 200

            active_user["user"] = _user("student-1")
            deliv = client.get(f"/api/v1/groups/{gid}/delivery").json()
            assert deliv["status"] == "completed"
    finally:
        app.dependency_overrides.clear()


def test_delivery_charge_allocation_equal_proportional_and_rounding():
    # Equal split with indivisible remainder: ₹100.00 (10000 paise) / 3
    eq = allocate_fee_paise({"a": 1000, "b": 2000, "c": 3000}, 10000, "equal")
    assert sum(eq.values()) == 10000
    assert sorted(eq.values()) == [3333, 3333, 3334]

    # Proportional split from spec: A=200, B=100, C=300, total fee=60 -> 20, 10, 30
    prop = allocate_fee_paise({"a": 20000, "b": 10000, "c": 30000}, 6000, "proportional")
    assert prop == {"a": 2000, "b": 1000, "c": 3000}
    assert sum(prop.values()) == 6000

    # Rounding edge case: proportional split with indivisible remainder
    prop_rem = allocate_fee_paise({"a": 10000, "b": 10000, "c": 10000}, 10000, "proportional")
    assert sum(prop_rem.values()) == 10000


def test_notifications_mark_read_and_group_charges_endpoint():
    tables = _make_tables()
    fake_db = FakeSupabase(tables)
    active_user = {"user": _user("student-1")}
    app.dependency_overrides[get_current_user] = lambda: active_user["user"]
    app.dependency_overrides[get_user_db] = lambda: fake_db

    try:
        with TestClient(app) as client:
            gid, did = _seed_checked_out_group(client, tables, active_user)

            charges = client.get(f"/api/v1/groups/{gid}/charges")
            assert charges.status_code == 200
            body = charges.json()
            assert body["total_delivery_fee"] == 60.0
            assert round(sum(b["delivery_fee_share"] for b in body["breakdown"]), 2) == 60.0

            # Recalculating with equal split updates contributions without double-counting
            active_user["user"] = _user("admin-1", role="admin")
            recalc = client.post(
                f"/api/v1/deliveries/{did}/charges/calculate",
                json={"total_delivery_fee": 50.0, "allocation_method": "equal"},
            )
            assert recalc.status_code == 200
            assert all(b["delivery_fee_share"] == 25.0 for b in recalc.json()["breakdown"])

            # Notifications read & mark as read
            active_user["user"] = _user("student-1")
            notifs = client.get("/api/v1/notifications").json()
            assert len(notifs) >= 1
            nid = notifs[0]["id"]
            marked = client.patch(f"/api/v1/notifications/{nid}/read")
            assert marked.status_code == 200
            assert marked.json()["is_read"] is True
    finally:
        app.dependency_overrides.clear()
