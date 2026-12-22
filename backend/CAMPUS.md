# Campus Bids and Chat to Cart

Run these commands from the backend directory. The API uses the existing Supabase bearer token. Register a confirmed college email through Supabase Auth. The server derives the campus from the verified email domain. A trusted database operator maps restaurant operators to restaurants and restaurants to their service areas.

```powershell
uv sync --frozen
uv run python scripts/migrate.py
uv run python -m scripts.seed_campus --college YOUR_COLLEGE_ID --domain YOUR_COLLEGE_DOMAIN --operator RESTAURANT_USER_UUID
uv run fastapi dev app/main.py
```

In another terminal run `uv run python -m scripts.campus_worker` to close offers, release waitlist slots and finalize orders. Docker Compose also includes this worker. The existing backend environment supplies the Supabase credentials, database URL and Gemini configuration. Optional settings are `CAMPUS_POLL_SECONDS` and `CART_SEARCH_LIMIT`. Seed only a demo campus. The script provisions sample menus and grants the specified operator access to those sample restaurants.

## Disposable demo

Run the universal checker from the backend directory with `uv run python test_gatepool.py --local`. It runs the GatePool regression suite and an isolated database demo. To check a running deployment, run `uv run python test_gatepool.py --live` with `BASE_URL`, the same backend database configuration, and a verified demo student's `STUDENT_TOKEN`. Live mode creates orders. Supply `RESTAURANT_TOKEN` for an operator mapped to the campus. Supply `ADMIN_TOKEN` and `DRIVER_TOKEN` for delivery checks and `DEMO_DRIVER_PHONE` when provisioning a new driver. The live runner reports database read-backs, failed sections, and any OpenAPI operations it did not exercise. Add `--strict` to treat unexercised operations as failures.

```powershell
uv run python -m scripts.demo_campus --pg-bin "C:/Program Files/PostgreSQL/18/bin"
```

The script creates a password-protected loopback PostgreSQL cluster, applies all migrations, seeds two campuses, substitutes test identities at the authentication boundary, exercises both features through FastAPI, then removes the temporary cluster. It simulates time passing in the disposable database. The demo uses structured cart requirements. The messages endpoint uses the configured Gemini client.

## API flows

Interactive request schemas are available at `/docs`. Paths below use the default `/api/v1` prefix.

- Create or join demand with `POST /campus-bids/pools`. Restaurants discover aggregated demand at `GET /campus-bids/restaurant/demand`. Submit and compare offers at `/campus-bids/pools/{pool}/offers`. Supply inclusive tier prices and disclose their included charges.
- Get share and consent details at `GET /campus-bids/offers/{bid}/invite`. Submit quantity, maximum unit price and explicit terms acceptance to `/lock`. The response distinguishes a commitment from a waitlist entry. Review commitments and individual penalty sources at `/campus-bids/me`.
- Pay or cancel at `POST /campus-bids/offers/{bid}/pay` or `/cancel`. If paid volume misses the frozen tier, the restaurant can honour the price or cancel and refund through `/campus-bids/restaurant/offers/{bid}/{decision}`. The server never reprices a payment. Designated database admins can record verified exceptions.
- Subscribe to `/campus-bids/live?after=0` over WebSocket. Send the Supabase bearer token as the first text frame. Reconnect with the last received event ID. HTTP clients can poll `/campus-bids/events?after=0`.
- Start a conversation with `POST /chat-to-cart/sessions` and an empty object or structured requirements. Post text to `/sessions/{id}/messages` under the same prefix. Categories can specify portions per guest. Recommendations use menu IDs, current availability, service area, opening hours, serving sizes, restaurant minimums, coupons and estimated arrival times.
- Choose a mode, preview swaps with `GET /sessions/{id}/swaps?category=...`, and preserve an item with `POST /sessions/{id}/selection`. A null item removes that lock. Review the bill at `/review`, then post the accepted total, item quantities, mode and mock payment outcome to `/checkout`. `/tracking` returns restaurant-specific child orders.
- Convert a plan using `/share`. Existing group APIs support inviting classmates and editing each restaurant's cart. `/shared-review` requotes those live carts together. Checkout of edited shared carts uses the existing group flow. Only solo shared carts can still be paid directly from the original plan. Direct payment closes those carts.

### Timed shared carts

- Apply `20261223000003_timed_groups.sql` and run `python -m scripts.campus_worker` alongside the API. The disposable preview runs this worker automatically.
- The creator posts a restaurant UUID, gate UUID and `minutes` (1–1440) to `POST /campus/groups`. `GET /campus/groups` returns open carts at the verified college plus the student's joined carts. Use `POST /groups/{id}/join` and the existing cart routes.
- At expiry the worker locks the basket. Empty carts and carts below the minimum close without charge. Contributors see a frozen food and delivery total at `GET /groups/{id}/payment`. Post `accepted_total` and `success` to the same path. Delivery and parcels are created only after everyone pays.
- During checkout `POST /groups/{id}/withdraw` cancels the order. A timeout charges only unpaid contributors. Previously paid students are refunded in the simulation and their prior fees are restored. A unique contribution ID prevents duplicate fees. The next successful shared, chat or bid payment collects the outstanding balance. Bid payments pass the displayed fee total as the `accepted_fees` query parameter.
