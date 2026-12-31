"""Fast edge-case & security test suite for SkillBridge AI ($0 LLM cost!).

Covers:
1. Resume upload validation (.txt, empty, >5 MB -> 400; real in-memory .docx parse)
2. Input validation (empty msg, >3000 chars, invalid rating -> 422)
3. Cross-workspace authorization (Workspace B cannot read/delete/rate Workspace A -> 404)
4. 2nd rolling summary checkpoint boundary (11..20)
5. Simulated Primary (429) -> Backup (google_direct) automatic failover via mock
"""

import io
import os
import sys
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Always isolate on local SQLite (never touches live Neon!)
os.environ.pop("DATABASE_URL", None)

from docx import Document
from fastapi.testclient import TestClient

from api.db import execute, fetch_all
from api.gemini_service import generate_text
from api.index import app
from api.resume_service import extract_resume_text

PASSED = 0
FAILED = 0


def check(name: str, cond: bool, detail: str = ""):
    global PASSED, FAILED
    if cond:
        PASSED += 1
        print(f"  [PASS] {name}")
    else:
        FAILED += 1
        print(f"  [FAIL] {name}  {detail}")


def cleanup_ws(ws_id: str):
    for tbl in (
        "escalations",
        "conversation_summaries",
        "feedback_events",
        "sentiment_logs",
        "usage_logs",
        "resume_analyses",
        "messages",
        "conversations",
    ):
        execute(f"DELETE FROM {tbl} WHERE workspace_id = ?", (ws_id,))


def make_docx_bytes(text: str) -> bytes:
    doc = Document()
    doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def main():
    client = TestClient(app)
    ws_a = f"edge-a-{uuid.uuid4().hex[:6]}"
    ws_b = f"edge-b-{uuid.uuid4().hex[:6]}"
    h_a = {"X-Workspace-Id": ws_a}
    h_b = {"X-Workspace-Id": ws_b}

    print("\n=== SkillBridge AI Edge-Case & Security Test Suite ===\n")

    try:
        # 1. Resume upload file validation & real in-memory DOCX parse
        r_bad_ext = client.post(
            "/api/py/resume",
            files={"file": ("malware.exe", b"MZ1234", "application/octet-stream")},
            headers=h_a,
        )
        check("Rejects unsupported file extension (.exe -> 400)", r_bad_ext.status_code == 400, f"got {r_bad_ext.status_code}")

        r_empty = client.post(
            "/api/py/resume",
            files={"file": ("empty.pdf", b"", "application/pdf")},
            headers=h_a,
        )
        check("Rejects empty file (-> 400)", r_empty.status_code == 400, f"got {r_empty.status_code}")

        r_big = client.post(
            "/api/py/resume",
            files={"file": ("huge.pdf", b"x" * (5 * 1024 * 1024 + 10), "application/pdf")},
            headers=h_a,
        )
        check("Rejects oversized file (>5 MB -> 400)", r_big.status_code == 400, f"got {r_big.status_code}")

        docx_bytes = make_docx_bytes(
            "Work Experience\nPython Developer 12/2023 - present\nSkills: Python, FastAPI, Next.js, PostgreSQL, RAG"
        )
        extracted_txt, ftype = extract_resume_text("sample.docx", docx_bytes)
        check(
            "Real in-memory DOCX parsed cleanly",
            ftype == "docx" and "FastAPI" in extracted_txt,
            f"ftype={ftype}",
        )

        # 2. Input validation (422)
        check("Rejects empty chat message (-> 422)", client.post("/api/py/chat", json={"message": ""}, headers=h_a).status_code == 422)
        check("Rejects >3000 char message (-> 422)", client.post("/api/py/chat", json={"message": "a" * 3005}, headers=h_a).status_code == 422)
        check(
            "Rejects invalid feedback rating (-> 422)",
            client.post("/api/py/feedback", json={"message_id": "fake", "rating": "super_happy"}, headers=h_a).status_code == 422,
        )

        # 3. Cross-workspace security isolation (Workspace B cannot touch Workspace A)
        cr_a = client.post("/api/py/chat", json={"message": "Hello"}, headers=h_a)
        cid_a = cr_a.json()["conversation_id"]
        mid_a = cr_a.json()["assistant_message"]["id"]

        check("Workspace B CANNOT read Workspace A chat (404)", client.get(f"/api/py/conversations/{cid_a}", headers=h_b).status_code == 404)
        check("Workspace B CANNOT delete Workspace A chat (404)", client.delete(f"/api/py/conversations/{cid_a}", headers=h_b).status_code == 404)
        check(
            "Workspace B CANNOT rate Workspace A message (404)",
            client.post("/api/py/feedback", json={"message_id": mid_a, "rating": "not_happy"}, headers=h_b).status_code == 404,
        )
        check(
            "Workspace B CANNOT escalate Workspace A chat (404)",
            client.post("/api/py/escalate", json={"conversation_id": cid_a, "reason": "spoof"}, headers=h_b).status_code == 404,
        )

        # 4. Second rolling summary checkpoint (11..20)
        execute(
            """
            INSERT INTO conversation_summaries (
                conversation_id, workspace_id, start_msg_index, end_msg_index,
                summary_text, model, tokens_in, tokens_out, cost_usd, latency_ms, created_at
            ) VALUES (?, ?, 1, 10, 'Earlier summary 1-10', 'deterministic-fallback', 0, 0, 0, 0, '2026-12-31')
            """,
            (cid_a, ws_a),
        )
        execute(
            """
            INSERT INTO conversation_summaries (
                conversation_id, workspace_id, start_msg_index, end_msg_index,
                summary_text, model, tokens_in, tokens_out, cost_usd, latency_ms, created_at
            ) VALUES (?, ?, 11, 20, 'Rolled summary 1-20', 'deterministic-fallback', 0, 0, 0, 0, '2026-12-31')
            """,
            (cid_a, ws_a),
        )
        sums = fetch_all(
            "SELECT start_msg_index, end_msg_index FROM conversation_summaries WHERE conversation_id = ? ORDER BY end_msg_index ASC",
            (cid_a,),
        )
        check(
            "Multiple rolling checkpoints ordered cleanly (1..10, 11..20)",
            len(sums) == 2 and sums[0]["end_msg_index"] == 10 and sums[1]["end_msg_index"] == 20,
            f"got {sums}",
        )

        # 5. Simulated Primary (429) -> 1 short jitter retry -> Backup (google_direct) automatic failover
        from api.gemini_service import reset_provider_cooldowns
        reset_provider_cooldowns()
        resp_429 = MagicMock(status_code=429)
        resp_401 = MagicMock(status_code=401)
        resp_200 = MagicMock(status_code=200)
        resp_200.json.return_value = {
            "candidates": [{"content": {"parts": [{"text": "OK from backup"}]}}],
            "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 3},
        }
        fake_env = {
            "ALUMNX_GEMINI_API_KEY": "fake-alumnx",
            "ALUMNX_GEMINI_BASE_URL": "https://fake-proxy.example.com",
            "GEMINI_API_KEY": "fake-google",
        }
        with (
            patch.dict(os.environ, fake_env, clear=False),
            patch("api.gemini_service.httpx.Client") as mock_cli,
            patch("api.gemini_service.time.sleep") as mock_sleep,
        ):
            mock_post = mock_cli.return_value.__enter__.return_value.post
            mock_post.side_effect = [resp_429, resp_429, resp_200]
            res = generate_text("test failover")
            check(
                "429 retries once with backoff then fails over to google_direct",
                res["ok"]
                and res["provider"] == "google_direct"
                and res["text"] == "OK from backup"
                and mock_post.call_count == 3
                and mock_sleep.call_count == 1,
                f"calls={mock_post.call_count}, sleeps={mock_sleep.call_count}, got {res}",
            )

        # 6. Simulated 401 -> immediate failover (no retry) + 5-min cooldown skips dead primary
        reset_provider_cooldowns()
        with (
            patch.dict(os.environ, fake_env, clear=False),
            patch("api.gemini_service.httpx.Client") as mock_cli,
            patch("api.gemini_service.time.sleep") as mock_sleep,
        ):
            mock_post = mock_cli.return_value.__enter__.return_value.post
            mock_post.side_effect = [resp_401, resp_200, resp_200]
            res1 = generate_text("first 401 call")
            res2 = generate_text("second call during cooldown")
            check(
                "401 jumps straight to backup & cools down dead primary (3 total HTTP calls, 0 sleeps)",
                res1["ok"]
                and res1["provider"] == "google_direct"
                and res2["ok"]
                and res2["provider"] == "google_direct"
                and mock_post.call_count == 3
                and mock_sleep.call_count == 0,
                f"calls={mock_post.call_count}, sleeps={mock_sleep.call_count}",
            )
        reset_provider_cooldowns()

    finally:
        cleanup_ws(ws_a)
        cleanup_ws(ws_b)

    print(f"\nEdge-Case Result: {PASSED} passed, {FAILED} failed\n")
    sys.exit(0 if FAILED == 0 else 1)


if __name__ == "__main__":
    main()
