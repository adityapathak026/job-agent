"""One entry point for every model call in the agent.

tier="cheap"  : bulk, low-stakes text (scoring 80 postings, drafting answers).
                OpenRouter free first, Claude if the chain is exhausted.
tier="strong" : judgement calls (mapping unknown form fields, reading screenshots).
                Claude first, free tier as a last resort (never for images).

Every caller must treat LLMUnavailable as a normal outcome: score=null, answer=
NEEDS_HUMAN. The one thing this layer must never do is fabricate."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from app.llm import anthropic_provider, openrouter

log = logging.getLogger(__name__)


class LLMUnavailable(Exception):
    pass


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    data: Any = None  # parsed JSON when want_json


async def complete(prompt: str, *, system: str | None = None, want_json: bool = False,
                   schema: dict | None = None, images: list[bytes] | None = None,
                   tier: str = "cheap", max_tokens: int = 1200,
                   temperature: float = 0.3, deadline: float | None = None) -> LLMResult:
    """`deadline` caps the whole fallback walk in seconds (interactive callers)."""
    import asyncio
    if deadline:
        try:
            return await asyncio.wait_for(_complete(prompt, system=system, want_json=want_json, schema=schema,
                                                    images=images, tier=tier, max_tokens=max_tokens,
                                                    temperature=temperature), deadline)
        except asyncio.TimeoutError:
            raise LLMUnavailable(f"no provider answered within {deadline:.0f}s")
    return await _complete(prompt, system=system, want_json=want_json, schema=schema, images=images,
                           tier=tier, max_tokens=max_tokens, temperature=temperature)


async def _complete(prompt: str, *, system, want_json, schema, images, tier, max_tokens, temperature) -> LLMResult:
    errors = []
    order = ["anthropic", "openrouter"] if (tier == "strong" or images) else ["openrouter", "anthropic"]
    for provider in order:
        try:
            if provider == "openrouter":
                if images:
                    continue
                text, model = await openrouter.complete(prompt, system=system, want_json=want_json,
                                                        max_tokens=max_tokens,
                                                        temperature=temperature)
            else:
                if not anthropic_provider.available():
                    errors.append("anthropic: no credentials")
                    continue
                text, model = await anthropic_provider.complete(
                    prompt, system=system, want_json=want_json, schema=schema, images=images,
                    max_tokens=max(max_tokens, 1024))
        except (openrouter.NoKey, openrouter.ChainExhausted, anthropic_provider.Unavailable) as e:
            errors.append(f"{provider}: {e}")
            continue
        except ValueError as e:  # refusal / bad schema — try the other tier once
            errors.append(f"{provider}: {e}")
            continue

        data = None
        if want_json:
            data = openrouter.extract_json(text)
            if data is None:
                errors.append(f"{provider}/{model}: unparseable JSON")
                continue
        log.debug("llm %s/%s ok", provider, model)
        return LLMResult(text=text, provider=provider, model=model, data=data)
    raise LLMUnavailable("; ".join(errors) or "no provider configured")


async def health() -> dict:
    """Which tiers are usable right now (for the dashboard and run preconditions)."""
    out = {"openrouter": {"key": bool(openrouter.settings.openrouter_api_key), "models": 0},
           "anthropic": {"configured": anthropic_provider.available(),
                         "model": anthropic_provider.settings.anthropic_model}}
    if out["openrouter"]["key"]:
        try:
            out["openrouter"]["models"] = len(await openrouter.discover())
        except Exception:
            pass
    return out
