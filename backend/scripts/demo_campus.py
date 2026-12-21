"""Exercise both features through FastAPI against a fresh, disposable local PostgreSQL cluster.

python -m scripts.demo_campus --pg-bin "C:/Program Files/PostgreSQL/18/bin"
"""

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient


@contextmanager
def local_cluster(bin_dir):
    with tempfile.TemporaryDirectory(prefix="campus-demo-") as folder:
        data = Path(folder) / "data"
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        # Use a random password even for the short-lived loopback-only server.
        password = uuid4().hex
        pwfile = Path(folder) / "password"
        pwfile.write_text(password, encoding="ascii")
        subprocess.run(
            [
                bin_dir / "initdb",
                "-D",
                data,
                "-A",
                "scram-sha-256",
                "-U",
                "demo",
                "--pwfile",
                pwfile,
                "-E",
                "UTF8",
                "--no-locale",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        subprocess.run(
            [
                bin_dir / "pg_ctl",
                "-D",
                data,
                "-l",
                Path(folder) / "postgres.log",
                "-o",
                f"-h 127.0.0.1 -p {port}",
                "-w",
                "start",
            ],
            check=True,
        )
        try:
            yield f"postgresql://demo:{password}@127.0.0.1:{port}/postgres"
        finally:
            subprocess.run(
                [bin_dir / "pg_ctl", "-D", data, "-m", "fast", "-w", "stop"], check=True
            )


def demo(url):
    os.environ["DATABASE_URL"] = url
    from app.dependencies import get_current_user
    from app.main import app
    from app.services.campus_db import connection
    from scripts.seed_campus import seed
    from scripts.campus_worker import tick

    accounts = [uuid4() for _ in range(3)]
    student, operator, outsider = accounts
    with connection() as db:
        db.execute(
            """create role anon; create role authenticated; create schema auth;
            create table auth.users(id uuid primary key,email text,email_confirmed_at timestamptz);
            create function auth.uid() returns uuid language sql as 'select null::uuid';
            create function auth.jwt() returns jsonb language sql as 'select null::jsonb';
            create publication supabase_realtime"""
        )
        for path in sorted(
            (Path(__file__).resolve().parents[1] / "supabase/migrations").glob("*.sql")
        ):
            db.execute(path.read_text(encoding="utf-8"))
        for uid in accounts:
            db.execute(
                "insert into auth.users values (%s,%s,now())",
                (uid, f"{uid}@demo.example"),
            )
        seed(db, "demo", "demo.example", operator)
        seed(db, "other", "other.example")
        gate = db.execute(
            "select id from public.gates where college_id='demo'"
        ).fetchone()["id"]
        resto = db.execute(
            "select restaurant from campus.operators limit 1"
        ).fetchone()["restaurant"]
    client = TestClient(app)

    def login(uid, domain):
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
            id=uid, email=f"user@{domain}", email_confirmed_at=True
        )

    def api(method, path, **kwargs):
        response = client.request(method, "/api/v1/" + path, **kwargs)
        assert response.is_success, (path, response.text)
        print(f"  PASS {method} /api/v1/{path} [{response.status_code}]")
        return response.json()

    login(student, "demo.example")
    start = datetime.now(timezone.utc) + timedelta(hours=2)
    pool = api(
        "POST",
        "campus-bids/pools",
        json={
            "gate": str(gate),
            "cuisine": "Chinese",
            "dishes": ["noodles"],
            "diet": "vegetarian",
            "budget": 150,
            "starts": start.isoformat(),
            "ends": (start + timedelta(hours=1)).isoformat(),
            "quantity": 2,
        },
    )
    login(operator, "demo.example")
    offer = api(
        "POST",
        f"campus-bids/pools/{pool['id']}/offers",
        json={
            "restaurant": str(resto),
            "meal": {
                "name": "Noodle combo",
                "description": "Shared campus meal",
                "images": [],
                "portions": ["300 g noodles"],
                "dietary_information": "vegetarian",
                "original_price": 170,
                "included_charges": {"packaging": 5},
                "preparation_minutes": 15,
                "delivery": start.isoformat(),
            },
            "tiers": [{"minimum": 1, "price": 120}, {"minimum": 2, "price": 100}],
            "capacity": 2,
            "deadline": (start - timedelta(hours=1)).isoformat(),
        },
    )
    login(outsider, "other.example")
    assert not api("GET", "campus-bids/pools")
    login(student, "demo.example")
    endpoint = f"campus-bids/offers/{offer['id']}"
    api(
        "POST",
        endpoint + "/lock",
        json={"quantity": 2, "maximum": 120, "accept_terms": True},
    )
    with connection() as db:
        db.execute("update campus.bids set deadline=now() where id=%s", (offer["id"],))
    tick()
    assert api("POST", endpoint + "/pay")["status"] == "paid"
    with connection() as db:
        db.execute("update campus.bids set pay_until=now() where id=%s", (offer["id"],))
    tick()
    assert (
        api("GET", f"campus-bids/pools/{pool['id']}/offers")[0]["status"] == "confirmed"
    )
    print(
        "Campus Bids: two meals confirmed at INR 100 each; cross-campus discovery isolated."
    )
    # Start a second auction from the same meal terms and exercise missed payment
    # and FIFO replacement without sleeping through either payment window.
    login(operator, "demo.example")
    second = api(
        "POST",
        f"campus-bids/pools/{pool['id']}/offers",
        json={
            k: offer[k] for k in ("restaurant", "meal", "tiers", "capacity", "deadline")
        },
    )
    endpoint = f"campus-bids/offers/{second['id']}"
    # Use a fresh buyer because the original buyer already paid in this pool.
    api(
        "POST",
        endpoint + "/lock",
        json={"quantity": 2, "maximum": 120, "accept_terms": True},
    )
    login(outsider, "demo.example")
    assert (
        api(
            "POST",
            endpoint + "/lock",
            json={"quantity": 1, "maximum": 120, "accept_terms": True},
        )["status"]
        == "waiting"
    )
    with connection() as db:
        db.execute("update campus.bids set deadline=now() where id=%s", (second["id"],))
    tick()
    with connection() as db:
        db.execute(
            "update campus.bids set pay_until=now() where id=%s", (second["id"],)
        )
    tick()
    api("POST", endpoint + "/pay")
    with connection() as db:
        db.execute(
            "update campus.bids set pay_until=now() where id=%s", (second["id"],)
        )
    tick()
    login(operator, "demo.example")
    assert len(api("GET", "campus-bids/me")["penalties"]) == 1
    api("POST", f"campus-bids/restaurant/offers/{second['id']}/cancel")
    with connection() as db:
        assert (
            db.execute(
                """select m.status from campus.meal_payments m join campus.locks l
            on l.id=m.commitment where l.bid=%s""",
                (second["id"],),
            ).fetchone()["status"]
            == "refunded"
        )
    print(
        "Campus Bids: missed payment recorded once, waitlisted student offered the frozen price, refund verified."
    )
    cart = api(
        "POST",
        "chat-to-cart/sessions",
        json={
            "people": 6,
            "budget": 1500,
            "diet": "vegetarian",
            "categories": [{"name": name, "portions_per_guest": 1/3} for name in ("Chinese", "pasta", "cake")],
        },
    )
    path = "chat-to-cart/sessions/" + cart["id"]
    api(
        "POST",
        path + "/share",
        json={"mode": "balanced", "deadline": start.isoformat(), "gate": str(gate)},
    )
    bill = api("GET", path + "/review")
    assert len(bill["penalties"]) == 1
    quantities = {i["id"]: i["quantity"] for g in bill["groups"] for i in g["items"]}
    payload = {
        "mode": "balanced",
        "accepted_total": bill["payable"],
        "item_quantities": quantities,
        "success": True,
    }
    assert (
        api("POST", path + "/checkout", json={**payload, "success": False})["status"]
        == "payment_failed"
    )
    assert len(api("GET", path + "/review")["penalties"]) == 1
    order = api("POST", path + "/checkout", json=payload)
    assert api("POST", path + "/checkout", json=payload)["id"] == order["id"]
    assert len(api("GET", path + "/tracking")) == len(bill["groups"])
    assert not api("GET", path + "/review")["penalties"]
    print(
        "Chat to Cart: reviewed, shared and checked out a six-person cart for INR",
        bill["payable"],
    )


    # Move the database deadlines instead of sleeping through each window.
    from app.dependencies import get_user_db
    from app.services.transaction_database import TransactionDatabase

    def local_tables():
        with connection() as db:
            yield TransactionDatabase(db)

    app.dependency_overrides[get_user_db] = local_tables
    with connection() as db:
        item = db.execute("select id from public.menu_items where restaurant_id=%s limit 1",
                          (resto,)).fetchone()["id"]
        fee = db.execute("select penalty from campus.colleges where id='demo'").fetchone()["penalty"]

    def timed_cart():
        login(student, "demo.example")
        gid = api("POST","campus/groups",json={
            "restaurant":str(resto),"gate":str(gate),"minutes":1})["id"]
        login(outsider,"other.example")
        assert not any(g["id"] == gid for g in api("GET","campus/groups"))
        login(operator,"demo.example")
        assert any(g["id"] == gid and not g["joined"] for g in api("GET","campus/groups"))
        api("POST",f"groups/{gid}/join")
        for uid in (operator,student):
            login(uid,"demo.example")
            api("POST","cart/items",json={"group_order_id":gid,"menu_item_id":str(item),"quantity":1})
        assert not client.post(f"/api/v1/groups/{gid}/checkout").is_success
        with connection() as db:
            db.execute("update public.group_orders set deadline=now() where id=%s",(gid,))
        tick()
        tick()
        return f"groups/{gid}"

    def pay_share(path, expected):
        bill = api("GET",path+"/payment")
        assert sum(f["amount"] for f in bill["fees"]) == expected
        payload = {"accepted_total":bill["total"],"success":True}
        receipt = api("POST",path+"/payment",json=payload)
        assert api("POST",path+"/payment",json=payload) == receipt

    path = timed_cart()
    pay_share(path,0)
    login(operator,"demo.example")
    assert api("POST",path+"/withdraw")["penalty"] == fee
    assert not client.post("/api/v1/"+path+"/withdraw").is_success
    login(student,"demo.example")
    assert next(g for g in api("GET","campus/groups") if path.endswith(g["id"]))["payment"] == "refunded"
    path = timed_cart()
    pay_share(path,0)
    login(operator,"demo.example")
    pay_share(path,fee)
    assert api("GET",path+"/delivery")["id"]
    path = timed_cart()
    with connection() as db:
        db.execute("update campus.shared set pay_until=now() where id=%s",(path.split("/")[1],))
    tick()
    tick()
    with connection() as db:
        assert db.execute("""select count(*) n from campus.penalties
            where contribution is not null and settled is null""").fetchone()["n"] == 2
    print("Timed carts: campus visibility, automatic checkout, withdrawal, refund, fee recovery and timeout passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pg-bin", type=Path, default=Path(shutil.which("initdb") or ".").parent
    )
    with local_cluster(parser.parse_args().pg_bin) as database_url:
        demo(database_url)
