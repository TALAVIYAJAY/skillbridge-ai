import os
import sqlite3
from pathlib import Path
from typing import Any, Iterable, Optional

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
SQLITE_PATH = Path(__file__).resolve().parent.parent / "skillbridge.db"

_SCHEMA_INITIALIZED = False


def get_db_engine() -> str:
    return "postgres" if DATABASE_URL else "sqlite"


def _ph(sql: str) -> str:
    """Convert '?' placeholders to '%s' when running on PostgreSQL."""
    if get_db_engine() == "postgres":
        return sql.replace("?", "%s")
    return sql


def get_connection() -> Any:
    if DATABASE_URL:
        import psycopg2
        from psycopg2.extras import RealDictCursor

        return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)

    conn = sqlite3.connect(str(SQLITE_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _init_schema_statements() -> list[str]:
    if get_db_engine() == "postgres":
        pk_auto = "SERIAL PRIMARY KEY"
    else:
        pk_auto = "INTEGER PRIMARY KEY AUTOINCREMENT"

    return [
        """
        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY,
            workspace_id TEXT NOT NULL,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            message_count INTEGER NOT NULL DEFAULT 0,
            total_tokens_in INTEGER NOT NULL DEFAULT 0,
            total_tokens_out INTEGER NOT NULL DEFAULT 0,
            total_cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
            is_deleted INTEGER NOT NULL DEFAULT 0
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS messages (
            id TEXT PRIMARY KEY,
            conversation_id TEXT NOT NULL,
            workspace_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            category TEXT DEFAULT '',
            sources_json TEXT DEFAULT '[]',
            jobs_json TEXT DEFAULT '[]',
            resume_summary_json TEXT DEFAULT '{{}}',
            grounded INTEGER NOT NULL DEFAULT 1,
            refused INTEGER NOT NULL DEFAULT 0,
            tokens_in INTEGER NOT NULL DEFAULT 0,
            tokens_out INTEGER NOT NULL DEFAULT 0,
            cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
            latency_ms INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS usage_logs (
            id {pk_auto},
            conversation_id TEXT NOT NULL,
            message_id TEXT NOT NULL,
            workspace_id TEXT NOT NULL,
            stage TEXT NOT NULL,
            model TEXT NOT NULL,
            provider TEXT NOT NULL DEFAULT 'unknown',
            tokens_in INTEGER NOT NULL DEFAULT 0,
            tokens_out INTEGER NOT NULL DEFAULT 0,
            cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
            latency_ms INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS feedback_events (
            id {pk_auto},
            conversation_id TEXT NOT NULL,
            message_id TEXT NOT NULL,
            workspace_id TEXT NOT NULL,
            rating TEXT NOT NULL,
            comment TEXT DEFAULT '',
            source TEXT NOT NULL DEFAULT 'human_provided',
            created_at TEXT NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS sentiment_logs (
            id {pk_auto},
            conversation_id TEXT NOT NULL,
            message_id TEXT NOT NULL,
            workspace_id TEXT NOT NULL,
            sentiment TEXT NOT NULL,
            confidence DOUBLE PRECISION NOT NULL DEFAULT 0.75,
            reason TEXT DEFAULT '',
            source TEXT NOT NULL DEFAULT 'ai_evaluated',
            created_at TEXT NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS resume_analyses (
            id {pk_auto},
            conversation_id TEXT NOT NULL,
            message_id TEXT NOT NULL,
            workspace_id TEXT NOT NULL,
            file_type TEXT NOT NULL,
            experience_years DOUBLE PRECISION DEFAULT 0,
            skills_count INTEGER NOT NULL DEFAULT 0,
            matched_jobs_count INTEGER NOT NULL DEFAULT 0,
            skills_json TEXT DEFAULT '[]',
            target_roles_json TEXT DEFAULT '[]',
            created_at TEXT NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS conversation_summaries (
            id {pk_auto},
            conversation_id TEXT NOT NULL,
            workspace_id TEXT NOT NULL,
            start_msg_index INTEGER NOT NULL,
            end_msg_index INTEGER NOT NULL,
            summary_text TEXT NOT NULL,
            model TEXT NOT NULL,
            tokens_in INTEGER NOT NULL DEFAULT 0,
            tokens_out INTEGER NOT NULL DEFAULT 0,
            cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
            latency_ms INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS escalations (
            id {pk_auto},
            conversation_id TEXT NOT NULL,
            workspace_id TEXT NOT NULL,
            reason TEXT NOT NULL,
            contact_name TEXT DEFAULT '',
            contact_channel TEXT DEFAULT '',
            summary_text TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'open',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS faq_cache (
            query_key TEXT PRIMARY KEY,
            answer_text TEXT NOT NULL,
            sources_json TEXT DEFAULT '[]',
            category TEXT DEFAULT '',
            hit_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_conv_ws ON conversations(workspace_id)",
        "CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conversation_id)",
        "CREATE INDEX IF NOT EXISTS idx_usage_conv ON usage_logs(conversation_id)",
        "CREATE INDEX IF NOT EXISTS idx_fb_msg ON feedback_events(message_id)",
        "CREATE INDEX IF NOT EXISTS idx_sent_msg ON sentiment_logs(message_id)",
        "CREATE INDEX IF NOT EXISTS idx_sum_conv ON conversation_summaries(conversation_id)",
        "CREATE INDEX IF NOT EXISTS idx_esc_status ON escalations(status)",
    ]


def ensure_schema() -> None:
    global _SCHEMA_INITIALIZED
    if _SCHEMA_INITIALIZED:
        return
    conn = get_connection()
    try:
        cur = conn.cursor()
        for stmt in _init_schema_statements():
            cur.execute(stmt)
        # Commit all CREATE TABLE / CREATE INDEX statements BEFORE optional ALTER TABLE
        # so a DuplicateColumn rollback on Postgres can never undo new tables!
        conn.commit()
        for col_sql in (
            "ALTER TABLE conversations ADD COLUMN is_deleted INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE usage_logs ADD COLUMN provider TEXT NOT NULL DEFAULT 'unknown'",
        ):
            try:
                cur.execute(col_sql)
                conn.commit()
            except Exception:
                if get_db_engine() == "postgres":
                    conn.rollback()
        _SCHEMA_INITIALIZED = True
    finally:
        conn.close()


def execute(sql: str, params: Iterable[Any] = ()) -> None:
    ensure_schema()
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(_ph(sql), tuple(params))
        conn.commit()
    finally:
        conn.close()


def fetch_one(sql: str, params: Iterable[Any] = ()) -> Optional[dict[str, Any]]:
    ensure_schema()
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(_ph(sql), tuple(params))
        row = cur.fetchone()
        return dict(row) if row is not None else None
    finally:
        conn.close()


def fetch_all(sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
    ensure_schema()
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(_ph(sql), tuple(params))
        rows = cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def check_db_connection() -> dict[str, Any]:
    engine = get_db_engine()
    try:
        ensure_schema()
        row = fetch_one("SELECT COUNT(*) AS cnt FROM conversations")
        return {
            "engine": engine,
            "connected": True,
            "conversations": int(row["cnt"]) if row else 0,
        }
    except Exception as exc:
        return {"engine": engine, "connected": False, "error": str(exc)}
