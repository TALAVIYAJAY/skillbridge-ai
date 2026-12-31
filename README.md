# SkillBridge AI

A production-ready, WhatsApp light-mode conversational AI assistant built with **Next.js 15**, **FastAPI**, **Hybrid RAG (`BM25 + gemini-embedding-001 256d + RRF`)**, **Read-Only Alumnx Jobs MCP**, **10-Message Rolling Summary Memory**, **Human Handoff Escalations**, **Observability & Offline RAGAS-Style Evals**, and a **1-line embeddable `widget.js`**.

> **Live App:** https://skillbridge-ai-six-pi.vercel.app  
> **Admin Dashboard:** https://skillbridge-ai-six-pi.vercel.app/dashboard  
> **Swagger / OpenAPI Docs:** https://skillbridge-ai-six-pi.vercel.app/api/py/docs  

## Core Features
- **Scope 1 — Grounded KB Chat & Cost Tracking (`/`):**
  - WhatsApp Light-Mode UI with isolated anonymous workspaces (`X-Workspace-Id` — zero login friction, zero cross-user pollution).
  - Hybrid RAG over 35 section-aware chunks from the 17-page Alumnx overview PDF (`BM25` + precomputed `256d gemini-embedding-001` vectors + `RRF`) with a **pre-LLM refusal gate**.
  - **10-Message Rolling Summary Memory** (`conversation_summaries` table) compresses turns `1–10`, `11–20`, etc. for long-chat recall at flat token cost.
  - **Clickable Verbatim Source Viewer** shows exact PDF chunk text & page range.
  - **Official Google Paid-Tier Cost Tracking** (incl. `thoughtsTokenCount`), stage-wise breakdown, USD & INR display.
- **Scope 2 — Resume Analysis, Read-Only MCP & Curriculum Mapper:**
  - Safe in-memory PDF/DOCX parsing (5 MB max, raw files never stored on disk).
  - Extracts non-PII skills & paid **Work Experience years** (ignores Education dates).
  - Fans out across 3 read-only Alumnx Jobs MCP tools (`search_jobs_by_resume`, `match_jobs`, `search_jobs_by_keyword`); **`post_job` is hard-blocked**.
  - Custom experience-fit & skill-overlap re-ranker + **Resume Gap → Alumnx 6-Week Curriculum Roadmap** mapper.
- **Scope 3 — 3-Tab Admin Analytics Dashboard (`/dashboard`):**
  - **`Overview`:** KPIs, strictly separated **`Human Provided`** vs **`AI Evaluated`** donuts, `Mixed (X Human · Y AI)` badges, Question Categories, Stage-wise Cost, soft-delete preserving billing, and `System & MCP Security Status`.
  - **`Session & Chat Inspector`:** Fixed-height 3-column drilldown (`Browser Sessions → Chats → Turn-by-Turn Trace` incl. rolling memory checkpoints), responsive mobile step navigation.
  - **`Evals & Health`:** Offline RAGAS-style `LLM-as-a-Judge` scores, **Live Budget Reconciliation** (`/v1/usage` vs. calculated DB sum), **`p50`/`p95` latency & fallback rate**, **`KB Gaps Queue`**, **`Human Escalations`** queue (AI 3-line summary + Resolve), and copyable **1-line `widget.js` embed snippet**.
- **Reliability & Optional Langfuse:**
  - Primary → Automatic Backup Gemini failover (`ALUMNX_GEMINI_API_KEY` proxy `gemini-3.1-flash-lite` → personal `GEMINI_API_KEY` direct Google).
  - Optional env-gated **Langfuse** REST trace hook (`api/langfuse_client.py`).

## Verified Evaluation & Test Results

| Suite | Command | Result |
| :--- | :--- | :--- |
| **Unit & Retrieval Evals** | `python evals/run_evals.py --live` | **`33 passed, 0 failed`** |
| **Full E2E Suite** *(incl. 12-msg rolling summary trigger!)* | `python evals/test_e2e_all.py` | **`30 passed, 0 failed`** |
| **Offline RAGAS-Style `LLM-as-a-Judge`** | `python evals/run_rag_evals.py` | **`Context Recall: 100%` · `Faithfulness: 90%` · `Answer Relevance: 100%` · `Refusal Accuracy: 100%`** (`₹0.52` one-time cost) |

## Drop-In Website Embed (`alumnx.com`)

```html
<script src="https://skillbridge-ai-six-pi.vercel.app/widget.js" defer></script>
```

## Local Setup

```bash
cp .env.example .env
# Add ALUMNX_GEMINI_API_KEY, ALUMNX_GEMINI_BASE_URL, GEMINI_API_KEY, ALUMNX_MCP_URL
# Keep DATABASE_URL commented out locally for SQLite

npm install
pip install -r requirements.txt

uvicorn api.index:app --reload --port 8000
npm run dev
```

## Security Notes
- All secrets live exclusively in server env vars (never committed, logged, or exposed).
- Read-only MCP allowlist hard-blocks `post_job` (`PermissionError`).
- Raw uploaded resume files are parsed strictly in memory and never stored or displayed.
- In enterprise production, `/dashboard` and `/api/py/analytics/*` should sit behind Admin SSO / RBAC.
