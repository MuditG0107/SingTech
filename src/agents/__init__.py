from __future__ import annotations

import os
import random
import time
from typing import TypeVar

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel

load_dotenv()

T = TypeVar("T", bound=BaseModel)
DEFAULT_MODEL = "gemini-3.5-flash-lite"
_CLIENT_CACHE: dict[str, genai.Client] = {}


def _get_client(api_key: str) -> genai.Client:
    client = _CLIENT_CACHE.get(api_key)
    if client is None:
        client = genai.Client(api_key=api_key)
        _CLIENT_CACHE[api_key] = client
    return client


def get_model_name(override: str | None = None) -> str:
    if override:
        return override
    return os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


def has_api_key() -> bool:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    return bool(key) and key != "your_gemini_api_key_here"


def _is_rate_limit_or_transient(exc: Exception) -> bool:
    msg = str(exc).upper()
    return any(
        token in msg
        for token in ("429", "RESOURCE_EXHAUSTED", "RATE LIMIT", "503", "UNAVAILABLE", "DEADLINE_EXCEEDED")
    )


def generate_structured(
    system_instruction: str,
    user_prompt: str,
    response_schema: type[T],
    model_name: str | None = None,
    max_retries: int = 4,
    base_delay: float = 2.0,
) -> T:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    model = get_model_name(model_name)
    client = _get_client(api_key)
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        response_mime_type="application/json",
        response_schema=response_schema,
        temperature=0.2,
    )

    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model,
                contents=user_prompt,
                config=config,
            )
            if response.parsed is not None and isinstance(response.parsed, response_schema):
                return response.parsed
            if response.text:
                return response_schema.model_validate_json(response.text)
            raise RuntimeError("Gemini returned an empty structured response.")
        except Exception as exc:
            last_exc = exc
            if attempt >= max_retries or not _is_rate_limit_or_transient(exc):
                raise
            sleep_s = base_delay * (2 ** attempt) + random.uniform(0.1, 0.8)
            time.sleep(sleep_s)

    raise RuntimeError(f"Gemini call failed after retries: {last_exc}")
