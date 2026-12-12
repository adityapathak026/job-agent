"""Tier 2: Claude via the official Anthropic SDK.

Used when the free tier fails, and first for anything needing real judgement —
mapping unfamiliar ATS form fields to profile facts, or reading a screenshot of a
form the DOM probe could not parse. Credentials resolve from the environment
(`ANTHROPIC_API_KEY`) or an `ant auth login` profile; nothing is stored here."""

from __future__ import annotations

import base64
import json
import logging

import anthropic

from app.config import settings

log = logging.getLogger(__name__)
_client: anthropic.AsyncAnthropic | None = None


class Unavailable(Exception):
    pass


def client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(max_retries=2, timeout=120.0)
    return _client


def available() -> bool:
    if not settings.anthropic_enabled:
        return False
    try:
        return bool(client().api_key or client().auth_token)
    except Exception:
        # The SDK may resolve an OAuth profile lazily; let the first call decide.
        return True


async def complete(prompt: str, system: str | None = None, want_json: bool = False,
                   schema: dict | None = None, images: list[bytes] | None = None,
                   max_tokens: int = 4096, effort: str = "medium") -> tuple[str, str]:
    """Returns (text, model). Raises Unavailable on auth/connection failure so the
    router can degrade; raises ValueError on a refusal (never silently)."""
    content: list[dict] = []
    for img in images or []:
        content.append({"type": "image", "source": {
            "type": "base64", "media_type": "image/png",
            "data": base64.standard_b64encode(img).decode()}})
    content.append({"type": "text", "text": prompt})

    kwargs: dict = dict(
        model=settings.anthropic_model,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": content}],
        output_config={"effort": effort},
        # Server-side refusal fallback: on a policy decline the API re-runs the request
        # on a fallback model inside the same call, routed by refusal category.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if system:
        kwargs["system"] = system
    if want_json and schema:
        kwargs["output_config"]["format"] = {"type": "json_schema", "schema": schema}

    try:
        resp = await client().beta.messages.create(**kwargs)
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
        raise Unavailable(f"anthropic auth: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise Unavailable(f"anthropic connection: {e}") from e
    except anthropic.BadRequestError as e:
        # Most likely a schema or parameter problem; surface loudly.
        raise ValueError(f"anthropic bad request: {e.message}") from e

    if resp.stop_reason == "refusal":
        cat = getattr(getattr(resp, "stop_details", None), "category", None)
        raise ValueError(f"anthropic refused (category={cat})")
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    if not text:
        raise ValueError("anthropic returned no text")
    return text, resp.model


def schema_from_example(example: dict) -> dict:
    """Tiny helper for callers that know the exact object shape they want back."""
    def typ(v):
        if isinstance(v, bool):
            return {"type": "boolean"}
        if isinstance(v, int):
            return {"type": "integer"}
        if isinstance(v, float):
            return {"type": "number"}
        if isinstance(v, list):
            return {"type": "array", "items": typ(v[0]) if v else {"type": "string"}}
        if isinstance(v, dict):
            return schema_from_example(v)
        return {"type": "string"}
    return {"type": "object", "properties": {k: typ(v) for k, v in example.items()},
            "required": list(example), "additionalProperties": False}


__all__ = ["complete", "available", "Unavailable", "schema_from_example", "json"]
