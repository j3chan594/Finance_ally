"""SQLite access with lazy schema creation and seeding."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from .config import SCHEMA_DIR

# Serializes write transactions (trades, watchlist edits, snapshots) across request threads.
write_lock = threading.Lock()


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def session(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Open a connection, commit on success, and always close it."""
    conn = connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path) -> None:
    """Create tables and seed default data if missing. Safe to run on every startup."""
    schema_sql = (SCHEMA_DIR / "schema.sql").read_text(encoding="utf-8")
    seed_sql = (SCHEMA_DIR / "seed.sql").read_text(encoding="utf-8").replace("{now}", utc_now())
    with session(db_path) as conn:
        conn.executescript(schema_sql)
        conn.executescript(seed_sql)
