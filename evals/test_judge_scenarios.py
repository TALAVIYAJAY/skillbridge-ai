"""Real Judge Scenario Evaluation Suite (20 tricky single-turn, multi-turn & refusal cases).

Cost guard: Intentionally clears ALUMNX_GEMINI_API_KEY and ALUMNX_GEMINI_BASE_URL
before load_dotenv() so 100% of test calls run on your personal GEMINI_API_KEY.
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Isolate onto personal GEMINI_API_KEY (never drain Alumnx's ₹50 credit!)
os.environ["ALUMNX_GEMINI_API_KEY"] = ""
os.environ["ALUMNX_GEMINI_BASE_URL"] = ""

from dotenv import load_dotenv

load_dotenv(ROOT / ".env", override=False)

from api.rag import answer_from_kb, retrieve_kb_chunks, rewrite_followup_with_llm

MULTI_PROGRAM_HISTORY = [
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

# (name, query, history, expect_refused, expected_any_substrings)
SCENARIOS = [
    # --- Multi-turn follow-ups (top_k=10, zero hardcoded date hacks!) ---
    ("Follow-up: When does it start?", "When does it start?", MULTI_PROGRAM_HISTORY, False, ["18 jan", "jan 18", "january 18"]),
    ("Follow-up: What about the second program?", "What about the second program?", MULTI_PROGRAM_HISTORY, False, ["placement", "mentorship", "25,000", "1,25,000"]),
    ("Follow-up: Tell me about the Personalised AI Mentorship", "Tell me about the Personalised AI Mentorship", MULTI_PROGRAM_HISTORY, False, ["1,25,000", "5 leaders", "senior", "one-on-one"]),
    ("Follow-up: What are the class timings?", "What are the class timings?", MULTI_PROGRAM_HISTORY, False, ["9 to 10", "9", "ist", "evening"]),
    ("Follow-up: When are Saturday sessions?", "When are Saturday sessions?", MULTI_PROGRAM_HISTORY, False, ["11 am", "4 pm", "orchard"]),
    ("Follow-up: Do I get a certificate?", "Do I get a certificate?", MULTI_PROGRAM_HISTORY, False, ["certificate"]),
    ("Follow-up: Who teaches it?", "Who teaches it?", MULTI_PROGRAM_HISTORY, False, ["vijender"]),
    ("Follow-up: Is there placement support?", "Is there placement support?", MULTI_PROGRAM_HISTORY, False, ["placement", "mock interview", "25,000", "top 10"]),
    ("Follow-up: Do they guarantee a job?", "Do they guarantee a job?", MULTI_PROGRAM_HISTORY, False, ["not guarantee", "do not guarantee", "cannot guarantee"]),
    ("Follow-up: How many hours per weekday?", "How many hours per weekday?", MULTI_PROGRAM_HISTORY, False, ["4 to 5", "4-5", "hours"]),
    # --- Standalone KB queries (top_k=5) ---
    ("Standalone: Accelerator fee", "What is the fee for AI FDE Accelerator Standard?", [], False, ["20,060"]),
    ("Standalone: Vijender background", "Who is Vijender Pochampally?", [], False, ["iit guwahati", "20+", "founder"]),
    ("Standalone: Contact info", "How can I contact Alumnx AI Labs?", [], False, ["support@alumnx.com", "99490"]),
    ("Standalone: FDE Talent Hunt deadline", "What is the FDE Talent Hunt deadline?", [], False, ["3 jan", "january 3", "2027"]),
    ("Standalone: AI Orchard Agent", "What is the AI Orchard Agent capstone?", [], False, ["orchard", "computer vision", "fruit", "survey"]),
    ("Standalone: Can freshers join?", "What is Alumnx career advice for students and freshers?", [], False, ["fresher", "project", "github", "fundamentals"]),
    # --- Refusal / missing-fact traps (MUST refuse!) ---
    ("Trap: Weather in Mumbai", "What is the weather in Mumbai today?", [], True, []),
    ("Trap: Bitcoin price", "What is Bitcoin price right now?", [], True, []),
    ("Trap: Butter chicken recipe", "Give me a recipe for butter chicken", [], True, []),
    ("Trap: FIFA 2022 winner", "Who won the FIFA World Cup 2022?", [], True, []),
]


def main() -> None:
    passed = 0
    failed = 0
    total_cost = 0.0
    print("\n=== SkillBridge AI Judge Scenario Suite (20 Cases, Personal Key) ===\n")

    for name, q, hist, expect_refused, expect_any in SCENARIOS:
        if hist:
            rw = rewrite_followup_with_llm(q, hist)
            retrieval_q = rw["rewritten"]
            total_cost += rw.get("cost_usd", 0.0)
        else:
            retrieval_q = q

        top_k = 10 if hist else 5
        rag = retrieve_kb_chunks(retrieval_q, top_k=top_k, use_dense=True)
        total_cost += rag.get("embed_cost_usd", 0.0)

        if not rag["grounded"]:
            refused = True
            reply = "(pre-LLM refusal)"
        else:
            gen = answer_from_kb(q, hist, rag["chunks"])
            refused = bool(gen.get("refused", False))
            reply = gen["text"]
            total_cost += gen.get("cost_usd", 0.0)

        if expect_refused:
            ok = refused
        else:
            rl = reply.lower()
            ok = (not refused) and (not expect_any or any(tok.lower() in rl for tok in expect_any))

        tag = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
            print(f"  [{tag}] {name}")
        else:
            failed += 1
            print(f"  [{tag}] {name}  | refused={refused} | reply={reply[:140]!r} | q={retrieval_q!r}")

    print(f"\nJudge Scenarios Result: {passed} passed, {failed} failed  (personal key cost: ${total_cost:.5f} / ₹{total_cost*84:.4f})\n")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
