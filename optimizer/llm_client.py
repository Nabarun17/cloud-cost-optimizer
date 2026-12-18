
from __future__ import annotations

import logging
import time
from typing import Protocol

import requests

from .config import Settings

log = logging.getLogger(__name__)

RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


class LLMError(Exception):
    """Raised when the LLM endpoint cannot produce a response."""


class ChatClient(Protocol):
    """Anything that can turn a list of chat messages into a text reply."""

    model: str

    def chat(self, messages: list[dict], *, temperature: float | None = None,
             max_tokens: int = 2048, json_mode: bool | None = None) -> str:
        ...


class OpenAICompatibleClient:
    """Calls ``{base_url}/chat/completions`` using ``requests``."""

    def __init__(self, settings: Settings, session: requests.Session | None = None):
        settings.require_token()
        self.settings = settings
        self.model = settings.model
        self.session = session or requests.Session()
        self._json_mode_supported = settings.json_mode

    # ------------------------------------------------------------------ public
    def chat(self, messages: list[dict], *, temperature: float | None = None,
             max_tokens: int = 2048, json_mode: bool | None = None) -> str:
        use_json_mode = self._json_mode_supported if json_mode is None else (json_mode and self._json_mode_supported)
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.settings.temperature if temperature is None else temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if use_json_mode:
            payload["response_format"] = {"type": "json_object"}

        try:
            return self._post_with_retries(payload)
        except _JsonModeRejected:
            # Some providers/models reject response_format. Disable it for the
            # rest of the session and fall back to prompt-only JSON enforcement.
            log.warning("Endpoint rejected response_format=json_object; retrying without it.")
            self._json_mode_supported = False
            payload.pop("response_format", None)
            return self._post_with_retries(payload)

    # ----------------------------------------------------------------- private
    def _post_with_retries(self, payload: dict) -> str:
        url = f"{self.settings.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.api_token}",
            "Content-Type": "application/json",
        }
        attempts = self.settings.max_http_retries + 1
        last_error = "unknown error"

        for attempt in range(1, attempts + 1):
            try:
                response = self.session.post(url, json=payload, headers=headers,
                                             timeout=self.settings.request_timeout)
            except requests.Timeout:
                last_error = f"request timed out after {self.settings.request_timeout}s"
            except requests.ConnectionError as exc:
                last_error = f"connection error: {exc}"
            else:
                if response.status_code == 200:
                    return self._extract_content(response)

                body = _safe_text(response)
                if response.status_code == 400 and "response_format" in payload and _mentions_response_format(body):
                    raise _JsonModeRejected(body)
                if response.status_code in (401, 403):
                    raise LLMError(
                        f"Authentication failed (HTTP {response.status_code}). Check HF_TOKEN in .env "
                        f"and that the token has 'Inference Providers' permission. Details: {body}"
                    )
                if response.status_code == 404:
                    raise LLMError(
                        f"Model or endpoint not found (HTTP 404) for model '{self.model}' at "
                        f"{self.settings.base_url}. Try another LLM_MODEL. Details: {body}"
                    )
                last_error = f"HTTP {response.status_code}: {body}"
                if response.status_code not in RETRYABLE_STATUS:
                    raise LLMError(f"LLM request failed: {last_error}")

            if attempt < attempts:
                delay = min(2 ** attempt, 30)
                log.warning("LLM call failed (%s); retry %d/%d in %ss", last_error, attempt,
                            attempts - 1, delay)
                time.sleep(delay)

        raise LLMError(f"LLM request failed after {attempts} attempt(s): {last_error}")

    @staticmethod
    def _extract_content(response: requests.Response) -> str:
        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"Unexpected response format from LLM endpoint: {_safe_text(response)}") from exc
        if not isinstance(content, str) or not content.strip():
            raise LLMError("LLM returned an empty response.")
        return content


class _JsonModeRejected(Exception):
    pass


def _mentions_response_format(body: str) -> bool:
    lowered = body.lower()
    return "response_format" in lowered or "json_object" in lowered or "json mode" in lowered


def _safe_text(response: requests.Response, limit: int = 500) -> str:
    try:
        text = response.text
    except Exception:  # pragma: no cover - defensive
        return "<unreadable body>"
    text = " ".join(text.split())
    return text[:limit] + ("..." if len(text) > limit else "")
