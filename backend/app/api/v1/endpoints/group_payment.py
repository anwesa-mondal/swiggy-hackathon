"""Mock settlement for an individual student's existing GatePool contribution."""

from app.services.timed_groups import lock_group, cancel, finish_if_paid
from decimal import Decimal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from app.services.campus_db import database, required, student
from app.api.v1.endpoints.party import jsonbill

router = APIRouter()
DB = Depends(database, scope="function")


@router.get("/{gid}/payment")
def review(gid: UUID, identity=Depends(student), db=DB):
    lock_group(db,gid)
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
    receipt = db.execute(
        "select * from campus.group_payments where group_id=%s and account=%s",
        (gid, account),
    ).fetchone()
    if receipt:
        return {"paid": True, "receipt": receipt}
    if contribution["payment_status"] == "paid":
        raise HTTPException(409, "Contribution already paid")
    fees = db.execute(
        "select source,amount from campus.penalties where account=%s and settled is null order by source for update",
        (account,),
    ).fetchall()
    return {
        "paid": False,
        "contribution": contribution["amount"],
        "fees": fees,
        "total": contribution["amount"] + sum(f["amount"] for f in fees),
    }


class Payment(BaseModel):
    accepted_total: Decimal
    success: bool


@router.post("/{gid}/payment")
def pay(gid: UUID, data: Payment, identity=Depends(student), db=DB):
    group = lock_group(db,gid)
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
    finish_if_paid(db,group)
    return {"paid": True, "receipt": receipt}


@router.post("/{gid}/withdraw")
def withdraw(gid: UUID, identity=Depends(student), db=DB):
    group = required(lock_group(db,gid))
    account, college = identity
    required(db.execute("""select 1 from campus.shared s join public.contributions c
        on c.group_order_id=s.id where s.id=%s and s.college=%s and c.student_id=%s
        and c.payment_status='pending'""",(gid,college["id"],account)).fetchone())
    if group["status"] != "locked" or group["overdue"]:
        raise HTTPException(409,"Checkout is not open")
    cancel(db,group,"A student backed out",account)
    return {"penalty":group["penalty"]}
