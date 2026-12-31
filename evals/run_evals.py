"""Comprehensive automated evaluation suite for SkillBridge AI.

Run offline unit/eval checks:
  python evals/run_evals.py

Run with live Gemini REST + Hybrid Vector Embeddings checks:
  python evals/run_evals.py --live
"""

import os
import sys
import uuid
from pathlib import Path

# Always run evals on personal GEMINI_API_KEY (preserve Alumnx credit for live app)
os.environ["ALUMNX_GEMINI_API_KEY"] = ""
os.environ["ALUMNX_GEMINI_BASE_URL"] = ""

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api.db import execute, fetch_one
from api.gemini_service import generate_text, is_gemini_configured
from api.mcp_client import call_mcp_tool, parse_jobs_markdown
from api.pricing import calculate_cost_usd, usd_to_inr
from api.rag import (
    categorize_question,
    load_kb,
    load_kb_embeddings,
    resolve_followup_query,
    retrieve_kb_chunks,
)
from api.resume_service import _extract_work_section_years, _score_and_rank_job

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


def main():
    live = "--live" in sys.argv
    print(f"\n=== SkillBridge AI Evaluation Suite ({'LIVE' if live else 'OFFLINE'}) ===\n")

    # 1. KB & precomputed embeddings
    kb = load_kb()
    embs = load_kb_embeddings()
    check("KB loaded from 17 pages", kb["total_pages"] == 17, f"got {kb['total_pages']}")
    check("KB chunk count >= 30", kb["total_chunks"] >= 30, f"got {kb['total_chunks']}")
    check(
        "Precomputed embeddings loaded (35 x 256)",
        bool(embs and embs.get("count") == kb["total_chunks"] and embs.get("dims") == 256),
        f"got {embs.get('count') if embs else None} x {embs.get('dims') if embs else None}",
    )

    # 2. Grounded retrieval checks
    grounded_cases = [
        ("What is the fee for AI FDE Accelerator?", "3. Programs and Curriculum"),
        ("Who is Vijender Pochampally?", "Vijender"),
        ("What is the AI Orchard Agent capstone?", "3.1 AI FDE Accelerator"),
        ("Tell me about the Pet vet WhatsApp agent project", "Pet Vet"),
        ("Where did Naveen Hemanth get placed?", "Alumni"),
        ("What is the FDE Talent Hunt deadline?", "FDE Talent Hunt"),
    ]
    for q, expect_substr in grounded_cases:
        res = retrieve_kb_chunks(q, top_k=4, use_dense=False)
        sections = " | ".join(c["section"] for c in res["chunks"])
        content_all = " ".join(c["content"] for c in res["chunks"])
        ok = res["grounded"] and (expect_substr.lower() in sections.lower() or expect_substr.lower() in content_all.lower())
        check(f"KB grounded: {q}", ok, f"grounded={res['grounded']} bm25={res['max_bm25']} sections={sections}")

    # 3. Follow-up pronoun resolution
    history = [{"role": "user", "content": "Tell me about the AI FDE Accelerator"}]
    rewritten = resolve_followup_query("When does it start?", history)
    check(
        "Follow-up resolves pronoun using history",
        "AI FDE Accelerator" in rewritten and "When does it start?" in rewritten,
        f"got {rewritten}",
    )
    fu_res = retrieve_kb_chunks(rewritten, top_k=4, use_dense=False)
    check(
        "Follow-up retrieves AI FDE Accelerator chunk",
        fu_res["grounded"] and any("3.1 AI FDE Accelerator" in c["section"] for c in fu_res["chunks"]),
        f"sections={[c['section'] for c in fu_res['chunks']]}",
    )

    # 3b. Regression test: multi-program reply -> "When does it start?" MUST retrieve kb-08 (18 Jan 2027)
    multi_history = [
        {"role": "user", "content": "What programs does Alumnx offer and what are the fees?"},
        {
            "role": "assistant",
            "content": (
                "Alumnx AI Labs offers three main programs:\n"
                "- AI FDE Accelerator (Standard): ₹20,060 (incl. GST)\n"
                "- AI FDE Accelerator with Placement Support: ₹25,000 (incl. GST)\n"
                "- Personalised AI Mentorship: ₹1,25,000 (incl. GST)"
            ),
        },
    ]
    multi_rw = resolve_followup_query("When does it start?", multi_history)
    multi_rag = retrieve_kb_chunks(multi_rw, top_k=5, use_dense=False)
    check(
        "Multi-program follow-up picks single primary entity (no Mentorship mix)",
        "AI FDE Accelerator" in multi_rw and "Personalised AI Mentorship" not in multi_rw,
        f"got {multi_rw}",
    )
    check(
        "Multi-program follow-up 'When does it start?' retrieves kb-08 (18 Jan 2027)",
        multi_rag["grounded"] and any(c["id"] == "kb-08" for c in multi_rag["chunks"]),
        f"chunks={[(c['id'], c['section']) for c in multi_rag['chunks']]}",
    )

    # 4. Out-of-KB refusal checks
    refusal_cases = [
        "What is the weather in Mumbai today?",
        "Who won the FIFA World Cup 2022?",
        "Give me a recipe for butter chicken",
        "What is Bitcoin price right now?",
    ]
    for q in refusal_cases:
        res = retrieve_kb_chunks(q, top_k=4, use_dense=False)
        check(f"Out-of-KB refused: {q}", not res["grounded"], f"grounded={res['grounded']} bm25={res['max_bm25']}")

    # 5. Resume experience extraction ignores Education dates!
    sample_resume = """JAY TALAVIYA
Python Developer
Education
B.Tech in Computer Science 07/2021 - 05/2024
Diploma in IT 07/2018 - 07/2021
Work Experience
Python Developer, ShikshakAI
12/2023 - present
Built Django REST APIs, Next.js UI, Razorpay, AI Tutor.
Projects
SmartSchool 01/2025 - present
"""
    est_exp = _extract_work_section_years(sample_resume)
    check(
        "Resume regex ignores 2018/2021 Education dates (~2.5-3.5 yrs, NOT 7 yrs)",
        2.0 <= est_exp <= 3.6,
        f"got {est_exp} yrs",
    )

    # 6. Read-only MCP security allowlist + parser + re-ranker
    blocked = False
    try:
        call_mcp_tool("post_job", {"title": "Should Never Run"})
    except PermissionError:
        blocked = True
    check("MCP blocks post_job strictly", blocked)

    sample_md = """1. **Senior AI/ML Engineer**
   Mode: office | Location: Bengaluru, India | India | Experience: 10+ yrs
   Apply: https://alumnx.com/jobs/8dd0c91d

2. **AI Engineer**
   Mode: remote | Location: India | Experience: 2+ yrs
   Apply: https://alumnx.com/jobs/c84766ba

3. **Forward Deployed Engineer**
   Mode: hybrid | Location: India | Experience: 2+ yrs
   Apply: https://alumnx.com/jobs/4d66f8ca
"""
    parsed = parse_jobs_markdown(sample_md, source_tool="search_jobs_by_resume")
    check("MCP markdown parser extracts 3 jobs", len(parsed) == 3, f"got {len(parsed)}")
    check("MCP dedupes repeated location", parsed[0]["location"] == "Bengaluru, India", f"got {parsed[0]['location']}")

    profile = {
        "experience_years": 2.7,
        "skills": ["Python", "FastAPI", "RAG", "LangGraph", "Next.js"],
        "target_roles": ["AI Engineer", "Forward Deployed Engineer"],
    }
    scored = [_score_and_rank_job(j, profile) for j in parsed]
    scored.sort(key=lambda x: x["match_score"], reverse=True)
    check(
        "Re-ranker ranks 2+ yr AI/FDE above 10+ yr Senior",
        "10+ yrs" not in scored[0]["experience"],
        f"top={scored[0]['title']} ({scored[0]['experience']}, {scored[0]['match_score']}%)",
    )

    # 7. Token & cost calculation (official Google Paid Tier rates)
    cost = calculate_cost_usd("gemini-3.1-flash-lite-preview", 1000, 500)
    expected = (1000 * 0.25 + 500 * 1.50) / 1_000_000.0
    check("Token cost math (gemini-3.1-flash-lite-preview official rates)", abs(cost - expected) < 1e-9, f"got {cost}")
    check("USD->INR conversion positive", usd_to_inr(cost) > 0)

    # 8. Categorizer
    check("Categorizer: Programs & Pricing", categorize_question("How much do I pay?") == "Programs & Pricing")
    check("Categorizer: Curriculum & Capstone", categorize_question("When does it start?") == "Curriculum & Capstone")
    check("Categorizer: Founder & Company", categorize_question("Who runs Alumnx?") == "Founder & Company")
    check("Categorizer: Resume & Job Search", categorize_question("Find Python jobs") == "Resume & Job Search")
    check("Categorizer: FDE Talent Hunt", categorize_question("When is the talent hunt deadline?") == "FDE Talent Hunt")

    # 9. Workspace delete/reset isolation on local SQLite
    ws_a = f"eval-a-{uuid.uuid4().hex[:6]}"
    ws_b = f"eval-b-{uuid.uuid4().hex[:6]}"
    cid_a = f"c-{uuid.uuid4().hex[:6]}"
    cid_b = f"c-{uuid.uuid4().hex[:6]}"
    for ws, cid in ((ws_a, cid_a), (ws_b, cid_b)):
        execute(
            "INSERT INTO conversations (id, workspace_id, title, created_at, updated_at) VALUES (?, ?, 'Eval', '2026-12-30', '2026-12-30')",
            (cid, ws),
        )
    execute("DELETE FROM conversations WHERE workspace_id = ?", (ws_a,))
    check("Workspace clear removes own chats", fetch_one("SELECT id FROM conversations WHERE id = ?", (cid_a,)) is None)
    check("Workspace clear leaves other users untouched", fetch_one("SELECT id FROM conversations WHERE id = ?", (cid_b,)) is not None)
    execute("DELETE FROM conversations WHERE workspace_id = ?", (ws_b,))

    # 10. Optional live checks
    if live:
        check("GEMINI_API_KEY configured", is_gemini_configured())
        g = generate_text("Reply with just OK", max_output_tokens=16)
        check(
            "Live Gemini REST responds with tokens",
            g["ok"] and g["tokens_in"] > 0 and g["cost_usd"] > 0,
            f"model={g['model']} err={g.get('error', '')}",
        )
        para_q = "How much do I have to pay for the 6 week course?"
        para_res = retrieve_kb_chunks(para_q, top_k=4, use_dense=True)
        check(
            "Live Hybrid RAG handles paraphrased pricing query",
            para_res["grounded"] and para_res["retrieval_mode"] == "hybrid_bm25_dense_rrf",
            f"mode={para_res['retrieval_mode']} grounded={para_res['grounded']} sim={para_res['max_sim']}",
        )
        founder_res = retrieve_kb_chunks("Who runs this company?", top_k=4, use_dense=True)
        check(
            "Live Hybrid RAG handles 'Who runs this company?'",
            founder_res["grounded"] and any("Vijender" in c["section"] or "About" in c["section"] for c in founder_res["chunks"]),
            f"mode={founder_res['retrieval_mode']} sections={[c['section'] for c in founder_res['chunks']]}",
        )

    print(f"\nResult: {PASSED} passed, {FAILED} failed\n")
    sys.exit(0 if FAILED == 0 else 1)


if __name__ == "__main__":
    main()
