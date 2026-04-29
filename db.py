"""
db.py – PostgreSQL connection pool for Irish Grown.

Configure via .env:
    DB_HOST     (default: localhost)
    DB_PORT     (default: 5432)
    DB_NAME     (default: irish_grown)
    DB_USER     (default: irishgrown_app)
    DB_PASSWORD
    DB_SSLMODE  (default: prefer)

Usage:
    from db import get_db, db_fetchone, db_fetchall, db_execute

    # Multi-statement transaction:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("INSERT ...", (...,))
            cur.execute("UPDATE ...", (...,))

    # One-shot helpers (auto-commit):
    row  = db_fetchone("SELECT ... WHERE id = %s", (id,))
    rows = db_fetchall("SELECT ... WHERE producer_id = %s", (pid,))
    db_execute("UPDATE products SET stock = %s WHERE id = %s", (n, id))
"""

import os
from contextlib import contextmanager

import psycopg2
import psycopg2.extras
from psycopg2 import pool
from dotenv import load_dotenv

load_dotenv()

_pool: pool.ThreadedConnectionPool | None = None


def _make_pool() -> pool.ThreadedConnectionPool:
    # DB_ prefixed names take precedence; fall back to the legacy single-word names
    # so existing .env files (USERNAME/PASSWORD/HOST/PORT/DBNAME) keep working.
    return pool.ThreadedConnectionPool(
        minconn=1,
        maxconn=10,
        host=os.getenv("DB_HOST")     or os.getenv("HOST",     "localhost"),
        port=int(os.getenv("DB_PORT") or os.getenv("PORT",     "5432")),
        dbname=os.getenv("DB_NAME")   or os.getenv("DBNAME",   "irish_grown"),
        user=os.getenv("DB_USER")     or os.getenv("USERNAME", "irishgrown_app"),
        password=os.getenv("DB_PASSWORD") or os.getenv("PASSWORD", ""),
        connect_timeout=5,
        sslmode=os.getenv("DB_SSLMODE", "prefer"),
    )


def get_pool() -> pool.ThreadedConnectionPool:
    global _pool
    if _pool is None or _pool.closed:
        _pool = _make_pool()
    return _pool


@contextmanager
def get_db():
    """Yield a connection; commit on success, rollback on exception."""
    p = get_pool()
    conn = p.getconn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        p.putconn(conn)


def db_fetchone(sql: str, params=None) -> dict | None:
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, params)
            row = cur.fetchone()
            return dict(row) if row else None


def db_fetchall(sql: str, params=None) -> list[dict]:
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, params)
            return [dict(r) for r in cur.fetchall()]


def db_execute(sql: str, params=None) -> None:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
