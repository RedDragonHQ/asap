"""Shared LLM client for ASAP agents.

Provides structured output from DeepSeek via OpenAI-compatible API with
Pydantic validation. Falls back gracefully when LLM is unavailable.

Usage in agent run():
    from asap.core.llm import structured_completion, is_llm_enabled

    if is_llm_enabled():
        result = await structured_completion(
            system_prompt="You are an evidence collector...",
            user_prompt="Analyze target: scanme.nmap.org",
            response_model=EvidenceResponse,
        )
        if result is not None:
            # use result.evidence_cards
            ...
    # fallback to fixture if result is None
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any, TypeVar

from openai import AsyncOpenAI
from pydantic import BaseModel, ValidationError

from ..config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_CLIENT: AsyncOpenAI | None = None


def _drop_unsupported_proxy_env() -> None:
    """Remove proxy env vars with schemes httpx rejects (e.g. socks:// without version)."""
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        value = os.environ.get(key, "")
        if value.lower().startswith("socks://"):
            os.environ.pop(key, None)


def _get_client() -> AsyncOpenAI | None:
    """Lazy-init the shared AsyncOpenAI client. Returns None if no API key."""
    global _CLIENT
    if not DEEPSEEK_API_KEY:
        return None
    if _CLIENT is None:
        _drop_unsupported_proxy_env()
        _CLIENT = AsyncOpenAI(
            api_key=DEEPSEEK_API_KEY,
            base_url=DEEPSEEK_BASE_URL,
        )
    return _CLIENT


def is_llm_enabled() -> bool:
    """Check if LLM mode is active (default True unless ASAP_LLM_MODE=mock)."""
    mode = os.getenv("ASAP_LLM_MODE", "llm").strip().lower()
    return mode != "mock" and bool(DEEPSEEK_API_KEY)


def _pydantic_to_tool_schema(model_class: type[BaseModel], name: str = "respond") -> dict[str, Any]:
    """Convert a Pydantic model into an OpenAI function tool definition."""
    schema = model_class.model_json_schema()
    # Remove $defs and resolve references for cleaner schema
    defs = schema.pop("$defs", {})

    def _resolve_refs(obj: Any) -> Any:
        if isinstance(obj, dict):
            if "$ref" in obj:
                ref_name = obj["$ref"].split("/")[-1]
                resolved = defs.get(ref_name, {})
                return _resolve_refs(resolved)
            return {k: _resolve_refs(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [_resolve_refs(item) for item in obj]
        return obj

    resolved_schema = _resolve_refs(schema)
    # Clean up any remaining pydantic-isms
    resolved_schema.pop("title", None)
    _strip_titles(resolved_schema)

    return {
        "type": "function",
        "function": {
            "name": name,
            "description": f"Structured response matching {model_class.__name__}",
            "parameters": resolved_schema,
        },
    }


def _strip_titles(obj: Any) -> None:
    """Recursively remove 'title' fields from JSON schema (OpenAI doesn't need them)."""
    if isinstance(obj, dict):
        obj.pop("title", None)
        for v in obj.values():
            _strip_titles(v)
    elif isinstance(obj, list):
        for item in obj:
            _strip_titles(item)


def _clean_tool_output_json(raw: str) -> str:
    """Clean up LLM tool call JSON that may have wrapping quotes, trailing chars, or truncation."""
    s = raw.strip()
    # Strip wrapping double-quotes: some models return '"{"key": ...}"'
    if s.startswith('"') and s.endswith('"'):
        try:
            s = json.loads(s)
        except (json.JSONDecodeError, TypeError):
            s = s[1:-1]
    if isinstance(s, str):
        s = s.strip()
        # Trim trailing characters after the last closing brace/bracket
        for end_char in ("}", "]"):
            idx = s.rfind(end_char)
            if idx >= 0 and idx < len(s) - 1:
                s = s[: idx + 1]
                break
    result = s if isinstance(s, str) else json.dumps(s)
    # If JSON is truncated, try to close open brackets/braces
    if not _is_valid_json(result):
        result = _close_truncated_json(result)
    return result


def _is_valid_json(s: str) -> bool:
    try:
        json.loads(s)
        return True
    except (json.JSONDecodeError, TypeError):
        return False


def _close_truncated_json(s: str) -> str:
    """Attempt to close truncated JSON by balancing open brackets/braces."""
    # Track open containers
    stack: list[str] = []
    in_string = False
    escape_next = False
    for ch in s:
        if escape_next:
            escape_next = False
            continue
        if ch == "\\":
            if in_string:
                escape_next = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch in ("{", "["):
            stack.append(ch)
        elif ch == "}" and stack and stack[-1] == "{":
            stack.pop()
        elif ch == "]" and stack and stack[-1] == "[":
            stack.pop()
    # Close any unclosed string
    if in_string:
        s += '"'
    # Close in reverse order
    for opener in reversed(stack):
        if opener == "{":
            s += "}"
        elif opener == "[":
            s += "]"
    return s


async def structured_completion(
    system_prompt: str,
    user_prompt: str,
    response_model: type[T],
    *,
    model: str = "deepseek-chat",
    temperature: float = 0.1,
    max_retries: int = 1,
) -> T | None:
    """Call DeepSeek with structured output via tool calling.

    Returns a validated Pydantic model instance, or None on failure.
    The caller should fall back to fixture data when None is returned.
    """
    client = _get_client()
    if client is None:
        logger.warning("No DeepSeek API key configured; skipping LLM call")
        return None

    tool_def = _pydantic_to_tool_schema(response_model)
    tool_name = tool_def["function"]["name"]

    messages: list[dict[str, str]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    for attempt in range(max_retries + 1):
        try:
            response = await client.chat.completions.create(
                model=model,
                messages=messages,
                tools=[tool_def],
                tool_choice={"type": "function", "function": {"name": tool_name}},
                temperature=temperature,
                max_tokens=8192,
            )

            message = response.choices[0].message
            if not message.tool_calls:
                logger.warning("LLM returned no tool calls on attempt %d", attempt + 1)
                if attempt < max_retries:
                    messages.append({"role": "assistant", "content": message.content or ""})
                    messages.append({
                        "role": "user",
                        "content": "You must call the 'respond' function with structured JSON output.",
                    })
                    continue
                return None

            raw_json = message.tool_calls[0].function.arguments
            cleaned = _clean_tool_output_json(raw_json)
            try:
                result = response_model.model_validate_json(cleaned)
                logger.info(
                    "LLM structured output OK: %s (attempt %d)",
                    response_model.__name__,
                    attempt + 1,
                )
                return result
            except ValidationError as ve:
                logger.warning(
                    "Pydantic validation failed on attempt %d: %s",
                    attempt + 1,
                    ve,
                )
                if attempt < max_retries:
                    messages.append({"role": "assistant", "content": message.content or ""})
                    messages.append({
                        "role": "user",
                        "content": (
                            f"Your structured output had validation errors:\n{ve}\n\n"
                            f"Please fix the JSON and call 'respond' again with correct data."
                        ),
                    })
                    continue
                return None

        except Exception as exc:
            logger.warning(
                "LLM API call failed on attempt %d: %s: %s",
                attempt + 1,
                type(exc).__name__,
                exc,
            )
            if attempt < max_retries:
                continue
            return None

    return None
