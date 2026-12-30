import os
import re
import time
import json
from typing import Any, Optional

from dotenv import load_dotenv

from api.pricing import (
    DEFAULT_CHAT_MODEL,
    DEFAULT_EMBED_MODEL,
    calculate_cost_usd,
    estimate_tokens,
)

load_dotenv()

_GEMINI_MODEL_CANDIDATES = [
    os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_CHAT_MODEL,
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
    "gemini-1.5-flash",
]


def _get_api_key() -> str:
    return os.getenv("GEMINI_API_KEY", "").strip()


def is_gemini_configured() -> bool:
    return bool(_get_api_key())


def _get_client():
    api_key = _get_api_key()
    if not api_key:
        return None
    from google import genai

    return genai.Client(api_key=api_key)


def generate_text(
    prompt: str,
    system_instruction: str = "",
    temperature: float = 0.2,
    max_output_tokens: int = 700,
    preferred_model: Optional[str] = None,
) -> dict[str, Any]:
    """Call Gemini and return text + exact token/cost usage metadata.

    Falls back gracefully (returning ok=False) if key is missing or API errors.
    """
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

    candidates = []
    if preferred_model:
        candidates.append(preferred_model)
    for m in _GEMINI_MODEL_CANDIDATES:
        if m and m not in candidates:
            candidates.append(m)

    start = time.perf_counter()
    last_err = ""
    try:
        from google.genai import types

        client = _get_client()
        if client is None:
            raise RuntimeError("Gemini client unavailable")

        cfg = types.GenerateContentConfig(
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            system_instruction=system_instruction or None,
        )

        for model in candidates:
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=cfg,
                )
                elapsed_ms = int((time.perf_counter() - start) * 1000)
                text = (getattr(resp, "text", None) or "").strip()
                usage = getattr(resp, "usage_metadata", None)
                tokens_in = int(
                    getattr(usage, "prompt_token_count", 0)
                    or estimate_tokens(system_instruction + "\n" + prompt)
                )
                tokens_out = int(
                    getattr(usage, "candidates_token_count", 0)
                    or estimate_tokens(text)
                )
                cost = calculate_cost_usd(model, tokens_in, tokens_out)
                return {
                    "ok": True,
                    "text": text,
                    "model": model,
                    "tokens_in": tokens_in,
                    "tokens_out": tokens_out,
                    "cost_usd": cost,
                    "latency_ms": elapsed_ms,
                }
            except Exception as exc:
                last_err = str(exc)
                # Continue trying next fallback model for 404/quota/model issues
                continue
    except Exception as exc:
        last_err = str(exc)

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
    temperature: float = 0.1,
    max_output_tokens: int = 500,
) -> dict[str, Any]:
    """Call Gemini expecting JSON output and parse robustly."""
    res = generate_text(
        prompt=prompt + "\n\nRespond with valid JSON only, no markdown fences.",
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
        parsed = json.loads(raw)
        return {**res, "data": parsed}
    except Exception:
        match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        if match:
            try:
                parsed = json.loads(match.group(0))
                return {**res, "data": parsed}
            except Exception:
                pass
    return {**res, "ok": False, "data": None, "error": "Failed to parse JSON"}


def embed_texts(texts: list[str]) -> tuple[Optional[list[list[float]]], int, float]:
    """Return (embeddings, tokens_in, cost_usd) or (None, 0, 0.0) on fallback."""
    if not _get_api_key() or not texts:
        return None, 0, 0.0
    try:
        client = _get_client()
        if client is None:
            return None, 0, 0.0
        resp = client.models.embed_content(
            model=DEFAULT_EMBED_MODEL,
            contents=texts,
        )
        embs = []
        for item in getattr(resp, "embeddings", []) or []:
            vals = getattr(item, "values", None)
            if vals:
                embs.append(list(vals))
        if len(embs) != len(texts):
            return None, 0, 0.0
        tokens_in = sum(estimate_tokens(t) for t in texts)
        cost = calculate_cost_usd(DEFAULT_EMBED_MODEL, tokens_in, 0)
        return embs, tokens_in, cost
    except Exception:
        return None, 0, 0.0
