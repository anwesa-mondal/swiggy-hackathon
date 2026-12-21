# Swiggy Campus

A college food-ordering prototype that helps classmates reach restaurant minimums, negotiate group prices and plan meals within a budget. Students choose a pickup gate for their verified campus. Restaurants can see pooled demand and price meals by quantity.

**[Watch the narrated demo · 3 min 57 sec](docs/media/swiggy-campus.mp4)** &nbsp; · &nbsp; [Download captions](docs/media/swiggy-campus.srt) &nbsp; · &nbsp; [Run locally](#run-the-showcase)

[![Swiggy Campus discovery screen with the three ordering options, cuisine picker and restaurant search](docs/media/discover.png)](docs/media/swiggy-campus.mp4)

## A day on campus

The recording follows Aanya from lunch to a birthday dinner. The screenshots come from recorded browser sessions, using the Next.js frontend, FastAPI endpoints and an isolated PostgreSQL database. The demo uses simulated accounts, prices and payments. The background cart, restaurant offers and first nine meals are seeded. Two student accounts create and join a new cart during filming. The app processes their payments, the tenth commitment and the birthday request. The video explains the bidding deadline and fulfilment process with graphics. Tracking is shown at confirmation. Restaurant photos come from Swiggy listings, with representative dishes identified in the [catalogue fixture](backend/scripts/fixtures/campus_showcase.json).

| Time | Scene | What to watch |
| --- | --- | --- |
| 00:00 | Campus pickup | Aanya chooses Main Gate. Each shared order shows its own collection point. |
| 00:25 | Shared carts | Aanya sets the timer. A classmate chooses her cart and joins. |
| 01:23 | Automatic checkout | Both students see their share and the ₹20 withdrawal warning. |
| 01:50 | Campus Bids | A restaurant offers a lower price when ten meals are committed. |
| 03:02 | Chat to Cart | Aanya budgets for five people, compares plans and adjusts quantities. |
| 03:41 | Tracking | One checkout creates separate orders for two kitchens. |

![Three paths from a shared cart, a campus meal request or a chat message to payment and tracking](docs/diagrams/ordering-flow.png)

[Edit the ordering flow in Excalidraw](docs/diagrams/ordering-flow.excalidraw)

### Lunch with classmates

Aanya selects Krishna Hostel Gate and starts a one-minute Domino’s cart. As group admin, she sets the countdown. **Active carts** shows every verified student at her college which carts are open, where to collect the food, how many students have joined and how much time remains.

![A classmate choosing a timed order from Active carts](docs/media/active-carts.png)

Aanya’s two portions of garlic breadsticks cost ₹218. Her classmate joins and adds ₹109, clearing the ₹300 minimum. The group shares one ₹60 delivery in proportion to food cost. Aanya pays ₹218 + ₹40 and her classmate pays ₹109 + ₹20. They save **₹60 together** compared with two separate deliveries.

![Shared cart showing the reached minimum, individual contributions and group checkout](docs/media/shared-cart.png)

**When the timer ends**, the basket locks. If the restaurant minimum is met, checkout opens automatically for each student with items. Everyone gets five minutes to pay in the demo. The last successful payment creates one delivery with individual parcels. Empty carts and carts below the minimum close without a fee.

![Individual checkout with a payment countdown and a late withdrawal warning](docs/media/shared-checkout.png)

**Backing out after the timer or missing payment** adds ₹20 to that student’s next successful checkout. Removing items before expiry is free. A withdrawal cancels this order and refunds classmates who already paid. At timeout, only unpaid contributors incur the fee. The film shows the warning and both students paying. The [database demo](backend/scripts/demo_campus.py) exercises withdrawal, timeout, refunds and one-time collection.


### A better price for the club

Students pool requests by pickup gate, food preferences, budget and time. Restaurants can plan a single batch for one campus drop and compete for the bulk order. Each kitchen sets its own campus discount, meal threshold, capacity and deadline. In this demo one account has already committed to nine meals. Aanya checks the cancellation terms and commits to the tenth meal. The quoted price falls from **₹119 to ₹99 per meal**, a ₹200 difference for the group. The tenth commitment changes the quote in the recording. The final price freezes at closing, when the five-minute payment window begins.

| Restaurant view | Student view |
| --- | --- |
| ![Restaurant dashboard showing the one-meal and ten-meal price tiers](docs/media/restaurant-offers.png) | ![Student view comparing offers after the tenth meal unlocks the lower price](docs/media/group-price.png) |

The background worker closes offers, manages payment deadlines and promotes waitlisted students when places become available. Restaurants can review a shortfall if payments fall below the agreed tier.

### A birthday dinner for five

> Pizza and chocolate cake for 5 people. Total budget 2000 rupees. Reserve 500 for cake and 1500 for pizza.

Gemini extracts the requirements from Aanya’s message. The planner checks available dishes, serving sizes, dietary restrictions, restaurant minimums, fees and discounts against the database. Two pizzas at three servings each cover five guests. Dessert has its own budget and serving requirement.

![Chat to Cart showing per-category budgets, serving counts, restaurant charges and quantity controls](docs/media/meal-plan.png)

In this run the balanced plan costs **₹917.85**. Adding one more pizza raises the total to **₹1,168.80**. Students can lock a dish, preview swaps, create a shared cart per restaurant or review the plan for direct mock checkout. Edits made to a shared cart are checked out through the shared-cart flow.

![The confirmed Domino’s Pizza and Campus Bakery orders with separate tracking states](docs/media/tracking.png)

## How it works

![Excalidraw architecture diagram covering the browser, API, identity, meal planning and background worker](docs/diagrams/system-flow.png)

[Download the editable system diagram](docs/diagrams/system-flow.excalidraw). Open either diagram by dragging its source file into [Excalidraw](https://excalidraw.com/).

| Layer | Responsibility |
| --- | --- |
| [Next.js frontend](frontend/app) | App Router screens, shadcn/ui, AI Elements and TanStack AI. The frontend sends requests through `/gateway`. |
| [FastAPI endpoints](backend/app/api/v1/endpoints) | Campus discovery, gate preferences, group membership, meal commitments, checkout and tracking. |
| [Meal planner](backend/app/services/party_planner.py) | Computes serving quantities, prices and feasible value, balanced and premium combinations. |
| [PostgreSQL migrations](backend/supabase/migrations) | Store catalogue, campus access, order state and payment records. Supabase Auth supplies verified identities in connected mode. |
| [Campus worker](backend/scripts/campus_worker.py) | Starts shared checkout, advances timed offers, payment windows and restaurant decisions. |

## Run the showcase

Install Node.js with npm, Python with uv, and PostgreSQL with its command-line tools. The commands below use PowerShell and PostgreSQL 18. Adjust the PostgreSQL binary path for your installation. For free-text meal planning, set `GEMINI_API_KEY` and `GEMINI_MODEL` in `backend/.env` using the [environment template](backend/.env.example).

**Terminal 1** — Start the isolated API from the repository root.

```powershell
cd backend
uv sync --frozen
uv run python -m scripts.preview_campus --pg-bin "C:/Program Files/PostgreSQL/18/bin" --port 8095
```

**Terminal 2** — Set `CAMPUS_API_ORIGIN=http://127.0.0.1:8095` in `frontend/.env.local`, then run these commands from the repository root.

```powershell
cd frontend
npm ci
npm run dev -- --hostname 127.0.0.1 --port 3000
```

Open [Swiggy Campus](http://127.0.0.1:3000). The preview provisions temporary local identities and a seeded database. Use the account menu to switch between Student, Friend, Guest student and Restaurant. Open a separate browser session to watch a second student’s view update.

**Reset demo scenarios** recreates the disposable database for everyone using that preview, including the timed payment example. The current fixture uses IGDTUW with Main Gate, Krishna Hostel Gate and Kaveri Hostel Gate. Campus and pickup choices come from database records.

For a connected deployment, follow the [backend setup](backend/README.md), [Supabase migration and worker guide](backend/CAMPUS.md) and [frontend authentication guide](frontend/README.md). Google sign-in requires provider configuration in Supabase and Google Cloud.

## Verify the flows

Run these commands from `backend`. The first runs the regression suite and local API demo. The second uses a separate disposable API for the browser test and requires the running frontend, Microsoft Edge and a working Gemini configuration.

```powershell
uv run python test_gatepool.py --local
uv run python -m scripts.preview_campus --pg-bin "C:/Program Files/PostgreSQL/18/bin" --port 8093 --check-browser
```

The [browser scenario](frontend/tests/campus.spec.ts) checks saved pickup preferences, shared checkout, the tenth-meal price change across two students, natural-language planning, quantity edits, sharing, payment review and tracking.
