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

    # Token & cost by provider (alumnx_proxy vs google_direct backup vs faq_cache)
    provider_rows = fetch_all(
        """
        SELECT
            COALESCE(NULLIF(provider, ''), 'unknown') AS provider,
            COUNT(*) AS calls,
            COALESCE(SUM(tokens_in), 0) AS tokens_in,
            COALESCE(SUM(tokens_out), 0) AS tokens_out,
            COALESCE(SUM(cost_usd), 0) AS cost_usd
        FROM usage_logs
        GROUP BY provider
        ORDER BY cost_usd DESC, calls DESC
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
            c.workspace_id,
            c.title,
            c.message_count,
            c.total_tokens_in,
            c.total_tokens_out,
            c.total_cost_usd,
            c.is_deleted,
            c.updated_at,
            (SELECT f.rating FROM feedback_events f WHERE f.conversation_id = c.id ORDER BY f.created_at DESC LIMIT 1) AS latest_human_rating,
            (SELECT s.sentiment FROM sentiment_logs s WHERE s.conversation_id = c.id ORDER BY s.created_at DESC LIMIT 1) AS latest_ai_sentiment,
            (SELECT COUNT(DISTINCT f.message_id) FROM feedback_events f WHERE f.conversation_id = c.id AND f.source = 'human_provided') AS human_rated_count,
            (SELECT COUNT(DISTINCT s.message_id) FROM sentiment_logs s WHERE s.conversation_id = c.id AND s.source = 'ai_evaluated' AND s.message_id NOT IN (SELECT DISTINCT f2.message_id FROM feedback_events f2 WHERE f2.conversation_id = c.id)) AS ai_only_count
        FROM conversations c
        ORDER BY c.updated_at DESC
        LIMIT 30
        """
    )

    conversations_clean = []
    for r in conv_rows:
        h_cnt = int(r.get("human_rated_count") or 0)
        a_cnt = int(r.get("ai_only_count") or 0)
        if h_cnt > 0 and a_cnt > 0:
            fb_source = f"Mixed ({h_cnt} Human · {a_cnt} AI)"
        elif h_cnt > 0:
            fb_source = "Human Provided"
        elif a_cnt > 0:
            fb_source = "AI Evaluated"
        else:
            fb_source = "None"
        has_human = h_cnt > 0
        conversations_clean.append({
            "id": str(r["id"])[:8],
            "full_id": str(r["id"]),
            "workspace_short": str(r.get("workspace_id") or "")[:10],
            "title": r["title"][:48],
            "message_count": int(r["message_count"] or 0),
            "tokens_in": int(r["total_tokens_in"] or 0),
            "tokens_out": int(r["total_tokens_out"] or 0),
            "cost_usd": round(float(r["total_cost_usd"] or 0.0), 6),
            "cost_inr": usd_to_inr(float(r["total_cost_usd"] or 0.0)),
            "is_deleted": bool(r.get("is_deleted", 0)),
            "human_count": h_cnt,
            "ai_count": a_cnt,
            "feedback_source": fb_source,
            "sentiment": r["latest_human_rating"] if has_human else (r.get("latest_ai_sentiment") or "neutral"),
            "updated_at": r["updated_at"],
        })

    total_cost_usd = float(totals.get("total_cost_usd") or 0.0)
    total_tokens_in = int(totals.get("total_tokens_in") or 0)
    total_tokens_out = int(totals.get("total_tokens_out") or 0)
    ws_count_row = fetch_one("SELECT COUNT(DISTINCT workspace_id) AS cnt FROM conversations") or {}
    total_sessions = int(ws_count_row.get("cnt") or 0)

    return {
        "privacy_mode": "aggregated_anonymized",
        "kpis": {
            "total_sessions": total_sessions,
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
        "usage_by_provider": [
            {
                "provider": str(r["provider"]),
                "calls": int(r["calls"]),
                "tokens_in": int(r["tokens_in"]),
                "tokens_out": int(r["tokens_out"]),
                "cost_usd": round(float(r["cost_usd"] or 0), 6),
                "cost_inr": usd_to_inr(float(r["cost_usd"] or 0)),
            }
            for r in provider_rows
        ],
        "conversations": conversations_clean,
    }


def get_admin_sessions() -> dict[str, Any]:
    """Return every browser workspace grouped with all of its chats (active + soft-deleted)."""
    rows = fetch_all(
        """
        SELECT
            c.id,
            c.workspace_id,
            c.title,
            c.message_count,
            c.total_tokens_in,
            c.total_tokens_out,
            c.total_cost_usd,
            c.is_deleted,
            c.created_at,
            c.updated_at,
            (SELECT f.rating FROM feedback_events f WHERE f.conversation_id = c.id ORDER BY f.created_at DESC LIMIT 1) AS latest_human_rating,
            (SELECT s.sentiment FROM sentiment_logs s WHERE s.conversation_id = c.id ORDER BY s.created_at DESC LIMIT 1) AS latest_ai_sentiment,
            (SELECT COUNT(DISTINCT f.message_id) FROM feedback_events f WHERE f.conversation_id = c.id AND f.source = 'human_provided') AS human_rated_count,
            (SELECT COUNT(DISTINCT s.message_id) FROM sentiment_logs s WHERE s.conversation_id = c.id AND s.source = 'ai_evaluated' AND s.message_id NOT IN (SELECT DISTINCT f2.message_id FROM feedback_events f2 WHERE f2.conversation_id = c.id)) AS ai_only_count,
            (SELECT COUNT(*) FROM resume_analyses ra WHERE ra.conversation_id = c.id) AS resume_count
        FROM conversations c
        ORDER BY c.updated_at DESC
        LIMIT 200
        """
    )

    sessions_map: dict[str, dict[str, Any]] = {}
    for r in rows:
        ws = str(r.get("workspace_id") or "default-demo")
        if ws not in sessions_map:
            sessions_map[ws] = {
                "workspace_id": ws,
                "label": "",
                "short_id": ws[:10],
                "active_chats": 0,
                "cleared_chats": 0,
                "total_chats": 0,
                "total_messages": 0,
                "total_tokens_in": 0,
                "total_tokens_out": 0,
                "total_cost_usd": 0.0,
                "resume_count": 0,
                "first_seen_at": r["created_at"],
                "last_active_at": r["updated_at"],
                "chats": [],
            }
        s = sessions_map[ws]
        is_del = bool(r.get("is_deleted", 0))
        cost = float(r.get("total_cost_usd") or 0.0)
        tok_in = int(r.get("total_tokens_in") or 0)
        tok_out = int(r.get("total_tokens_out") or 0)
        rc = int(r.get("resume_count") or 0)
        h_cnt = int(r.get("human_rated_count") or 0)
        a_cnt = int(r.get("ai_only_count") or 0)
        if h_cnt > 0 and a_cnt > 0:
            fb_source = f"Mixed ({h_cnt} Human · {a_cnt} AI)"
        elif h_cnt > 0:
            fb_source = "Human Provided"
        elif a_cnt > 0:
            fb_source = "AI Evaluated"
        else:
            fb_source = "None"
        has_human = h_cnt > 0

        s["total_chats"] += 1
        if is_del:
            s["cleared_chats"] += 1
        else:
            s["active_chats"] += 1
        s["total_messages"] += int(r.get("message_count") or 0)
        s["total_tokens_in"] += tok_in
        s["total_tokens_out"] += tok_out
        s["total_cost_usd"] += cost
        s["resume_count"] += rc
        if str(r["created_at"]) < str(s["first_seen_at"]):
            s["first_seen_at"] = r["created_at"]
        if str(r["updated_at"]) > str(s["last_active_at"]):
            s["last_active_at"] = r["updated_at"]

        s["chats"].append({
            "id": str(r["id"]),
            "short_id": str(r["id"])[:8],
            "title": r["title"],
            "message_count": int(r.get("message_count") or 0),
            "tokens_in": tok_in,
            "tokens_out": tok_out,
            "cost_usd": round(cost, 6),
            "cost_inr": usd_to_inr(cost),
            "is_deleted": is_del,
            "has_resume": rc > 0,
            "human_count": h_cnt,
            "ai_count": a_cnt,
            "feedback_source": fb_source,
            "sentiment": r["latest_human_rating"] if has_human else (r.get("latest_ai_sentiment") or "neutral"),
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
        })

    # Assign permanent chronological Visitor #1, #2, #3... by earliest first_seen_at
    by_first_seen = sorted(sessions_map.values(), key=lambda x: str(x["first_seen_at"]))
    for idx, s in enumerate(by_first_seen, start=1):
        s["label"] = f"Visitor #{idx}"
        s["total_cost_usd"] = round(float(s["total_cost_usd"]), 6)
        s["total_cost_inr"] = usd_to_inr(float(s["total_cost_usd"]))

    # Display list sorted by most recently active at the top
    ordered = sorted(by_first_seen, key=lambda x: str(x["last_active_at"]), reverse=True)
    return {"total_sessions": len(ordered), "sessions": ordered}


def get_admin_conversation_detail(conversation_id: str) -> dict[str, Any] | None:
    """Return full turn-by-turn admin trace for any chat (active or soft-deleted)."""
    import json

    conv = fetch_one("SELECT * FROM conversations WHERE id = ?", (conversation_id,))
    if not conv:
        return None

    msgs = fetch_all(
        "SELECT * FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
        (conversation_id,),
    )
    usage_summary = fetch_all(
        """
        SELECT stage, model, SUM(tokens_in) AS tokens_in, SUM(tokens_out) AS tokens_out,
               SUM(cost_usd) AS cost_usd, COUNT(*) AS calls, COALESCE(AVG(latency_ms), 0) AS avg_latency_ms
        FROM usage_logs
        WHERE conversation_id = ?
        GROUP BY stage, model
        ORDER BY cost_usd DESC
        """,
        (conversation_id,),
    )
    summaries = fetch_all(
        """
        SELECT start_msg_index, end_msg_index, summary_text, model,
               tokens_in, tokens_out, cost_usd, latency_ms, created_at
        FROM conversation_summaries
        WHERE conversation_id = ?
        ORDER BY end_msg_index ASC
        """,
        (conversation_id,),
    )

    hydrated = []
    for row in msgs:
        mid = str(row["id"])
        fb = fetch_one(
            "SELECT rating, comment, created_at FROM feedback_events WHERE message_id = ? ORDER BY created_at DESC LIMIT 1",
            (mid,),
        )
        sent = fetch_one(
            "SELECT sentiment, confidence, reason, created_at FROM sentiment_logs WHERE message_id = ? ORDER BY created_at DESC LIMIT 1",
            (mid,),
        )
        usage = fetch_all(
            "SELECT stage, model, tokens_in, tokens_out, cost_usd, latency_ms FROM usage_logs WHERE message_id = ? ORDER BY id ASC",
            (mid,),
        )
        hydrated.append({
            "id": mid,
            "role": row["role"],
            "content": row["content"],
            "category": row.get("category") or "",
            "sources": json.loads(row.get("sources_json") or "[]"),
            "jobs": json.loads(row.get("jobs_json") or "[]"),
            "resume_summary": json.loads(row.get("resume_summary_json") or "{}"),
            "grounded": bool(row.get("grounded", 1)),
            "refused": bool(row.get("refused", 0)),
            "tokens_in": int(row.get("tokens_in") or 0),
            "tokens_out": int(row.get("tokens_out") or 0),
            "cost_usd": round(float(row.get("cost_usd") or 0.0), 6),
            "cost_inr": usd_to_inr(float(row.get("cost_usd") or 0.0)),
            "latency_ms": int(row.get("latency_ms") or 0),
            "created_at": row["created_at"],
            "human_feedback": fb["rating"] if fb else None,
            "ai_sentiment": (
                {
                    "sentiment": sent["sentiment"],
                    "confidence": float(sent["confidence"]),
                    "reason": sent["reason"],
                }
                if sent
                else None
            ),
            "usage_breakdown": [
                {
                    "stage": u["stage"],
                    "model": u["model"],
                    "tokens_in": int(u["tokens_in"] or 0),
                    "tokens_out": int(u["tokens_out"] or 0),
                    "cost_usd": round(float(u["cost_usd"] or 0.0), 6),
                    "cost_inr": usd_to_inr(float(u["cost_usd"] or 0.0)),
                    "latency_ms": int(u["latency_ms"] or 0),
                }
                for u in usage
            ],
        })

    cost = float(conv.get("total_cost_usd") or 0.0)
    return {
        "conversation": {
            "id": str(conv["id"]),
            "short_id": str(conv["id"])[:8],
            "workspace_short": str(conv.get("workspace_id") or "")[:10],
            "title": conv["title"],
            "message_count": int(conv.get("message_count") or 0),
            "total_tokens_in": int(conv.get("total_tokens_in") or 0),
            "total_tokens_out": int(conv.get("total_tokens_out") or 0),
            "total_cost_usd": round(cost, 6),
            "total_cost_inr": usd_to_inr(cost),
            "is_deleted": bool(conv.get("is_deleted", 0)),
            "created_at": conv["created_at"],
            "updated_at": conv["updated_at"],
        },
        "messages": hydrated,
        "usage_by_stage": [
            {
                "stage": u["stage"],
                "model": u["model"],
                "calls": int(u["calls"]),
                "tokens_in": int(u["tokens_in"] or 0),
                "tokens_out": int(u["tokens_out"] or 0),
                "cost_usd": round(float(u["cost_usd"] or 0.0), 6),
                "cost_inr": usd_to_inr(float(u["cost_usd"] or 0.0)),
                "avg_latency_ms": int(round(float(u["avg_latency_ms"] or 0))),
            }
            for u in usage_summary
        ],
        "summaries": [
            {
                "start_msg_index": int(s["start_msg_index"]),
                "end_msg_index": int(s["end_msg_index"]),
                "summary_text": s["summary_text"],
                "model": s["model"],
                "tokens_in": int(s["tokens_in"] or 0),
                "tokens_out": int(s["tokens_out"] or 0),
                "cost_usd": round(float(s["cost_usd"] or 0.0), 6),
                "cost_inr": usd_to_inr(float(s["cost_usd"] or 0.0)),
                "latency_ms": int(s["latency_ms"] or 0),
                "created_at": s["created_at"],
            }
            for s in summaries
        ],
    }


def _percentile(values: list[int], pct: float) -> int:
    if not values:
        return 0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((pct / 100.0) * (len(s) - 1)))))
    return int(s[idx])


def get_evals_and_observability() -> dict[str, Any]:
    """Return offline golden-set eval report + live p50/p95 latency + KB Gaps Queue."""
    import json
    from pathlib import Path

    report_path = Path(__file__).resolve().parent.parent / "evals" / "latest_report.json"
    eval_report = None
    if report_path.exists():
        try:
            eval_report = json.loads(report_path.read_text(encoding="utf-8"))
        except Exception:
            eval_report = None

    lat_rows = fetch_all("SELECT latency_ms FROM messages WHERE role = 'assistant' AND latency_ms > 0")
    lats = [int(r["latency_ms"]) for r in lat_rows]

    # KB Gaps Queue: every Out-of-KB refused turn OR Human 'not_happy' turn
    gap_rows = fetch_all(
        """
        SELECT
            m.id AS assistant_msg_id,
            m.conversation_id,
            m.category,
            m.refused,
            m.created_at,
            (SELECT u.content FROM messages u
             WHERE u.conversation_id = m.conversation_id AND u.role = 'user' AND u.created_at <= m.created_at
             ORDER BY u.created_at DESC LIMIT 1) AS user_question,
            (SELECT f.rating FROM feedback_events f WHERE f.message_id = m.id ORDER BY f.created_at DESC LIMIT 1) AS human_rating
        FROM messages m
        WHERE m.role = 'assistant'
          AND (
            m.refused = 1
            OR m.id IN (SELECT message_id FROM feedback_events WHERE rating = 'not_happy')
            OR m.id IN (
              SELECT s.message_id FROM sentiment_logs s
              WHERE s.sentiment = 'not_happy'
                AND s.message_id NOT IN (SELECT message_id FROM feedback_events)
            )
          )
        ORDER BY m.created_at DESC
        LIMIT 25
        """
    )

    kb_gaps = []
    for g in gap_rows:
        hr = g.get("human_rating")
        if g.get("refused") and hr == "not_happy":
            reason = "Refused + Not happy"
        elif g.get("refused"):
            reason = "Out-of-KB refused"
        elif hr == "not_happy":
            reason = "User marked Not happy"
        else:
            reason = "AI detected Not happy"
        kb_gaps.append({
            "message_id": str(g["assistant_msg_id"])[:8],
            "conversation_id": str(g["conversation_id"]),
            "question": (g.get("user_question") or "(unknown)")[:180],
            "category": g.get("category") or "Out of Scope",
            "reason": reason,
            "created_at": g["created_at"],
        })

    # Provider fallback count
    fb_row = fetch_one("SELECT COUNT(*) AS cnt FROM usage_logs WHERE model = 'deterministic-fallback'") or {}
    total_calls_row = fetch_one("SELECT COUNT(*) AS cnt FROM usage_logs") or {}
    total_calls = int(total_calls_row.get("cnt") or 0)

    return {
        "eval_report": eval_report,
        "latency": {
            "sample_count": len(lats),
            "p50_ms": _percentile(lats, 50),
            "p95_ms": _percentile(lats, 95),
            "max_ms": max(lats) if lats else 0,
        },
        "reliability": {
            "total_stage_calls": total_calls,
            "fallback_calls": int(fb_row.get("cnt") or 0),
        },
        "kb_gaps_queue": kb_gaps,
    }


def get_escalations() -> dict[str, Any]:
    rows = fetch_all(
        """
        SELECT id, conversation_id, workspace_id, reason, contact_name,
               contact_channel, summary_text, status, created_at, updated_at
        FROM escalations
        ORDER BY CASE WHEN status = 'open' THEN 0 ELSE 1 END, created_at DESC
        LIMIT 50
        """
    )
    items = [
        {
            "id": int(r["id"]),
            "conversation_id": str(r["conversation_id"]),
            "workspace_short": str(r.get("workspace_id") or "")[:10],
            "reason": r["reason"],
            "contact_name": r.get("contact_name") or "",
            "contact_channel": r.get("contact_channel") or "",
            "summary_text": r.get("summary_text") or "",
            "status": r["status"],
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
        }
        for r in rows
    ]
    open_count = sum(1 for i in items if i["status"] == "open")
    return {"open_count": open_count, "total": len(items), "escalations": items}
