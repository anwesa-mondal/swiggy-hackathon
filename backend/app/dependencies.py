import threading
import time

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase import Client

from app.core.security import is_admin_user
from app.integrations.supabase import get_authenticated_supabase, get_supabase

bearer_scheme = HTTPBearer(auto_error=False)
_USER_CACHE_TTL_SECONDS = 60.0
_user_cache: dict[str, tuple[object, float]] = {}
_user_cache_lock = threading.Lock()


def get_access_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token",
        )
    return credentials.credentials


def get_current_user(token: str = Depends(get_access_token)):
    now = time.monotonic()
    with _user_cache_lock:
        cached = _user_cache.get(token)
        if cached is not None and cached[1] > now:
            return cached[0]

    try:
        # Supabase validates the access token and returns the authenticated user.
        response = get_supabase().auth.get_user(token)
        user = response.user
        if user is None:
            raise ValueError("No authenticated user")
        with _user_cache_lock:
            if len(_user_cache) >= 512:
                _user_cache.clear()
            _user_cache[token] = (user, now + _USER_CACHE_TTL_SECONDS)
        return user
    except Exception:
        with _user_cache_lock:
            _user_cache.pop(token, None)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
        )


def get_user_db(token: str = Depends(get_access_token)) -> Client:
    return get_authenticated_supabase(token)


def require_admin(user=Depends(get_current_user)):
    if not is_admin_user(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required",
        )
    return user


def require_delivery_person(
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
) -> dict:
    response = (
        db.table("delivery_persons")
        .select("*")
        .eq("user_id", str(user.id))
        .maybe_single()
        .execute()
    )
    person = response.data if response is not None else None
    if person is None or not person.get("is_active", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active delivery person profile required",
        )
    return person
