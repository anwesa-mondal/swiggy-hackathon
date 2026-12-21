"""Campus presentation fixtures. Commercial terms are simulated."""
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid5
from psycopg.types.json import Jsonb

from app.services.party_planner import Requirements, catalogue, plan

from pathlib import Path
import json

fixture=json.loads(Path(__file__).with_name("fixtures").joinpath("campus_showcase.json").read_text(encoding="utf-8"))
COLLEGE,GATES,MENUS,PHOTOS,PROMPT=(fixture[k] for k in ("college","gates","menus","photos","prompt"))

def key(label):
    return uuid5(NAMESPACE_URL,f"gatepool/{COLLEGE}/demo/{label}")


def seed(db,domain,buyer,friend,operator):
    db.execute("select pg_advisory_xact_lock(hashtextextended(%s,0))",(str(key("seed")),))
    db.execute("insert into campus.colleges values (%s,%s,5,2,20) on conflict(id) do nothing",(COLLEGE,domain.lower()))
    if db.execute("select email_domain from campus.colleges where id=%s",(COLLEGE,)).fetchone()["email_domain"]!=domain.lower():
        raise ValueError("Configured email domain differs from the existing college record")
    gates={}
    for gate in GATES:
        gates[gate]=db.execute("""insert into public.gates(college_id,gate_name) values (%s,%s)
            on conflict(college_id,gate_name) do update set gate_name=excluded.gate_name returning id""",(COLLEGE,gate)).fetchone()["id"]
    items,restaurants={},{}
    listing_photos = fixture.get("swiggy_photos", {})
    for index,(name,menu) in enumerate(MENUS.items()):
        minimum=300 if name=="Domino’s Pizza" else 0
        rid=db.execute("""insert into public.restaurants(name,location,minimum_order) values (%s,%s,%s)
            on conflict(name,location) do update set minimum_order=excluded.minimum_order returning id""",(name,COLLEGE,minimum)).fetchone()["id"]
        restaurants[name]=rid
        db.execute("""insert into campus.coverage values (%s,%s,20,10,0.05,350,30,%s,'00:00','00:00','Asia/Kolkata') on conflict do nothing""",
                   (COLLEGE,rid,20+index*2))
        db.execute("insert into campus.operators values (%s,%s) on conflict do nothing",(operator,rid))
        for title,tag,price,servings,diet,allergens in menu:
            mid=db.execute("""insert into public.menu_items(restaurant_id,name,price) values (%s,%s,%s)
                on conflict(restaurant_id,name) do update set price=excluded.price returning id""",(rid,title,price)).fetchone()["id"]
            items[title]=mid
            db.execute("""insert into campus.food(item,tags,diet,allergens,servings,rating) values (%s,%s,%s,%s,%s,%s)
                on conflict(item) do update set tags=excluded.tags,servings=excluded.servings""",(mid,[tag],diet,allergens,servings,4.1+index%6/10))
            photo=listing_photos.get(title) or fixture["dish_photos"].get(title)
            if photo:
                image,alt,filename,credit,license=photo
                db.execute("update campus.food set image=%s where item=%s",(image,mid))
                db.execute("""insert into campus.dish_photo values (%s,%s,%s,%s,%s) on conflict(item)
                    do update set alt=excluded.alt,source=excluded.source,credit=excluded.credit,license=excluded.license""",
                    (mid,alt,filename if filename.startswith("https://") else "https://commons.wikimedia.org/wiki/File:"+filename,credit,license))
        listing=listing_photos.get(menu[0][0])
        fallback=fixture["dish_photos"].get(menu[0][0])
        if listing or name in PHOTOS or fallback:
            if listing:
                image,alt,filename,credit,license=listing
            elif name in PHOTOS:
                slug,alt,filename,credit,license=PHOTOS[name]
                image="/media/"+slug+".webp"
            else:
                image,alt,filename,credit,license=fallback
            db.execute("""insert into campus.photo values (%s,%s,%s,%s,%s,%s) on conflict(restaurant) do update set image=excluded.image, alt=excluded.alt, source=excluded.source, credit=excluded.credit, license=excluded.license""",
                       (rid,image,alt,filename if filename.startswith("https://") else "https://commons.wikimedia.org/wiki/File:"+filename,credit,license))
    req={"people":6,"budget":1500,"diet":"vegetarian","gate":str(gates[GATES[2]]),
         "categories":[{"name":s,"portions_per_guest":q} for s,q in [("Chinese",0.5),("pizza",1),("chocolate cake",1)]]}
    db.execute("insert into campus.prompts values (%s,%s,%s) on conflict(college,prompt) do update set requirements=excluded.requirements",(COLLEGE,PROMPT,Jsonb(req)))
    if db.execute("select id from campus.sessions where id=%s",(key("session"),)).fetchone():
        return
    clock=datetime.now(timezone.utc)
    start=clock+timedelta(hours=3)
    db.execute("insert into campus.sessions(id,college,account,requirements) values (%s,%s,%s,%s)",(key("session"),COLLEGE,buyer,Jsonb(req)))
    db.execute("insert into public.group_orders(id,creator_id,restaurant_id,delivery_gate,deadline) values (%s,%s,%s,%s,%s)",
               (key("group"),buyer,restaurants["Domino’s Pizza"],GATES[1],clock+timedelta(hours=2)))
    db.execute("insert into campus.shared values (%s,%s,%s,%s)",(key("group"),key("session"),restaurants["Domino’s Pizza"],COLLEGE))
    for uid in (buyer,friend):
        db.execute("insert into public.group_members(group_order_id,student_id) values (%s,%s)",(key("group"),uid))
        db.execute("insert into public.cart_items(group_order_id,student_id,menu_item_id,quantity) values (%s,%s,%s,1)",(key("group"),uid,items["Garlic Breadsticks"]))
    for label in ("open","closed"):
        delivery=start if label=="open" else start+timedelta(minutes=30)
        pool=key(label)
        db.execute("""insert into campus.pools(id,college,gate,cuisine,dishes,diet,budget,starts,ends)
            values (%s,%s,%s,'chinese',%s,'vegetarian',150,%s,%s)""",(pool,COLLEGE,gates[GATES[0]],["noodles"],delivery,delivery+timedelta(minutes=30)))
        for uid,qty in [(friend,9),(buyer,1)]:
            db.execute("insert into campus.members values (%s,%s,%s)",(pool,uid,qty))
        for name in (("Wow! China","Wow! Momo") if label=="open" else ("Wow! China",)):
            bid=key(label+name)
            title=MENUS[name][0][0]
            tiers=[{"minimum":1,"price":"119"},{"minimum":10,"price":"99"}] if name=="Wow! China" else [{"minimum":1,"price":"109"}]
            meal={"name":title+" combo","description":"Campus meal with a sharing portion","images":[],"portions":[title],
                  "dietary_information":"vegetarian","original_price":"159","included_charges":{},"preparation_minutes":20,"delivery":delivery.isoformat()}
            db.execute("""insert into campus.bids(id,pool,restaurant,meal,tiers,capacity,deadline,status,price,pay_until)
                values (%s,%s,%s,%s,%s,30,%s,%s,%s,%s)""",(bid,pool,restaurants[name],Jsonb(meal),Jsonb(tiers),
                    clock+timedelta(hours=1) if label=="open" else clock-timedelta(seconds=1),
                    "open" if label=="open" else "payment",None if label=="open" else 119,None if label=="open" else clock+timedelta(minutes=5)))
            if name=="Wow! China":
                db.execute("""insert into campus.locks(bid,pool,account,quantity,maximum,status)
                    values (%s,%s,%s,%s,119,%s)""",(bid,pool,friend if label=="open" else buyer,9 if label=="open" else 1,"locked" if label=="open" else "payable"))


def preflight(db):
    req=db.execute("select requirements from campus.prompts where college=%s and prompt=%s",(COLLEGE,PROMPT)).fetchone()
    carts=plan(Requirements.model_validate(req["requirements"]),catalogue(db,COLLEGE),{},100000)["carts"]
    assert set(carts)=={"value","balanced","premium"}, "Missing feasible party plans"
    group=db.execute("""select sum(i.quantity*m.price) subtotal,r.minimum_order from public.cart_items i join public.menu_items m on m.id=i.menu_item_id
        join public.restaurants r on r.id=m.restaurant_id where group_order_id=%s group by r.minimum_order""",(key("group"),)).fetchone()
    assert 0<group["minimum_order"]-group["subtotal"]<=109
    assert db.execute("""select sum(l.quantity) n from campus.locks l join campus.bids b on l.bid=b.id
        where b.id=%s and l.status='locked' and b.deadline>now()""",(key("openWow! China"),)).fetchone()["n"]==9
    assert db.execute("select id from campus.bids where id=%s and pay_until>now()",(key("closedWow! China"),)).fetchone()
    print("Ready: shared minimum, tenth-meal price drop, payment window, three party plans.")


if __name__=="__main__":
    import argparse
    from uuid import UUID
    from app.services.campus_db import connection
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain",required=True)
    for role in ("buyer","friend","operator"):
        parser.add_argument("--"+role,type=UUID,required=True)
    args=parser.parse_args()
    with connection() as db:
        seed(db,args.domain,args.buyer,args.friend,args.operator)
        preflight(db)
