"""OpenAI calls. Failures are raised, never hidden behind the original text."""
import json
import os
from functools import lru_cache
from typing import Any, Dict

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError

load_dotenv()

REWRITE_MODEL = os.getenv("HUMANIZER_MODEL", "gpt-6.2-sol")
CHECK_MODEL = os.getenv("HUMANIZER_CHECK_MODEL", "gpt-4.1-mini")


class LLMError(RuntimeError):
    """The model could not be reached or gave no usable answer."""


def api_key() -> str | None:
    return os.getenv("OPENAI_API_KEY") or os.getenv("VITE_OPENAI_API_KEY")


@lru_cache(maxsize=1)
def _client() -> OpenAI:
    key = api_key()
    if not key:
        raise LLMError("OPENAI_API_KEY is not set on the server.")
    return OpenAI(api_key=key, timeout=90, max_retries=2)


def complete(system: str, user: str, model: str, temperature: float, json_mode: bool = False) -> str:
    extra: Dict[str, Any] = {"response_format": {"type": "json_object"}} if json_mode else {}
    if model.startswith(("gpt-3", "gpt-4")):
        extra.update(temperature=temperature, max_tokens=2000)
    else:
        # Newer models reason before answering: they take no temperature and need room for it.
        extra.update(max_completion_tokens=6000)
    try:
        response = _client().chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            store=False,
            **extra,
        )
    except OpenAIError as e:
        print(f"OpenAI error: {e}")
        raise LLMError("The writing model is not available right now. Your text was not changed.") from e
    content = (response.choices[0].message.content or "").strip()
    if not content:
        raise LLMError("The writing model returned an empty answer. Your text was not changed.")
    return content


def complete_json(system: str, user: str, model: str, temperature: float) -> Dict[str, Any]:
    try:
        data = json.loads(complete(system, user, model, temperature, json_mode=True))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}
