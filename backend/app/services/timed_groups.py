"""Freeze shared baskets at their deadline and settle each student once."""
from decimal import Decimal

from app.config import settings
from app.services.delivery_charge_service import allocate_fee_paise
from app.services.group_service import fulfill_group
from app.services.transaction_database import TransactionDatabase


def lock_group(db, gid):
    return db.execute("""select g.*,s.pay_until,s.fee,s.allocation,c.penalty,c.payment_minutes,
        r.minimum_order, g.deadline<=clock_timestamp() due, s.pay_until<=clock_timestamp() overdue
        from public.group_orders g join campus.shared s on s.id=g.id
        join public.restaurants r on r.id=g.restaurant_id join campus.colleges c on c.id=s.college
        where g.id=%s for update of g""", (gid,)).fetchone()


def cancel(db, group, reason, account=None):
    gid = group["id"]
    if group["status"] == "locked":
        db.execute("""with missed as (
            update public.contributions set payment_status='failed'
            where group_order_id=%s and payment_status='pending'
            and (%s::uuid is null or student_id=%s) returning id,student_id)
            insert into campus.penalties(source,account,amount,contribution)
            select id,student_id,%s,id from missed on conflict do nothing""",
            (gid,account,account,group["penalty"]))
        db.execute("""update campus.penalties set settled=null where settled in
            (select id from campus.group_payments where group_id=%s)""", (gid,))
        db.execute("""update public.contributions set payment_status='refunded'
            where group_order_id=%s and payment_status='paid'""", (gid,))
    db.execute("update campus.shared set reason=%s where id=%s", (reason,gid))
    db.execute("update public.group_orders set status='cancelled' where id=%s", (gid,))


def compute_student_breakdown(db, gid, fee_rupees=None, method=None):
    rows = db.execute("""select i.student_id, sum(i.quantity*m.price) subtotal
        from public.cart_items i join public.menu_items m on m.id=i.menu_item_id
        where i.group_order_id=%s group by i.student_id""", (gid,)).fetchall()
    food_paise = {str(r["student_id"]): int(round(float(r["subtotal"]) * 100)) for r in rows}
    if not food_paise:
        return {}
    fee = Decimal(str(fee_rupees if fee_rupees is not None else settings.DEFAULT_DELIVERY_FEE))
    alloc_method = method or settings.DEFAULT_DELIVERY_ALLOCATION_METHOD
    shares_paise = allocate_fee_paise(food_paise, int(round(float(fee) * 100)), alloc_method)
    platform_paise = int(round(settings.PLATFORM_FEE * 100))
    breakdown = {}
    for student_id, subtotal_p in food_paise.items():
        gst_p = int(round(subtotal_p * settings.GST_RATE))
        delivery_p = shares_paise.get(student_id, 0)
        total_p = subtotal_p + delivery_p + platform_paise + gst_p
        breakdown[student_id] = {
            "food_subtotal": Decimal(subtotal_p) / 100,
            "delivery_charge": Decimal(delivery_p) / 100,
            "platform_fee": Decimal(platform_paise) / 100,
            "gst": Decimal(gst_p) / 100,
            "total": Decimal(total_p) / 100,
        }
    return breakdown


def advance_group(db, gid, force_lock=False):
    group = lock_group(db, gid)
    if not group:
        return
    if group["status"] == "locked" and group["overdue"]:
        cancel(db, group, "Payment window expired")
        return
    if group["status"] != "open" or (not group["due"] and not force_lock):
        return
    fee = Decimal(str(settings.DEFAULT_DELIVERY_FEE))
    method = settings.DEFAULT_DELIVERY_ALLOCATION_METHOD
    breakdown = compute_student_breakdown(db, gid, fee, method)
    total_food = sum(v["food_subtotal"] for v in breakdown.values())
    if not breakdown or total_food < Decimal(str(group["minimum_order"])):
        cancel(db, group, "Restaurant minimum not reached")
        return
    db.execute("delete from public.contributions where group_order_id=%s", (gid,))
    for student_id, parts in breakdown.items():
        db.execute(
            """insert into public.contributions(group_order_id,student_id,amount)
               values (%s,%s,%s)""",
            (gid, student_id, parts["total"]),
        )
    db.execute(
        """update campus.shared set pay_until=clock_timestamp()+make_interval(mins=>%s),
           fee=%s,allocation=%s where id=%s""",
        (group["payment_minutes"], fee, method, gid),
    )
    db.execute("update public.group_orders set status='locked' where id=%s", (gid,))


def finish_if_paid(db, group):
    if not group or group["status"] != "locked":
        return
    pending = db.execute("""select 1 from public.contributions
        where group_order_id=%s and payment_status<>'paid'""", (group["id"],)).fetchone()
    if not pending:
        fulfill_group(
            TransactionDatabase(db), str(group["id"]), str(group["creator_id"]),
            {"restaurant_id": str(group["restaurant_id"]), "delivery_gate": group["delivery_gate"]},
            {}, frozen=group,
        )
