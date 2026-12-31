"""Optional env-gated Langfuse observability hook (REST ingestion).

Zero dependency and zero overhead when LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY are unset.
Never logs API keys, MCP URLs, or raw resume contents.
"""

import os
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv()


def is_langfuse_configured() -> bool:
    return bool(
        os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
        and os.getenv("LANGFUSE_SECRET_KEY", "").strip()
    )


def log_trace_event(
    name: str,
    user_id: str,
    session_id: str,
    input_text: str,
    output_text: str,
    metadata: dict[str, Any] | None = None,
    timeout: float = 3.0,
) -> bool:
    """Best-effort push of a trace event to Langfuse Cloud / self-hosted."""
    if not is_langfuse_configured():
        return False

    pub = os.getenv("LANGFUSE_PUBLIC_KEY", "").strip()
    sec = os.getenv("LANGFUSE_SECRET_KEY", "").strip()
    host = (os.getenv("LANGFUSE_HOST", "").strip() or "https://cloud.langfuse.com").rstrip("/")
    now = datetime.now(timezone.utc).isoformat()
    trace_id = str(uuid.uuid4())

    payload = {
        "batch": [
            {
                "id": str(uuid.uuid4()),
                "type": "trace-create",
                "timestamp": now,
                "body": {
                    "id": trace_id,
                    "name": name,
                    "userId": user_id[:20],
                    "sessionId": session_id[:36],
                    "input": (input_text or "")[:500],
                    "output": (output_text or "")[:800],
                    "metadata": metadata or {},
                },
            }
        ]
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            r = client.post(
                f"{host}/api/public/ingestion",
                auth=(pub, sec),
                json=payload,
            )
            return r.status_code in (200, 201, 207)
    except Exception:
        return False
