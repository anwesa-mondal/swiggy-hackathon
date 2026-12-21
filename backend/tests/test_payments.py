from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.dependencies import get_current_user, get_user_db
from app.integrations.supabase import get_supabase
from app.main import app
from app.services.payment_service import MockPaymentProvider
from tests.test_api import FakeSupabase, _make_tables


def _user(uid: str, role: str | None = None):
    app_meta = {"role": role} if role else {}
    return SimpleNamespace(id=uid, app_metadata=app_meta, user_metadata={})


def _make_payment_tables():
    tables = _make_tables()
    tables["cancellation_dues"] = []
    tables["group_discounts"] = []
    tables["payments"] = []
    tables["payment_transactions"] = []
    return tables


def _setup_closed_group(tables):
    tables["group_orders"].append(
        {
            "id": "g-pay-1",
            "creator_id": "student-1",
            "restaurant_id": "r1",
            "delivery_gate": "Main Gate",
            "deadline": "2026-12-22T22:00:00Z",
            "status": "ordered",
        }
    )
    tables["group_members"].extend(
        [
            {"id": "gm-1", "group_order_id": "g-pay-1", "student_id": "student-1", "confirmation_status": "confirmed"},
            {"id": "gm-2", "group_order_id": "g-pay-1", "student_id": "student-2", "confirmation_status": "confirmed"},
            {"id": "gm-3", "group_order_id": "g-pay-1", "student_id": "student-3", "confirmation_status": "unconfirmed"},
            {"id": "gm-4", "group_order_id": "g-pay-1", "student_id": "student-4", "confirmation_status": "cancelled"},
        ]
    )
    # m1 = 180.0, m2 = 45.0
    tables["cart_items"].extend(
        [
            {"id": "ci-1", "group_order_id": "g-pay-1", "student_id": "student-1", "menu_item_id": "m1", "quantity": 1},
            {"id": "ci-2", "group_order_id": "g-pay-1", "student_id": "student-2", "menu_item_id": "m2", "quantity": 2},
            {"id": "ci-3", "group_order_id": "g-pay-1", "student_id": "student-3", "menu_item_id": "m2", "quantity": 1},
        ]
    )
    # Finalized delivery & equal 60.00 fee (30.00 each for 2 confirmed participants)
    tables["deliveries"].append(
        {
            "id": "del-pay-1",
            "group_order_id": "g-pay-1",
            "delivery_person_id": None,
            "pickup_location": "Spice Junction",
            "delivery_gate": "Main Gate",
            "status": "unassigned",
            "delivery_fee": 60.0,
        }
    )
    tables["delivery_charges"].append(
        {
            "id": "dc-1",
            "delivery_id": "del-pay-1",
            "group_order_id": "g-pay-1",
            "total_delivery_fee": 60.0,
            "allocation_method": "equal",
        }
    )
    # Discount of 20.00 for student-1
    tables["group_discounts"].append(
        {"id": "disc-1", "group_order_id": "g-pay-1", "student_id": "student-1", "discount_amount": "20.00"}
    )
    # Outstanding cancellation due of 25.00 for student-1
    tables["cancellation_dues"].append(
        {
            "id": "due-1",
            "student_id": "student-1",
            "source_group_order_id": "old-g",
            "amount": "25.00",
            "reason": "Late cancellation",
            "status": "outstanding",
        }
    )


def test_initiate_payments_confirmed_only_itemized_and_idempotent():
    tables = _make_payment_tables()
    _setup_closed_group(tables)
    fake_db = FakeSupabase(tables)

    app.dependency_overrides[get_current_user] = lambda: _user("student-1")
    app.dependency_overrides[get_user_db] = lambda: fake_db

    try:
        with TestClient(app) as client:
            res = client.post("/api/v1/payments/groups/g-pay-1/initiate")
            assert res.status_code == 200
            body = res.json()

            # Only confirmed participants (student-1 & student-2); unconfirmed/cancelled excluded
            assert len(body["payments"]) == 2
            by_student = {p["student_id"]: p for p in body["payments"]}
            assert set(by_student.keys()) == {"student-1", "student-2"}

            # student-1: 180.00 + 30.00 - 20.00 + 25.00 = 215.00
            p1 = by_student["student-1"]
            assert Decimal(str(p1["food_subtotal"])) == Decimal("180.00")
            assert Decimal(str(p1["delivery_charge"])) == Decimal("30.00")
            assert Decimal(str(p1["discount_amount"])) == Decimal("20.00")
            assert Decimal(str(p1["outstanding_dues"])) == Decimal("25.00")
            assert Decimal(str(p1["final_amount"])) == Decimal("215.00")

            # student-2: 90.00 + 30.00 - 0.00 + 0.00 = 120.00
            p2 = by_student["student-2"]
            assert Decimal(str(p2["food_subtotal"])) == Decimal("90.00")
            assert Decimal(str(p2["delivery_charge"])) == Decimal("30.00")
            assert Decimal(str(p2["final_amount"])) == Decimal("120.00")

            # Repeated initiate does not generate duplicate payments
            res2 = client.post("/api/v1/payments/groups/g-pay-1/initiate")
            assert res2.status_code == 200
            assert len(tables["payments"]) == 2

            # Student history & outstanding dues endpoints
            dues = client.get("/api/v1/students/me/outstanding-dues")
            assert dues.status_code == 200
            assert len(dues.json()) == 1
            hist = client.get("/api/v1/students/me/payment-history")
            assert hist.status_code == 200
            assert len(hist.json()) == 1
    finally:
        app.dependency_overrides.clear()


def test_successful_and_failed_payment_dues_settlement_and_parcel_trigger():
    tables = _make_payment_tables()
    _setup_closed_group(tables)
    tables["cancellation_dues"].append(
        {
            "id": "due-2",
            "student_id": "student-2",
            "source_group_order_id": "old-g2",
            "amount": "15.00",
            "reason": "Previous cancellation",
            "status": "outstanding",
        }
    )
    fake_db = FakeSupabase(tables)
    active_user = {"user": _user("student-1")}
    provider = MockPaymentProvider()

    app.dependency_overrides[get_current_user] = lambda: active_user["user"]
    app.dependency_overrides[get_user_db] = lambda: fake_db
    app.dependency_overrides[get_supabase] = lambda: fake_db

    try:
        with TestClient(app) as client:
            summary = client.post("/api/v1/payments/groups/g-pay-1/initiate").json()
            by_student = {p["student_id"]: p for p in summary["payments"]}
            p1_id = by_student["student-1"]["id"]
            p2_id = by_student["student-2"]["id"]

            # student-2 payment fails via webhook -> due-2 remains outstanding, no parcel created
            fail_payload = json.dumps(
                {
                    "payment_id": p2_id,
                    "provider_reference": "fail_ref_2",
                    "status": "failed",
                }
            ).encode("utf-8")
            fail_sig = provider.sign_webhook_payload(fail_payload)
            fail_res = client.post(
                "/api/v1/payments/webhook",
                content=fail_payload,
                headers={"X-GatePool-Signature": fail_sig, "Content-Type": "application/json"},
            )
            assert fail_res.status_code == 200
            assert fail_res.json()["payment_status"] == "failed"
            due2 = next(d for d in tables["cancellation_dues"] if d["id"] == "due-2")
            assert due2["status"] == "outstanding"
            assert len(tables["delivery_parcels"]) == 0

            # student-1 verifies payment -> succeeds, settles due-1, creates parcel & OTP
            v1 = client.post(f"/api/v1/payments/{p1_id}/verify")
            assert v1.status_code == 200
            assert v1.json()["payment_status"] == "paid"
            due1 = next(d for d in tables["cancellation_dues"] if d["id"] == "due-1")
            assert due1["status"] == "settled"
            assert due1["settled_payment_id"] == p1_id
            assert len(tables["delivery_parcels"]) == 1
            assert tables["delivery_parcels"][0]["student_id"] == "student-1"

            # Repeated webhook callback for already-paid p1 -> idempotent, no duplicate parcel/settlement
            paid_payload = json.dumps(
                {
                    "payment_id": p1_id,
                    "provider_reference": "ok_ref_1",
                    "status": "paid",
                }
            ).encode("utf-8")
            paid_sig = provider.sign_webhook_payload(paid_payload)
            dup_cb = client.post(
                "/api/v1/payments/webhook",
                content=paid_payload,
                headers={"X-GatePool-Signature": paid_sig, "Content-Type": "application/json"},
            )
            assert dup_cb.status_code == 200
            assert len(tables["delivery_parcels"]) == 1
            settled_txs = [
                t for t in tables["payment_transactions"]
                if t["payment_id"] == p1_id and t["event_type"] == "payment_settled"
            ]
            assert len(settled_txs) == 1

            # Invalid webhook signature rejected
            bad_cb = client.post(
                "/api/v1/payments/webhook",
                content=paid_payload,
                headers={"X-GatePool-Signature": "bad-sig", "Content-Type": "application/json"},
            )
            assert bad_cb.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_expired_payment_excluded_after_deadline_and_concurrent_callbacks():
    tables = _make_payment_tables()
    _setup_closed_group(tables)
    fake_db = FakeSupabase(tables)
    provider = MockPaymentProvider()

    app.dependency_overrides[get_current_user] = lambda: _user("student-1")
    app.dependency_overrides[get_user_db] = lambda: fake_db
    app.dependency_overrides[get_supabase] = lambda: fake_db

    try:
        with TestClient(app) as client:
            summary = client.post("/api/v1/payments/groups/g-pay-1/initiate").json()
            by_student = {p["student_id"]: p for p in summary["payments"]}
            p1_id = by_student["student-1"]["id"]
            p2_id = by_student["student-2"]["id"]

            # Force student-2's payment deadline into the past
            past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
            for row in tables["payments"]:
                if row["id"] == p2_id:
                    row["payment_deadline"] = past

            # Checkout summary marks student-2 expired and excludes them
            cs = client.get("/api/v1/groups/g-pay-1/checkout-summary")
            assert cs.status_code == 200
            assert "student-2" in cs.json()["excluded_unpaid_student_ids"]
            assert cs.json()["expired_count"] == 1

            # Attempting to verify expired payment fails
            app.dependency_overrides[get_current_user] = lambda: _user("student-2")
            exp_verify = client.post(f"/api/v1/payments/{p2_id}/verify")
            assert exp_verify.status_code == 400

            # Concurrent webhook callbacks for student-1 produce exactly 1 settlement & 1 parcel
            paid_payload = json.dumps(
                {
                    "payment_id": p1_id,
                    "provider_reference": "concurrent_ref_1",
                    "status": "paid",
                }
            ).encode("utf-8")
            paid_sig = provider.sign_webhook_payload(paid_payload)

            def _send_cb(_idx):
                return client.post(
                    "/api/v1/payments/webhook",
                    content=paid_payload,
                    headers={"X-GatePool-Signature": paid_sig, "Content-Type": "application/json"},
                )

            with ThreadPoolExecutor(max_workers=4) as pool:
                responses = list(pool.map(_send_cb, range(4)))

            assert all(r.status_code == 200 for r in responses)
            assert len(tables["delivery_parcels"]) == 1
            settled_txs = [
                t for t in tables["payment_transactions"]
                if t["payment_id"] == p1_id and t["event_type"] == "payment_settled"
            ]
            assert len(settled_txs) == 1
    finally:
        app.dependency_overrides.clear()
