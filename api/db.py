import os
import sqlite3
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
SQLITE_PATH = Path(__file__).resolve().parent.parent / "skillbridge.db"


def get_db_engine() -> str:
    return "postgres" if DATABASE_URL else "sqlite"


def get_connection() -> Any:
    if DATABASE_URL:
        import psycopg2
        from psycopg2.extras import RealDictCursor

        return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)

    conn = sqlite3.connect(str(SQLITE_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def check_db_connection() -> dict[str, Any]:
    engine = get_db_engine()
    try:
        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT 1")
            cur.fetchone()
        finally:
            conn.close()
        return {"engine": engine, "connected": True}
    except Exception as exc:
        return {"engine": engine, "connected": False, "error": str(exc)}
