"""Mock settlement for an individual student's existing GatePool contribution."""

from decimal import Decimal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.v1.endpoints.party import jsonbill
from app.services.campus_db import database, required, student
from app.services.group_service import fulfill_group
from app.services.timed_groups import (
    advance_group,
    cancel,
    compute_student_breakdown,
    lock_group,
)
from app.services.transaction_database import TransactionDatabase

router = APIRouter()
DB = Depends(database, scope="function")


def _all_contributions_paid(db, gid: UUID) -> bool:
    pending = db.execute(
        """select 1 from public.contributions
           where group_order_id=%s and payment_status<>'paid'""",
        (gid,),
    ).fetchone()
    return pending is None


@router.post("/{gid}/lock")
def lock_now(gid: UUID, identity=Depends(student), db=DB):
    account, _ = identity
    group = required(lock_group(db, gid))
    if str(group["creator_id"]) != account:
        raise HTTPException(403, "Only the group creator can lock the cart early")
    if group["status"] != "open":
        return {"status": group["status"]}
    advance_group(db, gid, force_lock=True)
    updated = lock_group(db, gid)
    return {"status": updated["status"] if updated else "cancelled"}


@router.get("/{gid}/payment")
def review(gid: UUID, identity=Depends(student), db=DB):
    group = required(lock_group(db, gid))
    account, c = identity
    contribution = required(
        db.execute(
            """select ct.amount,ct.payment_status from public.contributions ct
        join public.group_orders g on g.id=ct.group_order_id join public.group_members m on m.group_order_id=g.id
        left join campus.shared s on s.id=g.id where ct.student_id=%s and m.student_id=ct.student_id
        and g.id=%s and (g.status in ('ordered','delivered') or (g.status='locked' and s.pay_until>clock_timestamp())) and (s.college is null or s.college=%s)
        for update of ct""",
            (account, gid, c["id"]),
        ).fetchone()
    )
    breakdown = compute_student_breakdown(
        db, gid, group.get("fee"), group.get("allocation")
    )
    mine = breakdown.get(
        account,
        {
            "food_subtotal": contribution["amount"],
            "delivery_charge": Decimal("0"),
            "platform_fee": Decimal("0"),
            "gst": Decimal("0"),
            "total": contribution["amount"],
        },
    )
    all_paid = _all_contributions_paid(db, gid)
    receipt = db.execute(
        "select * from campus.group_payments where group_id=%s and account=%s",
        (gid, account),
    ).fetchone()
    if receipt:
        return {
            "paid": True,
            "all_paid": all_paid,
            "receipt": receipt,
            "food_subtotal": mine["food_subtotal"],
            "delivery_charge": mine["delivery_charge"],
            "platform_fee": mine["platform_fee"],
            "gst": mine["gst"],
            "contribution": contribution["amount"],
            "fees": [],
            "total": receipt["amount"],
        }
    if contribution["payment_status"] == "paid":
        raise HTTPException(409, "Contribution already paid")
    fees = db.execute(
        "select source,amount from campus.penalties where account=%s and settled is null order by source for update",
        (account,),
    ).fetchall()
    return {
        "paid": False,
        "all_paid": all_paid,
        "food_subtotal": mine["food_subtotal"],
        "delivery_charge": mine["delivery_charge"],
        "platform_fee": mine["platform_fee"],
        "gst": mine["gst"],
        "contribution": contribution["amount"],
        "fees": fees,
        "total": contribution["amount"] + sum(f["amount"] for f in fees),
    }


class Payment(BaseModel):
    accepted_total: Decimal
    success: bool


@router.post("/{gid}/payment")
def pay(gid: UUID, data: Payment, identity=Depends(student), db=DB):
    lock_group(db, gid)
    bill = review(gid, identity, db)
    if bill["paid"]:
        return bill
    if data.accepted_total != bill["total"]:
        raise HTTPException(409, "Review the updated bill")
    if not data.success:
        return {"paid": False}
    account = identity[0]
    receipt = db.execute(
        """insert into campus.group_payments(group_id,account,amount,fees)
        values (%s,%s,%s,%s) returning *""",
        (gid, account, bill["total"], jsonbill(bill["fees"])),
    ).fetchone()
    db.execute(
        "update campus.penalties set settled=%s where source=any(%s::uuid[])",
        (receipt["id"], [f["source"] for f in bill["fees"]]),
    )
    db.execute(
        "update public.contributions set payment_status='paid' where group_order_id=%s and student_id=%s",
        (gid, account),
    )
    return {"paid": True, "all_paid": _all_contributions_paid(db, gid), "receipt": receipt}


@router.post("/{gid}/place-order")
def place_order(gid: UUID, identity=Depends(student), db=DB):
    group = required(lock_group(db, gid))
    if group["status"] in ("ordered", "delivered"):
        return {"status": group["status"]}
    if group["status"] != "locked":
        raise HTTPException(409, "Group cart must be locked before placing order")
    if not _all_contributions_paid(db, gid):
        raise HTTPException(409, "All participants must complete payment before placing order")

    fulfill_group(
        TransactionDatabase(db),
        str(group["id"]),
        str(group["creator_id"]),
        {"restaurant_id": str(group["restaurant_id"]), "delivery_gate": group["delivery_gate"]},
        {},
        frozen=group,
    )
    return {"status": "ordered"}


@router.post("/{gid}/complete-delivery")
def complete_delivery(gid: UUID, identity=Depends(student), db=DB):
    group = required(lock_group(db, gid))
    account, _ = identity
    delivery = required(
        db.execute("select * from public.deliveries where group_order_id=%s", (gid,)).fetchone()
    )
    if delivery["status"] != "completed":
        db.execute(
            """update public.deliveries
               set status='completed',
                   picked_up_at=coalesce(picked_up_at, now()),
                   arrived_at=coalesce(arrived_at, now()),
                   completed_at=now(),
                   updated_at=now()
               where id=%s""",
            (delivery["id"],),
        )
        db.execute(
            """insert into public.delivery_status_history(delivery_id,previous_status,new_status,changed_by,notes)
               values (%s,%s,'completed',%s,'Completed via demo end-order flow')""",
            (delivery["id"], delivery["status"], account),
        )
    db.execute(
        """update public.delivery_parcels
           set collection_status='collected', collected_at=coalesce(collected_at, now()), verified_by=%s
           where delivery_id=%s""",
        (account, delivery["id"]),
    )
    db.execute("update public.group_orders set status='delivered' where id=%s", (gid,))
    return {"status": "delivered", "delivery_status": "completed"}


@router.post("/{gid}/withdraw")
def withdraw(gid: UUID, identity=Depends(student), db=DB):
    group = required(lock_group(db, gid))
    account, college = identity
    required(db.execute("""select 1 from campus.shared s join public.contributions c
        on c.group_order_id=s.id where s.id=%s and s.college=%s and c.student_id=%s
        and c.payment_status='pending'""",(gid,college["id"],account)).fetchone())
    if group["status"] != "locked" or group["overdue"]:
        raise HTTPException(409,"Checkout is not open")
    cancel(db,group,"A student backed out",account)
    return {"penalty":group["penalty"]}
