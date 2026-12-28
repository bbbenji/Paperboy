"""Multi-provider LLM adapter supporting Gemini, OpenAI-compatible APIs, and Anthropic."""

from __future__ import annotations

import json
import os
import re
from typing import Literal

import httpx
from google import genai
from google.genai import types

ProviderName = Literal["gemini", "openai", "anthropic"]

_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*\n?(.*?)\n?```\s*$", re.DOTALL | re.IGNORECASE)

GITHUB_MODELS_BASE_URL = "https://models.inference.ai.azure.com"

_DEFAULT_MODELS: dict[ProviderName, str] = {
    "gemini": "gemini-3.5-flash-lite",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-haiku-latest",
}


def default_base_url_for(explicit_provider: str | None = None, env: dict[str, str] | None = None) -> str | None:
    """Return a default API base URL for preset providers (e.g. GitHub Models)."""
    source = env if env is not None else dict(os.environ)
    raw = (explicit_provider or source.get("LLM_PROVIDER") or "").strip().lower()
    if raw in {"github", "github-models"}:
        return GITHUB_MODELS_BASE_URL
    return None


def strip_json_fence(text: str) -> str:
    """Strip surrounding markdown code fences from an LLM JSON response."""
    match = _FENCE_RE.match(text.strip())
    return match.group(1).strip() if match else text.strip()


def resolve_provider(
    explicit_provider: str | None = None,
    env: dict[str, str] | None = None,
) -> tuple[ProviderName, str]:
    """Resolve (provider_name, api_key) from explicit config and environment variables."""
    source = env if env is not None else dict(os.environ)
    raw = (explicit_provider or source.get("LLM_PROVIDER") or "").strip().lower()
    generic_key = (source.get("LLM_API_KEY") or "").strip()

    if raw == "gemini":
        return "gemini", generic_key or (source.get("GEMINI_API_KEY") or "").strip()
    if raw in {"github", "github-models"}:
        return "openai", generic_key or (source.get("GITHUB_TOKEN") or "").strip()
    if raw in {"openai", "openai-compatible", "openrouter", "ollama"}:
        return "openai", generic_key or (source.get("OPENAI_API_KEY") or "").strip()
    if raw in {"anthropic", "claude"}:
        return "anthropic", generic_key or (source.get("ANTHROPIC_API_KEY") or "").strip()
    if raw:
        raise ValueError(
            f"Unsupported LLM_PROVIDER: {raw!r} (expected gemini, openai, anthropic, or github)"
        )

    # Auto-detect based on available API key.
    if source.get("GEMINI_API_KEY"):
        return "gemini", source["GEMINI_API_KEY"].strip()
    if source.get("OPENAI_API_KEY"):
        return "openai", source["OPENAI_API_KEY"].strip()
    if source.get("ANTHROPIC_API_KEY"):
        return "anthropic", source["ANTHROPIC_API_KEY"].strip()
    if generic_key:
        return "openai", generic_key
    return "gemini", ""


def default_model_for(provider: ProviderName) -> str:
    return _DEFAULT_MODELS[provider]


def generate_text(
    *,
    provider: ProviderName,
    api_key: str,
    model: str,
    prompt: str,
    temperature: float = 0.2,
    json_schema: dict | None = None,
    base_url: str | None = None,
    http_client: httpx.Client | None = None,
    gemini_client: genai.Client | None = None,
) -> str:
    """Call the configured LLM provider and return the text response."""
    if provider == "gemini":
        client = gemini_client if gemini_client is not None else genai.Client(api_key=api_key)
        if json_schema is not None:
            config = types.GenerateContentConfig(
                temperature=temperature,
                response_mime_type="application/json",
                response_json_schema=json_schema,
            )
        else:
            config = types.GenerateContentConfig(temperature=temperature)
        resp = client.models.generate_content(model=model, contents=prompt, config=config)
        return str(resp.text or "")

    owns_http = http_client is None
    http = http_client or httpx.Client(timeout=120.0)
    try:
        if provider == "openai":
            root = (base_url or "https://api.openai.com/v1").rstrip("/")
            headers = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            payload: dict = {
                "model": model,
                "temperature": temperature,
                "messages": [{"role": "user", "content": prompt}],
            }
            if json_schema is not None:
                payload["response_format"] = {"type": "json_object"}
                payload["messages"][0]["content"] = (
                    prompt
                    + "\n\nRespond with ONLY valid JSON matching this schema:\n"
                    + json.dumps(json_schema)
                )
            resp = http.post(f"{root}/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return str(data["choices"][0]["message"]["content"] or "")

        if provider == "anthropic":
            root = (base_url or "https://api.anthropic.com").rstrip("/")
            headers = {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            }
            content = prompt
            if json_schema is not None:
                content = (
                    prompt
                    + "\n\nRespond with ONLY valid JSON (no markdown fences) matching this schema:\n"
                    + json.dumps(json_schema)
                )
            payload = {
                "model": model,
                "max_tokens": 8192,
                "temperature": temperature,
                "messages": [{"role": "user", "content": content}],
            }
            resp = http.post(f"{root}/v1/messages", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            blocks = data.get("content") or []
            return "".join(str(b.get("text", "")) for b in blocks if b.get("type") == "text")

        raise ValueError(f"Unsupported provider: {provider!r}")
    finally:
        if owns_http:
            http.close()
