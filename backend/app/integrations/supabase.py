from functools import lru_cache

from supabase import Client, create_client

from app.config import settings


@lru_cache
def get_supabase() -> Client:
    return create_client(
        settings.SUPABASE_URL,
        settings.SUPABASE_PUBLISHABLE_KEY,
    )


def get_authenticated_supabase(access_token: str) -> Client:
    """Create a per-request Supabase client authenticated with the user's JWT for RLS."""
    client = create_client(
        settings.SUPABASE_URL,
        settings.SUPABASE_PUBLISHABLE_KEY,
    )
    client.postgrest.auth(access_token)
    return client
