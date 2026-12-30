import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Optional

from api.gemini_service import embed_texts, generate_json, generate_text

KB_PATH = Path(__file__).resolve().parent / "kb_data.json"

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
    "won", "win", "winner", "get", "got", "make", "made", "does", "much",
    "also", "very", "really", "actually", "still", "thing", "things",
}

_KB_CACHE: Optional[dict[str, Any]] = None
_CHUNK_EMBEDDINGS: Optional[list[list[float]]] = None

REFUSAL_MESSAGE = (
    "I don't have that information in the Alumnx AI Labs knowledge base. "
    "I can answer questions about Alumnx AI Labs, Vijender Pochampally, "
    "programs & pricing, curriculum, FDE career advice, projects, alumni stories, "
    "and the FDE Talent Hunt — or you can upload your resume to find matching jobs."
)


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9₹+.]+", (text or "").lower())
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS]


def load_kb() -> dict[str, Any]:
    global _KB_CACHE
    if _KB_CACHE is None:
        raw = json.loads(KB_PATH.read_text(encoding="utf-8"))
        chunks = raw.get("chunks", [])
        # Precompute tokenized chunks and IDF for BM25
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


def _ensure_dense_embeddings(chunks: list[dict[str, Any]]) -> Optional[list[list[float]]]:
    global _CHUNK_EMBEDDINGS
    if _CHUNK_EMBEDDINGS is not None:
        return _CHUNK_EMBEDDINGS
    texts = [f"{c['section']}\n{c['content']}" for c in chunks]
    embs, _, _ = embed_texts(texts)
    if embs:
        _CHUNK_EMBEDDINGS = embs
    return _CHUNK_EMBEDDINGS


def retrieve_kb_chunks(
    query: str,
    top_k: int = 4,
    use_dense: bool = False,
) -> dict[str, Any]:
    """Hybrid retrieval: BM25 + lexical char-ngram cosine (or Gemini dense) fused via RRF."""
    kb = load_kb()
    chunks = kb["chunks"]
    q_tokens = _tokenize(query)

    bm25 = _bm25_scores(q_tokens, kb)
    max_bm25 = max(bm25) if bm25 else 0.0

    # Secondary semantic signal: Gemini dense embeddings when enabled, else char 3-gram cosine
    dense_scores: list[float] = []
    embed_tokens = 0
    embed_cost = 0.0
    retrieval_mode = "hybrid_bm25_ngram_rrf"

    if use_dense:
        c_embs = _ensure_dense_embeddings(chunks)
        q_emb_res, e_tok, e_cost = embed_texts([query])
        if c_embs and q_emb_res:
            q_vec = q_emb_res[0]
            dense_scores = [_cosine_vec(q_vec, ce) for ce in c_embs]
            embed_tokens = e_tok
            embed_cost = e_cost
            retrieval_mode = "hybrid_bm25_dense_rrf"

    if not dense_scores:
        q_vec = _char_ngram_vec(query)
        dense_scores = [
            _cosine_counter(q_vec, _char_ngram_vec(c["section"] + " " + c["content"]))
            for c in chunks
        ]

    # Exact domain-term coverage check to avoid false positives on out-of-KB queries
    bm25_order = sorted(range(len(chunks)), key=lambda i: bm25[i], reverse=True)
    dense_order = sorted(range(len(chunks)), key=lambda i: dense_scores[i], reverse=True)

    rrf_k = 40
    rrf: dict[int, float] = {i: 0.0 for i in range(len(chunks))}
    for rank, idx in enumerate(bm25_order[:12]):
        if bm25[idx] > 0:
            rrf[idx] += 1.0 / (rrf_k + rank + 1)
    for rank, idx in enumerate(dense_order[:12]):
        if dense_scores[idx] > 0.14:
            rrf[idx] += 1.0 / (rrf_k + rank + 1)

    ranked_indices = sorted(rrf.keys(), key=lambda i: (rrf[i], bm25[i]), reverse=True)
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

    # Compute token coverage on the best BM25 chunk so single-word coincidence
    # (e.g. "weather in Mumbai today" matching "today") never triggers grounding.
    best_bm25_idx = bm25_order[0] if bm25_order else 0
    best_tok_set = set(kb["_docs_tokens"][best_bm25_idx]) if kb["_docs_tokens"] else set()
    matched_q_terms = [t for t in set(q_tokens) if t in best_tok_set]
    coverage = len(matched_q_terms) / max(1, len(set(q_tokens)))

    # Strong grounding threshold: require real lexical overlap or strong dense match
    top_dense = max(dense_scores) if dense_scores else 0.0
    is_grounded = bool(
        (max_bm25 >= 4.2 and len(matched_q_terms) >= 1)
        or (len(matched_q_terms) >= 2 and coverage >= 0.45 and max_bm25 >= 2.6)
        or (retrieval_mode == "hybrid_bm25_dense_rrf" and top_dense >= 0.60)
    )

    return {
        "grounded": is_grounded,
        "retrieval_mode": retrieval_mode,
        "max_bm25": round(max_bm25, 3),
        "max_sim": round(top_dense, 3),
        "embed_tokens": embed_tokens,
        "embed_cost_usd": embed_cost,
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
    if any(k in q for k in ("fee", "price", "cost", "pricing", "plan", "₹", "rs", "gst", "mentorship", "standard", "placement support")):
        return "Programs & Pricing"
    if any(k in q for k in ("week", "curriculum", "syllabus", "orchard", "saturday", "schedule", "timing", "date", "langgraph", "rag", "mcp")):
        return "Curriculum & Capstone"
    if any(k in q for k in ("vijender", "founder", "ceo", "iit", "address", "hyderabad", "kondapur", "contact", "email", "phone", "whatsapp", "about alumnx")):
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
) -> dict[str, Any]:
    """Generate a strictly KB-grounded answer using Gemini (or deterministic fallback)."""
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
        hist_lines.append(f"{label}: {h.get('content', '')[:350]}")
    history_text = "\n".join(hist_lines) if hist_lines else "(Start of conversation)"

    system_instruction = (
        "You are the official WhatsApp-style AI assistant for Alumnx AI Labs. "
        "Answer the user's question STRICTLY using ONLY the provided Knowledge Base excerpts. "
        "Do NOT invent facts, prices, dates, or links that are not in the excerpts. "
        "If the excerpts do not contain the answer, respond exactly: "
        "'I don't have that information in the Alumnx AI Labs knowledge base.' "
        "Keep replies concise, friendly, clear, and WhatsApp-readable (short paragraphs or bullet points). "
        "End with a short 'Sources:' line naming the section(s) used."
    )
    prompt = (
        f"Recent conversation:\n{history_text}\n\n"
        f"Knowledge Base excerpts:\n{context_text}\n\n"
        f"User question: {query}\n\n"
        "Answer:"
    )

    res = generate_text(
        prompt=prompt,
        system_instruction=system_instruction,
        temperature=0.15,
        max_output_tokens=600,
    )
    if res["ok"] and res["text"]:
        refused = "don't have that information in the alumnx ai labs knowledge base" in res["text"].lower()
        return {**res, "refused": refused}

    # Deterministic fallback: stitch top relevant chunk cleanly
    best = chunks[0]
    snippet = best["content"][:700].strip()
    fallback_text = (
        f"Based on **{best['section']}** (p.{best['page_start']}):\n\n"
        f"{snippet}\n\n"
        f"Sources: {best['section']}"
    )
    return {
        "text": fallback_text,
        "refused": False,
        "model": "deterministic-fallback",
        "tokens_in": 0,
        "tokens_out": 0,
        "cost_usd": 0.0,
        "latency_ms": 0,
    }


def evaluate_sentiment_ai(user_message: str, assistant_reply: str) -> dict[str, Any]:
    """Infer user sentiment when explicit human feedback is not provided.

    Returns sentiment in {'happy', 'neutral', 'not_happy'} + confidence + short reason.
    """
    prompt = (
        "Classify the user's likely sentiment in this turn into exactly one of: "
        "happy, neutral, not_happy.\n"
        f"User message: {user_message[:400]}\n"
        f"Assistant reply: {assistant_reply[:400]}\n\n"
        'Return JSON: {"sentiment": "happy|neutral|not_happy", "confidence": 0.0-1.0, "reason": "short reason"}'
    )
    res = generate_json(prompt=prompt, temperature=0.0, max_output_tokens=120)
    if res["ok"] and isinstance(res.get("data"), dict):
        s = str(res["data"].get("sentiment", "neutral")).strip().lower()
        if s not in {"happy", "neutral", "not_happy"}:
            s = "neutral"
        conf = float(res["data"].get("confidence", 0.72) or 0.72)
        conf = max(0.3, min(0.99, conf))
        reason = str(res["data"].get("reason", "Inferred from turn context"))[:180]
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

    # Deterministic fallback heuristic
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
