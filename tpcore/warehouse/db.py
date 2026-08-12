"""
Warehouse connection helpers.

One connection factory for the whole platform. Uses psycopg2. The DSN comes
from config, so credentials live in exactly one place.
"""

from contextlib import contextmanager

import psycopg2
import psycopg2.extras

from tpcore.config.settings import Warehouse


def connect():
    """Open a new Postgres connection (RealDictCursor for dict rows)."""
    return psycopg2.connect(Warehouse.dsn(),
                            cursor_factory=psycopg2.extras.RealDictCursor)


@contextmanager
def cursor(commit: bool = True):
    """Context manager yielding a cursor, commits on clean exit."""
    conn = connect()
    try:
        with conn.cursor() as cur:
            yield cur
        if commit:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def run_sql_file(path: str):
    """Execute a .sql file (used for migrations)."""
    with open(path, "r", encoding="utf-8") as fh:
        sql = fh.read()
    with cursor() as cur:
        cur.execute(sql)
