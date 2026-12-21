from datetime import datetime, timedelta, timezone
from decimal import Decimal

from psycopg.types.json import Jsonb


def now():
    return datetime.now(timezone.utc)


def event(db, college, kind, bid=None, account=None, **detail):
    db.execute(
        "insert into campus.events(college,account,kind,bid,detail) values (%s,%s,%s,%s,%s)",
        (college, account, kind, bid, Jsonb(detail)),
    )


def count(db, bid, states):
    return db.execute(
        "select coalesce(sum(quantity),0) as n from campus.locks where bid=%s and status=any(%s)",
        (bid, states),
    ).fetchone()["n"]


def pricing(tiers, quantity):
    eligible = [tier for tier in tiers if tier["minimum"] <= quantity]
    upcoming = next((t for t in tiers if t["minimum"] > quantity), None)
    return {
        "price": eligible[-1]["price"] if eligible else None,
        "next": upcoming,
        "remaining": upcoming["minimum"] - quantity if upcoming else 0,
    }


def penalize(db, bid, status):
    db.execute(
        """insert into campus.penalties(source,account,amount)
        select l.id,l.account,c.penalty from campus.locks l join campus.pools p on p.id=l.pool
        join campus.colleges c on c.id=p.college where bid=%s and l.status=%s on conflict do nothing""",
        (bid, status),
    )


def cancel_bid(db, bid):
    db.execute(
        """update campus.penalties set settled=null where settled in
        (select id from campus.locks where bid=%s)""", (bid,)
    )
    db.execute(
        """update campus.meal_payments set status='refunded' where commitment in
               (select id from campus.locks where bid=%s)""",
        (bid,),
    )
    db.execute("update campus.bids set status='cancelled' where id=%s", (bid,))
    db.execute(
        """update campus.locks set status=case when status='paid' then 'refunded' else 'released' end
               where bid=%s and status in ('paid','locked','payable','waiting')""",
        (bid,),
    )


def advance(db, bid, college):
    bid_id = bid["id"]
    clock = now()
    if bid["status"] == "open" and clock >= bid["deadline"]:
        qty = count(db, bid_id, ["locked"])
        price = pricing(bid["tiers"], qty)["price"]
        if price is None:
            cancel_bid(db, bid_id)
            event(db, college["id"], "minimum_missed", bid_id)
            return
        until = bid["deadline"] + timedelta(minutes=college["payment_minutes"])
        db.execute(
            "update campus.bids set status='payment',price=%s,pay_until=%s where id=%s",
            (price, until, bid_id),
        )
        db.execute(
            """update campus.locks set status=case when maximum >= %s then 'payable' else 'released' end
                   where bid=%s and status='locked'""",
            (price, bid_id),
        )
        event(
            db,
            college["id"],
            "payment_window",
            bid_id,
            price=price,
            until=until.isoformat(),
        )
        bid = {**bid, "status": "payment", "price": price, "pay_until": until}
    if bid["status"] not in ("payment", "replacement") or clock < bid["pay_until"]:
        return
    db.execute(
        "update campus.locks set status='unpaid' where bid=%s and status='payable'",
        (bid_id,),
    )
    penalize(db, bid_id, "unpaid")
    paid = count(db, bid_id, ["paid"])
    if bid["status"] == "payment":
        free = bid["capacity"] - paid
        promoted = False
        for row in db.execute(
            "select * from campus.locks where bid=%s and status='waiting' order by created,id",
            (bid_id,),
        ):
            if row["quantity"] <= free and row["maximum"] >= bid["price"]:
                db.execute(
                    "update campus.locks set status='payable' where id=%s", (row["id"],)
                )
                free -= row["quantity"]
                promoted = True
                event(db, college["id"], "waitlist_payment", bid_id, row["account"])
        if promoted:
            db.execute(
                "update campus.bids set status='replacement',pay_until=%s where id=%s",
                (clock + timedelta(minutes=college["replacement_minutes"]), bid_id),
            )
            return
    db.execute(
        "update campus.locks set status='released' where bid=%s and status='waiting'",
        (bid_id,),
    )
    if not paid:
        cancel_bid(db, bid_id)
    elif Decimal(pricing(bid["tiers"], paid)["price"] or 0) != bid["price"]:
        db.execute(
            "update campus.bids set status='restaurant_review' where id=%s", (bid_id,)
        )
    else:
        confirm(db, bid, paid)
    event(db, college["id"], "payment_closed", bid_id, paid=paid)


def confirm(db, bid, quantity):
    bill = Jsonb(
        {
            "quantity": quantity,
            "unit_price": str(bid["price"]),
            "total": str(quantity * bid["price"]),
        }
    )
    order = db.execute(
        "insert into campus.orders(bid,bill) values (%s,%s) returning id",
        (bid["id"], bill),
    ).fetchone()
    db.execute(
        "insert into campus.children(parent,restaurant,bill) values (%s,%s,%s)",
        (order["id"], bid["restaurant"], bill),
    )
    db.execute("update campus.bids set status='confirmed' where id=%s", (bid["id"],))


def advance_pool(db, pool, college):
    db.execute("select id from campus.pools where id=%s for update", (pool,)).fetchone()
    for bid in db.execute(
        "select * from campus.bids where pool=%s and status in ('open','payment','replacement')",
        (pool,),
    ).fetchall():
        advance(db, bid, college)
