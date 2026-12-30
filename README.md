# SkillBridge AI

A WhatsApp-style light-mode conversational AI assistant with **grounded knowledge-base RAG**, **PDF/DOCX resume analysis + read-only MCP job matching**, **stage-wise token/cost tracking**, and an **analytics dashboard separating Human Provided feedback from AI Evaluated sentiment**.

## Features
- **WhatsApp Light-Mode Chat UI (`/`):**
  - Persistent multi-turn chat history isolated per anonymous browser workspace (`X-Workspace-Id` in `localStorage` — zero login friction, zero cross-user pollution).
  - Answers strictly from the 17-page Alumnx AI Labs overview knowledge base (`api/kb_data.json`, 35 section-aware chunks) using **Hybrid BM25 + RRF retrieval** and a **strict refusal gate** when information isn't in the KB.
  - Inline **source citations**, expandable **per-message & per-stage token/cost breakdown** (USD + INR), and **Happy / Neutral / Not happy** feedback buttons.
- **Resume Analysis & Smart Job Matching (Read-Only MCP):**
  - Upload **PDF or Word (`.docx`)** resumes right inside chat (validated, 5 MB max, parsed strictly in memory — raw files never saved to disk).
  - Extracts structured non-PII profile (skills, experience years, target roles) and fans out across read-only Alumnx Jobs MCP tools (`search_jobs_by_resume`, `match_jobs`, `search_jobs_by_keyword`).
  - **`post_job` is explicitly blocked** by an allowlist.
  - Custom **experience-fit & skill-overlap re-ranker** scores every role, flags gaps, deduplicates listings, and explains why each role fits.
- **Analytics Dashboard (`/dashboard`):**
  - Open aggregated view (zero raw resumes or PII exposed).
  - KPI cards, **Question Categories** bar chart, **two strictly separated Sentiment cards (`Human Provided` vs `AI Evaluated`)**, **Stage-wise Token & Cost breakdown**, and anonymized conversation-level metrics.

## Tech Stack
- **Frontend:** Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS v4, Lucide Icons, Recharts
- **Backend:** FastAPI (`/api/py/*`) on Vercel Serverless Functions
- **AI:** Google Gemini (`google-genai`) with automatic deterministic fallbacks
- **Database:** Dual-engine — **SQLite (`skillbridge.db`)** locally when `DATABASE_URL` is unset, **Neon PostgreSQL** automatically on Vercel when `DATABASE_URL` is set

## Local Setup

```bash
# 1. Environment variables
cp .env.example .env
# Add GEMINI_API_KEY and ALUMNX_MCP_URL

# 2. Frontend dependencies
npm install

# 3. Backend dependencies
python -m venv .venv
.venv\Scripts\activate      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# 4. Run FastAPI backend (http://127.0.0.1:8000)
uvicorn api.index:app --reload --port 8000

# 5. Run Next.js frontend (http://localhost:3000)
npm run dev
```

## Verification & Evals

```bash
# Run automated eval suite (KB grounding, refusal, MCP allowlist, parser, re-ranker, cost math)
python evals/run_evals.py

# Production frontend build check
npm run build
```

## Environment Variables
| Variable | Purpose |
| :--- | :--- |
| `GEMINI_API_KEY` | Server-side Gemini API key (optional fallback if unset) |
| `ALUMNX_MCP_URL` | Personal Alumnx Jobs MCP URL (server-side only; never commit or expose) |
| `DATABASE_URL` | Optional locally (uses SQLite); Neon PostgreSQL URL on Vercel |

## Design Decisions & Security
- **Zero-login anonymous workspace isolation (`Option C`):** Keeps judging instant while isolating every browser's chats and resumes. In production, `/dashboard` would be placed behind admin/SSO auth.
- **Strictly read-only MCP:** Allowlist restricts calls to search/match tools only (`post_job` raises `PermissionError`).
- **In-memory resume parsing:** Uploaded PDF/DOCX bytes are never written to disk or exposed across sessions.
- **Dual-engine portability:** Identical API behavior on SQLite (local) and Neon PostgreSQL (Vercel).
