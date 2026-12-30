import os
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.db import check_db_connection

load_dotenv()

app = FastAPI(title="SkillBridge AI API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/py/health")
def health() -> dict:
    db_status = check_db_connection()
    return {
        "status": "ok",
        "service": "skillbridge-ai",
        "db": db_status,
        "env": {
            "gemini_configured": bool(os.getenv("GEMINI_API_KEY", "").strip()),
            "mcp_configured": bool(os.getenv("ALUMNX_MCP_URL", "").strip()),
            "database_url_configured": bool(os.getenv("DATABASE_URL", "").strip()),
        },
    }
