# GatePool Backend

See the [Campus Bids and Chat to Cart guide](CAMPUS.md) for database setup, seeding and the universal GatePool test runner.

## Setup

1. Copy `.env.example` to `.env` and fill in the Supabase values.
2. Install dependencies with `uv sync`.
3. Start Redis (optional for the health endpoint):
   `docker run --name gatepool-redis -p 6379:6379 -d redis:7-alpine`
4. Start the API:
   `uv run fastapi dev app/main.py`

API docs: http://127.0.0.1:8000/docs

## Important

- Never commit `.env`.
- Never expose a Supabase service-role key in frontend code (and ensure RLS policies are configured when using the publishable key).
- Configure Supabase Row Level Security and validate group membership.
- The example group/cart services are starter scaffolding, not production-ready.
- Keep PostgreSQL as the source of truth; Redis is a cache/temporary-state layer.
