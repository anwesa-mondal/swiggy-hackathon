from contextlib import contextmanager

import psycopg
from fastapi import Depends, HTTPException
from psycopg.rows import dict_row

from app.config import settings
from app.dependencies import get_current_user
from scripts.migrate import normalize_database_url


@contextmanager
def connection():
    if not settings.DATABASE_URL:
        raise HTTPException(503, "Campus database is not configured")
    with psycopg.connect(
        normalize_database_url(settings.DATABASE_URL), row_factory=dict_row
    ) as db:
        yield db


def database():
    with connection() as db:
        yield db


def student(user=Depends(get_current_user), db=Depends(database, scope="function")):
    email = user.email or ""
    if user.email_confirmed_at and "@" in email:
        college = db.execute(
            "select * from campus.colleges where email_domain=%s",
            (email.rsplit("@", 1)[1].lower(),),
        ).fetchone()
        if college:
            return str(user.id), college
    raise HTTPException(403, "Verified college email required")


def required(row):
    if row is None:
        raise HTTPException(404, "Resource unavailable")
    return row
