# SkillBridge AI

Conversational AI assistant with grounded knowledge-base RAG, resume-to-job matching, token/cost tracking, and sentiment analytics.

## Tech Stack
- **Frontend:** Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS v4, Recharts
- **Backend:** FastAPI (`/api/py/*`) on Vercel Serverless Functions
- **Database:** Dual-engine — **SQLite** locally when `DATABASE_URL` is unset, **Neon PostgreSQL** automatically on Vercel when `DATABASE_URL` is set

## Local Setup

```bash
# 1. Copy environment template and add your local keys
cp .env.example .env

# 2. Install frontend dependencies
npm install

# 3. Install backend dependencies
python -m venv .venv
.venv\Scripts\activate      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# 4. Run backend (http://127.0.0.1:8000)
uvicorn api.index:app --reload --port 8000

# 5. Run frontend (http://localhost:3000)
npm run dev
```

## Environment Variables
| Variable | Purpose |
| :--- | :--- |
| `GEMINI_API_KEY` | Server-side Gemini API key (required for AI features) |
| `ALUMNX_MCP_URL` | Private MCP server URL for job search (never commit or expose) |
| `DATABASE_URL` | Optional locally (uses SQLite); set to Neon PostgreSQL URL on Vercel |

## Health Check
- `GET /api/py/health` — Returns service status, active DB engine (`sqlite` or `postgres`), and env readiness flags (without exposing any secret values).
