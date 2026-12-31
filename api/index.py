import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from api.analytics import (
    get_admin_conversation_detail,
    get_admin_sessions,
    get_dashboard_analytics,
    get_escalations,
    get_evals_and_observability,
)
from api.db import check_db_connection, execute, fetch_all, fetch_one
from api.gemini_service import (
    is_alumnx_proxy_configured,
    is_gemini_configured,
    is_google_backup_configured,
)
from api.langfuse_client import is_langfuse_configured, log_trace_event
from api.mcp_client import ALLOWED_MCP_TOOLS, is_mcp_configured
from api.pricing import DEFAULT_CHAT_MODEL, DEFAULT_EMBED_MODEL, usd_to_inr
from api.rag import (
    REFUSAL_MESSAGE,
    answer_from_kb,
    categorize_question,
    evaluate_sentiment_ai,
    is_greeting,
    is_job_search_intent,
    load_kb,
    load_kb_embeddings,
    resolve_followup_query,
    retrieve_kb_chunks,
    rewrite_followup_with_llm,
    summarize_history_chunk,
)
from api.resume_service import (
    extract_resume_profile,
    extract_resume_text,
    find_ranked_jobs_for_resume,
    search_jobs_by_text,
)

load_dotenv()

app = FastAPI(
    title="SkillBridge AI API",
    version="1.1.0",
    docs_url="/api/py/docs",
    openapi_url="/api/py/openapi.json",
    redoc_url="/api/py/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _faq_cache_key(text: str) -> str:
    import re
    clean = re.sub(r"[^a-z0-9\s]+", "", (text or "").lower())
    return re.sub(r"\s+", " ", clean).strip()[:180]


def _safe_workspace(x_workspace_id: Optional[str]) -> str:
    ws = (x_workspace_id or "").strip()
    if not ws or len(ws) > 100:
        return "default-demo"
    return "".join(c for c in ws if c.isalnum() or c in "-_")[:80] or "default-demo"


def _log_usage(
    conversation_id: str,
    message_id: str,
    workspace_id: str,
    stage: str,
    model: str,
    tokens_in: int,
    tokens_out: int,
    cost_usd: float,
    latency_ms: int,
    provider: str = "unknown",
) -> None:
    execute(
        """
        INSERT INTO usage_logs (
            conversation_id, message_id, workspace_id, stage, model, provider,
            tokens_in, tokens_out, cost_usd, latency_ms, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            conversation_id,
            message_id,
            workspace_id,
            stage,
            model,
            provider or "unknown",
            int(tokens_in),
            int(tokens_out),
            float(cost_usd),
            int(latency_ms),
            _now_iso(),
        ),
    )


def _ensure_conversation(workspace_id: str, conversation_id: Optional[str], title_seed: str) -> str:
    if conversation_id:
        existing = fetch_one(
            "SELECT id FROM conversations WHERE id = ? AND workspace_id = ? AND is_deleted = 0",
            (conversation_id, workspace_id),
        )
        if existing:
            return str(existing["id"])
    cid = str(uuid.uuid4())
    now = _now_iso()
    title = (title_seed or "New Chat").strip().replace("\n", " ")[:48]
    execute(
        """
        INSERT INTO conversations (
            id, workspace_id, title, created_at, updated_at,
            message_count, total_tokens_in, total_tokens_out, total_cost_usd
        ) VALUES (?, ?, ?, ?, ?, 0, 0, 0, 0)
        """,
        (cid, workspace_id, title, now, now),
    )
    return cid


def _update_conversation_totals(
    conversation_id: str,
    tokens_in: int,
    tokens_out: int,
    cost_usd: float,
    messages_added: int = 2,
) -> None:
    execute(
        """
        UPDATE conversations
        SET message_count = message_count + ?,
            total_tokens_in = total_tokens_in + ?,
            total_tokens_out = total_tokens_out + ?,
            total_cost_usd = total_cost_usd + ?,
            updated_at = ?
        WHERE id = ?
        """,
        (messages_added, int(tokens_in), int(tokens_out), float(cost_usd), _now_iso(), conversation_id),
    )


def _hydrate_message(row: dict) -> dict:
    mid = str(row["id"])
    fb = fetch_one(
        "SELECT rating, comment, created_at FROM feedback_events WHERE message_id = ? ORDER BY created_at DESC LIMIT 1",
        (mid,),
    )
    sent = fetch_one(
        "SELECT sentiment, confidence, reason FROM sentiment_logs WHERE message_id = ? ORDER BY created_at DESC LIMIT 1",
        (mid,),
    )
    usage = fetch_all(
        "SELECT stage, model, tokens_in, tokens_out, cost_usd, latency_ms FROM usage_logs WHERE message_id = ? ORDER BY id ASC",
        (mid,),
    )
    return {
        "id": mid,
        "conversation_id": row["conversation_id"],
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
        "usage_breakdown": usage,
    }


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=3000)
    conversation_id: Optional[str] = None


class FeedbackRequest(BaseModel):
    message_id: str
    rating: str = Field(..., pattern="^(happy|neutral|not_happy)$")
    comment: Optional[str] = ""


class EscalationRequest(BaseModel):
    conversation_id: str
    reason: str = Field(..., min_length=2, max_length=300)
    contact_name: Optional[str] = Field(default="", max_length=120)
    contact_channel: Optional[str] = Field(default="", max_length=160)


class EscalationStatusRequest(BaseModel):
    status: str = Field(..., pattern="^(open|resolved)$")


@app.get("/api/py/health")
def health() -> dict:
    db_status = check_db_connection()
    kb = load_kb()
    embs = load_kb_embeddings()
    return {
        "status": "ok",
        "service": "skillbridge-ai",
        "db": db_status,
        "kb": {
            "source": kb.get("source"),
            "pages": kb.get("total_pages"),
            "chunks": kb.get("total_chunks"),
            "embeddings_loaded": bool(embs and embs.get("count")),
            "embedding_model": embs.get("model") if embs else None,
            "embedding_dims": embs.get("dims") if embs else 0,
        },
        "ai": {
            "primary_model": DEFAULT_CHAT_MODEL,
            "embed_model": DEFAULT_EMBED_MODEL,
            "gemini_configured": is_gemini_configured(),
            "alumnx_proxy_configured": is_alumnx_proxy_configured(),
            "google_backup_configured": is_google_backup_configured(),
            "langfuse_configured": is_langfuse_configured(),
        },
        "mcp": {
            "configured": is_mcp_configured(),
            "allowed_tools": sorted(ALLOWED_MCP_TOOLS),
            "post_job_blocked": True,
        },
    }


@app.get("/api/py/conversations")
def list_conversations(x_workspace_id: Optional[str] = Header(default=None)) -> dict:
    ws = _safe_workspace(x_workspace_id)
    rows = fetch_all(
        """
        SELECT id, title, message_count, total_tokens_in, total_tokens_out,
               total_cost_usd, created_at, updated_at
        FROM conversations
        WHERE workspace_id = ? AND is_deleted = 0
        ORDER BY updated_at DESC
        LIMIT 50
        """,
        (ws,),
    )
    items = []
    for r in rows:
        cost = float(r["total_cost_usd"] or 0.0)
        items.append({
            **r,
            "total_cost_usd": round(cost, 6),
            "total_cost_inr": usd_to_inr(cost),
        })
    return {"workspace_id": ws, "conversations": items}


@app.delete("/api/py/conversations")
def clear_all_conversations(x_workspace_id: Optional[str] = Header(default=None)) -> dict:
    """WhatsApp-style 'Clear all chats' (soft delete).

    Hides all chats from the caller's private sidebar immediately while
    preserving anonymized usage/cost/feedback records for global billing analytics.
    """
    ws = _safe_workspace(x_workspace_id)
    count_row = fetch_one(
        "SELECT COUNT(*) AS cnt FROM conversations WHERE workspace_id = ? AND is_deleted = 0",
        (ws,),
    )
    deleted_count = int(count_row["cnt"]) if count_row else 0
    execute(
        "UPDATE conversations SET is_deleted = 1, updated_at = ? WHERE workspace_id = ? AND is_deleted = 0",
        (_now_iso(), ws),
    )
    return {"cleared": True, "deleted_conversations": deleted_count}


@app.get("/api/py/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str,
    x_workspace_id: Optional[str] = Header(default=None),
) -> dict:
    ws = _safe_workspace(x_workspace_id)
    conv = fetch_one(
        "SELECT * FROM conversations WHERE id = ? AND workspace_id = ? AND is_deleted = 0",
        (conversation_id, ws),
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    msgs = fetch_all(
        "SELECT * FROM messages WHERE conversation_id = ? AND workspace_id = ? ORDER BY created_at ASC",
        (conversation_id, ws),
    )
    usage = fetch_all(
        """
        SELECT stage, model, SUM(tokens_in) AS tokens_in, SUM(tokens_out) AS tokens_out,
               SUM(cost_usd) AS cost_usd, COUNT(*) AS calls
        FROM usage_logs
        WHERE conversation_id = ? AND workspace_id = ?
        GROUP BY stage, model
        """,
        (conversation_id, ws),
    )
    cost = float(conv.get("total_cost_usd") or 0.0)
    return {
        "conversation": {
            **conv,
            "total_cost_usd": round(cost, 6),
            "total_cost_inr": usd_to_inr(cost),
        },
        "messages": [_hydrate_message(m) for m in msgs],
        "usage_by_stage": [
            {
                "stage": u["stage"],
                "model": u["model"],
                "calls": int(u["calls"]),
                "tokens_in": int(u["tokens_in"] or 0),
                "tokens_out": int(u["tokens_out"] or 0),
                "cost_usd": round(float(u["cost_usd"] or 0.0), 6),
            }
            for u in usage
        ],
    }


@app.delete("/api/py/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    x_workspace_id: Optional[str] = Header(default=None),
) -> dict:
    """Soft-delete a single chat from the user's sidebar (preserves cost/analytics)."""
    ws = _safe_workspace(x_workspace_id)
    existing = fetch_one(
        "SELECT id FROM conversations WHERE id = ? AND workspace_id = ? AND is_deleted = 0",
        (conversation_id, ws),
    )
    if not existing:
        raise HTTPException(status_code=404, detail="Conversation not found")
    execute(
        "UPDATE conversations SET is_deleted = 1, updated_at = ? WHERE id = ? AND workspace_id = ?",
        (_now_iso(), conversation_id, ws),
    )
    return {"deleted": True, "id": conversation_id}


@app.post("/api/py/chat")
def chat(
    body: ChatRequest,
    x_workspace_id: Optional[str] = Header(default=None),
) -> dict:
    ws = _safe_workspace(x_workspace_id)
    user_text = body.message.strip()
    if not user_text:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    conv_id = _ensure_conversation(ws, body.conversation_id, user_text)
    all_history_rows = fetch_all(
        "SELECT role, content FROM messages WHERE conversation_id = ? AND workspace_id = ? ORDER BY created_at ASC",
        (conv_id, ws),
    )
    latest_sum_row = fetch_one(
        "SELECT end_msg_index, summary_text FROM conversation_summaries WHERE conversation_id = ? AND workspace_id = ? ORDER BY end_msg_index DESC LIMIT 1",
        (conv_id, ws),
    )
    last_summarized_idx = int(latest_sum_row["end_msg_index"]) if latest_sum_row else 0
    rolling_summary = str(latest_sum_row["summary_text"]) if latest_sum_row else ""
    history = all_history_rows[last_summarized_idx:][-8:]

    rw_res = rewrite_followup_with_llm(user_text, history) if (history and not is_greeting(user_text)) else {
        "rewritten": user_text, "used_llm": False, "model": "deterministic", "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0, "latency_ms": 0
    }
    retrieval_query = rw_res["rewritten"]
    category = categorize_question(retrieval_query, is_resume=False)
    user_msg_id = str(uuid.uuid4())
    asst_msg_id = str(uuid.uuid4())
    now = _now_iso()

    execute(
        """
        INSERT INTO messages (
            id, conversation_id, workspace_id, role, content, category, created_at
        ) VALUES (?, ?, ?, 'user', ?, ?, ?)
        """,
        (user_msg_id, conv_id, ws, user_text, category, now),
    )

    total_in = rw_res["tokens_in"]
    total_out = rw_res["tokens_out"]
    total_cost = rw_res["cost_usd"]
    total_latency = rw_res["latency_ms"]
    if rw_res.get("used_llm") and (rw_res["tokens_in"] or rw_res["tokens_out"]):
        _log_usage(
            conv_id, asst_msg_id, ws,
            stage="query_rewrite",
            model=rw_res["model"],
            provider=rw_res.get("provider", "unknown"),
            tokens_in=rw_res["tokens_in"],
            tokens_out=rw_res["tokens_out"],
            cost_usd=rw_res["cost_usd"],
            latency_ms=rw_res["latency_ms"],
        )
    sources: list[dict] = []
    jobs: list[dict] = []
    grounded = True
    refused = False

    if is_greeting(user_text):
        reply_text = (
            "Hello! I'm the **Alumnx AI Assistant**. You can ask me about:\n"
            "• **Programs & fees** (AI FDE Accelerator, Personalised Mentorship)\n"
            "• **Curriculum, Vijender Pochampally, projects & alumni stories**\n"
            "• **Live jobs** — e.g. *\"find Python AI jobs\"* or upload your **PDF/DOCX resume**"
        )
    elif is_job_search_intent(user_text):
        job_res = search_jobs_by_text(user_text, top_n=8)
        jobs = job_res["jobs"]
        if jobs:
            reply_text = (
                f"I found **{len(jobs)} active job(s)** on Alumnx Jobs via `{job_res['tool_used']}` "
                "(read-only MCP). Open any card below to view and apply."
            )
            sources = [{"section": f"Alumnx Jobs MCP ({job_res['tool_used']})", "page_start": 0, "page_end": 0}]
        else:
            reply_text = (
                "I couldn't fetch matching jobs right now"
                + (f" ({job_res['error']})." if job_res.get("error") else ". Try a broader keyword like 'AI Engineer' or 'Python'.")
            )
            grounded = False
    else:
        cache_key = _faq_cache_key(user_text) if not history else ""
        cached = fetch_one("SELECT * FROM faq_cache WHERE query_key = ?", (cache_key,)) if cache_key else None
        if cached:
            reply_text = str(cached["answer_text"])
            sources = json.loads(cached.get("sources_json") or "[]")
            grounded = True
            refused = False
            execute(
                "UPDATE faq_cache SET hit_count = hit_count + 1, updated_at = ? WHERE query_key = ?",
                (_now_iso(), cache_key),
            )
            _log_usage(
                conv_id, asst_msg_id, ws,
                stage="kb_cache_hit",
                model="faq-cache",
                provider="faq_cache",
                tokens_in=0,
                tokens_out=0,
                cost_usd=0.0,
                latency_ms=5,
            )
        else:
            # Wider top_k=10 on follow-up turns so multi-program schedules, timings,
            # mentors, and "second program" answers are all in context with zero keyword hacks.
            rag_top_k = 10 if history else 5
            rag = retrieve_kb_chunks(retrieval_query, top_k=rag_top_k, use_dense=True)
            if rag.get("embed_tokens"):
                _log_usage(
                    conv_id, asst_msg_id, ws,
                    stage="kb_embedding",
                    model=rag["embed_model"],
                    provider=rag.get("embed_provider", "unknown"),
                    tokens_in=rag["embed_tokens"],
                    tokens_out=0,
                    cost_usd=rag["embed_cost_usd"],
                    latency_ms=rag["embed_latency_ms"],
                )
                total_in += rag["embed_tokens"]
                total_cost += rag["embed_cost_usd"]
                total_latency += rag["embed_latency_ms"]

            if not rag["grounded"]:
                reply_text = REFUSAL_MESSAGE
                grounded = False
                refused = True
            else:
                gen = answer_from_kb(user_text, history, rag["chunks"], rolling_summary=rolling_summary)
                reply_text = gen["text"]
                refused = bool(gen.get("refused", False))
                grounded = not refused
                sources = [
                    {
                        "id": c["id"],
                        "section": c["section"],
                        "page_start": c["page_start"],
                        "page_end": c["page_end"],
                        "bm25": c["bm25"],
                        "rrf": c["rrf"],
                    }
                    for c in rag["chunks"]
                ]
                if gen["tokens_in"] or gen["tokens_out"]:
                    _log_usage(
                        conv_id, asst_msg_id, ws,
                        stage="kb_answer",
                        model=gen["model"],
                        provider=gen.get("provider", "unknown"),
                        tokens_in=gen["tokens_in"],
                        tokens_out=gen["tokens_out"],
                        cost_usd=gen["cost_usd"],
                        latency_ms=gen["latency_ms"],
                    )
                total_in += gen["tokens_in"]
                total_out += gen["tokens_out"]
                total_cost += gen["cost_usd"]
                total_latency += gen["latency_ms"]
                # Cache standalone grounded answers (only real LLM responses, never fallbacks)
                if cache_key and grounded and not refused and gen.get("model") != "deterministic-fallback":
                    try:
                        execute(
                            """
                            INSERT INTO faq_cache (query_key, answer_text, sources_json, category, hit_count, created_at, updated_at)
                            VALUES (?, ?, ?, ?, 0, ?, ?)
                            """,
                            (cache_key, reply_text, json.dumps(sources), category, _now_iso(), _now_iso()),
                        )
                    except Exception:
                        pass

    # Automatic AI-evaluated sentiment (stored separately from human_provided feedback)
    sent = evaluate_sentiment_ai(user_text, reply_text)
    if sent["tokens_in"] or sent["tokens_out"]:
        _log_usage(
            conv_id, asst_msg_id, ws,
            stage="sentiment_eval",
            model=sent["model"],
            provider=sent.get("provider", "unknown"),
            tokens_in=sent["tokens_in"],
            tokens_out=sent["tokens_out"],
            cost_usd=sent["cost_usd"],
            latency_ms=sent["latency_ms"],
        )
        total_in += sent["tokens_in"]
        total_out += sent["tokens_out"]
        total_cost += sent["cost_usd"]
        total_latency += sent["latency_ms"]

    execute(
        """
        INSERT INTO sentiment_logs (
            conversation_id, message_id, workspace_id, sentiment, confidence, reason, source, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'ai_evaluated', ?)
        """,
        (conv_id, asst_msg_id, ws, sent["sentiment"], sent["confidence"], sent["reason"], _now_iso()),
    )

    execute(
        """
        INSERT INTO messages (
            id, conversation_id, workspace_id, role, content, category,
            sources_json, jobs_json, grounded, refused,
            tokens_in, tokens_out, cost_usd, latency_ms, created_at
        ) VALUES (?, ?, ?, 'assistant', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            asst_msg_id,
            conv_id,
            ws,
            reply_text,
            category,
            json.dumps(sources),
            json.dumps(jobs),
            1 if grounded else 0,
            1 if refused else 0,
            total_in,
            total_out,
            total_cost,
            total_latency,
            _now_iso(),
        ),
    )

    _update_conversation_totals(conv_id, total_in, total_out, total_cost, messages_added=2)

    # Optional env-gated Langfuse trace hook (no-op if keys unset)
    log_trace_event(
        name="skillbridge_chat_turn",
        user_id=ws,
        session_id=conv_id,
        input_text=user_text,
        output_text=reply_text,
        metadata={
            "category": category,
            "grounded": grounded,
            "refused": refused,
            "tokens_in": total_in,
            "tokens_out": total_out,
            "cost_usd": round(total_cost, 6),
        },
    )

    # Option B: Progressive Rolling Summary every 10 messages (msg 10, 20, 30...)
    new_total_msgs = len(all_history_rows) + 2
    if new_total_msgs >= last_summarized_idx + 10 and new_total_msgs % 10 == 0:
        chunk_msgs = all_history_rows[last_summarized_idx:] + [
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": reply_text},
        ]
        s_res = summarize_history_chunk(rolling_summary, chunk_msgs)
        execute(
            """
            INSERT INTO conversation_summaries (
                conversation_id, workspace_id, start_msg_index, end_msg_index,
                summary_text, model, tokens_in, tokens_out, cost_usd, latency_ms, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                conv_id,
                ws,
                last_summarized_idx + 1,
                new_total_msgs,
                s_res["summary"],
                s_res["model"],
                s_res["tokens_in"],
                s_res["tokens_out"],
                s_res["cost_usd"],
                s_res["latency_ms"],
                _now_iso(),
            ),
        )
        if s_res["tokens_in"] or s_res["tokens_out"]:
            _log_usage(
                conv_id, asst_msg_id, ws,
                stage="history_summary",
                model=s_res["model"],
                provider=s_res.get("provider", "unknown"),
                tokens_in=s_res["tokens_in"],
                tokens_out=s_res["tokens_out"],
                cost_usd=s_res["cost_usd"],
                latency_ms=s_res["latency_ms"],
            )
            _update_conversation_totals(
                conv_id, s_res["tokens_in"], s_res["tokens_out"], s_res["cost_usd"], messages_added=0
            )

    asst_row = fetch_one("SELECT * FROM messages WHERE id = ?", (asst_msg_id,))
    user_row = fetch_one("SELECT * FROM messages WHERE id = ?", (user_msg_id,))
    return {
        "conversation_id": conv_id,
        "user_message": _hydrate_message(user_row),
        "assistant_message": _hydrate_message(asst_row),
    }


@app.post("/api/py/resume")
async def upload_resume(
    file: UploadFile = File(...),
    conversation_id: Optional[str] = Form(default=None),
    x_workspace_id: Optional[str] = Header(default=None),
) -> dict:
    ws = _safe_workspace(x_workspace_id)
    filename = file.filename or "resume.pdf"
    content_bytes = await file.read()

    try:
        resume_text, file_type = extract_resume_text(filename, content_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    conv_id = _ensure_conversation(ws, conversation_id, f"Resume: {filename}")
    user_msg_id = str(uuid.uuid4())
    asst_msg_id = str(uuid.uuid4())
    now = _now_iso()

    execute(
        """
        INSERT INTO messages (
            id, conversation_id, workspace_id, role, content, category, created_at
        ) VALUES (?, ?, ?, 'user', ?, 'Resume & Job Search', ?)
        """,
        (user_msg_id, conv_id, ws, f"Uploaded resume: {filename} ({file_type.upper()}, processed in memory)", now),
    )

    prof_res = extract_resume_profile(resume_text)
    profile = prof_res["profile"]

    total_in = prof_res["tokens_in"]
    total_out = prof_res["tokens_out"]
    total_cost = prof_res["cost_usd"]
    total_latency = prof_res["latency_ms"]

    if prof_res["tokens_in"] or prof_res["tokens_out"]:
        _log_usage(
            conv_id, asst_msg_id, ws,
            stage="resume_extraction",
            model=prof_res["model"],
            provider=prof_res.get("provider", "unknown"),
            tokens_in=prof_res["tokens_in"],
            tokens_out=prof_res["tokens_out"],
            cost_usd=prof_res["cost_usd"],
            latency_ms=prof_res["latency_ms"],
        )

    match_res = find_ranked_jobs_for_resume(resume_text, profile, top_n=8)
    jobs = match_res["jobs"]

    execute(
        """
        INSERT INTO resume_analyses (
            conversation_id, message_id, workspace_id, file_type, experience_years,
            skills_count, matched_jobs_count, skills_json, target_roles_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            conv_id,
            asst_msg_id,
            ws,
            file_type,
            float(profile.get("experience_years") or 0.0),
            len(profile.get("skills") or []),
            len(jobs),
            json.dumps(profile.get("skills") or []),
            json.dumps(profile.get("target_roles") or []),
            _now_iso(),
        ),
    )

    if jobs:
        reply_text = (
            f"I analyzed your **{file_type.upper()}** resume in memory and checked "
            f"**{match_res['total_candidates']} unique roles** across {len(match_res['tools_called'])} read-only "
            f"Alumnx MCP tools. Here are your **top {len(jobs)} matches** ranked by experience fit "
            f"(`{profile.get('experience_years', 0)} yrs`) and skill overlap:"
        )
    else:
        reply_text = (
            "I parsed your resume successfully, but couldn't retrieve matching jobs from the Alumnx MCP server right now."
            + (f" ({'; '.join(match_res['errors'])})" if match_res.get("errors") else "")
        )

    resume_summary = {
        "file_type": file_type.upper(),
        "experience_years": profile.get("experience_years", 0),
        "skills": profile.get("skills", [])[:12],
        "target_roles": profile.get("target_roles", []),
        "total_candidates": match_res["total_candidates"],
        "tools_called": match_res["tools_called"],
        "curriculum_roadmap": match_res.get("curriculum_roadmap", []),
    }

    execute(
        """
        INSERT INTO sentiment_logs (
            conversation_id, message_id, workspace_id, sentiment, confidence, reason, source, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'ai_evaluated', ?)
        """,
        (
            conv_id,
            asst_msg_id,
            ws,
            "happy" if jobs else "neutral",
            0.78 if jobs else 0.65,
            "Successful resume-to-job match" if jobs else "No MCP jobs returned",
            _now_iso(),
        ),
    )

    execute(
        """
        INSERT INTO messages (
            id, conversation_id, workspace_id, role, content, category,
            sources_json, jobs_json, resume_summary_json, grounded, refused,
            tokens_in, tokens_out, cost_usd, latency_ms, created_at
        ) VALUES (?, ?, ?, 'assistant', ?, 'Resume & Job Search', ?, ?, ?, 1, 0, ?, ?, ?, ?, ?)
        """,
        (
            asst_msg_id,
            conv_id,
            ws,
            reply_text,
            json.dumps([{"section": "Alumnx Jobs MCP (read-only)", "page_start": 0, "page_end": 0}]),
            json.dumps(jobs),
            json.dumps(resume_summary),
            total_in,
            total_out,
            total_cost,
            total_latency,
            _now_iso(),
        ),
    )

    _update_conversation_totals(conv_id, total_in, total_out, total_cost, messages_added=2)

    asst_row = fetch_one("SELECT * FROM messages WHERE id = ?", (asst_msg_id,))
    user_row = fetch_one("SELECT * FROM messages WHERE id = ?", (user_msg_id,))
    return {
        "conversation_id": conv_id,
        "user_message": _hydrate_message(user_row),
        "assistant_message": _hydrate_message(asst_row),
    }


@app.post("/api/py/feedback")
def submit_feedback(
    body: FeedbackRequest,
    x_workspace_id: Optional[str] = Header(default=None),
) -> dict:
    ws = _safe_workspace(x_workspace_id)
    msg = fetch_one(
        "SELECT id, conversation_id FROM messages WHERE id = ? AND workspace_id = ?",
        (body.message_id, ws),
    )
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found")

    execute(
        "DELETE FROM feedback_events WHERE message_id = ? AND workspace_id = ?",
        (body.message_id, ws),
    )
    execute(
        """
        INSERT INTO feedback_events (
            conversation_id, message_id, workspace_id, rating, comment, source, created_at
        ) VALUES (?, ?, ?, ?, ?, 'human_provided', ?)
        """,
        (msg["conversation_id"], body.message_id, ws, body.rating, (body.comment or "")[:300], _now_iso()),
    )
    return {
        "ok": True,
        "message_id": body.message_id,
        "rating": body.rating,
        "source": "human_provided",
    }


@app.get("/api/py/analytics")
def analytics() -> dict:
    return get_dashboard_analytics()


@app.get("/api/py/analytics/sessions")
def analytics_sessions() -> dict:
    """Admin view: browser sessions grouped with all individual chats (active + cleared)."""
    return get_admin_sessions()


@app.get("/api/py/analytics/conversations/{conversation_id}")
def analytics_conversation_detail(conversation_id: str) -> dict:
    """Admin view: full turn-by-turn observability trace for any chat."""
    detail = get_admin_conversation_detail(conversation_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return detail


@app.get("/api/py/kb/{chunk_id}")
def get_kb_chunk(chunk_id: str) -> dict:
    """Return exact verbatim chunk text from the Alumnx PDF for citation proof."""
    kb = load_kb()
    for c in kb.get("chunks", []):
        if c["id"] == chunk_id:
            return {
                "id": c["id"],
                "section": c["section"],
                "page_start": c["page_start"],
                "page_end": c["page_end"],
                "content": c["content"],
                "source": kb.get("source"),
            }
    raise HTTPException(status_code=404, detail="KB chunk not found")


@app.get("/api/py/budget")
def get_budget_status() -> dict:
    """Reconcile calculated DB spend vs. live Alumnx proxy /v1/usage (key never exposed)."""
    import os
    import httpx

    calc_row = fetch_one("SELECT COALESCE(SUM(total_cost_usd), 0) AS total_usd FROM conversations") or {}
    calculated_usd = round(float(calc_row.get("total_usd") or 0.0), 6)

    key = os.getenv("ALUMNX_GEMINI_API_KEY", "").strip()
    base = os.getenv("ALUMNX_GEMINI_BASE_URL", "").strip().rstrip("/")
    actual = None
    if key and base:
        try:
            with httpx.Client(timeout=6.0) as client:
                r = client.get(f"{base}/v1/usage", headers={"Authorization": f"Bearer {key}"})
                if r.status_code == 200:
                    actual = r.json()
        except Exception:
            actual = None

    return {
        "calculated_usd": calculated_usd,
        "calculated_inr": usd_to_inr(calculated_usd),
        "budget_cap_usd": 0.55,
        "budget_cap_inr": 50.0,
        "proxy_configured": bool(key and base),
        "actual_proxy_usage": actual,
    }


@app.post("/api/py/escalate")
def create_escalation(
    body: EscalationRequest,
    x_workspace_id: Optional[str] = Header(default=None),
) -> dict:
    """Human Handoff: escalate a conversation with a compact AI summary for Alumnx team."""
    ws = _safe_workspace(x_workspace_id)
    conv = fetch_one(
        "SELECT id, title FROM conversations WHERE id = ? AND workspace_id = ?",
        (body.conversation_id, ws),
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    msgs = fetch_all(
        "SELECT role, content FROM messages WHERE conversation_id = ? AND workspace_id = ? ORDER BY created_at DESC LIMIT 6",
        (body.conversation_id, ws),
    )
    s_res = summarize_history_chunk("", list(reversed(msgs)))
    now = _now_iso()
    execute(
        """
        INSERT INTO escalations (
            conversation_id, workspace_id, reason, contact_name,
            contact_channel, summary_text, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, 'open', ?, ?)
        """,
        (
            body.conversation_id,
            ws,
            body.reason.strip(),
            (body.contact_name or "").strip(),
            (body.contact_channel or "").strip(),
            s_res["summary"],
            now,
            now,
        ),
    )
    return {"ok": True, "status": "open", "summary": s_res["summary"]}


@app.get("/api/py/escalations/mine")
def my_escalations(x_workspace_id: Optional[str] = Header(default=None)) -> dict:
    """Return callback requests submitted from THIS browser workspace only."""
    ws = _safe_workspace(x_workspace_id)
    rows = fetch_all(
        """
        SELECT e.id, e.conversation_id, e.reason, e.contact_name, e.contact_channel,
               e.summary_text, e.status, e.created_at, e.updated_at,
               c.title AS chat_title
        FROM escalations e
        LEFT JOIN conversations c ON c.id = e.conversation_id
        WHERE e.workspace_id = ?
        ORDER BY e.created_at DESC
        LIMIT 30
        """,
        (ws,),
    )
    return {"escalations": rows}


@app.get("/api/py/analytics/evals")
def analytics_evals() -> dict:
    return get_evals_and_observability()


@app.get("/api/py/analytics/escalations")
def analytics_escalations() -> dict:
    return get_escalations()


@app.patch("/api/py/analytics/escalations/{esc_id}")
def update_escalation_status(esc_id: int, body: EscalationStatusRequest) -> dict:
    row = fetch_one("SELECT id FROM escalations WHERE id = ?", (esc_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Escalation not found")
    execute(
        "UPDATE escalations SET status = ?, updated_at = ? WHERE id = ?",
        (body.status, _now_iso(), esc_id),
    )
    return {"ok": True, "id": esc_id, "status": body.status}
