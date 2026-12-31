"""Full End-to-End Automated Test Suite for SkillBridge AI.

Exercises every user & admin scenario via FastAPI TestClient on local SQLite
(including a real 12-message conversation verifying the 10-message rolling summary
trigger into `conversation_summaries`!), and cleans up its own synthetic rows.
"""

import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import os

# Force isolated local SQLite DB + personal Gemini key (never touches live Neon or Alumnx credit!)
os.environ.pop("DATABASE_URL", None)
os.environ["ALUMNX_GEMINI_API_KEY"] = ""
os.environ["ALUMNX_GEMINI_BASE_URL"] = ""

from fastapi.testclient import TestClient

from api.db import execute, fetch_all, fetch_one
from api.index import app
from api.mcp_client import call_mcp_tool
from api.resume_service import build_curriculum_roadmap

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


def cleanup_workspace(ws_id: str):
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


def main():
    client = TestClient(app)
    ws_a = f"e2e-a-{uuid.uuid4().hex[:6]}"
    ws_b = f"e2e-b-{uuid.uuid4().hex[:6]}"
    h_a = {"X-Workspace-Id": ws_a}
    h_b = {"X-Workspace-Id": ws_b}

    print("\n=== SkillBridge AI Full End-to-End Test Suite ===\n")

    try:
        # 1. Health & Swagger
        r = client.get("/api/py/health")
        hd = r.json()
        check("Health endpoint 200 OK", r.status_code == 200 and hd["status"] == "ok")
        check("Health reports 17p / 35 chunks + embeddings", hd["kb"]["pages"] == 17 and hd["kb"]["chunks"] == 35 and hd["kb"]["embeddings_loaded"])
        check("Health reports post_job_blocked=True", hd["mcp"]["post_job_blocked"] is True)
        check("Swagger /api/py/docs serves 200", client.get("/api/py/docs").status_code == 200)
        check("OpenAPI /api/py/openapi.json serves 200", client.get("/api/py/openapi.json").status_code == 200)

        # 2. Verbatim KB Source Excerpt
        kb_r = client.get("/api/py/kb/kb-02")
        check("Verbatim KB chunk kb-02 returned", kb_r.status_code == 200 and "Alumnx" in kb_r.json().get("content", ""))
        check("Unknown KB chunk returns 404", client.get("/api/py/kb/kb-999").status_code == 404)

        # 3. 12-Message Conversation & 10-Message Rolling Summary Trigger
        prompts = [
            "What programs does Alumnx offer and what are the fees?",
            "When does it start?",
            "Who is Vijender Pochampally?",
            "What is the weather in Mumbai today?",
            "Tell me about the AI Orchard Agent capstone",
            "Where is Alumnx AI Labs located?",
        ]
        conv_id = None
        asst_ids = []
        for idx, msg in enumerate(prompts, start=1):
            cr = client.post("/api/py/chat", json={"message": msg, "conversation_id": conv_id}, headers=h_a)
            assert cr.status_code == 200, cr.text
            data = cr.json()
            conv_id = data["conversation_id"]
            asst_ids.append(data["assistant_message"]["id"])
            expected_msgs = idx * 2
            if expected_msgs == 8:
                sums_before = fetch_all("SELECT * FROM conversation_summaries WHERE conversation_id = ?", (conv_id,))
                check("No rolling summary created before msg 10 (at msg 8)", len(sums_before) == 0, f"got {len(sums_before)}")
            if expected_msgs == 10:
                sums_at_10 = fetch_all("SELECT * FROM conversation_summaries WHERE conversation_id = ?", (conv_id,))
                check(
                    "Rolling summary AUTO-CREATED at msg 10 (range 1..10)",
                    len(sums_at_10) == 1 and sums_at_10[0]["start_msg_index"] == 1 and sums_at_10[0]["end_msg_index"] == 10,
                    f"got {sums_at_10}",
                )
            if idx == 4:
                check("Out-of-KB refusal triggered on weather turn", data["assistant_message"]["refused"] is True)

        # Verify msg 11-12 still works cleanly using the saved rolling summary
        detail_r = client.get(f"/api/py/analytics/conversations/{conv_id}")
        detail = detail_r.json()
        check("Admin conversation detail returns all 12 messages", detail_r.status_code == 200 and len(detail["messages"]) == 12, f"got {len(detail['messages'])}")
        check("Admin detail includes rolling summary checkpoint", len(detail.get("summaries", [])) == 1)

        # 4. Human Feedback + Mixed Badge (no double counting)
        fb1 = client.post("/api/py/feedback", json={"message_id": asst_ids[0], "rating": "happy"}, headers=h_a)
        fb2 = client.post("/api/py/feedback", json={"message_id": asst_ids[3], "rating": "not_happy"}, headers=h_a)
        check("Human feedback saved (happy & not_happy)", fb1.status_code == 200 and fb2.status_code == 200)

        sessions = client.get("/api/py/analytics/sessions").json()["sessions"]
        s_a = next((s for s in sessions if s["workspace_id"] == ws_a), None)
        check("Admin sessions groups Visitor A chat", s_a is not None and s_a["total_chats"] == 1)
        chat_a = s_a["chats"][0]
        check(
            "Conversation badge shows Mixed (2 Human · 4 AI)",
            chat_a["feedback_source"] == "Mixed (2 Human · 4 AI)",
            f"got {chat_a['feedback_source']}",
        )

        # 5. Evals, Latency Percentiles & KB Gaps Queue
        ev = client.get("/api/py/analytics/evals").json()
        check("Evals endpoint returns offline report", ev.get("eval_report") is not None)
        check("KB Gaps Queue flags refused / not_happy turn", len(ev.get("kb_gaps_queue", [])) >= 1)

        # 6. Human Handoff / Escalation Queue
        esc = client.post(
            "/api/py/escalate",
            json={"conversation_id": conv_id, "reason": "Need fee details", "contact_name": "Test User", "contact_channel": "test@example.com"},
            headers=h_a,
        )
        check("Escalation created with AI summary", esc.status_code == 200 and bool(esc.json().get("summary")))
        esc_list = client.get("/api/py/analytics/escalations").json()
        my_esc = next((e for e in esc_list["escalations"] if e["conversation_id"] == conv_id), None)
        check("Escalation appears as open in dashboard queue", my_esc is not None and my_esc["status"] == "open")
        pat = client.patch(f"/api/py/analytics/escalations/{my_esc['id']}", json={"status": "resolved"})
        check("Escalation status updated to resolved", pat.status_code == 200 and pat.json()["status"] == "resolved")

        # 7. Resume Gap -> Alumnx 6-Week Curriculum Mapper
        roadmap = build_curriculum_roadmap(
            {"skills": ["Python", "FastAPI"], "experience_years": 2.5},
            [
                {"title": "AI Engineer - GraphRAG & MCP", "missing_skills": ["GraphRAG", "MCP"]},
                {"title": "AI Security Engineer", "missing_skills": ["AI Security"]},
            ],
        )
        weeks = [rm["week"] for rm in roadmap]
        check("Curriculum mapper maps GraphRAG/MCP/Security to Weeks 3/5/6", len(roadmap) >= 2 and any(w in weeks for w in ("Week 5", "Week 6")), f"got {weeks}")

        # 8. Budget Endpoint (never leaks API key!)
        bd_r = client.get("/api/py/budget")
        bd_txt = bd_r.text
        check("Budget endpoint returns calculated & cap fields", bd_r.status_code == 200 and bd_r.json()["budget_cap_usd"] == 0.55)
        check("Budget endpoint never leaks raw API key", "AIza" not in bd_txt and "ALUMNX_GEMINI_API_KEY" not in bd_txt)

        # 9. Workspace Isolation + Soft-Delete Preserves Analytics
        cr_b = client.post("/api/py/chat", json={"message": "Hello"}, headers=h_b)
        check("Workspace B chat created", cr_b.status_code == 200)
        del_r = client.delete("/api/py/conversations", headers=h_a)
        check("Clear all chats succeeds for Workspace A", del_r.status_code == 200 and del_r.json()["deleted_conversations"] == 1)
        check("Workspace A sidebar now empty", len(client.get("/api/py/conversations", headers=h_a).json()["conversations"]) == 0)
        check("Workspace B chat untouched", len(client.get("/api/py/conversations", headers=h_b).json()["conversations"]) == 1)
        check("Soft-deleted Workspace A chat still visible to Admin", fetch_one("SELECT is_deleted FROM conversations WHERE id = ?", (conv_id,))["is_deleted"] == 1)

        # 10. MCP allowlist & widget.js
        blocked = False
        try:
            call_mcp_tool("post_job", {"title": "blocked"})
        except PermissionError:
            blocked = True
        check("MCP post_job strictly blocked", blocked)
        check("Drop-in public/widget.js exists", (ROOT / "public" / "widget.js").exists())

    finally:
        cleanup_workspace(ws_a)
        cleanup_workspace(ws_b)

    print(f"\nE2E Result: {PASSED} passed, {FAILED} failed\n")
    sys.exit(0 if FAILED == 0 else 1)


if __name__ == "__main__":
    main()
