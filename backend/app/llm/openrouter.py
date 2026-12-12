"""Tier 1: OpenRouter free models. Ported from the job-hunt skill's llm.py.

* The free roster churns completely every few months, so models are DISCOVERED at
  runtime from /api/v1/models and cached — never hardcoded.
* Free tiers rate-limit hard. Every call walks a fallback chain, honours Retry-After
  and moves on when a model is exhausted for the day.
* Degrading is normal: no key or an exhausted chain raises, and the router falls
  through to the next tier. Garbage is never emitted silently."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path

import httpx

from app.config import settings

log = logging.getLogger(__name__)
API = "https://openrouter.ai/api/v1"
DENY = ("lyria", "content-safety", "whisper", "tts", "embed", "guard", "vision-only", "toolcall")
# Rough quality/availability order for this workload, re-checked 2026-12-12 (gemma free
# endpoints were provider-429 all day; the aggregator alias and nemotron answered in 1-3s).
# A preference, not a whitelist: anything newly discovered still joins the chain after these.
PREFER = ("openrouter/free", "nemotron-3-ultra", "nemotron-3.5-super", "muse-ember", "flint-v1",
          "nemotron-3.5-lightning", "gemma-4-31b", "gemma-4-26b", "nemotron-3-nano", "gpt-oss",
          "llama-4", "qwen3", "deepseek")
# Many free models are reasoning models: they spend the output budget thinking and return
# empty `content` when max_tokens is tight. Keep reasoning low and the budget generous.
MIN_MAX_TOKENS = 3000


class NoKey(Exception):
    pass


class ChainExhausted(Exception):
    pass


def _cache_path() -> Path:
    return settings.data_dir / "openrouter-models.json"


def _headers(key: str | None = None) -> dict:
    h = {"Content-Type": "application/json", "X-Title": "job-agent"}
    if key:
        h["Authorization"] = f"Bearer {key}"
    return h


async def discover(force: bool = False, need_json: bool = False) -> list[str]:
    cached = None
    path = _cache_path()
    if not force and path.exists():
        try:
            cached = json.loads(path.read_text())
            if time.time() - cached.get("fetched_at", 0) < settings.llm_cache_hours * 3600:
                return _rank(cached["models"], need_json)
        except (OSError, ValueError, KeyError):
            cached = None
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.get(f"{API}/models", headers=_headers())
            r.raise_for_status()
            data = r.json()["data"]
    except Exception as e:  # offline or OpenRouter down — a stale cache beats no chain
        log.warning("openrouter discovery failed: %s", e)
        return _rank(cached["models"], need_json) if cached else []

    models = []
    for m in data:
        mid = m.get("id", "")
        pricing = m.get("pricing") or {}
        arch = m.get("architecture") or {}
        if not (mid.endswith(":free") or mid == "openrouter/free"):
            continue
        if float(pricing.get("prompt") or 0) != 0:
            continue
        if "text" not in (arch.get("output_modalities") or []):
            continue
        if any(d in mid.lower() for d in DENY):
            continue
        models.append({"id": mid, "context_length": m.get("context_length") or 0,
                       "json": "response_format" in (m.get("supported_parameters") or []),
                       "vision": "image" in (arch.get("input_modalities") or [])})
    try:
        path.write_text(json.dumps({"fetched_at": time.time(), "models": models}, indent=1))
    except OSError:
        pass
    return _rank(models, need_json)


def _rank(models: list[dict], need_json: bool) -> list[str]:
    def prefer(m):
        for i, p in enumerate(PREFER):
            if p in m["id"]:
                return i
        return len(PREFER)

    return [m["id"] for m in sorted(models, key=lambda m: (1 if need_json and not m.get("json") else 0,
                                                            prefer(m)))]


def extract_json(text: str):
    """Free models wrap JSON in prose or ```json fences. Dig it out."""
    try:
        return json.loads(text)
    except ValueError:
        pass
    if "```" in text:
        seg = text.split("```")[1]
        seg = seg.split("\n", 1)[1] if seg.lstrip().lower().startswith("json") else seg
        try:
            return json.loads(seg.strip())
        except (ValueError, IndexError):
            pass
    for a, b in (("{", "}"), ("[", "]")):
        i, j = text.find(a), text.rfind(b)
        if i != -1 and j > i:
            try:
                return json.loads(text[i:j + 1])
            except ValueError:
                continue
    return None


async def complete(prompt: str, system: str | None = None, want_json: bool = False,
                   max_tokens: int = 1200, temperature: float = 0.3,
                   tries_per_model: int = 2, max_models: int = 6,
                   request_timeout: float = 60.0) -> tuple[str, str]:
    """Walk the fallback chain until one model answers. Returns (text, model_id)."""
    key = settings.openrouter_api_key
    if not key:
        raise NoKey("no OpenRouter key")
    chain = (await discover(need_json=want_json))[:max_models]
    if not chain:
        raise ChainExhausted("no free models discoverable")

    msgs = ([{"role": "system", "content": system}] if system else []) + \
        [{"role": "user", "content": prompt}]
    last_err = "unknown"
    async with httpx.AsyncClient(timeout=request_timeout) as c:
        for mid in chain:
            body = {"model": mid, "messages": msgs, "max_tokens": max(max_tokens, MIN_MAX_TOKENS),
                    "temperature": temperature, "reasoning": {"effort": "low"}}
            if want_json:
                body["response_format"] = {"type": "json_object"}
            for attempt in range(tries_per_model):
                try:
                    r = await c.post(f"{API}/chat/completions", json=body, headers=_headers(key))
                except httpx.HTTPError as e:
                    last_err = f"{mid}: {type(e).__name__}"
                    break
                if r.status_code in (429, 502, 503, 529):
                    wait = float(r.headers.get("Retry-After") or (2 ** attempt) * 3)
                    last_err = f"{mid}: HTTP {r.status_code}"
                    if wait > 10 or attempt == tries_per_model - 1:
                        break  # per-day exhaustion won't clear in seconds — next model
                    await asyncio.sleep(wait)
                    continue
                if r.status_code in (401, 403):
                    raise NoKey(f"OpenRouter rejected key: {r.status_code}")
                if r.status_code >= 400:
                    last_err = f"{mid}: HTTP {r.status_code} {r.text[:120]}"
                    break
                payload = r.json()
                choices = payload.get("choices") or []
                message = (choices[0].get("message") or {}) if choices else {}
                text = (message.get("content") or "").strip()
                if not text and want_json and message.get("reasoning"):
                    # Some reasoning models put the final JSON in the reasoning stream.
                    found = extract_json(message["reasoning"])
                    text = json.dumps(found) if found is not None else ""
                if not text:
                    last_err = f"{mid}: empty content {payload.get('error', '')}"
                    break
                if want_json and extract_json(text) is None:
                    last_err = f"{mid}: unparseable json"
                    break
                return text, mid
    raise ChainExhausted(f"all {len(chain)} free models failed; last: {last_err}")
