from types import SimpleNamespace
import uuid

from fastapi.testclient import TestClient

from app.dependencies import get_current_user, get_user_db
from app.main import app


class FakeResponse:
    def __init__(self, data):
        self.data = data


class FakeQuery:
    def __init__(self, tables: dict[str, list[dict]], table_name: str):
        self.tables = tables
        self.table_name = table_name
        self.op = "select"
        self.filters: list[tuple[str, object]] = []
        self.payload = None
        self.on_conflict: str | None = None
        self.single = False

    def select(self, *_args, **_kwargs):
        self.op = "select"
        return self

    def insert(self, payload, **_kwargs):
        self.op = "insert"
        self.payload = payload
        return self

    def upsert(self, payload, on_conflict: str | None = None, **_kwargs):
        self.op = "upsert"
        self.payload = payload
        self.on_conflict = on_conflict
        return self

    def update(self, payload):
        self.op = "update"
        self.payload = payload
        return self

    def delete(self):
        self.op = "delete"
        return self

    def eq(self, col: str, val):
        self.filters.append((col, val))
        return self

    def order(self, *_args, **_kwargs):
        return self

    def maybe_single(self):
        self.single = True
        return self

    def _matches(self, row: dict) -> bool:
        return all(row.get(k) == v for k, v in self.filters)

    def execute(self):
        rows = self.tables.setdefault(self.table_name, [])

        if self.op == "select":
            matched = [dict(r) for r in rows if self._matches(r)]
            if self.single:
                return FakeResponse(matched[0] if matched else None)
            return FakeResponse(matched)

        if self.op == "insert":
            item = dict(self.payload)
            item.setdefault("id", str(uuid.uuid4()))
            rows.append(item)
            return FakeResponse([dict(item)])

        if self.op == "upsert":
            item = dict(self.payload)
            conflict_cols = [c.strip() for c in (self.on_conflict or "id").split(",")]
            for idx, existing in enumerate(rows):
                if all(existing.get(c) == item.get(c) for c in conflict_cols):
                    updated = {**existing, **item}
                    rows[idx] = updated
                    return FakeResponse([dict(updated)])
            item.setdefault("id", str(uuid.uuid4()))
            rows.append(item)
            return FakeResponse([dict(item)])

        if self.op == "update":
            updated_rows = []
            for idx, existing in enumerate(rows):
                if self._matches(existing):
                    updated = {**existing, **self.payload}
                    rows[idx] = updated
                    updated_rows.append(dict(updated))
            return FakeResponse(updated_rows)

        if self.op == "delete":
            kept = []
            deleted = []
            for r in rows:
                if self._matches(r):
                    deleted.append(dict(r))
                else:
                    kept.append(r)
            self.tables[self.table_name] = kept
            return FakeResponse(deleted)

        raise AssertionError(f"Unsupported op: {self.op}")


class FakeSupabase:
    def __init__(self, tables: dict[str, list[dict]]):
        self.tables = tables

    def table(self, name: str) -> FakeQuery:
        return FakeQuery(self.tables, name)


def _make_tables():
    return {
        "students": [],
        "gates": [
            {"id": "g1", "college_id": "campus-01", "gate_name": "Main Gate"},
            {"id": "g2", "college_id": "campus-02", "gate_name": "East Gate"},
        ],
        "restaurants": [
            {
                "id": "r1",
                "name": "Spice Junction",
                "location": "MG Road",
                "minimum_order": 200.0,
            },
            {
                "id": "r2",
                "name": "Midnight Slice",
                "location": "Tech Park",
                "minimum_order": 150.0,
            },
        ],
        "menu_items": [
            {
                "id": "m1",
                "restaurant_id": "r1",
                "name": "Paneer Bowl",
                "price": 180.0,
                "available": True,
            },
            {
                "id": "m2",
                "restaurant_id": "r1",
                "name": "Masala Chaas",
                "price": 45.0,
                "available": True,
            },
            {
                "id": "m3",
                "restaurant_id": "r1",
                "name": "Sold Out Wrap",
                "price": 120.0,
                "available": False,
            },
            {
                "id": "m4",
                "restaurant_id": "r2",
                "name": "Margherita Pizza",
                "price": 240.0,
                "available": True,
            },
        ],
        "group_orders": [],
        "group_members": [],
        "cart_items": [],
        "contributions": [],
        "delivery_persons": [],
        "deliveries": [],
        "delivery_status_history": [],
        "delivery_locations": [],
        "notifications": [],
        "delivery_parcels": [],
        "delivery_charges": [],
    }


def test_protected_routes_require_token():
    app.dependency_overrides.clear()
    with TestClient(app) as client:
        res = client.get("/api/v1/students/me")
    assert res.status_code == 401


def test_student_profile_and_catalogue(monkeypatch):
    tables = _make_tables()
    fake_db = FakeSupabase(tables)
    current_user = SimpleNamespace(id="student-1")

    monkeypatch.setattr("app.services.catalogue_service.get_supabase", lambda: fake_db)
    app.dependency_overrides[get_current_user] = lambda: current_user
    app.dependency_overrides[get_user_db] = lambda: fake_db

    try:
        with TestClient(app) as client:
            assert client.get("/api/v1/students/me").status_code == 404

            put_res = client.put(
                "/api/v1/students/me",
                json={"name": "Anwesa", "college_id": "campus-01", "hostel": "H1"},
            )
            assert put_res.status_code == 200
            assert put_res.json()["name"] == "Anwesa"

            get_res = client.get("/api/v1/students/me")
            assert get_res.status_code == 200
            assert get_res.json()["college_id"] == "campus-01"

            gates_res = client.get("/api/v1/gates?college_id=campus-01")
            assert gates_res.status_code == 200
            assert len(gates_res.json()) == 1

            rest_res = client.get("/api/v1/restaurants")
            assert rest_res.status_code == 200
            assert len(rest_res.json()) == 2

            menu_res = client.get("/api/v1/restaurants/r1/menu")
            assert menu_res.status_code == 200
            assert len(menu_res.json()) == 3
    finally:
        app.dependency_overrides.clear()


def test_group_cart_billing_and_checkout_flow():
    tables = _make_tables()
    fake_db = FakeSupabase(tables)
    active_user = {"id": "student-1"}

    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=active_user["id"])
    app.dependency_overrides[get_user_db] = lambda: fake_db

    try:
        with TestClient(app) as client:
            # Creator creates group -> auto-added as member
            g_res = client.post(
                "/api/v1/groups",
                json={
                    "restaurant_id": "r1",
                    "delivery_gate": "Main Gate",
                    "deadline": "2026-12-20T22:00:00Z",
                },
            )
            assert g_res.status_code == 201
            group_id = g_res.json()["id"]

            # List open groups
            list_res = client.get("/api/v1/groups")
            assert list_res.status_code == 200
            assert len(list_res.json()) == 1

            # Student 2 cannot add item before joining
            active_user["id"] = "student-2"
            non_member_res = client.post(
                "/api/v1/cart/items",
                json={"group_order_id": group_id, "menu_item_id": "m1", "quantity": 1},
            )
            assert non_member_res.status_code == 403

            # Student 2 joins group
            join_res = client.post(f"/api/v1/groups/{group_id}/join")
            assert join_res.status_code == 200

            # Wrong restaurant item rejected
            wrong_rest_res = client.post(
                "/api/v1/cart/items",
                json={"group_order_id": group_id, "menu_item_id": "m4", "quantity": 1},
            )
            assert wrong_rest_res.status_code == 400

            # Unavailable item rejected
            unavail_res = client.post(
                "/api/v1/cart/items",
                json={"group_order_id": group_id, "menu_item_id": "m3", "quantity": 1},
            )
            assert unavail_res.status_code == 400

            # Student 2 adds Masala Chaas (45.0)
            c2_res = client.post(
                "/api/v1/cart/items",
                json={"group_order_id": group_id, "menu_item_id": "m2", "quantity": 1},
            )
            assert c2_res.status_code == 201
            c2_item_id = c2_res.json()["id"]

            # Checkout fails below minimum order (45 < 200)
            active_user["id"] = "student-1"
            fail_checkout = client.post(f"/api/v1/groups/{group_id}/checkout")
            assert fail_checkout.status_code == 400

            # Student 1 adds Paneer Bowl (180.0) -> total 225.0 >= 200.0
            c1_res = client.post(
                "/api/v1/cart/items",
                json={"group_order_id": group_id, "menu_item_id": "m1", "quantity": 1},
            )
            assert c1_res.status_code == 201

            # Update & view cart
            active_user["id"] = "student-2"
            patch_res = client.patch(
                f"/api/v1/cart/items/{c2_item_id}", json={"quantity": 2}
            )
            assert patch_res.status_code == 200
            assert patch_res.json()["quantity"] == 2

            cart_list = client.get(f"/api/v1/cart/{group_id}")
            assert cart_list.status_code == 200
            assert len(cart_list.json()) == 2

            # Summary & checkout by creator
            active_user["id"] = "student-1"
            summary = client.get(f"/api/v1/groups/{group_id}/summary")
            assert summary.status_code == 200
            assert summary.json()["total_amount"] == 270.0
            assert summary.json()["meets_minimum_order"] is True

            checkout = client.post(f"/api/v1/groups/{group_id}/checkout")
            assert checkout.status_code == 200
            assert checkout.json()["status"] == "ordered"
            assert checkout.json()["delivery_status"] == "unassigned"
    finally:
        app.dependency_overrides.clear()


def test_recommendations_endpoint_with_fallback(monkeypatch):
    tables = _make_tables()
    fake_db = FakeSupabase(tables)

    async def fake_list_menu_items(restaurant_id: str):
        return [m for m in tables["menu_items"] if m["restaurant_id"] == restaurant_id]

    monkeypatch.setattr("app.services.catalogue_service.get_supabase", lambda: fake_db)
    monkeypatch.setattr("app.agents.nodes.list_menu_items", fake_list_menu_items)
    monkeypatch.setattr("app.agents.nodes._get_llm", lambda: None)
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id="student-1")

    try:
        with TestClient(app) as client:
            res = client.post(
                "/api/v1/recommendations",
                json={
                    "restaurant_id": "r1",
                    "request": "Recommend paneer under Rs 200",
                },
            )
        assert res.status_code == 200
        body = res.json()
        assert len(body["recommendations"]) >= 1
        assert all(item["id"] != "m3" for item in body["recommendations"])
        assert body["explanation"]
    finally:
        app.dependency_overrides.clear()
