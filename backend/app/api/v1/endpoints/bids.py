from typing import Literal
import asyncio
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from starlette.concurrency import run_in_threadpool
from app.config import settings
from app.services.campus_db import connection
from uuid import UUID
from decimal import Decimal
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, AwareDatetime, PositiveInt
from psycopg.types.json import Jsonb

from app.dependencies import get_current_user
from app.services.campus_db import database, required, student
from app.services.auction import (
    advance_pool,
    cancel_bid,
    confirm,
    count,
    event,
    now,
    pricing,
)

router = APIRouter()
DB = Depends(database, scope="function")
Student = Depends(student)


class Request(BaseModel):
    gate: UUID
    cuisine: str = Field(min_length=1)
    dishes: list[str]
    diet: str
    budget: Decimal = Field(gt=0, decimal_places=2)
    starts: AwareDatetime
    ends: AwareDatetime
    quantity: PositiveInt


@router.post("/pools")
def join(request: Request, identity=Student, db=DB):
    account, c = identity
    required(
        db.execute(
            "select id from public.gates where id=%s and college_id=%s",
            (request.gate, c["id"]),
        ).fetchone()
    )
    if not now() < request.starts < request.ends:
        raise HTTPException(422, "Invalid delivery window")
    cuisine = request.cuisine.strip().casefold()
    diet = request.diet.strip().casefold()
    dishes = sorted({v.strip().casefold() for v in request.dishes if v.strip()})
    db.execute(
        "select pg_advisory_xact_lock(hashtextextended(%s,0))",
        (f"{c['id']}/{request.gate}/{cuisine}/{diet}",),
    )
    pool = db.execute(
        """select * from campus.pools where college=%s and gate=%s and cuisine=%s and diet=%s
        and budget<=%s and starts>=%s and ends<=%s and dishes @> %s::text[]
        order by budget desc,starts,id limit 1""",
        (
            c["id"],
            request.gate,
            cuisine,
            diet,
            request.budget,
            request.starts,
            request.ends,
            dishes,
        ),
    ).fetchone()
    if not pool:
        pool = db.execute(
            """insert into campus.pools(college,gate,cuisine,dishes,diet,budget,starts,ends)
        values (%s,%s,%s,%s,%s,%s,%s,%s) on conflict(college,gate,cuisine,dishes,diet,budget,starts,ends)
        do update set budget=excluded.budget returning *""",
            (
                c["id"],
                request.gate,
                cuisine,
                dishes,
                diet,
                request.budget,
                request.starts,
                request.ends,
            ),
        ).fetchone()
    db.execute(
        """insert into campus.members values (%s,%s,%s) on conflict(pool,account) do update set quantity=excluded.quantity""",
        (pool["id"], account, request.quantity),
    )
    event(db, c["id"], "campus_demand", pool_id=str(pool["id"]))
    return pool


def discover(db, college=None, operator=None):
    return db.execute(
        """select p.*,count(m.account) as students,coalesce(sum(m.quantity),0) as meals,
        (select count(*) from campus.bids b where b.pool=p.id and b.status='open' and b.deadline>now()) as live_offers,
        (select min(deadline) from campus.bids b where b.pool=p.id and b.status='open' and b.deadline>now()) as next_close
        from campus.pools p left join campus.members m on p.id=m.pool where ends>now()
        and (p.college=%s or exists(select 1 from campus.coverage c join campus.operators o on o.restaurant=c.restaurant
        where c.college=p.college and o.account=%s)) group by p.id order by students desc""",
        (college, operator),
    ).fetchall()


@router.get("/pools")
def pools(identity=Student, db=DB):
    return discover(db, college=identity[1]["id"])


@router.delete("/pools/{pool}/membership")
def leave(pool: UUID, identity=Student, db=DB):
    db.execute(
        "delete from campus.members m using campus.pools p where m.pool=p.id and p.college=%s and m.pool=%s and m.account=%s",
        (identity[1]["id"], pool, identity[0]),
    )
    return {"left": True}


@router.get("/restaurant/demand")
def demand(user=Depends(get_current_user), db=DB):
    return discover(db, operator=user.id)


class Tier(BaseModel):
    minimum: PositiveInt
    price: Decimal = Field(gt=0, decimal_places=2)


class Meal(BaseModel):
    name: str
    description: str
    images: list[str]
    portions: list[str]
    dietary_information: str
    original_price: Decimal = Field(gt=0)
    included_charges: dict[str, Decimal]
    preparation_minutes: PositiveInt
    delivery: AwareDatetime


class Offer(BaseModel):
    restaurant: UUID
    meal: Meal
    tiers: list[Tier] = Field(min_length=1)
    capacity: PositiveInt
    deadline: AwareDatetime


@router.post("/pools/{pool}/offers")
def offer(pool: UUID, data: Offer, user=Depends(get_current_user), db=DB):
    p = required(
        db.execute(
            """select p.* from campus.pools p join campus.coverage c on c.college=p.college
        join campus.operators o on o.restaurant=c.restaurant where p.id=%s and o.account=%s and o.restaurant=%s""",
            (pool, user.id, data.restaurant),
        ).fetchone()
    )
    tiers = data.tiers
    if (
        not now() < data.deadline < p["starts"]
        or not p["starts"] <= data.meal.delivery <= p["ends"]
        or data.deadline + timedelta(minutes=data.meal.preparation_minutes)
        > data.meal.delivery
        or tiers[-1].minimum > data.capacity
        or tiers[0].price > min(data.meal.original_price, p["budget"])
        or any(v < 0 for v in data.meal.included_charges.values())
        or any(
            a.minimum >= b.minimum or a.price <= b.price
            for a, b in zip(tiers, tiers[1:])
        )
    ):
        raise HTTPException(422, "Invalid pricing tiers, capacity or fulfilment window")
    bid = db.execute(
        """insert into campus.bids(pool,restaurant,meal,tiers,capacity,deadline)
        values (%s,%s,%s,%s,%s,%s) returning *""",
        (
            pool,
            data.restaurant,
            Jsonb(data.meal.model_dump(mode="json")),
            Jsonb([t.model_dump(mode="json") for t in tiers]),
            data.capacity,
            data.deadline,
        ),
    ).fetchone()
    event(db, p["college"], "new_bid", bid["id"])
    return bid


@router.get("/pools/{pool}/offers")
def compare(pool: UUID, identity=Student, db=DB):
    required(
        db.execute(
            "select id from campus.pools where id=%s and college=%s",
            (pool, identity[1]["id"]),
        ).fetchone()
    )
    advance_pool(db, pool, identity[1])
    rows = db.execute(
        """select b.*,r.name as restaurant_name from campus.bids b join public.restaurants r on r.id=b.restaurant
                    where b.pool=%s order by b.deadline""",
        (pool,),
    ).fetchall()
    for b in rows:
        n = count(db, b["id"], ["locked", "payable", "paid"])
        b.update(
            locked_meals=n,
            estimate=pricing(b["tiers"], n),
            lowest=b["tiers"][-1]["price"],
        )
    return rows


class Lock(BaseModel):
    quantity: PositiveInt
    maximum: Decimal = Field(gt=0, decimal_places=2)
    accept_terms: Literal[True]


def current_bid(db, bid, c):
    row = required(
        db.execute(
            """select b.pool from campus.bids b join campus.pools p on b.pool=p.id where b.id=%s and p.college=%s""",
            (bid, c["id"]),
        ).fetchone()
    )
    advance_pool(db, row["pool"], c)
    return db.execute("select * from campus.bids where id=%s", (bid,)).fetchone()


@router.post("/offers/{bid}/lock")
def lock(bid: UUID, data: Lock, identity=Student, db=DB):
    account, c = identity
    b = current_bid(db, bid, c)
    existing = db.execute(
        """select * from campus.locks where account=%s and pool=%s and status in ('locked','waiting','payable','paid')""",
        (account, b["pool"]),
    ).fetchone()
    if (
        existing
        and existing["bid"] == bid
        and existing["quantity"] == data.quantity
        and existing["maximum"] == data.maximum
    ):
        return existing
    if (
        b["status"] != "open"
        or data.quantity > b["capacity"]
        or data.maximum < Decimal(b["tiers"][-1]["price"])
    ):
        raise HTTPException(409, "Offer closed or quantity exceeds capacity")
    if existing:
        if existing["status"] not in ("locked", "waiting"):
            raise HTTPException(409, "Existing commitment has closed")
        db.execute(
            "update campus.locks set status='switched' where id=%s", (existing["id"],)
        )
    before = count(db, bid, ["locked"])
    waiting = before + data.quantity > b["capacity"]
    row = db.execute(
        """insert into campus.locks(bid,pool,account,quantity,maximum,status)
        values (%s,%s,%s,%s,%s,%s) returning *""",
        (
            bid,
            b["pool"],
            account,
            data.quantity,
            data.maximum,
            "waiting" if waiting else "locked",
        ),
    ).fetchone()
    after = pricing(b["tiers"], before if waiting else before + data.quantity)
    kind = (
        "price_drop"
        if after["price"] != pricing(b["tiers"], before)["price"]
        else "commitment"
    )
    event(db, c["id"], kind, bid, **after)
    if after["next"] and after["remaining"] <= data.quantity:
        event(db, c["id"], "almost_unlocked", bid, **after)
    return row


@router.get("/me")
def commitments(identity=Student, db=DB):
    account, c = identity
    return {
        "commitments": db.execute(
            """select l.* from campus.locks l join campus.pools p on p.id=l.pool
            where l.account=%s and p.college=%s order by created desc""",
            (account, c["id"]),
        ).fetchall(),
        "penalties": db.execute(
            "select * from campus.penalties where account=%s", (account,)
        ).fetchall(),
    }


@router.get("/offers/{bid}/invite")
def invite(bid: UUID, identity=Student, db=DB):
    offer = current_bid(db, bid, identity[1])
    if offer["status"] != "open":
        raise HTTPException(409, "Offer closed")
    return {
        "pool": offer["pool"],
        "offer": bid,
        "college": identity[1]["id"],
        "deadline": offer["deadline"],
        "comparison_path": f"{settings.API_V1_PREFIX}/campus-bids/pools/{offer['pool']}/offers",
        "free_until": offer["deadline"],
        "pay_now": 0,
        "penalty": identity[1]["penalty"],
        "payment_minutes": identity[1]["payment_minutes"],
        "maximum_unit_price": offer["tiers"][0]["price"],
    }


@router.post("/offers/{bid}/{action}")
def act(bid: UUID, action: Literal["pay", "cancel"], identity=Student, db=DB, accepted_fees: Decimal = Decimal(0)):
    account, c = identity
    b = current_bid(db, bid, c)
    l = required(
        db.execute(
            "select * from campus.locks where bid=%s and account=%s order by created desc limit 1",
            (bid, account),
        ).fetchone()
    )
    if action == "pay":
        if l["status"] == "paid":
            return l
        if l["status"] != "payable":
            raise HTTPException(409, "Payment window unavailable")
        fees = db.execute(
            """select source,amount from campus.penalties where account=%s
            and settled is null order by source for update""", (account,)
        ).fetchall()
        if sum(row["amount"] for row in fees) != accepted_fees:
            raise HTTPException(409, "Review the changed cancellation fees")
        db.execute(
            "update campus.penalties set settled=%s where source=any(%s::uuid[])",
            (l["id"], [row["source"] for row in fees]),
        )
        status = "paid"
        db.execute(
            "insert into campus.meal_payments(commitment,amount,status) values (%s,%s,'paid')",
            (l["id"], b["price"] * l["quantity"] + accepted_fees),
        )
    else:
        if l["status"] not in ("locked", "waiting", "payable"):
            return l
        if l["status"] == "payable":
            db.execute(
                "insert into campus.penalties(source,account,amount,settled) values (%s,%s,%s,null) on conflict do nothing",
                (l["id"], account, c["penalty"]),
            )
        status = "cancelled"
    return db.execute(
        "update campus.locks set status=%s where id=%s returning *", (status, l["id"])
    ).fetchone()


@router.post("/restaurant/offers/{bid}/{decision}")
def resolve(
    bid: UUID,
    decision: Literal["honour", "cancel", "arriving"],
    user=Depends(get_current_user),
    db=DB,
):
    c = required(
        db.execute(
            """select c.* from campus.bids b join campus.pools p on p.id=b.pool join campus.colleges c on c.id=p.college
        join campus.operators o on o.restaurant=b.restaurant where o.account=%s and b.id=%s""",
            (user.id, bid),
        ).fetchone()
    )
    b = current_bid(db, bid, c)
    if decision == "honour" and b["status"] == "restaurant_review":
        confirm(db, b, count(db, bid, ["paid"]))
    elif decision == "cancel" and b["status"] in (
        "restaurant_review",
        "open",
        "payment",
        "replacement",
    ):
        cancel_bid(db, bid)
    elif decision == "arriving" and b["status"] == "confirmed":
        db.execute(
            "update campus.children set status='arriving' where parent in (select id from campus.orders where bid=%s)",
            (bid,),
        )
    else:
        raise HTTPException(409, "Decision unavailable")
    event(db, c["id"], decision, bid)
    return {"decision": decision}


@router.post("/exceptions/{commitment}")
def exception(
    commitment: UUID,
    reason: Literal["verified_payment_failure", "platform_failure", "meal_changed"],
    user=Depends(get_current_user),
    db=DB,
):
    required(
        db.execute(
            "select user_id from public.admin_users where user_id=%s", (user.id,)
        ).fetchone()
    )
    row = required(
        db.execute(
            "select pool from campus.locks where id=%s", (commitment,)
        ).fetchone()
    )
    db.execute("select id from campus.pools where id=%s for update", (row["pool"],))
    row = required(
        db.execute(
            "select status from campus.locks where id=%s", (commitment,)
        ).fetchone()
    )
    if row["status"] not in ("locked", "payable", "cancelled", "unpaid", "released"):
        raise HTTPException(409, "Commitment is ineligible for release")
    if db.execute(
        "select source from campus.penalties where source=%s and settled is not null",
        (commitment,),
    ).fetchone():
        raise HTTPException(409, "Already settled; refund review needed")
    db.execute(
        "insert into campus.exceptions(commitment,verified_by,reason) values (%s,%s,%s) on conflict do nothing",
        (commitment, user.id, reason),
    )
    db.execute("delete from campus.penalties where source=%s", (commitment,))
    db.execute("update campus.locks set status='released' where id=%s", (commitment,))
    return {"status": "released"}


@router.get("/restaurant/orders")
def restaurant_orders(user=Depends(get_current_user), db=DB):
    return db.execute(
        """select c.id,c.restaurant,c.status,c.bill,p.bid from campus.children c
        join campus.operators o on o.restaurant=c.restaurant join campus.orders p on p.id=c.parent
        where o.account=%s""",
        (user.id,),
    ).fetchall()


@router.post("/restaurant/orders/{child}/tracking")
def update_tracking(
    child: UUID,
    status: Literal["preparing", "arriving", "delivered"],
    user=Depends(get_current_user),
    db=DB,
):
    return required(
        db.execute(
            """update campus.children c set status=%s from campus.operators o
        where o.restaurant=c.restaurant and o.account=%s and c.id=%s returning c.id,c.status""",
            (status, user.id, child),
        ).fetchone()
    )


@router.get("/events")
def events(after: int = 0, identity=Student, db=DB):
    return db.execute(
        """select * from campus.events where id>%s and college=%s and (account is null or account=%s)
                      order by id limit 100""",
        (after, identity[1]["id"], identity[0]),
    ).fetchall()


@router.websocket("/live")
async def live(socket: WebSocket, after: int = 0):
    await socket.accept()
    try:
        token = await asyncio.wait_for(socket.receive_text(), timeout=15)

        def batch():
            user = socket.app.dependency_overrides.get(get_current_user,get_current_user)(token)
            with connection() as db:
                return events(after, student(user, db), db)

        while True:
            rows = await run_in_threadpool(batch)
            await socket.send_json(jsonable_encoder({"events": rows}))
            if rows:
                after = rows[-1]["id"]
            await asyncio.sleep(settings.CAMPUS_POLL_SECONDS)
    except (HTTPException, TimeoutError):
        await socket.close(code=1008)
    except WebSocketDisconnect:
        return
