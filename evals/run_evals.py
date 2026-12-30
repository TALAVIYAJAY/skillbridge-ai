"""Automated evaluation suite for SkillBridge AI.

Tests:
1. KB loading (35 chunks, 17 pages)
2. KB grounded retrieval accuracy (pricing, founder, curriculum, alumni, talent hunt)
3. Out-of-KB refusal gate (weather, sports, cooking, crypto price)
4. Read-only MCP allowlist (post_job strictly blocked!)
5. MCP Markdown parser on real captured Alumnx Jobs output format
6. Custom experience-fit & skill-overlap re-ranker
7. Token & cost calculation accuracy
8. Question categorizer accuracy
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api.mcp_client import call_mcp_tool, parse_jobs_markdown
from api.pricing import calculate_cost_usd, usd_to_inr
from api.rag import categorize_question, load_kb, retrieve_kb_chunks
from api.resume_service import _score_and_rank_job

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
    print("\n=== SkillBridge AI Evaluation Suite ===\n")

    # 1. KB loading
    kb = load_kb()
    check("KB loaded from 17 pages", kb["total_pages"] == 17, f"got {kb['total_pages']}")
    check("KB chunk count >= 30", kb["total_chunks"] >= 30, f"got {kb['total_chunks']}")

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
        check(f"KB grounded: {q}", ok, f"grounded={res['grounded']} max_bm25={res['max_bm25']} sections={sections}")

    # 3. Out-of-KB refusal checks
    refusal_cases = [
        "What is the weather in Mumbai today?",
        "Who won the FIFA World Cup 2022?",
        "Give me a recipe for butter chicken",
        "What is Bitcoin price right now?",
    ]
    for q in refusal_cases:
        res = retrieve_kb_chunks(q, top_k=4, use_dense=False)
        check(f"Out-of-KB refused: {q}", not res["grounded"], f"grounded={res['grounded']} bm25={res['max_bm25']} sim={res['max_sim']}")

    # 4. Read-only MCP security allowlist
    blocked = False
    try:
        call_mcp_tool("post_job", {"title": "Should Never Run"})
    except PermissionError:
        blocked = True
    check("MCP blocks post_job strictly", blocked)

    # 5. MCP Markdown parser
    sample_md = """Here are jobs matching "AI Engineer":

1. **Senior AI/ML Engineer**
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

    # 6. Custom experience-fit re-ranker
    profile = {
        "experience_years": 2.5,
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

    # 7. Token & cost calculation
    cost = calculate_cost_usd("gemini-2.5-flash", 1000, 500)
    expected = (1000 * 0.15 + 500 * 0.60) / 1_000_000.0
    check("Token cost calculation accurate", abs(cost - expected) < 1e-9, f"got {cost} expected {expected}")
    check("USD->INR conversion positive", usd_to_inr(cost) > 0)

    # 8. Categorizer
    check("Categorizer: Programs & Pricing", categorize_question("What are the fees?") == "Programs & Pricing")
    check("Categorizer: Founder & Company", categorize_question("Who is Vijender?") == "Founder & Company")
    check("Categorizer: Resume & Job Search", categorize_question("Find Python jobs") == "Resume & Job Search")
    check("Categorizer: FDE Talent Hunt", categorize_question("When is the talent hunt deadline?") == "FDE Talent Hunt")

    print(f"\nResult: {PASSED} passed, {FAILED} failed\n")
    sys.exit(0 if FAILED == 0 else 1)


if __name__ == "__main__":
    main()
