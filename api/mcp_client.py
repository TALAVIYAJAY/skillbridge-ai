"""Strictly READ-ONLY Alumnx Jobs MCP client.

Security rule:
- ALUMNX_MCP_URL is read ONLY from server environment variables.
- Never log, return, or expose the MCP URL.
- `post_job` is explicitly BLOCKED by an allowlist check.
"""

import json
import os
import re
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv()

ALLOWED_MCP_TOOLS = {
    "search_jobs_by_keyword",
    "search_jobs_by_resume",
    "match_jobs",
    "get_recent_jobs",
    "get_alumni_jobs",
}

BLOCKED_MCP_TOOLS = {"post_job"}


def is_mcp_configured() -> bool:
    return bool(os.getenv("ALUMNX_MCP_URL", "").strip())


def _parse_rpc_body(content_type: str, raw: str) -> dict[str, Any]:
    raw_s = (raw or "").strip()
    if "text/event-stream" in (content_type or "") or raw_s.startswith("event:") or raw_s.startswith("data:"):
        for line in raw_s.splitlines():
            if line.startswith("data:"):
                part = line[5:].strip()
                if part and part != "[DONE]":
                    try:
                        return json.loads(part)
                    except Exception:
                        continue
    return json.loads(raw_s)


def call_mcp_tool(tool_name: str, arguments: dict[str, Any], timeout: float = 20.0) -> dict[str, Any]:
    """Call an allowlisted read-only tool on the Alumnx Jobs MCP server."""
    if tool_name in BLOCKED_MCP_TOOLS or tool_name not in ALLOWED_MCP_TOOLS:
        raise PermissionError(f"Tool '{tool_name}' is blocked by the read-only MCP allowlist.")

    mcp_url = os.getenv("ALUMNX_MCP_URL", "").strip()
    if not mcp_url:
        return {"ok": False, "text": "", "jobs": [], "error": "ALUMNX_MCP_URL not configured"}

    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": tool_name,
            "arguments": arguments,
        },
    }
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }

    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(mcp_url, json=payload, headers=headers)
            resp.raise_for_status()
            data = _parse_rpc_body(resp.headers.get("Content-Type", ""), resp.text)
    except Exception as exc:
        # Return clean error without leaking MCP URL
        return {"ok": False, "text": "", "jobs": [], "error": f"MCP request failed: {type(exc).__name__}"}

    if "error" in data:
        msg = data["error"].get("message", "Unknown MCP error") if isinstance(data["error"], dict) else str(data["error"])
        return {"ok": False, "text": "", "jobs": [], "error": msg}

    content = (data.get("result") or {}).get("content") or []
    texts = [c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"]
    combined_text = "\n\n".join(texts).strip()
    jobs = parse_jobs_markdown(combined_text, source_tool=tool_name)
    return {
        "ok": True,
        "text": combined_text,
        "jobs": jobs,
        "error": "",
    }


def parse_jobs_markdown(text: str, source_tool: str = "mcp") -> list[dict[str, Any]]:
    """Parse Alumnx Jobs MCP markdown output into structured job dicts.

    Expected format:
      1. **Senior AI Engineer**
         Mode: hybrid | Location: India | Experience: 6+ yrs
         Apply: https://alumnx.com/jobs/46653489
    """
    if not text:
        return []

    jobs: list[dict[str, Any]] = []
    # Split on numbered bold titles like "1. **Title**"
    blocks = re.split(r"(?=\n?\s*\d+\.\s+\*\*)", text)
    for block in blocks:
        title_match = re.search(r"\d+\.\s+\*\*(.+?)\*\*", block)
        if not title_match:
            continue
        title = title_match.group(1).strip()

        url_match = re.search(r"(https?://alumnx\.com/jobs/[A-Za-z0-9_-]+)", block)
        if not url_match:
            url_match = re.search(r"Apply:\s*(https?://\S+)", block, flags=re.IGNORECASE)
        apply_url = url_match.group(1).strip() if url_match else ""
        if not apply_url:
            continue

        job_id = apply_url.rstrip("/").split("/")[-1]
        mode_match = re.search(r"Mode:\s*([^|\n]+)", block, flags=re.IGNORECASE)
        loc_match = re.search(r"Location:\s*([^|\n]+)", block, flags=re.IGNORECASE)
        exp_match = re.search(r"Experience:\s*([^|\n]+)", block, flags=re.IGNORECASE)

        mode = mode_match.group(1).strip() if mode_match else "Not specified"
        location = loc_match.group(1).strip() if loc_match else "India"
        experience = exp_match.group(1).strip() if exp_match else "Not specified"

        # Clean duplicate "| India | India"
        loc_parts = []
        for p in [x.strip() for x in location.split("|") if x.strip()]:
            if p not in loc_parts:
                loc_parts.append(p)
        location = ", ".join(loc_parts) if loc_parts else "India"

        jobs.append({
            "id": job_id,
            "title": title,
            "mode": mode,
            "location": location,
            "experience": experience,
            "apply_url": apply_url,
            "source_tools": [source_tool],
        })

    return jobs
