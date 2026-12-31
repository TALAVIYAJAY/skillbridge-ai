"""Lightweight Gemini REST client with Primary -> Automatic Backup failover.

Provider order:
1. Primary (Alumnx credit proxy): ALUMNX_GEMINI_API_KEY + ALUMNX_GEMINI_BASE_URL
   Models: gemini-3.1-flash-lite -> gemini-3.5-flash-lite
2. Backup (direct Google AI Studio): GEMINI_API_KEY
   Models: gemini-3.1-flash-lite-preview -> gemini-2.5-flash
"""

import json
import os
import random
import re
import time
from typing import Any, Optional

import httpx
from dotenv import load_dotenv

from api.pricing import (
    ALUMNX_CHAT_MODELS,
    DEFAULT_EMBED_DIMS,
    DEFAULT_EMBED_MODEL,
    GOOGLE_CHAT_MODELS,
    calculate_cost_usd,
    estimate_tokens,
)

load_dotenv()

_GOOGLE_DEFAULT_BASE = "https://generativelanguage.googleapis.com"
_TRANSIENT_HTTP_CODES = {429, 500, 502, 503, 504}
_AUTH_ERROR_CODES = {401, 403}
_COOLDOWN_SECONDS = 300.0  # 5-min in-memory circuit breaker on 401/403
_PROVIDER_COOLDOWN_UNTIL: dict[str, float] = {}


def reset_provider_cooldowns() -> None:
    """Clear in-memory circuit-breaker cooldowns (useful for tests)."""
    _PROVIDER_COOLDOWN_UNTIL.clear()


def _is_cooling_down(provider_name: str) -> bool:
    until = _PROVIDER_COOLDOWN_UNTIL.get(provider_name, 0.0)
    return time.monotonic() < until


def _mark_cooldown(provider_name: str, seconds: float = _COOLDOWN_SECONDS) -> None:
    _PROVIDER_COOLDOWN_UNTIL[provider_name] = time.monotonic() + seconds


def _jitter_backoff_sleep(attempt: int) -> None:
    # attempt 0 -> ~0.35s - 0.75s (short cap to keep live chat snappy)
    base = 0.35 * (2 ** attempt)
    time.sleep(min(0.9, base + random.uniform(0.05, 0.25)))


def _get_alumnx_key() -> str:
    return os.getenv("ALUMNX_GEMINI_API_KEY", "").strip()


def _get_alumnx_base() -> str:
    raw = os.getenv("ALUMNX_GEMINI_BASE_URL", "").strip().rstrip("/")
    return raw


def _get_google_key() -> str:
    return os.getenv("GEMINI_API_KEY", "").strip()


def is_alumnx_proxy_configured() -> bool:
    return bool(_get_alumnx_key() and _get_alumnx_base())


def is_google_backup_configured() -> bool:
    return bool(_get_google_key())


def is_gemini_configured() -> bool:
    return is_alumnx_proxy_configured() or is_google_backup_configured()


def _provider_chain(preferred_model: Optional[str] = None) -> list[dict[str, Any]]:
    chain: list[dict[str, Any]] = []
    if is_alumnx_proxy_configured() and not _is_cooling_down("alumnx_proxy"):
        models = []
        if preferred_model and preferred_model in ALUMNX_CHAT_MODELS:
            models.append(preferred_model)
        for m in ALUMNX_CHAT_MODELS:
            if m not in models:
                models.append(m)
        chain.append({
            "name": "alumnx_proxy",
            "base_url": _get_alumnx_base(),
            "api_key": _get_alumnx_key(),
            "models": models,
        })
    if is_google_backup_configured() and not _is_cooling_down("google_direct"):
        models = []
        if preferred_model and preferred_model in GOOGLE_CHAT_MODELS:
            models.append(preferred_model)
        for m in GOOGLE_CHAT_MODELS:
            if m not in models:
                models.append(m)
        chain.append({
            "name": "google_direct",
            "base_url": _GOOGLE_DEFAULT_BASE,
            "api_key": _get_google_key(),
            "models": models,
        })
    return chain


def generate_text(
    prompt: str,
    system_instruction: str = "",
    temperature: float = 0.2,
    max_output_tokens: int = 600,
    preferred_model: Optional[str] = None,
    timeout: float = 18.0,
) -> dict[str, Any]:
    """Call Gemini REST with automatic Primary (Alumnx) -> Backup (Google) failover."""
    chain = _provider_chain(preferred_model)
    if not chain:
        return {
            "ok": False,
            "text": "",
            "model": "deterministic-fallback",
            "provider": "none",
            "tokens_in": 0,
            "tokens_out": 0,
            "cost_usd": 0.0,
            "latency_ms": 0,
            "error": "No Gemini API key configured",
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
        for provider in chain:
            base = provider["base_url"]
            key = provider["api_key"]
            pname = provider["name"]
            skip_provider = False
            for model in provider["models"]:
                if skip_provider:
                    break
                url = f"{base}/v1beta/models/{model}:generateContent"
                headers = {"Content-Type": "application/json", "x-goog-api-key": key}
                for attempt in range(2):  # 1 initial + 1 quick jitter retry on transient errors
                    try:
                        resp = client.post(url, params={"key": key}, json=payload, headers=headers)
                        if resp.status_code != 200:
                            last_err = f"{pname}/{model} HTTP {resp.status_code}"
                            # Auth / budget exhausted: activate 5-min cooldown & jump straight to backup
                            if resp.status_code in _AUTH_ERROR_CODES:
                                _mark_cooldown(pname)
                                skip_provider = True
                                break
                            # Rate limit / transient 5xx: 1 short retry with jitter, then fail over
                            if resp.status_code in _TRANSIENT_HTTP_CODES:
                                if attempt == 0:
                                    _jitter_backoff_sleep(attempt)
                                    continue
                                if resp.status_code == 429:
                                    skip_provider = True
                                break
                            break
                        data = resp.json()
                        candidates = data.get("candidates") or []
                        if not candidates:
                            last_err = f"{pname}/{model} empty candidates"
                            break
                        parts = (candidates[0].get("content") or {}).get("parts") or []
                        text = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
                        if not text:
                            last_err = f"{pname}/{model} empty text"
                            break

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
                            "provider": pname,
                            "tokens_in": tokens_in,
                            "tokens_out": tokens_out,
                            "cost_usd": calculate_cost_usd(model, tokens_in, tokens_out),
                            "latency_ms": elapsed_ms,
                        }
                    except Exception as exc:
                        last_err = f"{pname}/{model} {type(exc).__name__}"
                        if attempt == 0:
                            _jitter_backoff_sleep(attempt)
                            continue
                        break

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    return {
        "ok": False,
        "text": "",
        "model": "deterministic-fallback",
        "provider": "fallback",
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


def embed_query_with_meta(
    text: str,
    dims: int = DEFAULT_EMBED_DIMS,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """Embed a single short user query via gemini-embedding-001 with retry + failover metadata."""
    chain = _provider_chain()
    if not chain or not (text or "").strip():
        return {"vector": None, "tokens_in": 0, "cost_usd": 0.0, "latency_ms": 0, "provider": "none"}

    payload = {
        "model": f"models/{DEFAULT_EMBED_MODEL}",
        "content": {"parts": [{"text": text.strip()[:1000]}]},
        "outputDimensionality": dims,
    }
    start = time.perf_counter()

    with httpx.Client(timeout=timeout) as client:
        for provider in chain:
            base = provider["base_url"]
            key = provider["api_key"]
            pname = provider["name"]
            url = f"{base}/v1beta/models/{DEFAULT_EMBED_MODEL}:embedContent"
            headers = {"Content-Type": "application/json", "x-goog-api-key": key}
            for attempt in range(2):
                try:
                    resp = client.post(url, params={"key": key}, json=payload, headers=headers)
                    if resp.status_code != 200:
                        if resp.status_code in _AUTH_ERROR_CODES:
                            _mark_cooldown(pname)
                            break
                        if resp.status_code in _TRANSIENT_HTTP_CODES and attempt == 0:
                            _jitter_backoff_sleep(attempt)
                            continue
                        break
                    data = resp.json()
                    vals = (data.get("embedding") or {}).get("values")
                    if not vals or len(vals) != dims:
                        break
                    tokens_in = estimate_tokens(text)
                    cost = calculate_cost_usd(DEFAULT_EMBED_MODEL, tokens_in, 0)
                    elapsed_ms = int((time.perf_counter() - start) * 1000)
                    return {
                        "vector": list(vals),
                        "tokens_in": tokens_in,
                        "cost_usd": cost,
                        "latency_ms": elapsed_ms,
                        "provider": pname,
                    }
                except Exception:
                    if attempt == 0:
                        _jitter_backoff_sleep(attempt)
                        continue
                    break

    return {
        "vector": None,
        "tokens_in": 0,
        "cost_usd": 0.0,
        "latency_ms": int((time.perf_counter() - start) * 1000),
        "provider": "none",
    }


def embed_query(
    text: str,
    dims: int = DEFAULT_EMBED_DIMS,
    timeout: float = 10.0,
) -> tuple[Optional[list[float]], int, float, int]:
    """Backward-compatible wrapper returning (vector, tokens_in, cost_usd, latency_ms)."""
    res = embed_query_with_meta(text, dims=dims, timeout=timeout)
    return res["vector"], res["tokens_in"], res["cost_usd"], res["latency_ms"]
