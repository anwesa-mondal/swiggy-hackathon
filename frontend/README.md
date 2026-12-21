# Swiggy Campus

## Run the local showcase

From `backend`, install the backend dependencies with `uv sync`. Start the isolated API with PostgreSQL installed locally.

```powershell
uv run python -m scripts.preview_campus --pg-bin "C:/Program Files/PostgreSQL/18/bin" --port 8095
```

From `frontend`, set `CAMPUS_API_ORIGIN=http://127.0.0.1:8095` in `.env.local`, then run `npm ci` and `npm run dev`. Open [the frontend](http://127.0.0.1:3000). The preview uses a disposable PostgreSQL database and provides four local identities in the account menu. Reset demo scenarios there to restart timed offers.

## Demo walkthrough

1. Choose a pickup gate. Reload the page to see the saved preference. Campus and gate choices come from the verified account's campus records.
2. Open Domino’s at Krishna Hostel Gate. Set a one-minute timer and start a shared cart. Add two garlic breadsticks. In a second browser tab, switch to Friend, choose the new cart in Active carts, join and add another portion. When the countdown ends, pay in both tabs. To test the ₹20 fee on a separate run, back out during checkout or miss payment, then review the next bill.
3. In Campus Bids compare the open offers. Nine meals are already committed. Lock the tenth to drop the Wow! China price from ₹119 to ₹99. Open the payment-stage offer to try a mock payment within five minutes of seeding.
4. In Chat to Cart select the six-person vegetarian prompt. Compare value, balanced and premium plans, lock or swap an item, then share or check out and track each restaurant order. Free-text requests use the backend's configured AI service.
5. Select the Restaurant account to view campus demand and operate offers. Use separate browser sessions to follow changes as different students.

From `backend`, run `uv run python test_gatepool.py --local` for database-backed endpoint demos. With the frontend running, run the preview command above with `--port 8093 --check-browser` for the isolated Playwright scenario. The browser test defaults to installed Microsoft Edge.

## Connected backend

Point `CAMPUS_API_ORIGIN` at the running FastAPI service and apply the backend Supabase migrations. For the presentation seed, run `uv run python -m scripts.seed_showcase --domain <college-domain> --buyer <uuid> --friend <uuid> --operator <uuid>` using your confirmed demonstration accounts. Campus names, gates, restaurants, dishes and image credits are in `backend/scripts/fixtures/campus_showcase.json`. Prices and availability are demonstration data.

For college Google sign-in, configure the Google web OAuth client in Supabase, register the Supabase callback in Google Cloud and allow the frontend return URL in Supabase Auth. The backend maps confirmed email domains to campuses. [Supabase Google setup](https://supabase.com/docs/guides/auth/social-login/auth-google)

## Media

The primary photos for all fourteen seeded dishes come from Swiggy restaurant listings. Each record links to its listing and identifies representative photography. The Swiggy mark is from Simple Icons.
