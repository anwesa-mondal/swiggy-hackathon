v# GatePool Backend Documentation

GatePool is a campus group-ordering backend built with **FastAPI**, **Supabase** (PostgreSQL, Auth, Row Level Security, Realtime), **Redis** (menu caching), **LangGraph + Google Gemini** (food recommendations), and **MCP** (Model Context Protocol).

---

## 1. Architecture & Directory Layout

```text
backend/
├── app/
│   ├── main.py                         # FastAPI app, CORS, lifespan (Redis ping), /health
│   ├── config.py                       # Pydantic Settings loaded from .env
│   ├── dependencies.py                 # Bearer JWT auth (get_current_user) & RLS DB client (get_user_db)
│   ├── api/v1/
│   │   ├── router.py                   # Mounts all v1 endpoint routers under /api/v1
│   │   └── endpoints/
│   │       ├── students.py             # GET/PUT /students/me
│   │       ├── gates.py                # GET /gates
│   │       ├── restaurants.py          # GET /restaurants, GET /restaurants/{id}/menu
│   │       ├── groups.py               # Group CRUD, join, billing summary, checkout, delivery & charges
│   │       ├── cart.py                 # Shared cart item CRUD
│   │       ├── delivery_persons.py     # Delivery personnel management & availability
│   │       ├── deliveries.py           # Delivery assignment, status machine, GPS tracking, parcels, charges
│   │       ├── notifications.py        # User notifications & read status
│   │       └── recommendations.py      # POST /recommendations (LangGraph + Gemini)
│   ├── schemas/                        # Pydantic models (student, catalogue, group, cart, delivery, delivery_person, notification, recommendation)
│   ├── services/                       # Business logic (student, catalogue, group, cart, delivery*, parcel, charge, notification)
│   ├── integrations/
│   │   ├── supabase.py                 # Anon/publishable client + per-request JWT client
│   │   └── redis.py                    # Async Redis connection pool
│   ├── agents/                         # LangGraph recommendation workflow & Gemini nodes
│   ├── mcp/server.py                   # FastMCP server exposing read/advisory tools
│   └── core/exceptions.py              # Domain exceptions (NotFoundError, ForbiddenError, ValidationError)
├── supabase/migrations/                # Ordered SQL migrations & seed data
├── scripts/migrate.py                  # Python migration runner (tracks applied files in _migrations)
├── tests/                              # Pytest suite (test_health.py, test_api.py, test_delivery.py — 12 tests)
├── Dockerfile & docker-compose.yml     # Containerized API (hot-reload) + Redis
├── test_gatepool.py                    # Live end-to-end API smoke test script
└── test_console.html                   # Interactive browser API test console
```

---

## 2. Environment Variables (`.env`)

| Variable | Description | Example |
|---|---|---|
| `APP_NAME` | Service title | `GatePool` |
| `APP_ENV` | Environment name | `development` |
| `API_V1_PREFIX` | API prefix | `/api/v1` |
| `FRONTEND_ORIGIN` | Allowed CORS origin | `http://localhost:5173` |
| `SUPABASE_URL` | Supabase project URL | `https://xxx.supabase.co` |
| `SUPABASE_PUBLISHABLE_KEY` | Supabase publishable/anon key | `sb_publishable_...` |
| `DATABASE_URL` | Direct Postgres URI for migrations | `postgresql://postgres:...@db.xxx.supabase.co:5432/postgres` |
| `REDIS_URL` | Redis connection URL (`redis://redis:6379/0` in Docker) | `redis://localhost:6379/0` |
| `GEMINI_API_KEY` | Google Gemini API key | `...` |
| `GEMINI_MODEL` | Gemini model name | `gemini-3.5-flash-lite` |
| `ADMIN_USER_IDS` | Comma-separated admin UUIDs (synced to `public.admin_users` by `migrate.py`) | `uuid-1,uuid-2` |
| `DELIVERY_MAX_ACTIVE_ASSIGNMENTS` | Max concurrent active deliveries per driver | `2` |
| `DEFAULT_DELIVERY_FEE` | Default delivery fee in INR at checkout | `60.0` |
| `DEFAULT_DELIVERY_ALLOCATION_METHOD` | Default fee split (`equal` or `proportional`) | `proportional` |
| `PARCEL_OTP_TTL_MINUTES` | Parcel collection OTP expiry window | `120` |
| `PARCEL_OTP_MAX_ATTEMPTS` | Max failed OTP attempts before regeneration required | `5` |
| `LOCATION_UPDATE_MIN_INTERVAL_SECONDS` | Minimum seconds between GPS updates per delivery | `5` |

---

## 3. Database Schema & RLS

Managed by `scripts/migrate.py` using `supabase/migrations/`:

| Table | Purpose | RLS Summary |
|---|---|---|
| `students` | Student profile (`id`, `name`, `college_id`, `hostel`) linked to `auth.users` | Authenticated read; insert/update own row (`auth.uid() = id`) |
| `gates` | Campus collection gates (`id`, `college_id`, `gate_name`) | Public (`anon` + `authenticated`) read |
| `restaurants` | Restaurant catalogue (`id`, `name`, `location`, `minimum_order`) | Public read |
| `menu_items` | Menu items (`id`, `restaurant_id`, `name`, `price`, `available`) | Public read |
| `group_orders` | Group sessions (`id`, `creator_id`, `restaurant_id`, `delivery_gate`, `deadline`, `status`) | Authenticated read; creator insert/update |
| `group_members` | Group participants (`id`, `group_order_id`, `student_id`) | Authenticated read; self insert/delete |
| `cart_items` | Shared cart items (`id`, `group_order_id`, `student_id`, `menu_item_id`, `quantity`) | Authenticated read; own items in `open` groups only |
| `contributions` | Per-student split (`id`, `group_order_id`, `student_id`, `amount`, `payment_status`) | Authenticated read; self or group creator insert/update |
| `delivery_persons` | Delivery partners (`id`, `user_id`, `name`, `phone`, `college_id`, `is_available`, `is_active`, `current_latitude/longitude`) | Admin create/manage; partner updates own availability |
| `deliveries` | Group delivery lifecycle (`id`, `group_order_id`, `delivery_person_id`, `status`, timestamps, `delivery_fee`) | Group members, assigned partner, admin |
| `delivery_status_history` | Audit log of every delivery status transition | Group members, assigned partner, admin |
| `delivery_locations` | GPS coordinates (`latitude`, `longitude`, `recorded_at`) | Assigned partner insert; group members/admin read |
| `notifications` | Persistent + Realtime user notifications (`dedupe_key` for idempotency) | Own notifications only (`auth.uid() = user_id`) |
| `delivery_parcels` | Per-student parcel OTP hashes (`verification_code_hash`, `collection_status`) | Student sees own; assigned partner/admin see delivery parcels |
| `delivery_charges` | Delivery fee & allocation strategy (`equal` or `proportional`) | Group members, assigned partner, admin |
| `admin_users` | Admin user UUIDs synced from `ADMIN_USER_IDS` | Self select; checked by `public.is_admin_user()` RLS |

Supabase Realtime is enabled on `group_orders`, `group_members`, `cart_items`, `contributions`, `deliveries`, `delivery_locations`, `notifications`, and `delivery_parcels`.

---

## 4. API Reference

Base URL: `http://127.0.0.1:8000`  
Interactive Swagger docs: `http://127.0.0.1:8000/docs`

Protected endpoints require header: `Authorization: Bearer <supabase_access_token>`

### Health
- `GET /health` *(Public)* — Returns `{"status": "ok", "service": "GatePool", "redis_available": bool}`.

### Catalogue
- `GET /api/v1/gates?college_id=` *(Public)* — List campus delivery gates.
- `GET /api/v1/restaurants` *(Public)* — List restaurants with `minimum_order`.
- `GET /api/v1/restaurants/{restaurant_id}/menu` *(Public)* — List menu items (cached in Redis for 300s under `menu:{restaurant_id}`).

### Students
- `GET /api/v1/students/me` *(Auth)* — Get current student profile (`404` if not yet created).
- `PUT /api/v1/students/me` *(Auth)* — Create or update profile: `{"name", "college_id", "hostel"}`.

### Groups & Billing
- `GET /api/v1/groups` *(Auth)* — List all `open` group orders.
- `POST /api/v1/groups` *(Auth)* — Create a group order (`{"restaurant_id", "delivery_gate", "deadline"}`) and auto-add creator to `group_members`.
- `GET /api/v1/groups/{group_id}` *(Auth)* — Get a single group order.
- `POST /api/v1/groups/{group_id}/join` *(Auth)* — Join an `open` group order.
- `GET /api/v1/groups/{group_id}/summary` *(Auth, Member)* — Server-side calculation of per-student `contributions`, `total_amount`, and `meets_minimum_order`.
- `POST /api/v1/groups/{group_id}/checkout` *(Auth, Creator)* — Validates non-empty cart and `minimum_order`, then transitions status to `ordered`.

### Shared Cart
- `POST /api/v1/cart/items` *(Auth, Member)* — Add item (`{"group_order_id", "menu_item_id", "quantity"}`). Validates open group, membership, restaurant match, and availability.
- `GET /api/v1/cart/{group_order_id}` *(Auth, Member)* — List all items in the group's shared cart.
- `PATCH /api/v1/cart/items/{item_id}` *(Auth, Owner)* — Update quantity (`{"quantity": 1..20}`).
- `DELETE /api/v1/cart/items/{item_id}` *(Auth, Owner)* — Remove item (`204 No Content`).

### AI Recommendations (LangGraph + Gemini)
- `POST /api/v1/recommendations` *(Auth)* — Advisory recommendations from real menu items:
  `{"restaurant_id", "request", "budget"?, "group_size"?, "preferences"?}` → `{"recommendations": [...], "explanation": "..."}`.

### Delivery Personnel
- `POST /api/v1/delivery-persons` *(Admin)* — Create delivery personnel.
- `GET /api/v1/delivery-persons` *(Admin)* — List delivery personnel.
- `PATCH /api/v1/delivery-persons/me/availability` *(Delivery Person)* — Toggle `is_available`.
- `GET /api/v1/delivery-persons/me/deliveries` *(Delivery Person)* — List assigned deliveries.

### Delivery Lifecycle, Tracking, Parcels & Charges
- `GET /api/v1/groups/{group_id}/delivery` *(Auth, Member/Driver/Admin)* — Retrieve group's delivery record.
- `GET /api/v1/groups/{group_id}/charges` *(Auth, Member/Admin)* — Retrieve per-student food + delivery fee breakdown.
- `POST /api/v1/deliveries/{delivery_id}/assign` *(Admin)* — Assign or reassign a delivery person (auto or manual).
- `GET /api/v1/deliveries/{delivery_id}` *(Auth, Member/Driver/Admin)* — Fetch delivery details.
- `POST /api/v1/deliveries/{delivery_id}/accept` *(Delivery Person)* — Accept assignment (`assigned → accepted`).
- `POST /api/v1/deliveries/{delivery_id}/reject` *(Delivery Person)* — Reject assignment (`assigned → rejected`, notifies admin).
- `PATCH /api/v1/deliveries/{delivery_id}/status` *(Delivery Person / Admin)* — Validated state transition (`picked_up`, `out_for_delivery`, `arrived_at_gate`, `completed`, `cancelled`, `failed`).
- `GET /api/v1/deliveries/{delivery_id}/history` *(Auth, Member/Driver/Admin)* — Fetch status transition history.
- `POST /api/v1/deliveries/{delivery_id}/location` *(Delivery Person)* — Submit GPS coordinates (rate-limited).
- `GET /api/v1/deliveries/{delivery_id}/location` *(Auth, Member/Driver/Admin)* — Get latest GPS location & delivery gate.
- `GET /api/v1/deliveries/{delivery_id}/parcels` *(Auth)* — List parcel collection statuses (without OTPs).
- `POST /api/v1/deliveries/{delivery_id}/parcels/{parcel_id}/verify` *(Delivery Person / Admin)* — Verify 6-digit OTP; auto-completes delivery when all parcels are collected.
- `POST /api/v1/deliveries/{delivery_id}/parcels/{parcel_id}/regenerate-code` *(Student Owner / Admin)* — Regenerate expired/locked OTP.
- `POST /api/v1/deliveries/{delivery_id}/charges/calculate` *(Admin)* — Calculate & allocate delivery fee (`equal` or `proportional`, exact paise math).

### Notifications
- `GET /api/v1/notifications` *(Auth)* — Fetch current user's notifications.
- `PATCH /api/v1/notifications/{notification_id}/read` *(Auth)* — Mark notification as read.

---

## 5. Common Commands

```powershell
cd backend

# Run database migrations
.venv\Scripts\python.exe scripts/migrate.py

# Run test suite (12 unit/integration tests)
.venv\Scripts\pytest.exe -v

# Run live end-to-end smoke test against running server
$env:STUDENT_TOKEN = "<supabase_jwt>"
$env:ADMIN_TOKEN = "<admin_jwt>"
.venv\Scripts\python.exe test_gatepool.py

# Start API locally (no Docker)
.venv\Scripts\fastapi.exe dev app/main.py

# Start API + Redis with Docker (hot-reload enabled)
docker compose up -d

# Run MCP server
.venv\Scripts\python.exe -m app.mcp.server
```
