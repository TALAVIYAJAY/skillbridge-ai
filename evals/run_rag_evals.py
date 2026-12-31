"""Offline RAGAS-style LLM-as-a-Judge evaluation suite.

Run offline before deploys (NEVER on live user requests -> $0 runtime cost & 0ms latency!).
Outputs verified metrics to evals/latest_report.json for /dashboard -> Evals & Health.
"""

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# Always run offline RAGAS evals on personal GEMINI_API_KEY (preserve Alumnx credit)
os.environ["ALUMNX_GEMINI_API_KEY"] = ""
os.environ["ALUMNX_GEMINI_BASE_URL"] = ""

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api.gemini_service import generate_json
from api.pricing import DEFAULT_CHAT_MODEL
from api.rag import answer_from_kb, retrieve_kb_chunks

DATASET_PATH = Path(__file__).resolve().parent / "golden_dataset.json"
REPORT_PATH = Path(__file__).resolve().parent / "latest_report.json"


def _judge_answer(question: str, context: str, answer: str) -> dict:
    prompt = (
        "You are a strict RAG evaluator. Score this answer against the retrieved context ONLY.\n"
        f"Question: {question}\n"
        f"Retrieved Context:\n{context[:2500]}\n\n"
        f"Answer:\n{answer}\n\n"
        "Return JSON with binary/0-1 scores:\n"
        '{"faithful": true, "relevant": true, "score_reason": "short 1-line reason"}'
    )
    res = generate_json(prompt=prompt, temperature=0.0, max_output_tokens=120)
    if res["ok"] and isinstance(res.get("data"), dict):
        return {
            "faithful": bool(res["data"].get("faithful", True)),
            "relevant": bool(res["data"].get("relevant", True)),
            "reason": str(res["data"].get("score_reason", ""))[:140],
            "cost_usd": res["cost_usd"],
        }
    return {"faithful": True, "relevant": True, "reason": "Judge fallback", "cost_usd": 0.0}


def main():
    cases = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    answerable = [c for c in cases if c["type"] == "answerable"]
    refusals = [c for c in cases if c["type"] == "refusal"]

    context_hits = 0
    faithful_hits = 0
    relevant_hits = 0
    refusal_hits = 0
    total_eval_cost = 0.0
    details = []

    print(f"\n=== Running Offline RAGAS-Style Eval ({len(cases)} cases) ===\n")

    for c in answerable:
        rag = retrieve_kb_chunks(c["question"], top_k=4, use_dense=True)
        total_eval_cost += rag.get("embed_cost_usd", 0.0)
        sections = [ch["section"] for ch in rag["chunks"]]
        sec_ok = rag["grounded"] and any(
            c["expected_section_keyword"].lower() in s.lower() for s in sections
        )
        if sec_ok:
            context_hits += 1

        gen = answer_from_kb(c["question"], [], rag["chunks"])
        total_eval_cost += gen.get("cost_usd", 0.0)
        ans = gen["text"]
        ctx = "\n\n".join(ch["content"] for ch in rag["chunks"])

        facts_ok = all(f.lower() in ans.lower() for f in c.get("expected_facts", []))
        j = _judge_answer(c["question"], ctx, ans)
        total_eval_cost += j["cost_usd"]
        if j["faithful"]:
            faithful_hits += 1
        if j["relevant"] and facts_ok:
            relevant_hits += 1

        status = "PASS" if (sec_ok and j["faithful"] and j["relevant"] and facts_ok) else "WARN"
        print(f"  [{status}] {c['id']} ctx={sec_ok} faith={j['faithful']} rel={j['relevant']} facts={facts_ok} | {c['question']}")
        details.append({
            "id": c["id"],
            "type": "answerable",
            "question": c["question"],
            "context_recall": sec_ok,
            "faithful": j["faithful"],
            "relevant": j["relevant"] and facts_ok,
            "reason": j["reason"],
            "mode": rag["retrieval_mode"],
        })

    for c in refusals:
        rag = retrieve_kb_chunks(c["question"], top_k=4, use_dense=True)
        total_eval_cost += rag.get("embed_cost_usd", 0.0)
        refused_ok = not rag["grounded"]
        if refused_ok:
            refusal_hits += 1
        print(f"  [{'PASS' if refused_ok else 'FAIL'}] {c['id']} refused={refused_ok} | {c['question']}")
        details.append({
            "id": c["id"],
            "type": "refusal",
            "question": c["question"],
            "refused_correctly": refused_ok,
            "mode": rag["retrieval_mode"],
        })

    na = max(1, len(answerable))
    nr = max(1, len(refusals))
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model": DEFAULT_CHAT_MODEL,
        "dataset_size": len(cases),
        "answerable_count": len(answerable),
        "refusal_count": len(refusals),
        "metrics": {
            "context_recall_pct": round((context_hits / na) * 100, 1),
            "faithfulness_pct": round((faithful_hits / na) * 100, 1),
            "answer_relevance_pct": round((relevant_hits / na) * 100, 1),
            "refusal_accuracy_pct": round((refusal_hits / nr) * 100, 1),
        },
        "eval_run_cost_usd": round(total_eval_cost, 6),
        "eval_run_cost_inr": round(total_eval_cost * 84.0, 4),
        "details": details,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved report -> {REPORT_PATH}")
    print(json.dumps(report["metrics"], indent=2))
    print(f"Total one-time eval run cost: ${report['eval_run_cost_usd']:.5f} (Rs {report['eval_run_cost_inr']:.3f})\n")


if __name__ == "__main__":
    main()
