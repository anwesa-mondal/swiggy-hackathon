from abc import ABC, abstractmethod
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import hmac
import threading
import uuid

from supabase import Client

from app.config import settings
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.services.delivery_charge_service import allocate_fee_paise
from app.services.notification_service import create_notification
from app.services.parcel_service import ensure_parcel_for_student

TWO_PLACES = Decimal("0.01")
_settlement_lock = threading.Lock()


def _d(value) -> Decimal:
    return Decimal(str(value or "0")).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_dt(raw) -> datetime:
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    return datetime.fromisoformat(str(raw).replace("Z", "+00:00"))


class PaymentProvider(ABC):
    @abstractmethod
    def create_reference(self, payment_id: str, amount: Decimal) -> str:
        """Create a provider-side payment reference."""

    @abstractmethod
    def verify_with_provider(self, provider_reference: str, expected_amount: Decimal) -> str:
        """Verify payment status with the provider ('paid' or 'failed')."""

    @abstractmethod
    def sign_webhook_payload(self, raw_body: bytes) -> str:
        """Generate HMAC signature for webhook verification."""

    @abstractmethod
    def verify_webhook_signature(self, raw_body: bytes, signature: str) -> bool:
        """Verify webhook HMAC signature."""


class MockPaymentProvider(PaymentProvider):
    def create_reference(self, payment_id: str, amount: Decimal) -> str:
        return f"mock_pay_{payment_id}_{uuid.uuid4().hex[:8]}"

    def verify_with_provider(self, provider_reference: str, expected_amount: Decimal) -> str:
        if provider_reference.startswith("fail_"):
            return "failed"
        return "paid"

    def sign_webhook_payload(self, raw_body: bytes) -> str:
        return hmac.new(
            settings.PAYMENT_WEBHOOK_SECRET.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()

    def verify_webhook_signature(self, raw_body: bytes, signature: str) -> bool:
        expected = self.sign_webhook_payload(raw_body)
        return hmac.compare_digest(expected, signature.strip())


_default_provider: PaymentProvider = MockPaymentProvider()


def get_payment_provider() -> PaymentProvider:
    return _default_provider


def _record_transaction(
    db: Client,
    payment_id: str,
    student_id: str,
    event_type: str,
    status: str,
    amount: Decimal,
    provider_reference: str | None = None,
    idempotency_key: str | None = None,
) -> None:
    if idempotency_key:
        existing = (
            db.table("payment_transactions")
            .select("id")
            .eq("idempotency_key", idempotency_key)
            .maybe_single()
            .execute()
        )
        if existing is not None and existing.data is not None:
            return

    db.table("payment_transactions").insert(
        {
            "payment_id": payment_id,
            "student_id": student_id,
            "event_type": event_type,
            "status": status,
            "amount": str(amount),
            "provider_reference": provider_reference,
            "idempotency_key": idempotency_key,
        },
        returning="minimal",
    ).execute()


def _is_group_participant(db: Client, group: dict, user_id: str) -> bool:
    if str(group.get("creator_id")) == user_id:
        return True
    member_resp = (
        db.table("group_members")
        .select("id")
        .eq("group_order_id", group["id"])
        .eq("student_id", user_id)
        .maybe_single()
        .execute()
    )
    return member_resp is not None and member_resp.data is not None


def expire_overdue_payments(db: Client, group_order_id: str) -> None:
    now = _now()
    resp = (
        db.table("payments")
        .select("*")
        .eq("group_order_id", group_order_id)
        .execute()
    )
    for p in resp.data or []:
        if p["payment_status"] in {"pending", "processing"}:
            deadline = _parse_dt(p["payment_deadline"])
            if now > deadline:
                db.table("payments").update({"payment_status": "expired"}).eq(
                    "id", p["id"]
                ).execute()
                _record_transaction(
                    db=db,
                    payment_id=p["id"],
                    student_id=str(p["student_id"]),
                    event_type="payment_expired",
                    status="expired",
                    amount=_d(p["final_amount"]),
                    provider_reference=p.get("payment_provider_reference"),
                    idempotency_key=f"expire:{p['id']}",
                )


def initiate_group_payments(
    db: Client,
    group_id: str,
    actor_user_id: str,
    is_admin: bool = False,
    provider: PaymentProvider | None = None,
) -> dict:
    group_resp = (
        db.table("group_orders")
        .select("*")
        .eq("id", group_id)
        .maybe_single()
        .execute()
    )
    if group_resp is None or group_resp.data is None:
        raise NotFoundError("Group not found")
    group = group_resp.data

    if not is_admin and str(group["creator_id"]) != actor_user_id:
        raise ForbiddenError("Only the group creator or admin can initiate group payments")

    if group["status"] not in {"locked", "ordered"}:
        raise ValidationError(
            f"Payments can only be initiated after group closure (current status: '{group['status']}')"
        )

    # Idempotency: if payment records already exist for this group, return summary
    existing_resp = (
        db.table("payments")
        .select("*")
        .eq("group_order_id", group_id)
        .execute()
    )
    if existing_resp.data:
        return get_checkout_summary(db=db, group_id=group_id, user_id=actor_user_id, is_admin=is_admin)

    # 1. Retrieve confirmed participants only
    members_resp = (
        db.table("group_members")
        .select("student_id, confirmation_status")
        .eq("group_order_id", group_id)
        .execute()
    )
    confirmed_ids = sorted(
        {
            str(row["student_id"])
            for row in (members_resp.data or [])
            if row.get("confirmation_status", "confirmed") == "confirmed"
        }
    )
    if not confirmed_ids:
        raise ValidationError("No confirmed participants found for this group order")

    # 2. Food subtotals in Decimal from cart_items x menu_items
    cart_resp = (
        db.table("cart_items")
        .select("student_id, menu_item_id, quantity")
        .eq("group_order_id", group_id)
        .execute()
    )
    menu_resp = (
        db.table("menu_items")
        .select("id, price")
        .eq("restaurant_id", group["restaurant_id"])
        .execute()
    )
    prices = {row["id"]: _d(row["price"]) for row in (menu_resp.data or [])}

    food_subtotals: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for item in cart_resp.data or []:
        sid = str(item["student_id"])
        if sid in confirmed_ids:
            unit_price = prices.get(item["menu_item_id"], Decimal("0.00"))
            food_subtotals[sid] = (
                food_subtotals[sid] + (unit_price * Decimal(int(item["quantity"])))
            ).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)

    participating_ids = [sid for sid in confirmed_ids if food_subtotals[sid] > Decimal("0.00")]
    if not participating_ids:
        participating_ids = confirmed_ids

    # 3. Use finalized delivery charges if available, else compute without mutating existing fee
    charge_resp = (
        db.table("delivery_charges")
        .select("*")
        .eq("group_order_id", group_id)
        .maybe_single()
        .execute()
    )
    if charge_resp is not None and charge_resp.data is not None:
        total_fee = _d(charge_resp.data["total_delivery_fee"])
        method = charge_resp.data["allocation_method"]
    else:
        total_fee = _d(settings.DEFAULT_DELIVERY_FEE)
        method = settings.DEFAULT_DELIVERY_ALLOCATION_METHOD

    subtotals_paise = {
        sid: int((food_subtotals[sid] * 100).to_integral_value(rounding=ROUND_HALF_UP))
        for sid in participating_ids
    }
    total_fee_paise = int((total_fee * 100).to_integral_value(rounding=ROUND_HALF_UP))
    fee_shares_paise = allocate_fee_paise(subtotals_paise, total_fee_paise, method)

    # 4. Group discounts per participant
    discount_resp = (
        db.table("group_discounts")
        .select("student_id, discount_amount")
        .eq("group_order_id", group_id)
        .execute()
    )
    discounts = {
        str(row["student_id"]): _d(row["discount_amount"])
        for row in (discount_resp.data or [])
    }

    # 5. Outstanding cancellation dues per participant
    dues_resp = (
        db.table("cancellation_dues")
        .select("student_id, amount, status")
        .eq("status", "outstanding")
        .execute()
    )
    dues_by_student: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for row in dues_resp.data or []:
        sid = str(row["student_id"])
        dues_by_student[sid] = (dues_by_student[sid] + _d(row["amount"])).quantize(
            TWO_PLACES, rounding=ROUND_HALF_UP
        )

    active_provider = provider or get_payment_provider()
    deadline_iso = (_now() + timedelta(minutes=settings.PAYMENT_DEADLINE_MINUTES)).isoformat()

    for sid in participating_ids:
        food = food_subtotals[sid]
        delivery_share = (Decimal(fee_shares_paise.get(sid, 0)) / Decimal("100")).quantize(
            TWO_PLACES, rounding=ROUND_HALF_UP
        )
        discount = discounts.get(sid, Decimal("0.00"))
        outstanding = dues_by_student.get(sid, Decimal("0.00"))
        final_amount = max(
            Decimal("0.00"),
            (food + delivery_share - discount + outstanding).quantize(
                TWO_PLACES, rounding=ROUND_HALF_UP
            ),
        )

        payment_id = str(uuid.uuid4())
        provider_ref = active_provider.create_reference(payment_id, final_amount)

        inserted = (
            db.table("payments")
            .insert(
                {
                    "id": payment_id,
                    "group_order_id": group_id,
                    "student_id": sid,
                    "food_subtotal": str(food),
                    "delivery_charge": str(delivery_share),
                    "discount_amount": str(discount),
                    "outstanding_dues": str(outstanding),
                    "final_amount": str(final_amount),
                    "payment_status": "pending",
                    "payment_provider_reference": provider_ref,
                    "payment_deadline": deadline_iso,
                }
            )
            .execute()
        )
        created_payment = inserted.data[0] if inserted.data else {"id": payment_id}

        _record_transaction(
            db=db,
            payment_id=created_payment["id"],
            student_id=sid,
            event_type="payment_initiated",
            status="pending",
            amount=final_amount,
            provider_reference=provider_ref,
            idempotency_key=f"init:{group_id}:{sid}",
        )

        create_notification(
            db=db,
            user_id=sid,
            title="Payment Requested",
            message=f"Please pay INR {final_amount} before {deadline_iso} to confirm your parcel.",
            notification_type="payment_requested",
            group_order_id=group_id,
            dedupe_key=f"payment_requested:{group_id}:{sid}",
        )

    return get_checkout_summary(db=db, group_id=group_id, user_id=actor_user_id, is_admin=is_admin)


def get_checkout_summary(
    db: Client, group_id: str, user_id: str, is_admin: bool = False
) -> dict:
    group_resp = (
        db.table("group_orders")
        .select("*")
        .eq("id", group_id)
        .maybe_single()
        .execute()
    )
    if group_resp is None or group_resp.data is None:
        raise NotFoundError("Group not found")
    group = group_resp.data

    if not is_admin and not _is_group_participant(db, group, user_id):
        raise ForbiddenError("Only group participants or admin can view checkout summary")

    expire_overdue_payments(db, group_id)

    payments_resp = (
        db.table("payments")
        .select("*")
        .eq("group_order_id", group_id)
        .execute()
    )
    payments = payments_resp.data or []

    total_payable = sum((_d(p["final_amount"]) for p in payments), Decimal("0.00")).quantize(
        TWO_PLACES, rounding=ROUND_HALF_UP
    )
    paid_ids = sorted(str(p["student_id"]) for p in payments if p["payment_status"] == "paid")
    excluded_ids = sorted(
        str(p["student_id"])
        for p in payments
        if p["payment_status"] in {"expired", "failed", "refunded"}
    )

    return {
        "group_order_id": group_id,
        "group_status": group["status"],
        "total_payable": total_payable,
        "paid_count": len(paid_ids),
        "pending_count": sum(1 for p in payments if p["payment_status"] in {"pending", "processing"}),
        "expired_count": sum(1 for p in payments if p["payment_status"] == "expired"),
        "confirmed_paid_student_ids": paid_ids,
        "excluded_unpaid_student_ids": excluded_ids,
        "payments": payments,
    }


def get_payment_detail(
    db: Client, payment_id: str, user_id: str, is_admin: bool = False
) -> dict:
    resp = (
        db.table("payments")
        .select("*")
        .eq("id", payment_id)
        .maybe_single()
        .execute()
    )
    if resp is None or resp.data is None:
        raise NotFoundError("Payment not found")
    payment = resp.data

    if not is_admin and str(payment["student_id"]) != user_id:
        raise ForbiddenError("You can only view your own payment details")

    expire_overdue_payments(db, payment["group_order_id"])
    refreshed = (
        db.table("payments")
        .select("*")
        .eq("id", payment_id)
        .maybe_single()
        .execute()
    )
    return refreshed.data if (refreshed is not None and refreshed.data is not None) else payment


def _settle_payment_locked(
    db: Client,
    payment: dict,
    target_status: str,
    provider_reference: str | None,
    idempotency_key: str,
) -> dict:
    payment_id = payment["id"]
    student_id = str(payment["student_id"])
    group_id = str(payment["group_order_id"])

    # Idempotent: already paid -> never settle twice or duplicate parcels
    if payment["payment_status"] == "paid":
        return payment

    if payment["payment_status"] == "expired" or _now() > _parse_dt(payment["payment_deadline"]):
        if payment["payment_status"] != "expired":
            db.table("payments").update({"payment_status": "expired"}).eq("id", payment_id).execute()
            _record_transaction(
                db=db,
                payment_id=payment_id,
                student_id=student_id,
                event_type="payment_expired",
                status="expired",
                amount=_d(payment["final_amount"]),
                provider_reference=provider_reference or payment.get("payment_provider_reference"),
                idempotency_key=f"expire:{payment_id}",
            )
        raise ValidationError("Payment request has expired and cannot be settled")

    if target_status == "failed":
        db.table("payments").update(
            {
                "payment_status": "failed",
                "payment_provider_reference": provider_reference or payment.get("payment_provider_reference"),
            }
        ).eq("id", payment_id).execute()
        _record_transaction(
            db=db,
            payment_id=payment_id,
            student_id=student_id,
            event_type="payment_failed",
            status="failed",
            amount=_d(payment["final_amount"]),
            provider_reference=provider_reference or payment.get("payment_provider_reference"),
            idempotency_key=idempotency_key,
        )
        updated = (
            db.table("payments").select("*").eq("id", payment_id).maybe_single().execute()
        )
        return updated.data if (updated is not None and updated.data is not None) else payment

    # target_status == "paid"
    now_iso = _now().isoformat()
    db.table("payments").update(
        {
            "payment_status": "paid",
            "paid_at": now_iso,
            "payment_provider_reference": provider_reference or payment.get("payment_provider_reference"),
        }
    ).eq("id", payment_id).execute()

    # Sync contributions table
    db.table("contributions").upsert(
        {
            "group_order_id": group_id,
            "student_id": student_id,
            "amount": str(_d(payment["final_amount"])),
            "payment_status": "paid",
        },
        on_conflict="group_order_id,student_id",
    ).execute()

    # Settle outstanding cancellation dues only on confirmed payment (never twice)
    if _d(payment["outstanding_dues"]) > Decimal("0.00"):
        dues_resp = (
            db.table("cancellation_dues")
            .select("id")
            .eq("student_id", student_id)
            .eq("status", "outstanding")
            .execute()
        )
        for due in dues_resp.data or []:
            db.table("cancellation_dues").update(
                {
                    "status": "settled",
                    "settled_payment_id": payment_id,
                    "settled_at": now_iso,
                }
            ).eq("id", due["id"]).execute()

    _record_transaction(
        db=db,
        payment_id=payment_id,
        student_id=student_id,
        event_type="payment_settled",
        status="paid",
        amount=_d(payment["final_amount"]),
        provider_reference=provider_reference or payment.get("payment_provider_reference"),
        idempotency_key=f"settle:{payment_id}",
    )

    # Trigger parcel & OTP creation for the paid participant if delivery exists (or create delivery if needed)
    deliv_resp = (
        db.table("deliveries")
        .select("id")
        .eq("group_order_id", group_id)
        .maybe_single()
        .execute()
    )
    if deliv_resp is not None and deliv_resp.data is not None:
        ensure_parcel_for_student(
            db=db,
            delivery_id=deliv_resp.data["id"],
            group_order_id=group_id,
            student_id=student_id,
        )

    create_notification(
        db=db,
        user_id=student_id,
        title="Payment Confirmed",
        message=f"Payment of INR {payment['final_amount']} succeeded.",
        notification_type="payment_confirmed",
        group_order_id=group_id,
        dedupe_key=f"payment_confirmed:{payment_id}",
    )

    updated = db.table("payments").select("*").eq("id", payment_id).maybe_single().execute()
    return updated.data if (updated is not None and updated.data is not None) else payment


def verify_payment(
    db: Client,
    payment_id: str,
    actor_user_id: str,
    provider_reference: str | None = None,
    is_admin: bool = False,
    provider: PaymentProvider | None = None,
) -> dict:
    with _settlement_lock:
        resp = (
            db.table("payments")
            .select("*")
            .eq("id", payment_id)
            .maybe_single()
            .execute()
        )
        if resp is None or resp.data is None:
            raise NotFoundError("Payment not found")
        payment = resp.data

        if not is_admin and str(payment["student_id"]) != actor_user_id:
            raise ForbiddenError("You can only verify your own payment")

        if payment["payment_status"] == "paid":
            return payment

        active_provider = provider or get_payment_provider()
        ref = provider_reference or payment.get("payment_provider_reference") or ""
        provider_status = active_provider.verify_with_provider(
            ref, _d(payment["final_amount"])
        )
        return _settle_payment_locked(
            db=db,
            payment=payment,
            target_status=provider_status,
            provider_reference=ref,
            idempotency_key=f"verify:{payment_id}:{provider_status}",
        )


def process_payment_webhook(
    db: Client,
    raw_body: bytes,
    signature: str | None,
    payload,
    provider: PaymentProvider | None = None,
) -> dict:
    active_provider = provider or get_payment_provider()
    if not signature or not active_provider.verify_webhook_signature(raw_body, signature):
        raise ForbiddenError("Invalid payment webhook signature")

    with _settlement_lock:
        resp = (
            db.table("payments")
            .select("*")
            .eq("id", payload.payment_id)
            .maybe_single()
            .execute()
        )
        if resp is None or resp.data is None:
            raise NotFoundError("Payment not found")
        payment = resp.data

        idem = payload.idempotency_key or f"webhook:{payload.payment_id}:{payload.status}"
        return _settle_payment_locked(
            db=db,
            payment=payment,
            target_status=payload.status,
            provider_reference=payload.provider_reference,
            idempotency_key=idem,
        )


def get_my_payment_history(db: Client, student_id: str) -> list[dict]:
    resp = (
        db.table("payments")
        .select("*")
        .eq("student_id", student_id)
        .order("created_at", desc=True)
        .execute()
    )
    return resp.data or []


def get_my_outstanding_dues(db: Client, student_id: str) -> list[dict]:
    resp = (
        db.table("cancellation_dues")
        .select("*")
        .eq("student_id", student_id)
        .eq("status", "outstanding")
        .order("created_at", desc=True)
        .execute()
    )
    return resp.data or []
