import io
import re
from datetime import datetime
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
    """Extract plain text from PDF or DOCX strictly in memory (nothing saved to disk)."""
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


def _extract_work_section_years(text: str) -> float:
    """Estimate work experience strictly from the Work Experience section (ignores Education dates!)."""
    # 1. Explicit "X years of experience" mention
    m = re.search(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?experience", text, flags=re.IGNORECASE)
    if m:
        return round(float(m.group(1)), 1)

    # 2. Slice ONLY the Work Experience / Experience section so Education years (2018-2024) are excluded
    sec_match = re.search(
        r"(?:work\s+experience|professional\s+experience|employment\s+history|\bexperience\b)(.*?)(?:\n\s*(?:education|projects|achievements|certifications|skills|publications)\b|\Z)",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    section = sec_match.group(1) if sec_match else ""
    if not section:
        return 0.0

    # Match date ranges like "12/2023 - present", "Jan 2023 - Aug 2026", "2023 - 2025"
    now = datetime.now()
    now_val = now.year + (now.month - 1) / 12.0
    total_months = 0.0

    month_map = {
        "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
        "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
    }

    def _to_val(token: str) -> float:
        t = token.strip().lower()
        if t in {"present", "current", "now", "till date"}:
            return now_val
        mm_yyyy = re.fullmatch(r"(\d{1,2})\s*/\s*(20\d{2})", t)
        if mm_yyyy:
            mo = max(1, min(12, int(mm_yyyy.group(1))))
            yr = int(mm_yyyy.group(2))
            return yr + (mo - 1) / 12.0
        mon_yyyy = re.fullmatch(r"([a-z]{3,9})\.?\s*(20\d{2})", t)
        if mon_yyyy and mon_yyyy.group(1)[:3] in month_map:
            mo = month_map[mon_yyyy.group(1)[:3]]
            yr = int(mon_yyyy.group(2))
            return yr + (mo - 1) / 12.0
        yr_only = re.fullmatch(r"(20\d{2})", t)
        if yr_only:
            return float(int(yr_only.group(1)))
        return -1.0

    range_pat = re.compile(
        r"((?:\d{1,2}\s*/\s*20\d{2})|(?:[A-Za-z]{3,9}\.?\s*20\d{2})|(?:20\d{2}))"
        r"\s*(?:-|–|—|to)\s*"
        r"((?:\d{1,2}\s*/\s*20\d{2})|(?:[A-Za-z]{3,9}\.?\s*20\d{2})|(?:20\d{2})|present|current|now|till\s+date)",
        flags=re.IGNORECASE,
    )
    for m_r in range_pat.finditer(section):
        s_val = _to_val(m_r.group(1))
        e_val = _to_val(m_r.group(2))
        if s_val > 0 and e_val >= s_val:
            span = (e_val - s_val) * 12.0
            if 0 < span <= 240:
                total_months += span

    if total_months > 0:
        return round(min(25.0, total_months / 12.0), 1)
    return 0.0


def _regex_extract_profile(text: str) -> dict[str, Any]:
    lower = text.lower()
    skills = []
    for sk in KNOWN_SKILLS:
        pat = r"(?<![a-z0-9])" + re.escape(sk) + r"(?![a-z0-9])"
        if re.search(pat, lower):
            skills.append(sk.title() if sk not in {"sql", "rag", "mcp", "llm", "nlp", "aws", "gcp", "ci/cd", "c++", "html", "css"} else sk.upper())

    exp_years = _extract_work_section_years(text)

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
        "experience_years": exp_years,
        "target_roles": roles[:4],
        "education_summary": "Parsed from resume",
        "search_keywords": roles[:2],
    }


def extract_resume_profile(resume_text: str) -> dict[str, Any]:
    """Use Gemini REST to extract non-PII technical profile with accurate WORK experience years."""
    today_str = datetime.now().strftime("%B %Y")
    prompt = (
        f"Today's date is {today_str}.\n"
        "Extract ONLY non-PII technical profile fields from this resume (NO name, email, phone, or address).\n"
        "IMPORTANT: Calculate `experience_years` STRICTLY from paid Work Experience dates ONLY. "
        "Do NOT include Education / B.Tech / Diploma / college years!\n"
        "Return JSON with exact keys:\n"
        '{"skills": ["..."], "experience_years": 2.5, "target_roles": ["..."], '
        '"education_summary": "short degree summary", "search_keywords": ["short role keyword 1", "short role keyword 2"]}\n\n'
        f"Resume text:\n{resume_text[:8000]}"
    )
    res = generate_json(prompt=prompt, temperature=0.05, max_output_tokens=400)
    if res["ok"] and isinstance(res.get("data"), dict):
        d = res["data"]
        skills = [str(s).strip() for s in (d.get("skills") or []) if str(s).strip()][:20]
        roles = [str(r).strip() for r in (d.get("target_roles") or []) if str(r).strip()][:4]
        kws = [str(k).strip() for k in (d.get("search_keywords") or []) if str(k).strip()][:3]
        try:
            exp_y = float(d.get("experience_years", 0) or 0)
        except Exception:
            exp_y = _extract_work_section_years(resume_text)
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
                "provider": res.get("provider", "unknown"),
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

    matched_skills = list(dict.fromkeys(matched_signals))[:4]
    if not matched_skills and sources:
        matched_skills = [s.title() for s in profile.get("skills", [])[:3]]

    missing_skills = []
    if user_exp < min_exp:
        missing_skills.append(f"{min_exp:g}+ yrs exp (profile: {user_exp:g} yrs)")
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

    _merge(call_mcp_tool("search_jobs_by_resume", {"resumeText": resume_text[:6000], "topN": 10}), "search_jobs_by_resume")
    _merge(call_mcp_tool("match_jobs", {"resumeText": resume_text[:6000], "topN": 10}), "match_jobs")
    kw = (profile.get("search_keywords") or profile.get("target_roles") or ["AI Engineer"])[0]
    _merge(call_mcp_tool("search_jobs_by_keyword", {"keyword": kw, "topN": 8}), "search_jobs_by_keyword")

    ranked = [_score_and_rank_job(j, profile) for j in merged.values()]
    ranked.sort(key=lambda x: (x["match_score"], len(x["source_tools"])), reverse=True)

    return {
        "jobs": ranked[:top_n],
        "total_candidates": len(merged),
        "tools_called": calls_made,
        "errors": errors,
        "curriculum_roadmap": build_curriculum_roadmap(profile, ranked[:top_n]),
    }


ALUMNX_WEEK_MAP = [
    {
        "week": "Week 1",
        "title": "Generative AI & LLM Foundations",
        "skills": ["llm", "genai", "prompt", "api", "chatbot", "gemini", "openai"],
        "project": "The eCommerce Chatbot",
    },
    {
        "week": "Week 2",
        "title": "Building AI Agents",
        "skills": ["agent", "agents", "langchain", "langgraph", "crewai", "adk", "agno", "eval", "evals", "observability"],
        "project": "The Pet Store WhatsApp Agent",
    },
    {
        "week": "Week 3",
        "title": "Agentic Applications in Production",
        "skills": ["multi-agent", "memory", "guardrail", "guardrails", "security", "ai security", "harness", "sdd"],
        "project": "The Agentic App",
    },
    {
        "week": "Week 4",
        "title": "Retrieval-Augmented Generation (RAG)",
        "skills": ["rag", "vector", "embedding", "embeddings", "chunking", "pgvector", "multimodal"],
        "project": "The RAG Chatbot",
    },
    {
        "week": "Week 5",
        "title": "Enterprise Knowledge Systems",
        "skills": ["graphrag", "hybrid rag", "agentic rag", "rag eval", "rag security", "knowledge base"],
        "project": "The Knowledge Base",
    },
    {
        "week": "Week 6",
        "title": "Tool Integration with MCP",
        "skills": ["mcp", "model context protocol", "remote mcp", "tool", "tools"],
        "project": "The MCP Toolbox",
    },
]


def build_curriculum_roadmap(profile: dict[str, Any], ranked_jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Map real skill gaps from matched Alumnx jobs directly to Alumnx AI FDE Accelerator weeks."""
    user_skills_l = {s.lower() for s in (profile.get("skills") or [])}
    gap_counts: dict[str, int] = {}

    for j in ranked_jobs[:6]:
        for g in (j.get("missing_skills") or []):
            gl = g.lower()
            if "yrs exp" in gl:
                continue
            gap_counts[g] = gap_counts.get(g, 0) + 1
        title_l = (j.get("title") or "").lower()
        for kw, label in [
            ("rag", "RAG"),
            ("graphrag", "GraphRAG"),
            ("agent", "AI Agents"),
            ("mcp", "MCP"),
            ("security", "AI Security"),
            ("eval", "Evals & Observability"),
            ("llm", "LLM APIs"),
        ]:
            if kw in title_l and kw not in user_skills_l:
                gap_counts[label] = gap_counts.get(label, 0) + 1

    # Always highlight the highest-leverage FDE weeks even if resume is strong
    roadmap: list[dict[str, Any]] = []
    seen_weeks: set[str] = set()
    for gap_label, job_hits in sorted(gap_counts.items(), key=lambda kv: kv[1], reverse=True):
        gl = gap_label.lower()
        for wk in ALUMNX_WEEK_MAP:
            if wk["week"] in seen_weeks:
                continue
            if any(sk in gl or gl in sk for sk in wk["skills"]):
                seen_weeks.add(wk["week"])
                roadmap.append({
                    "week": wk["week"],
                    "title": wk["title"],
                    "project": wk["project"],
                    "gap_skill": gap_label,
                    "job_hits": job_hits,
                    "reason": f"Appears in {job_hits} of your top matched role(s) — built hands-on in {wk['project']}.",
                })
                break

    if not roadmap:
        # Suggest advanced enterprise weeks if candidate already covers basics
        for wk in (ALUMNX_WEEK_MAP[4], ALUMNX_WEEK_MAP[5]):
            roadmap.append({
                "week": wk["week"],
                "title": wk["title"],
                "project": wk["project"],
                "gap_skill": "Production Depth",
                "job_hits": len(ranked_jobs[:5]),
                "reason": f"Deepens production readiness alongside your existing skills via {wk['project']}.",
            })

    return roadmap[:4]


def search_jobs_by_text(query: str, top_n: int = 8) -> dict[str, Any]:
    q = (query or "").lower()
    if "recent" in q or "latest" in q:
        res = call_mcp_tool("get_recent_jobs", {})
        tool_used = "get_recent_jobs"
    elif "alumni" in q:
        res = call_mcp_tool("get_alumni_jobs", {"topN": top_n})
        tool_used = "get_alumni_jobs"
    else:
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
