import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Optional

from api.gemini_service import embed_query_with_meta, generate_json, generate_text
from api.pricing import DEFAULT_EMBED_MODEL

KB_PATH = Path(__file__).resolve().parent / "kb_data.json"
KB_EMB_PATH = Path(__file__).resolve().parent / "kb_embeddings.json"

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "as", "and",
    "or", "but", "if", "this", "that", "these", "those", "it", "its", "i",
    "me", "my", "you", "your", "we", "our", "they", "their", "what", "who",
    "when", "where", "why", "how", "can", "could", "would", "should", "do",
    "does", "did", "about", "tell", "give", "show", "please", "want", "need",
    "know", "have", "has", "had", "will", "just", "any", "all", "some", "much",
    "many", "more", "most", "there", "here", "hi", "hello", "hey",
    "today", "tomorrow", "yesterday", "now", "right", "currently", "latest",
    "won", "win", "winner", "get", "got", "make", "made", "also", "very",
    "really", "actually", "still", "thing", "things",
}

_KB_CACHE: Optional[dict[str, Any]] = None
_EMB_CACHE: Optional[dict[str, Any]] = None

REFUSAL_MESSAGE = (
    "I don't have that information in the Alumnx AI Labs knowledge base. "
    "I can help with Alumnx programs, fees, curriculum, Vijender Pochampally, "
    "projects, alumni stories, and the FDE Talent Hunt — or upload your resume to find matching jobs."
)


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9₹+.]+", (text or "").lower())
    out: list[str] = []
    for t in tokens:
        if len(t) <= 1 or t in STOPWORDS:
            continue
        # Lightweight general plural stemmer (e.g. certificates -> certificate, fees -> fee)
        if len(t) > 4 and t.endswith("s") and not t.endswith(("ss", "us", "is", "rs")):
            t = t[:-1]
        out.append(t)
    return out


def load_kb() -> dict[str, Any]:
    global _KB_CACHE
    if _KB_CACHE is None:
        raw = json.loads(KB_PATH.read_text(encoding="utf-8"))
        chunks = raw.get("chunks", [])
        docs_tokens = []
        df: Counter[str] = Counter()
        for c in chunks:
            toks = _tokenize(c["section"] + " " + c["content"])
            docs_tokens.append(toks)
            for t in set(toks):
                df[t] += 1
        n_docs = max(1, len(chunks))
        avg_dl = sum(len(d) for d in docs_tokens) / n_docs
        idf = {
            t: math.log(1 + (n_docs - freq + 0.5) / (freq + 0.5))
            for t, freq in df.items()
        }
        raw["_docs_tokens"] = docs_tokens
        raw["_idf"] = idf
        raw["_avg_dl"] = avg_dl
        _KB_CACHE = raw
    return _KB_CACHE


def load_kb_embeddings() -> Optional[dict[str, Any]]:
    global _EMB_CACHE
    if _EMB_CACHE is None and KB_EMB_PATH.exists():
        try:
            _EMB_CACHE = json.loads(KB_EMB_PATH.read_text(encoding="utf-8"))
        except Exception:
            _EMB_CACHE = None
    return _EMB_CACHE


def _bm25_scores(query_tokens: list[str], kb: dict[str, Any]) -> list[float]:
    k1, b = 1.5, 0.75
    docs_tokens = kb["_docs_tokens"]
    idf = kb["_idf"]
    avg_dl = kb["_avg_dl"] or 1.0
    scores: list[float] = []
    for toks in docs_tokens:
        dl = len(toks)
        tf = Counter(toks)
        s = 0.0
        for qt in query_tokens:
            if qt not in tf:
                continue
            f = tf[qt]
            denom = f + k1 * (1 - b + b * dl / avg_dl)
            s += idf.get(qt, 0.0) * (f * (k1 + 1) / max(denom, 1e-6))
        scores.append(s)
    return scores


def _char_ngram_vec(text: str, n: int = 3) -> Counter[str]:
    clean = re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower())
    clean = re.sub(r"\s+", " ", clean).strip()
    if len(clean) < n:
        return Counter([clean]) if clean else Counter()
    return Counter(clean[i : i + n] for i in range(len(clean) - n + 1))


def _cosine_counter(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    common = set(a.keys()) & set(b.keys())
    if not common:
        return 0.0
    dot = sum(a[k] * b[k] for k in common)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / max(na * nb, 1e-9)


def _cosine_vec(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / max(na * nb, 1e-9)


def resolve_followup_query(query: str, history: list[dict[str, str]]) -> str:
    """Resolve short pronoun follow-ups like 'When does it start?' using recent history.

    Deterministic (0 extra LLM tokens, 0ms latency). Prefers named entities from
    the previous assistant reply (e.g. 'AI FDE Accelerator') over noisy old text.
    """
    if not history:
        return query
    q_l = (query or "").lower().strip()
    words = q_l.split()
    # Skip forcing the first entity when user asks about another/second item in a list
    asks_other_item = bool(re.search(r"\b(second|other|third|last|another|mentorship)\b", q_l))
    has_pronoun = bool(re.search(r"\b(it|its|this|that|they|them|their|he|his|she|her|there|same)\b", q_l))
    if len(words) <= 8 and has_pronoun and not asks_other_item:
        known_entities = [
            "AI FDE Accelerator",
            "Personalised AI Mentorship",
            "AI Orchard Agent",
            "FDE Talent Hunt",
            "Vijender Pochampally",
            "Pet Vet",
            "WhatsApp agent",
            "AgriGPT",
        ]
        found_entities: list[str] = []
        for h in reversed(history[-4:]):
            content_l = (h.get("content") or "").lower()
            for ent in known_entities:
                if ent.lower() in content_l and ent not in found_entities:
                    found_entities.append(ent)
            if found_entities:
                break
        if found_entities:
            # Use the PRIMARY flagship entity only so singular pronouns ("it")
            # don't mix two competing programs and push schedule chunks out of top-k.
            return f"{found_entities[0]} {query}"
        for h in reversed(history):
            if h.get("role") == "user":
                prev = (h.get("content") or "").strip()
                if prev and prev.lower() != q_l and len(prev.split()) >= 3:
                    return f"{prev} — {query}"
    return query


def rewrite_followup_with_llm(query: str, history: list[dict[str, str]]) -> dict[str, Any]:
    """Conditional micro query rewrite (~150 tokens) ONLY for short ambiguous follow-ups.

    Returns {rewritten, used_llm, model, tokens_in, tokens_out, cost_usd, latency_ms}.
    Standalone questions cost $0 and skip the LLM completely.
    """
    q_clean = (query or "").strip()
    if not history or len(q_clean.split()) > 8:
        return {
            "rewritten": q_clean,
            "used_llm": False,
            "model": "deterministic",
            "tokens_in": 0,
            "tokens_out": 0,
            "cost_usd": 0.0,
            "latency_ms": 0,
        }

    q_l = q_clean.lower()
    is_ambiguous = bool(
        re.search(
            r"\b(it|its|this|that|they|them|their|he|his|she|her|there|same|more|timing|online|offline|refund|duration|eligibility|certificate)\b",
            q_l,
        )
    )
    if not is_ambiguous:
        return {
            "rewritten": q_clean,
            "used_llm": False,
            "model": "deterministic",
            "tokens_in": 0,
            "tokens_out": 0,
            "cost_usd": 0.0,
            "latency_ms": 0,
        }

    # Fast deterministic entity rewrite FIRST: if an exact entity matched, skip LLM
    # (0 extra tokens, 0 ms, avoids merging multiple competing program names).
    det_rewrite = resolve_followup_query(q_clean, history)
    if det_rewrite != q_clean and " — " not in det_rewrite:
        return {
            "rewritten": det_rewrite,
            "used_llm": False,
            "model": "deterministic",
            "tokens_in": 0,
            "tokens_out": 0,
            "cost_usd": 0.0,
            "latency_ms": 0,
        }

    hist_lines = [
        f"{'User' if h.get('role') == 'user' else 'Assistant'}: {(h.get('content') or '')[:220]}"
        for h in history[-4:]
    ]
    prompt = (
        "Rewrite the user's latest follow-up message into ONE short standalone search query "
        "using the conversation context. Keep it under 14 words. Reply with ONLY the rewritten query.\n\n"
        f"Conversation:\n" + "\n".join(hist_lines) + "\n\n"
        f"Latest message: {q_clean}\n"
        "Standalone query:"
    )
    res = generate_text(prompt=prompt, temperature=0.0, max_output_tokens=40, timeout=8.0)
    if res["ok"] and res["text"]:
        rw = res["text"].strip().strip('"').strip("'")
        if rw and len(rw.split()) <= 20:
            return {
                "rewritten": rw,
                "used_llm": True,
                "model": res["model"],
                "provider": res.get("provider", "unknown"),
                "tokens_in": res["tokens_in"],
                "tokens_out": res["tokens_out"],
                "cost_usd": res["cost_usd"],
                "latency_ms": res["latency_ms"],
            }

    return {
        "rewritten": det_rewrite,
        "used_llm": False,
        "model": "deterministic-fallback",
        "tokens_in": 0,
        "tokens_out": 0,
        "cost_usd": 0.0,
        "latency_ms": 0,
    }


def retrieve_kb_chunks(
    query: str,
    top_k: int = 4,
    use_dense: bool = True,
) -> dict[str, Any]:
    """Hybrid RAG: BM25 + precomputed Gemini vector embeddings (fallback: char 3-gram) fused via RRF."""
    kb = load_kb()
    chunks = kb["chunks"]
    q_tokens = _tokenize(query)

    bm25 = _bm25_scores(q_tokens, kb)
    max_bm25 = max(bm25) if bm25 else 0.0

    dense_scores: list[float] = []
    embed_tokens = 0
    embed_cost = 0.0
    embed_latency_ms = 0
    embed_provider = "none"
    retrieval_mode = "hybrid_bm25_ngram_rrf"

    if use_dense:
        emb_store = load_kb_embeddings()
        if emb_store and emb_store.get("embeddings"):
            dims = int(emb_store.get("dims", 256))
            e_res = embed_query_with_meta(query, dims=dims)
            q_vec = e_res["vector"]
            if q_vec:
                emb_map = emb_store["embeddings"]
                dense_scores = [
                    _cosine_vec(q_vec, emb_map.get(c["id"], []))
                    for c in chunks
                ]
                embed_tokens = e_res["tokens_in"]
                embed_cost = e_res["cost_usd"]
                embed_latency_ms = e_res["latency_ms"]
                embed_provider = e_res["provider"]
                retrieval_mode = "hybrid_bm25_dense_rrf"

    if not dense_scores:
        q_ng = _char_ngram_vec(query)
        dense_scores = [
            _cosine_counter(q_ng, _char_ngram_vec(c["section"] + " " + c["content"]))
            for c in chunks
        ]

    bm25_order = sorted(range(len(chunks)), key=lambda i: bm25[i], reverse=True)
    dense_order = sorted(range(len(chunks)), key=lambda i: dense_scores[i], reverse=True)

    rrf_k = 40
    rrf: dict[int, float] = {i: 0.0 for i in range(len(chunks))}
    for rank, idx in enumerate(bm25_order[:12]):
        if bm25[idx] > 0:
            rrf[idx] += 1.0 / (rrf_k + rank + 1)
    dense_min = 0.48 if retrieval_mode == "hybrid_bm25_dense_rrf" else 0.14
    for rank, idx in enumerate(dense_order[:12]):
        if dense_scores[idx] > dense_min:
            rrf[idx] += 1.0 / (rrf_k + rank + 1)

    ranked_indices = sorted(rrf.keys(), key=lambda i: (rrf[i], bm25[i], dense_scores[i]), reverse=True)
    top_indices = ranked_indices[:top_k]

    top_results = []
    for idx in top_indices:
        c = chunks[idx]
        top_results.append({
            "id": c["id"],
            "section": c["section"],
            "page_start": c["page_start"],
            "page_end": c["page_end"],
            "content": c["content"],
            "bm25": round(bm25[idx], 3),
            "sim": round(dense_scores[idx], 3),
            "rrf": round(rrf[idx], 5),
        })

    # Coverage check to avoid false positives from single coincidental words
    best_bm25_idx = bm25_order[0] if bm25_order else 0
    best_tok_set = set(kb["_docs_tokens"][best_bm25_idx]) if kb["_docs_tokens"] else set()
    matched_q_terms = [t for t in set(q_tokens) if t in best_tok_set]
    coverage = len(matched_q_terms) / max(1, len(set(q_tokens)))
    top_dense = max(dense_scores) if dense_scores else 0.0

    is_grounded = bool(
        (max_bm25 >= 4.2 and len(matched_q_terms) >= 1)
        or (len(matched_q_terms) >= 2 and coverage >= 0.45 and max_bm25 >= 2.6)
        or (retrieval_mode == "hybrid_bm25_dense_rrf" and top_dense >= 0.65)
    )

    return {
        "grounded": is_grounded,
        "retrieval_mode": retrieval_mode,
        "max_bm25": round(max_bm25, 3),
        "max_sim": round(top_dense, 3),
        "embed_model": DEFAULT_EMBED_MODEL if retrieval_mode == "hybrid_bm25_dense_rrf" else "",
        "embed_provider": embed_provider,
        "embed_tokens": embed_tokens,
        "embed_cost_usd": embed_cost,
        "embed_latency_ms": embed_latency_ms,
        "chunks": top_results if is_grounded else [],
    }


def categorize_question(query: str, is_resume: bool = False) -> str:
    """Fast deterministic question categorizer (0 extra tokens)."""
    if is_resume:
        return "Resume & Job Search"
    q = (query or "").lower()
    if any(k in q for k in ("resume", "cv", "job", "opening", "hiring", "apply", "role", "vacancy", "mcp")):
        return "Resume & Job Search"
    if any(k in q for k in ("talent hunt", "hackathon", "submit", "deadline", "prize", "intern")):
        return "FDE Talent Hunt"
    if any(k in q for k in ("fee", "price", "cost", "pricing", "plan", "₹", "rs", "gst", "mentorship", "standard", "placement support", "pay")):
        return "Programs & Pricing"
    if any(k in q for k in ("week", "curriculum", "syllabus", "orchard", "saturday", "schedule", "timing", "date", "start", "langgraph", "rag")):
        return "Curriculum & Capstone"
    if any(k in q for k in ("vijender", "founder", "ceo", "iit", "address", "hyderabad", "kondapur", "contact", "email", "phone", "whatsapp", "about alumnx", "runs")):
        return "Founder & Company"
    if any(k in q for k in ("project", "vet", "trading", "capacitor", "drone", "alumni", "success stor", "epam", "tradl", "databeat", "superpe", "globaldata")):
        return "Projects & Alumni"
    if any(k in q for k in ("fde", "forward deployed", "career", "roadmap", "interview", "mistake", "fresher", "ml engineer", "data scientist")):
        return "FDE & Career Advice"
    if any(k in q for k in ("hi", "hello", "hey", "thanks", "thank you", "bye")):
        return "Greeting / General"
    return "Out of Scope"


def is_greeting(query: str) -> bool:
    clean = re.sub(r"[^a-z\s]+", "", (query or "").lower()).strip()
    return clean in {
        "hi", "hello", "hey", "good morning", "good afternoon",
        "good evening", "namaste", "hii", "hiii",
    }


def is_job_search_intent(query: str) -> bool:
    q = (query or "").lower()
    patterns = [
        r"\bfind\b.*\bjob",
        r"\bsearch\b.*\bjob",
        r"\bjob[s]?\b.*\b(for|in|matching|openings|roles)",
        r"\brecent jobs\b",
        r"\blatest jobs\b",
        r"\balumni jobs\b",
        r"\bopenings?\b",
        r"\bhiring\b",
    ]
    return any(re.search(p, q) for p in patterns)


def answer_from_kb(
    query: str,
    history: list[dict[str, str]],
    chunks: list[dict[str, Any]],
    rolling_summary: str = "",
) -> dict[str, Any]:
    """Generate a short, natural, strictly KB-grounded WhatsApp answer via Gemini REST."""
    if not chunks:
        return {
            "text": REFUSAL_MESSAGE,
            "refused": True,
            "model": "deterministic-fallback",
            "tokens_in": 0,
            "tokens_out": 0,
            "cost_usd": 0.0,
            "latency_ms": 0,
        }

    context_blocks = []
    for c in chunks:
        pages = f"p.{c['page_start']}" if c["page_start"] == c["page_end"] else f"p.{c['page_start']}-{c['page_end']}"
        context_blocks.append(f"[{c['section']} | {pages}]\n{c['content']}")
    context_text = "\n\n---\n\n".join(context_blocks)

    hist_lines = []
    for h in history[-6:]:
        label = "User" if h.get("role") == "user" else "Assistant"
        hist_lines.append(f"{label}: {h.get('content', '')[:300]}")
    history_text = "\n".join(hist_lines) if hist_lines else "(Start of conversation)"

    system_instruction = (
        "You are a helpful WhatsApp assistant for Alumnx AI Labs. "
        "Answer STRICTLY using ONLY the provided Knowledge Base excerpts. "
        "Do NOT invent any facts, prices, dates, or links. "
        "If the excerpts do not contain the answer, reply ONLY: "
        "'I don't have that information in the Alumnx AI Labs knowledge base.' "
        "Write in clean, short, friendly plain English (2-4 concise sentences or brief bullet points). "
        "Do NOT dump raw PDF headers or repeat 'Sources:' inside the message body — citations are shown separately in the UI."
    )
    summary_block = f"Earlier conversation summary:\n{rolling_summary.strip()}\n\n" if (rolling_summary or "").strip() else ""
    prompt = (
        f"{summary_block}"
        f"Recent conversation:\n{history_text}\n\n"
        f"Knowledge Base excerpts:\n{context_text}\n\n"
        f"User question: {query}\n\n"
        "Short, natural reply:"
    )

    res = generate_text(
        prompt=prompt,
        system_instruction=system_instruction,
        temperature=0.15,
        max_output_tokens=360,
    )
    if res["ok"] and res["text"]:
        refused = "don't have that information in the alumnx ai labs knowledge base" in res["text"].lower()
        return {**res, "refused": refused}

    # Clean deterministic fallback if Gemini is temporarily unreachable
    best = chunks[0]
    first_paras = [p.strip() for p in best["content"].splitlines() if len(p.strip()) > 25][:3]
    snippet = " ".join(first_paras)[:420].strip()
    return {
        "text": snippet or best["content"][:400].strip(),
        "refused": False,
        "model": "deterministic-fallback",
        "tokens_in": 0,
        "tokens_out": 0,
        "cost_usd": 0.0,
        "latency_ms": 0,
    }


def evaluate_sentiment_ai(user_message: str, assistant_reply: str) -> dict[str, Any]:
    """Infer user sentiment when explicit human feedback is not provided."""
    prompt = (
        "Classify the user's likely sentiment into exactly one of: happy, neutral, not_happy.\n"
        f"User message: {user_message[:350]}\n"
        f"Assistant reply: {assistant_reply[:350]}\n\n"
        'Return JSON: {"sentiment": "happy|neutral|not_happy", "confidence": 0.0-1.0, "reason": "short reason"}'
    )
    res = generate_json(prompt=prompt, temperature=0.0, max_output_tokens=100)
    if res["ok"] and isinstance(res.get("data"), dict):
        s = str(res["data"].get("sentiment", "neutral")).strip().lower()
        if s not in {"happy", "neutral", "not_happy"}:
            s = "neutral"
        try:
            conf = float(res["data"].get("confidence", 0.72) or 0.72)
        except Exception:
            conf = 0.72
        conf = max(0.3, min(0.99, conf))
        reason = str(res["data"].get("reason", "Inferred from turn context"))[:160]
        return {
            "sentiment": s,
            "confidence": round(conf, 2),
            "reason": reason,
            "model": res["model"],
            "tokens_in": res["tokens_in"],
            "tokens_out": res["tokens_out"],
            "cost_usd": res["cost_usd"],
            "latency_ms": res["latency_ms"],
        }

    um = (user_message or "").lower()
    ar = (assistant_reply or "").lower()
    if any(w in um for w in ("thanks", "thank you", "great", "awesome", "helpful", "nice", "perfect", "love")):
        s, conf, reason = "happy", 0.80, "Positive cue in user message"
    elif any(w in um for w in ("bad", "wrong", "useless", "not working", "error", "frustrated", "hate", "terrible")):
        s, conf, reason = "not_happy", 0.78, "Negative cue in user message"
    elif "don't have that information" in ar:
        s, conf, reason = "neutral", 0.70, "Question was outside the knowledge base"
    else:
        s, conf, reason = "neutral", 0.72, "Standard informational turn"

    return {
        "sentiment": s,
        "confidence": conf,
        "reason": reason,
        "model": "deterministic-fallback",
        "tokens_in": 0,
        "tokens_out": 0,
        "cost_usd": 0.0,
        "latency_ms": 0,
    }


def summarize_history_chunk(
    previous_summary: str,
    recent_messages: list[dict[str, str]],
) -> dict[str, Any]:
    """Create/update a compact progressive rolling summary every 10 messages."""
    lines = []
    for m in recent_messages:
        who = "User" if m.get("role") == "user" else "Assistant"
        lines.append(f"{who}: {(m.get('content') or '')[:280]}")
    transcript = "\n".join(lines)

    prev_block = f"Previous summary:\n{previous_summary.strip()}\n\n" if (previous_summary or "").strip() else ""
    prompt = (
        f"{prev_block}"
        f"New messages to fold in:\n{transcript}\n\n"
        "Write an updated compact summary (3-5 short bullet points, under 120 words) capturing key facts, "
        "user preferences, topics asked, and answers given. No markdown headers."
    )
    res = generate_text(
        prompt=prompt,
        system_instruction="You compress chat history into concise, factual memory bullets for future turns.",
        temperature=0.1,
        max_output_tokens=200,
    )
    if res["ok"] and res["text"]:
        return {
            "summary": res["text"].strip()[:1000],
            "model": res["model"],
            "provider": res.get("provider", "unknown"),
            "tokens_in": res["tokens_in"],
            "tokens_out": res["tokens_out"],
            "cost_usd": res["cost_usd"],
            "latency_ms": res["latency_ms"],
        }

    # Safe deterministic fallback
    user_topics = [
        (m.get("content") or "")[:60].strip()
        for m in recent_messages
        if m.get("role") == "user"
    ][:4]
    fallback = "Topics discussed: " + "; ".join(user_topics)
    if previous_summary:
        fallback = f"{previous_summary[:300]} | {fallback}"
    return {
        "summary": fallback[:800],
        "model": "deterministic-fallback",
        "tokens_in": 0,
        "tokens_out": 0,
        "cost_usd": 0.0,
        "latency_ms": 0,
    }
