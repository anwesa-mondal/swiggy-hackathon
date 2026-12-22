from uuid import UUID
from datetime import datetime, timezone
from typing import Literal
from decimal import Decimal
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, AwareDatetime
from psycopg.types.json import Jsonb
from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.nodes import _get_llm
from app.config import settings
from app.services.campus_db import database, required, student
from app.services.party_planner import Requirements, catalogue, plan, quote

router = APIRouter()
DB = Depends(database, scope="function")
Student = Depends(student)
Mode = Literal["value", "balanced", "premium"]


def session(db, sid, identity):
    return required(
        db.execute(
            "select * from campus.sessions where id=%s and account=%s and college=%s for update",
            (sid, identity[0], identity[1]["id"]),
        ).fetchone()
    )


def generate(db, s, selection=None):
    req = Requirements.model_validate(s["requirements"])
    if req.gate:
        required(
            db.execute(
                "select id from public.gates where id=%s and college_id=%s",
                (req.gate, s["college"]),
            ).fetchone()
        )
    result = plan(
        req,
        catalogue(db, s["college"]),
        s["selection"] if selection is None else selection,
        settings.CART_SEARCH_LIMIT,
    )
    if req.people and req.categories and not req.allergies:
        result["campus_offers"] = db.execute(
            """select b.id,p.id as pool,b.meal,b.deadline from campus.bids b
            join campus.pools p on p.id=b.pool where p.college=%s and p.cuisine=any(%s) and b.status='open'
            and b.deadline>now() and (%s::uuid is null or p.gate=%s) and (%s::text is null or lower(b.meal->>'dietary_information')=lower(%s))
            and (%s::timestamptz is null or (b.meal->>'delivery')::timestamptz<=%s)
            and b.capacity-coalesce((select sum(quantity) from campus.locks l where l.bid=b.id and status='locked'),0)>=%s
            and (b.tiers->0->>'price')::numeric*%s<=%s""",
            (
                s["college"],
                [c.name.casefold() for c in req.categories],
                req.gate,
                req.gate,
                req.diet,
                req.diet,
                req.deliver_by,
                req.deliver_by,
                req.people,
                req.people,
                result.get("budget"),
            ),
        ).fetchall()
    return result


@router.post("/sessions")
def start(requirements: Requirements, identity=Student, db=DB):
    row = db.execute(
        "insert into campus.sessions(college,account,requirements) values (%s,%s,%s) returning *",
        (identity[1]["id"], identity[0], Jsonb(requirements.model_dump(mode="json"))),
    ).fetchone()
    return {"id": row["id"], **generate(db, row)}


@router.get("/sessions/{sid}")
def read(sid: UUID, identity=Student, db=DB):
    s = session(db, sid, identity)
    return {**s, **generate(db, s)}


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@router.post("/sessions/{sid}/messages")
def message(sid: UUID, data: Message, identity=Student, db=DB):
    s = session(db, sid, identity)
    model = _get_llm()
    if model is None:
        raise HTTPException(
            503, "Configure GEMINI_API_KEY or submit structured requirements"
        )
    tags = sorted(
        {
            tag
            for item in catalogue(db, s["college"])
            for tag in [*item["tags"], item["name"]]
        }
    )
    try:
        gates=db.execute("select id,gate_name from public.gates where college_id=%s",(s["college"],)).fetchall()
        req = model.with_structured_output(Requirements).invoke(
            [
                SystemMessage(
                    content="Update the previous meal requirements with the user's edit. Preserve all other constraints. "
                    "Prefer matching catalogue labels for categories. Unknown requested categories must remain present. "
                    "A budget attached to one category belongs in Category.budget; budget at the root is the total for the entire order. If the user gives a total and an amount for one of two categories, the remainder is available for the other. Preserve the total across edits. Only set portions_per_guest when the user explicitly asks for smaller or larger portions. Leave missing critical fields null. Never supply menu prices. "
                    "Today is " + datetime.now(timezone.utc).isoformat()
                ),
                HumanMessage(
                    content=json.dumps(
                        {
                            "previous": s["requirements"],
                            "labels": tags,
                            "available_delivery_gates": [{"id":str(g["id"]),"name":g["gate_name"]} for g in gates],
                            "message": data.text,
                        }
                    )
                ),
            ]
        )
    except Exception as exc:
        raise HTTPException(503, "Meal request interpretation unavailable") from exc
    req = Requirements.model_validate(req)
    s["requirements"] = req.model_dump(mode="json")
    if set(s["selection"]) - {c.name for c in req.categories}:
        raise HTTPException(
            409, "Unlock selected items before removing their categories"
        )
    result = generate(db, s)
    s["messages"].append(
        {
            "user": data.text,
            "requirements": s["requirements"],
            "reply": result.get("question") or result.get("suggestion") or f"Here are the meal options for {req.people} people within your budget.",
        }
    )
    db.execute(
        "update campus.sessions set requirements=%s,messages=%s where id=%s",
        (Jsonb(s["requirements"]), Jsonb(s["messages"]), sid),
    )
    return {"requirements": req, **result}


class Choice(BaseModel):
    category: str
    item: UUID | None = None
    quantity: int | None = Field(default=None, gt=0)
    allow_smaller: bool = False


@router.post("/sessions/{sid}/selection")
def select(sid: UUID, data: Choice, preview: bool = False, identity=Student, db=DB):
    s = session(db, sid, identity)
    selection = s["selection"].copy()
    if data.category not in {
        c["name"] for c in s["requirements"].get("categories", [])
    }:
        raise HTTPException(422, "Unknown category")
    if data.item:
        selection[data.category] = {"id": str(data.item), "quantity": data.quantity, "allow_smaller": data.allow_smaller}
    else:
        selection.pop(data.category, None)
    result = generate(db, s, selection)
    if not preview:
        if data.item and not result.get("carts"):
            raise HTTPException(409, "Selection cannot satisfy the cart requirements")
        db.execute(
            "update campus.sessions set selection=%s where id=%s",
            (Jsonb(selection), sid),
        )
    return result


def bill_for(db, s, mode):
    bill = generate(db, s).get("carts", {}).get(mode)
    if not bill:
        raise HTTPException(409, "No feasible cart")
    return bill


def jsonbill(bill):
    return Jsonb(json.loads(json.dumps(bill, default=str)))


@router.get("/sessions/{sid}/review")
def review(sid: UUID, mode: Mode = "balanced", identity=Student, db=DB):
    s = session(db, sid, identity)
    bill = bill_for(db, s, mode)
    fees = db.execute(
        "select source,amount from campus.penalties where account=%s and settled is null order by source for update",
        (identity[0],),
    ).fetchall()
    return {
        **bill,
        "penalties": fees,
        "payable": bill["total"] + sum(f["amount"] for f in fees),
    }


class Payment(BaseModel):
    mode: Mode
    accepted_total: Decimal = Field(gt=0)
    item_quantities: dict[UUID, int]
    success: bool


@router.post("/sessions/{sid}/checkout")
def checkout(sid: UUID, data: Payment, identity=Student, db=DB):
    session(db, sid, identity)
    existing = db.execute(
        "select * from campus.orders where session=%s", (sid,)
    ).fetchone()
    if existing:
        return existing
    bill = review(sid, data.mode, identity, db)
    quantities = {}
    for group in bill["groups"]:
        for item in group["items"]:
            key = UUID(item["id"])
            quantities[key] = quantities.get(key, 0) + item["quantity"]
    if (
        quantities != data.item_quantities
        or bill["payable"] != data.accepted_total
        or bill["remaining"] < bill["payable"] - bill["total"]
    ):
        raise HTTPException(
            409, "Review the changed items, fees or budget before paying"
        )
    if not data.success:
        return {"status": "payment_failed"}
    shared = db.execute("""select g.id,g.status from campus.shared s join public.group_orders g
        on g.id=s.id where s.session=%s order by g.id for update of g""",(sid,)).fetchall()
    for cart in shared:
        if cart["status"] == "cancelled":
            continue
        if cart["status"] != "open" or db.execute("""select 1 from public.group_members
            where group_order_id=%s and student_id<>%s""",(cart["id"],identity[0])).fetchone():
            raise HTTPException(409,"Finish checkout in your shared carts")
        db.execute("update public.group_orders set status='cancelled' where id=%s",(cart["id"],))
        db.execute("update campus.shared set reason='Paid in Chat to Cart' where id=%s",(cart["id"],))
    order = db.execute(
        "insert into campus.orders(account,session,bill) values (%s,%s,%s) returning *",
        (identity[0], sid, jsonbill(bill)),
    ).fetchone()
    for g in bill["groups"]:
        db.execute(
            "insert into campus.children(parent,restaurant,bill) values (%s,%s,%s)",
            (order["id"], g["restaurant"], jsonbill(g)),
        )
    db.execute(
        "update campus.penalties set settled=%s where source=any(%s::uuid[])",
        (order["id"], [f["source"] for f in bill["penalties"]]),
    )
    return order


@router.get("/sessions/{sid}/tracking")
def track(sid: UUID, identity=Student, db=DB):
    session(db, sid, identity)
    return db.execute(
        "select c.* from campus.children c join campus.orders p on p.id=c.parent where p.session=%s",
        (sid,),
    ).fetchall()


class Share(BaseModel):
    mode: Mode
    deadline: AwareDatetime
    gate: UUID


@router.post("/sessions/{sid}/share")
def share(sid: UUID, data: Share, identity=Student, db=DB):
    s = session(db, sid, identity)
    if db.execute("select 1 from campus.orders where session=%s",(sid,)).fetchone():
        raise HTTPException(409,"Already ordered")
    if data.deadline <= datetime.now(timezone.utc):
        raise HTTPException(422, "Deadline must be in the future")
    gate = required(
        db.execute(
            "select gate_name from public.gates where id=%s and college_id=%s",
            (data.gate, s["college"]),
        ).fetchone()
    )
    groups = []
    for g in bill_for(db, s, data.mode)["groups"]:
        old = db.execute(
            "select id from campus.shared where session=%s and restaurant=%s",
            (sid, g["restaurant"]),
        ).fetchone()
        if old:
            groups.append(old["id"])
            continue
        group = db.execute(
            """insert into public.group_orders(creator_id,restaurant_id,delivery_gate,deadline)
              values (%s,%s,%s,%s) returning id""",
            (identity[0], g["restaurant"], gate["gate_name"], data.deadline),
        ).fetchone()["id"]
        db.execute(
            "insert into campus.shared values (%s,%s,%s,%s)",
            (group, sid, g["restaurant"], s["college"]),
        )
        db.execute(
            "insert into public.group_members(group_order_id,student_id) values (%s,%s)",
            (group, identity[0]),
        )
        for item in g["items"]:
            left = item["quantity"]
            while left:
                qty = min(20, left)
                db.execute(
                    "insert into public.cart_items(group_order_id,student_id,menu_item_id,quantity) values (%s,%s,%s,%s)",
                    (group, identity[0], item["id"], qty),
                )
                left -= qty
        groups.append(group)
    return {"groups": groups}


@router.get("/sessions/{sid}/shared-review")
def shared_review(sid: UUID, identity=Student, db=DB):
    s = session(db, sid, identity)
    req = Requirements.model_validate(s["requirements"])
    available = {r["id"]: r for r in catalogue(db, s["college"])}
    items = db.execute(
        """select i.menu_item_id,sum(i.quantity) quantity from campus.shared s
        join public.cart_items i on i.group_order_id=s.id where s.session=%s group by i.menu_item_id""",
        (sid,),
    ).fetchall()
    if not items or any(i["menu_item_id"] not in available for i in items):
        raise HTTPException(409, "Shared cart is empty or contains unavailable items")
    budget = req.budget or req.per_person_budget * req.people
    bill = quote(
        [(available[i["menu_item_id"]], i["quantity"], "shared") for i in items],
        budget,
        req.people,
    )
    if bill is None:
        raise HTTPException(409, "Restaurant minimum not reached")
    return bill


@router.get("/sessions/{sid}/swaps")
def swaps(sid: UUID, category: str, mode: Mode = "balanced", identity=Student, db=DB):
    s = session(db, sid, identity)
    initial = generate(db, s)
    bill = initial.get("carts", {}).get(mode)
    if not bill or category not in initial["sections"]:
        raise HTTPException(409, "No matching cart category")
    held = {
        i["category"]: {"id": i["id"], "quantity": i["quantity"]}
        for g in bill["groups"]
        for i in g["items"]
    }
    rows = catalogue(db, s["college"])
    req = Requirements.model_validate(s["requirements"])
    options = []
    for item in initial["sections"][category]:
        revised = plan(
            req,
            rows,
            {**held, category: {"id": item["id"]}},
            settings.CART_SEARCH_LIMIT,
        )
        total = revised["minimum_feasible"]
        if total is not None:
            options.append(
                {
                    **item,
                    "updated_total": total,
                    "difference": total - bill["total"],
                    "over_budget": total > initial["budget"],
                }
            )
    return options
