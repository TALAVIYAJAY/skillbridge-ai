import io
import re
from typing import Any

from api.gemini_service import generate_json
from api.mcp_client import call_mcp_tool

MAX_RESUME_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_EXTENSIONS = {".pdf", ".docx"}

KNOWN_SKILLS = [
    "python", "django", "fastapi", "flask", "next.js", "nextjs", "react",
    "typescript", "javascript", "node.js", "nodejs", "postgresql", "postgres",
    "mysql", "mongodb", "sqlite", "redis", "docker", "kubernetes", "aws",
    "azure", "gcp", "langchain", "langgraph", "rag", "pgvector", "mcp",
    "openai", "gemini", "llm", "machine learning", "deep learning", "pytorch",
    "tensorflow", "scikit-learn", "pandas", "numpy", "nlp", "computer vision",
    "data science", "sql", "rest api", "graphql", "git", "ci/cd", "c++", "java",
    "go", "rust", "tailwind", "html", "css", "power bi", "tableau", "spark",
]


def extract_resume_text(filename: str, content_bytes: bytes) -> tuple[str, str]:
    """Extract plain text from PDF or DOCX strictly in memory (nothing saved to disk).

    Returns (text, file_type).
    """
    if not content_bytes:
        raise ValueError("Uploaded file is empty.")
    if len(content_bytes) > MAX_RESUME_BYTES:
        raise ValueError("File is too large. Maximum allowed size is 5 MB.")

    lower = (filename or "").lower()
    ext = ""
    for e in ALLOWED_EXTENSIONS:
        if lower.endswith(e):
            ext = e
            break
    if not ext:
        raise ValueError("Only PDF (.pdf) and Word (.docx) resumes are supported.")

    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content_bytes))
        pages_text = [(p.extract_text() or "") for p in reader.pages[:10]]
        text = "\n".join(pages_text).strip()
        if not text:
            raise ValueError("Could not extract readable text from this PDF.")
        return text[:15000], "pdf"

    # .docx
    from docx import Document

    doc = Document(io.BytesIO(content_bytes))
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            row_txt = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_txt:
                parts.append(row_txt)
    text = "\n".join(parts).strip()
    if not text:
        raise ValueError("Could not extract readable text from this Word document.")
    return text[:15000], "docx"


def _regex_extract_profile(text: str) -> dict[str, Any]:
    lower = text.lower()
    skills = []
    for sk in KNOWN_SKILLS:
        pat = r"(?<![a-z0-9])" + re.escape(sk) + r"(?![a-z0-9])"
        if re.search(pat, lower):
            skills.append(sk.title() if sk not in {"sql", "rag", "mcp", "llm", "nlp", "aws", "gcp", "ci/cd", "c++", "html", "css"} else sk.upper())

    exp_years = 0.0
    m = re.search(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?experience", lower)
    if m:
        exp_years = float(m.group(1))
    else:
        # Infer from year ranges like 2023 - 2026 or 12/2023 - present
        years = [int(y) for y in re.findall(r"\b(201\d|202\d)\b", text)]
        if "present" in lower and years:
            work_years = [y for y in years if y >= 2018]
            if work_years:
                # Conservative span estimate
                exp_years = max(0.0, min(15.0, float(2026 - max(2019, min(work_years)))))
        if exp_years == 0.0 and ("intern" in lower or "fresher" in lower or "b.tech" in lower):
            exp_years = 1.0

    roles = []
    if any(k in lower for k in ("ai", "llm", "rag", "agent", "langchain", "langgraph")):
        roles.append("AI Engineer")
    if any(k in lower for k in ("python", "django", "fastapi", "backend")):
        roles.append("Backend / Python Developer")
    if any(k in lower for k in ("react", "next.js", "typescript", "full stack")):
        roles.append("Full Stack Engineer")
    if any(k in lower for k in ("data science", "machine learning", "pandas")):
        roles.append("ML / Data Engineer")
    if not roles:
        roles = ["Software Engineer"]

    return {
        "skills": list(dict.fromkeys(skills))[:18],
        "experience_years": round(exp_years, 1),
        "target_roles": roles[:4],
        "education_summary": "Parsed from resume",
        "search_keywords": roles[:2],
    }


def extract_resume_profile(resume_text: str) -> dict[str, Any]:
    """Use Gemini to extract structured non-PII profile; fallback to regex parser."""
    prompt = (
        "Extract ONLY non-PII technical profile fields from this resume (do NOT include name, email, phone, or address).\n"
        "Return JSON with exact keys:\n"
        '{"skills": ["..."], "experience_years": 2.5, "target_roles": ["..."], '
        '"education_summary": "short degree summary", "search_keywords": ["short keyword 1", "short keyword 2"]}\n\n'
        f"Resume text:\n{resume_text[:8000]}"
    )
    res = generate_json(prompt=prompt, temperature=0.1, max_output_tokens=400)
    if res["ok"] and isinstance(res.get("data"), dict):
        d = res["data"]
        skills = [str(s).strip() for s in (d.get("skills") or []) if str(s).strip()][:20]
        roles = [str(r).strip() for r in (d.get("target_roles") or []) if str(r).strip()][:4]
        kws = [str(k).strip() for k in (d.get("search_keywords") or []) if str(k).strip()][:3]
        try:
            exp_y = float(d.get("experience_years", 0) or 0)
        except Exception:
            exp_y = 0.0
        if skills or roles:
            return {
                "profile": {
                    "skills": skills,
                    "experience_years": round(max(0.0, min(30.0, exp_y)), 1),
                    "target_roles": roles or ["Software Engineer"],
                    "education_summary": str(d.get("education_summary", "")).strip()[:160],
                    "search_keywords": kws or (roles[:2] if roles else ["AI Engineer"]),
                },
                "model": res["model"],
                "tokens_in": res["tokens_in"],
                "tokens_out": res["tokens_out"],
                "cost_usd": res["cost_usd"],
                "latency_ms": res["latency_ms"],
            }

    return {
        "profile": _regex_extract_profile(resume_text),
        "model": "deterministic-fallback",
        "tokens_in": 0,
        "tokens_out": 0,
        "cost_usd": 0.0,
        "latency_ms": 0,
    }


def _parse_exp_range(exp_str: str) -> tuple[float, float]:
    """Parse strings like '2+ yrs', '3-5 yrs', '0 to 2 years' into (min_y, max_y)."""
    s = (exp_str or "").lower()
    m_range = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)", s)
    if m_range:
        return float(m_range.group(1)), float(m_range.group(2))
    m_plus = re.search(r"(\d+(?:\.\d+)?)\s*\+", s)
    if m_plus:
        lo = float(m_plus.group(1))
        return lo, lo + 4.0
    m_single = re.search(r"(\d+(?:\.\d+)?)", s)
    if m_single:
        v = float(m_single.group(1))
        return max(0.0, v - 1.0), v + 2.0
    return 0.0, 10.0


def _score_and_rank_job(job: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    """Custom deterministic re-ranker scoring experience fit, skill/title overlap, and multi-tool consensus."""
    user_exp = float(profile.get("experience_years", 0) or 0)
    user_skills = [s.lower() for s in profile.get("skills", [])]
    user_roles = [r.lower() for r in profile.get("target_roles", [])]

    title_l = job["title"].lower()
    min_exp, max_exp = _parse_exp_range(job.get("experience", ""))

    # 1. Experience Fit (0 - 40 pts)
    if min_exp - 0.5 <= user_exp <= max_exp + 1.0:
        exp_pts = 40
        exp_fit = "Strong fit"
    elif user_exp < min_exp:
        gap = min_exp - user_exp
        if gap <= 1.5:
            exp_pts = 28
            exp_fit = "Slight stretch"
        elif gap <= 3.0:
            exp_pts = 15
            exp_fit = "Senior role"
        else:
            exp_pts = 5
            exp_fit = "Too senior"
    else:
        exp_pts = 30
        exp_fit = "Good fit"

    # 2. Title & Role Relevance (0 - 30 pts)
    role_pts = 0
    matched_signals = []
    role_keywords = {
        "ai": ["ai", "llm", "agent", "genai", "rag", "ml"],
        "backend": ["backend", "python", "django", "fastapi", "api"],
        "full": ["full stack", "fullstack", "next", "react", "frontend", "sde", "software"],
        "fde": ["forward deployed", "fde", "solutions", "founding", "engineer"],
        "data": ["data", "ml", "analytics"],
    }
    for r in user_roles:
        for token in re.findall(r"[a-z]+", r):
            if len(token) >= 3 and token in title_l:
                role_pts += 12
                matched_signals.append(token.upper() if len(token) <= 3 else token.title())
    for sk in user_skills:
        if len(sk) >= 2 and sk in title_l:
            role_pts += 10
            matched_signals.append(sk.title() if len(sk) > 3 else sk.upper())
    for _, kws in role_keywords.items():
        if any(k in title_l for k in kws) and any(k in " ".join(user_skills + user_roles) for k in kws):
            role_pts += 6
    role_pts = min(30, role_pts)

    # 3. Multi-tool Retrieval Consensus (0 - 20 pts)
    sources = job.get("source_tools", [])
    consensus_pts = 0
    if "search_jobs_by_resume" in sources:
        consensus_pts += 12
    if "match_jobs" in sources:
        consensus_pts += 6
    if "search_jobs_by_keyword" in sources:
        consensus_pts += 5
    consensus_pts = min(20, consensus_pts)

    # 4. Seniority keyword penalty when candidate < 4 yrs
    penalty = 0
    if user_exp < 4.0 and any(w in title_l for w in ("staff", "principal", "director", "manager", "lead ", "head of")):
        penalty = 14
    elif user_exp < 3.0 and "senior" in title_l:
        penalty = 8

    # 5. Remote/Hybrid convenience bonus (0 - 10 pts)
    mode_l = job.get("mode", "").lower()
    mode_pts = 8 if "remote" in mode_l else 6 if "hybrid" in mode_l else 4

    score = max(12, min(98, exp_pts + role_pts + consensus_pts + mode_pts - penalty))

    # Build clean matched & missing skill cues
    matched_skills = list(dict.fromkeys(matched_signals))[:4]
    if not matched_skills and sources:
        matched_skills = [s.title() for s in profile.get("skills", [])[:3]]

    missing_skills = []
    if user_exp < min_exp:
        missing_skills.append(f"{min_exp:g}+ yrs experience (profile: {user_exp:g} yrs)")
    if "graphrag" in title_l and "graphrag" not in user_skills:
        missing_skills.append("GraphRAG")
    if "security" in title_l and "security" not in user_skills:
        missing_skills.append("AI Security")
    if "kubernetes" in title_l and "kubernetes" not in user_skills:
        missing_skills.append("Kubernetes")

    reason_parts = [f"{exp_fit} ({job['experience']} vs {user_exp:g} yrs)"]
    if matched_skills:
        reason_parts.append("matches " + ", ".join(matched_skills[:3]))
    if len(sources) > 1:
        reason_parts.append(f"surfaced by {len(sources)} search tools")

    return {
        **job,
        "match_score": int(score),
        "experience_fit": exp_fit,
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "why_it_fits": "; ".join(reason_parts) + ".",
    }


def find_ranked_jobs_for_resume(resume_text: str, profile: dict[str, Any], top_n: int = 8) -> dict[str, Any]:
    """Multi-tool read-only MCP fanout + dedupe + custom experience-fit re-ranking."""
    calls_made: list[str] = []
    errors: list[str] = []
    merged: dict[str, dict[str, Any]] = {}

    def _merge(res: dict[str, Any], tool_name: str):
        calls_made.append(tool_name)
        if not res.get("ok"):
            if res.get("error"):
                errors.append(f"{tool_name}: {res['error']}")
            return
        for j in res.get("jobs", []):
            key = j["apply_url"].lower()
            if key in merged:
                if tool_name not in merged[key]["source_tools"]:
                    merged[key]["source_tools"].append(tool_name)
            else:
                merged[key] = {**j, "source_tools": [tool_name]}

    # 1. Targeted resume eligibility search
    _merge(call_mcp_tool("search_jobs_by_resume", {"resumeText": resume_text[:6000], "topN": 10}), "search_jobs_by_resume")
    # 2. Broader match_jobs recall
    _merge(call_mcp_tool("match_jobs", {"resumeText": resume_text[:6000], "topN": 10}), "match_jobs")
    # 3. Targeted keyword search on top extracted role
    kw = (profile.get("search_keywords") or profile.get("target_roles") or ["AI Engineer"])[0]
    _merge(call_mcp_tool("search_jobs_by_keyword", {"keyword": kw, "topN": 8}), "search_jobs_by_keyword")

    ranked = [_score_and_rank_job(j, profile) for j in merged.values()]
    ranked.sort(key=lambda x: (x["match_score"], len(x["source_tools"])), reverse=True)

    return {
        "jobs": ranked[:top_n],
        "total_candidates": len(merged),
        "tools_called": calls_made,
        "errors": errors,
    }


def search_jobs_by_text(query: str, top_n: int = 8) -> dict[str, Any]:
    """Handle natural-language job searches inside chat (read-only MCP)."""
    q = (query or "").lower()
    if "recent" in q or "latest" in q:
        res = call_mcp_tool("get_recent_jobs", {})
        tool_used = "get_recent_jobs"
    elif "alumni" in q:
        res = call_mcp_tool("get_alumni_jobs", {"topN": top_n})
        tool_used = "get_alumni_jobs"
    else:
        # Clean filler words to extract crisp keyword
        kw = re.sub(
            r"\b(find|search|show|me|give|latest|active|open|jobs|job|roles|role|openings|opening|for|in|please|on|alumnx)\b",
            " ",
            q,
        )
        kw = re.sub(r"\s+", " ", kw).strip() or "AI Engineer"
        res = call_mcp_tool("search_jobs_by_keyword", {"keyword": kw, "topN": top_n})
        tool_used = "search_jobs_by_keyword"

    jobs = res.get("jobs", [])[:top_n]
    for j in jobs:
        j["match_score"] = 0
        j["experience_fit"] = "Keyword match"
        j["matched_skills"] = []
        j["missing_skills"] = []
        j["why_it_fits"] = f"Returned via {tool_used}."
    return {
        "ok": res.get("ok", False),
        "jobs": jobs,
        "tool_used": tool_used,
        "error": res.get("error", ""),
    }
