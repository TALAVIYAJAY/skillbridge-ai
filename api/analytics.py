"""Aggregated, zero-PII analytics builder for /dashboard.

Clearly separates:
- `human_provided`: explicit Happy / Neutral / Not happy clicks by users
- `ai_evaluated`: sentiment inferred by Gemini when no human rating was given
"""

from typing import Any

from api.db import fetch_all, fetch_one
from api.pricing import usd_to_inr


def get_dashboard_analytics() -> dict[str, Any]:
    totals = fetch_one(
        """
        SELECT
            COUNT(*) AS total_conversations,
            COALESCE(SUM(message_count), 0) AS total_messages,
            COALESCE(SUM(total_tokens_in), 0) AS total_tokens_in,
            COALESCE(SUM(total_tokens_out), 0) AS total_tokens_out,
            COALESCE(SUM(total_cost_usd), 0) AS total_cost_usd
        FROM conversations
        """
    ) or {}

    assistant_counts = fetch_one(
        """
        SELECT
            COUNT(*) AS total_queries,
            SUM(CASE WHEN refused = 1 THEN 1 ELSE 0 END) AS refused_count,
            COALESCE(AVG(latency_ms), 0) AS avg_latency_ms
        FROM messages
        WHERE role = 'assistant'
        """
    ) or {}

    # Question categories
    cat_rows = fetch_all(
        """
        SELECT COALESCE(NULLIF(category, ''), 'General') AS category, COUNT(*) AS count
        FROM messages
        WHERE role = 'user'
        GROUP BY category
        ORDER BY count DESC
        """
    )

    # Human Provided feedback distribution
    human_rows = fetch_all(
        """
        SELECT rating AS label, COUNT(*) AS count
        FROM feedback_events
        WHERE source = 'human_provided'
        GROUP BY rating
        """
    )
    human_map = {"happy": 0, "neutral": 0, "not_happy": 0}
    for r in human_rows:
        lbl = str(r["label"]).lower()
        if lbl in human_map:
            human_map[lbl] = int(r["count"])
    human_total = sum(human_map.values())

    # AI Evaluated sentiment distribution (strictly separated from human_provided)
    ai_rows = fetch_all(
        """
        SELECT sentiment AS label, COUNT(*) AS count
        FROM sentiment_logs
        WHERE source = 'ai_evaluated'
          AND message_id NOT IN (SELECT DISTINCT message_id FROM feedback_events)
        GROUP BY sentiment
        """
    )
    ai_map = {"happy": 0, "neutral": 0, "not_happy": 0}
    for r in ai_rows:
        lbl = str(r["label"]).lower()
        if lbl in ai_map:
            ai_map[lbl] = int(r["count"])
    ai_total = sum(ai_map.values())

    # Token & cost by stage
    stage_rows = fetch_all(
        """
        SELECT
            stage,
            COUNT(*) AS calls,
            COALESCE(SUM(tokens_in), 0) AS tokens_in,
            COALESCE(SUM(tokens_out), 0) AS tokens_out,
            COALESCE(SUM(cost_usd), 0) AS cost_usd,
            COALESCE(AVG(latency_ms), 0) AS avg_latency_ms
        FROM usage_logs
        GROUP BY stage
        ORDER BY cost_usd DESC, tokens_in DESC
        """
    )

    # Token & cost by model
    model_rows = fetch_all(
        """
        SELECT
            model,
            COUNT(*) AS calls,
            COALESCE(SUM(tokens_in), 0) AS tokens_in,
            COALESCE(SUM(tokens_out), 0) AS tokens_out,
            COALESCE(SUM(cost_usd), 0) AS cost_usd
        FROM usage_logs
        GROUP BY model
        ORDER BY calls DESC
        """
    )

    # Resume analysis count (aggregated only — zero raw PII)
    resume_stats = fetch_one(
        """
        SELECT
            COUNT(*) AS total_resumes,
            COALESCE(AVG(matched_jobs_count), 0) AS avg_matches
        FROM resume_analyses
        """
    ) or {}

    # Anonymized conversation-level analytics (no message text / no raw resume)
    conv_rows = fetch_all(
        """
        SELECT
            c.id,
            c.title,
            c.message_count,
            c.total_tokens_in,
            c.total_tokens_out,
            c.total_cost_usd,
            c.updated_at,
            (SELECT f.rating FROM feedback_events f WHERE f.conversation_id = c.id ORDER BY f.created_at DESC LIMIT 1) AS latest_human_rating,
            (SELECT s.sentiment FROM sentiment_logs s WHERE s.conversation_id = c.id ORDER BY s.created_at DESC LIMIT 1) AS latest_ai_sentiment
        FROM conversations c
        ORDER BY c.updated_at DESC
        LIMIT 30
        """
    )

    conversations_clean = []
    for r in conv_rows:
        has_human = bool(r.get("latest_human_rating"))
        conversations_clean.append({
            "id": str(r["id"])[:8],
            "title": r["title"][:48],
            "message_count": int(r["message_count"] or 0),
            "tokens_in": int(r["total_tokens_in"] or 0),
            "tokens_out": int(r["total_tokens_out"] or 0),
            "cost_usd": round(float(r["total_cost_usd"] or 0.0), 6),
            "cost_inr": usd_to_inr(float(r["total_cost_usd"] or 0.0)),
            "feedback_source": "Human Provided" if has_human else ("AI Evaluated" if r.get("latest_ai_sentiment") else "None"),
            "sentiment": r["latest_human_rating"] if has_human else (r.get("latest_ai_sentiment") or "neutral"),
            "updated_at": r["updated_at"],
        })

    total_cost_usd = float(totals.get("total_cost_usd") or 0.0)
    total_tokens_in = int(totals.get("total_tokens_in") or 0)
    total_tokens_out = int(totals.get("total_tokens_out") or 0)

    return {
        "privacy_mode": "aggregated_anonymized",
        "kpis": {
            "total_conversations": int(totals.get("total_conversations") or 0),
            "total_queries": int(assistant_counts.get("total_queries") or 0),
            "refused_count": int(assistant_counts.get("refused_count") or 0),
            "avg_latency_ms": int(round(float(assistant_counts.get("avg_latency_ms") or 0))),
            "total_tokens_in": total_tokens_in,
            "total_tokens_out": total_tokens_out,
            "total_tokens": total_tokens_in + total_tokens_out,
            "total_cost_usd": round(total_cost_usd, 6),
            "total_cost_inr": usd_to_inr(total_cost_usd),
            "total_resumes": int(resume_stats.get("total_resumes") or 0),
            "avg_job_matches": round(float(resume_stats.get("avg_matches") or 0), 1),
            "human_satisfaction_pct": round((human_map["happy"] / human_total) * 100, 1) if human_total else None,
        },
        "question_categories": [
            {"category": r["category"], "count": int(r["count"])} for r in cat_rows
        ],
        "feedback_human_provided": {
            "source_label": "Human Provided",
            "total": human_total,
            "distribution": [
                {"label": "Happy", "key": "happy", "count": human_map["happy"]},
                {"label": "Neutral", "key": "neutral", "count": human_map["neutral"]},
                {"label": "Not happy", "key": "not_happy", "count": human_map["not_happy"]},
            ],
        },
        "sentiment_ai_evaluated": {
            "source_label": "AI Evaluated",
            "total": ai_total,
            "distribution": [
                {"label": "Happy", "key": "happy", "count": ai_map["happy"]},
                {"label": "Neutral", "key": "neutral", "count": ai_map["neutral"]},
                {"label": "Not happy", "key": "not_happy", "count": ai_map["not_happy"]},
            ],
        },
        "usage_by_stage": [
            {
                "stage": r["stage"],
                "calls": int(r["calls"]),
                "tokens_in": int(r["tokens_in"]),
                "tokens_out": int(r["tokens_out"]),
                "cost_usd": round(float(r["cost_usd"] or 0), 6),
                "cost_inr": usd_to_inr(float(r["cost_usd"] or 0)),
                "avg_latency_ms": int(round(float(r["avg_latency_ms"] or 0))),
            }
            for r in stage_rows
        ],
        "usage_by_model": [
            {
                "model": r["model"],
                "calls": int(r["calls"]),
                "tokens_in": int(r["tokens_in"]),
                "tokens_out": int(r["tokens_out"]),
                "cost_usd": round(float(r["cost_usd"] or 0), 6),
            }
            for r in model_rows
        ],
        "conversations": conversations_clean,
    }
