"""
Database connection management for Multi-Agent Business Process Automation Platform.
Manages Neon Postgres connection pool using psycopg2.
Also provides async connection via asyncpg for streaming endpoints.
"""

import os
import contextlib
import logging
from typing import Generator, AsyncGenerator, Optional

import psycopg2
import psycopg2.pool
from psycopg2.extras import RealDictCursor

logger = logging.getLogger(__name__)

# Global connection pool (initialized on startup)
_pool: Optional[psycopg2.pool.ThreadedConnectionPool] = None


def get_database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise ValueError("DATABASE_URL environment variable is not set")
    return url


def init_pool(min_conn: int = 1, max_conn: int = 10) -> None:
    """Initialize the connection pool. Called during app startup."""
    global _pool
    if _pool is None:
        database_url = get_database_url()
        _pool = psycopg2.pool.ThreadedConnectionPool(
            min_conn,
            max_conn,
            database_url,
        )
        logger.info("Database connection pool initialized (min=%d, max=%d)", min_conn, max_conn)


def close_pool() -> None:
    """Close all connections in the pool. Called during app shutdown."""
    global _pool
    if _pool:
        _pool.closeall()
        _pool = None
        logger.info("Database connection pool closed")


@contextlib.contextmanager
def get_db() -> Generator[RealDictCursor, None, None]:
    """
    Synchronous context manager that yields a psycopg2 cursor.
    Automatically commits on success and rolls back on error.

    Usage:
        with get_db() as cur:
            cur.execute("SELECT * FROM users WHERE id = %s", (user_id,))
            row = cur.fetchone()
    """
    global _pool
    conn = None
    try:
        if _pool is None:
            # Fallback for environments where init_pool wasn't called
            conn = psycopg2.connect(get_database_url())
        else:
            conn = _pool.getconn()

        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
        conn.commit()
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if conn:
            if _pool:
                _pool.putconn(conn)
            else:
                conn.close()


async def get_async_db():
    """
    Async context manager using asyncpg for streaming/async endpoints.
    Returns an asyncpg connection.

    Usage:
        async with get_async_db() as conn:
            rows = await conn.fetch("SELECT * FROM workflows WHERE user_id = $1", user_id)
    """
    try:
        import asyncpg
    except ImportError:
        raise RuntimeError("asyncpg is required for async database access. Install it with: pip install asyncpg")

    database_url = get_database_url()
    # asyncpg uses postgresql:// scheme
    asyncpg_url = database_url.replace("postgres://", "postgresql://")

    conn = await asyncpg.connect(asyncpg_url)
    try:
        yield conn
    finally:
        await conn.close()


def execute_query(sql: str, params: tuple = ()) -> list:
    """
    Convenience function to execute a query and return all rows as dicts.
    """
    with get_db() as cur:
        cur.execute(sql, params)
        return [dict(row) for row in (cur.fetchall() or [])]


def execute_one(sql: str, params: tuple = ()) -> Optional[dict]:
    """
    Convenience function to execute a query and return one row as dict.
    """
    with get_db() as cur:
        cur.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row else None


def execute_write(sql: str, params: tuple = ()) -> Optional[dict]:
    """
    Convenience function to execute an INSERT/UPDATE/DELETE and return RETURNING row.
    """
    with get_db() as cur:
        cur.execute(sql, params)
        try:
            row = cur.fetchone()
            return dict(row) if row else None
        except psycopg2.ProgrammingError:
            return None
