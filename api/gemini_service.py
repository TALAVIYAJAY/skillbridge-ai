"""Lightweight Gemini REST client using httpx.

Avoids heavy SDK cold-start issues on Vercel Serverless Functions while
returning exact `promptTokenCount` / `candidatesTokenCount` usage metadata.
"""

import json
import os
import re
import time
from typing import Any, Optional

import httpx
from dotenv import load_dotenv

from api.pricing import (
    BACKUP_CHAT_MODEL,
    DEFAULT_CHAT_MODEL,
    DEFAULT_EMBED_DIMS,
    DEFAULT_EMBED_MODEL,
    calculate_cost_usd,
    estimate_tokens,
)

load_dotenv()

_GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


def _get_api_key() -> str:
    return os.getenv("GEMINI_API_KEY", "").strip()


def is_gemini_configured() -> bool:
    return bool(_get_api_key())


def _model_candidates(preferred_model: Optional[str] = None) -> list[str]:
    env_model = os.getenv("GEMINI_MODEL", "").strip()
    ordered = [preferred_model, env_model, DEFAULT_CHAT_MODEL, BACKUP_CHAT_MODEL]
    result: list[str] = []
    for m in ordered:
        if m and m not in result:
            result.append(m)
    return result


def generate_text(
    prompt: str,
    system_instruction: str = "",
    temperature: float = 0.2,
    max_output_tokens: int = 600,
    preferred_model: Optional[str] = None,
    timeout: float = 18.0,
) -> dict[str, Any]:
    """Call Gemini REST generateContent and return exact token & cost metadata."""
    api_key = _get_api_key()
    if not api_key:
        return {
            "ok": False,
            "text": "",
            "model": "deterministic-fallback",
            "tokens_in": 0,
            "tokens_out": 0,
            "cost_usd": 0.0,
            "latency_ms": 0,
            "error": "GEMINI_API_KEY not configured",
        }

    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_output_tokens,
        },
    }
    if system_instruction:
        payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

    start = time.perf_counter()
    last_err = ""

    with httpx.Client(timeout=timeout) as client:
        for model in _model_candidates(preferred_model):
            url = f"{_GEMINI_BASE}/{model}:generateContent?key={api_key}"
            try:
                resp = client.post(url, json=payload)
                if resp.status_code != 200:
                    last_err = f"{model} HTTP {resp.status_code}"
                    continue
                data = resp.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    last_err = f"{model} empty candidates"
                    continue
                parts = (candidates[0].get("content") or {}).get("parts") or []
                text = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
                if not text:
                    last_err = f"{model} empty text"
                    continue

                usage = data.get("usageMetadata") or {}
                tokens_in = int(
                    usage.get("promptTokenCount")
                    or estimate_tokens(system_instruction + "\n" + prompt)
                )
                cand_out = int(usage.get("candidatesTokenCount") or 0)
                thoughts_out = int(usage.get("thoughtsTokenCount") or 0)
                tokens_out = (cand_out + thoughts_out) or estimate_tokens(text)
                elapsed_ms = int((time.perf_counter() - start) * 1000)
                return {
                    "ok": True,
                    "text": text,
                    "model": model,
                    "tokens_in": tokens_in,
                    "tokens_out": tokens_out,
                    "cost_usd": calculate_cost_usd(model, tokens_in, tokens_out),
                    "latency_ms": elapsed_ms,
                }
            except Exception as exc:
                last_err = f"{model} {type(exc).__name__}"
                continue

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    return {
        "ok": False,
        "text": "",
        "model": "deterministic-fallback",
        "tokens_in": 0,
        "tokens_out": 0,
        "cost_usd": 0.0,
        "latency_ms": elapsed_ms,
        "error": last_err,
    }


def generate_json(
    prompt: str,
    system_instruction: str = "",
    temperature: float = 0.05,
    max_output_tokens: int = 450,
) -> dict[str, Any]:
    """Call Gemini REST expecting a JSON object."""
    res = generate_text(
        prompt=prompt + "\n\nRespond with a valid JSON object only, no markdown fences.",
        system_instruction=system_instruction,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
    )
    if not res["ok"]:
        return {**res, "data": None}

    raw = res["text"].strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
    raw = re.sub(r"\s*```$", "", raw).strip()
    try:
        return {**res, "data": json.loads(raw)}
    except Exception:
        match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        if match:
            try:
                return {**res, "data": json.loads(match.group(0))}
            except Exception:
                pass
    return {**res, "ok": False, "data": None, "error": "Failed to parse JSON"}


def embed_query(
    text: str,
    dims: int = DEFAULT_EMBED_DIMS,
    timeout: float = 8.0,
) -> tuple[Optional[list[float]], int, float, int]:
    """Embed a single short user query via gemini-embedding-001.

    Returns (vector_or_none, tokens_in, cost_usd, latency_ms).
    """
    api_key = _get_api_key()
    if not api_key or not (text or "").strip():
        return None, 0, 0.0, 0

    url = f"{_GEMINI_BASE}/{DEFAULT_EMBED_MODEL}:embedContent?key={api_key}"
    payload = {
        "model": f"models/{DEFAULT_EMBED_MODEL}",
        "content": {"parts": [{"text": text.strip()[:1000]}]},
        "outputDimensionality": dims,
    }
    start = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, json=payload)
            if resp.status_code != 200:
                return None, 0, 0.0, int((time.perf_counter() - start) * 1000)
            data = resp.json()
            vals = (data.get("embedding") or {}).get("values")
            if not vals or len(vals) != dims:
                return None, 0, 0.0, int((time.perf_counter() - start) * 1000)
            tokens_in = estimate_tokens(text)
            cost = calculate_cost_usd(DEFAULT_EMBED_MODEL, tokens_in, 0)
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return list(vals), tokens_in, cost, elapsed_ms
    except Exception:
        return None, 0, 0.0, int((time.perf_counter() - start) * 1000)
