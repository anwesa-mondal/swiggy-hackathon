from contextlib import contextmanager
import queue

import psycopg
from fastapi import Depends, HTTPException
from psycopg.rows import dict_row

from app.config import settings
from app.dependencies import get_current_user
from scripts.migrate import normalize_database_url

_POOL_SIZE = 5
_pool: queue.LifoQueue[psycopg.Connection] = queue.LifoQueue(maxsize=_POOL_SIZE)


def _new_connection() -> psycopg.Connection:
    return psycopg.connect(
        normalize_database_url(settings.DATABASE_URL),
        row_factory=dict_row,
        autocommit=False,
    )


def _acquire_connection() -> psycopg.Connection:
    while True:
        try:
            conn = _pool.get_nowait()
        except queue.Empty:
            return _new_connection()

        if conn.closed:
            continue
        try:
            conn.execute("select 1")
            conn.rollback()
            return conn
        except Exception:
            try:
                conn.close()
            except Exception:
                pass


def _release_connection(conn: psycopg.Connection) -> None:
    if conn.closed:
        return
    try:
        conn.rollback()
        _pool.put_nowait(conn)
    except Exception:
        try:
            conn.close()
        except Exception:
            pass


@contextmanager
def connection():
    if not settings.DATABASE_URL:
        raise HTTPException(503, "Campus database is not configured")
    conn = _acquire_connection()
    try:
        yield conn
        if not conn.closed:
            conn.commit()
    except Exception:
        if not conn.closed:
            try:
                conn.rollback()
            except Exception:
                pass
        raise
    finally:
        _release_connection(conn)


def database():
    with connection() as db:
        yield db


def student(user=Depends(get_current_user), db=Depends(database, scope="function")):
    uid = str(user.id)
    email = user.email or ""

    # 1. Prefer the student's selected college_id from public.students
    profile = db.execute(
        "select college_id from public.students where id=%s",
        (uid,),
    ).fetchone()
    if profile and profile.get("college_id"):
        college = db.execute(
            "select * from campus.colleges where id=%s",
            (profile["college_id"],),
        ).fetchone()
        if college:
            return uid, college

    # 2. Fall back to email domain match if configured
    if "@" in email:
        college = db.execute(
            "select * from campus.colleges where email_domain=%s",
            (email.rsplit("@", 1)[1].lower(),),
        ).fetchone()
        if college:
            return uid, college

    # 3. Fall back to the first available college, or provision campus-01
    college = db.execute("select * from campus.colleges order by id limit 1").fetchone()
    if college:
        return uid, college

    fallback_id = (profile.get("college_id") if profile else None) or "campus-01"
    domain = email.rsplit("@", 1)[1].lower() if "@" in email else "campus.local"
    college = db.execute(
        """insert into campus.colleges(id, email_domain, payment_minutes, penalty, cancel_window)
           values (%s, %s, 5, 2, 20)
           on conflict (id) do update set id=excluded.id
           returning *""",
        (fallback_id, domain),
    ).fetchone()
    return uid, college


def required(row):
    if row is None:
        raise HTTPException(404, "Resource unavailable")
    return row
