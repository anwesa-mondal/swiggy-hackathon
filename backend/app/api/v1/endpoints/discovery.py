from uuid import UUID
from pydantic import BaseModel, Field

from fastapi import APIRouter, Depends
from app.dependencies import get_current_user
from app.services.campus_db import database, required, student
from app.services.party_planner import catalogue

router = APIRouter()
DB = Depends(database, scope="function")


@router.get("/auth-config")
def auth_config():
    from app.config import settings
    return {"url":settings.SUPABASE_URL,"key":settings.SUPABASE_PUBLISHABLE_KEY}


@router.get("/workspace")
def workspace(user=Depends(get_current_user), db=DB):
    restaurants = db.execute("""select r.id,r.name from campus.operators o
        join public.restaurants r on r.id=o.restaurant where o.account=%s order by name""",(user.id,)).fetchall()
    return {"restaurants": restaurants}


@router.get("/groups")
def active_groups(identity=Depends(student), db=DB):
    account, college = identity
    cid = college["id"]
    return db.execute("""select g.*,r.name,s.pay_until,s.reason,
        (select count(*) from public.group_members where group_order_id=g.id) members,
        (select payment_status from public.contributions where group_order_id=g.id and student_id=%s) payment,
        exists(select 1 from public.group_members m where m.group_order_id=g.id
        and m.student_id=%s) as joined from campus.shared s join public.group_orders g on g.id=s.id
        join public.restaurants r on r.id=g.restaurant_id where s.college=%s and
        ((g.status='open' and g.deadline>now()) or exists(select 1 from public.group_members m
        where m.group_order_id=g.id and m.student_id=%s)) order by g.deadline""",(account,account,cid,account)).fetchall()

@router.get("/discover")
def discover(identity=Depends(student), db=DB):
    account, college = identity
    cid = college["id"]
    gates = db.execute("""select id,gate_name from public.gates where college_id=%s order by gate_name""",(cid,)).fetchall()
    pref = db.execute("""select p.gate from campus.preferences p join public.gates g on g.id=p.gate
        where p.account=%s and g.college_id=%s""",(account,cid)).fetchone()
    restaurants = db.execute("""select r.id,r.name,r.minimum_order,c.eta,f.image,f.alt,f.source,f.credit,f.license
        from campus.coverage c join public.restaurants r on r.id=c.restaurant
        left join campus.photo f on f.restaurant=r.id where c.college=%s order by r.name""",(cid,)).fetchall()
    groups = active_groups(identity,db)
    photos=db.execute("""select f.* from campus.dish_photo f join public.menu_items m on m.id=f.item
        join campus.coverage c on c.restaurant=m.restaurant_id where c.college=%s""",(cid,)).fetchall()
    return {"penalty":college["penalty"],"payment_minutes":college["payment_minutes"],"college":cid,"account":account,"gate":pref["gate"] if pref else None,"gates":gates,"photos":photos,
            "restaurants":restaurants,"items":catalogue(db,cid),"groups":groups,
            "prompts":db.execute("select prompt,requirements from campus.prompts where college=%s",(cid,)).fetchall(),
            "orders":db.execute("""select o.id,o.session,o.bill,s.requirements->>'gate' gate from campus.orders o
                join campus.sessions s on s.id=o.session where o.account=%s and s.college=%s""",(account,cid)).fetchall()}


@router.put("/gate/{gate}")
def choose_gate(gate:UUID,identity=Depends(student),db=DB):
    required(db.execute("select id from public.gates where id=%s and college_id=%s",(gate,identity[1]["id"])).fetchone())
    db.execute("""insert into campus.preferences values (%s,%s) on conflict(account) do update set gate=excluded.gate""",(identity[0],gate))
    return {"gate":gate}


@router.get("/operator/offers")
def operator_offers(user=Depends(get_current_user),db=DB):
    return db.execute("""select b.*,p.college,p.cuisine,r.name from campus.bids b
        join campus.pools p on p.id=b.pool join campus.operators o on o.restaurant=b.restaurant
        join public.restaurants r on r.id=b.restaurant where o.account=%s order by b.deadline desc""",(user.id,)).fetchall()


class NewGroup(BaseModel):
    restaurant: UUID
    gate: UUID
    minutes: int = Field(default=60, ge=1, le=1440)


@router.post("/groups")
def new_group(body:NewGroup,identity=Depends(student),db=DB):
    account,c=identity
    gate=required(db.execute("""select gate_name from public.gates g join campus.coverage v on v.college=g.college_id
        where g.id=%s and g.college_id=%s and v.restaurant=%s""",(body.gate,c["id"],body.restaurant)).fetchone())
    session=db.execute("insert into campus.sessions(college,account) values (%s,%s) returning id",(c["id"],account)).fetchone()
    group=db.execute("""insert into public.group_orders(creator_id,restaurant_id,delivery_gate,deadline)
        values (%s,%s,%s,now()+make_interval(mins=>%s)) returning id""",(account,body.restaurant,gate["gate_name"],body.minutes)).fetchone()
    db.execute("insert into campus.shared values (%s,%s,%s,%s)",(group["id"],session["id"],body.restaurant,c["id"]))
    db.execute("insert into public.group_members(group_order_id,student_id) values (%s,%s)",(group["id"],account))
    return group
