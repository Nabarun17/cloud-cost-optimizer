
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from jsonschema import Draft202012Validator

from .llm_client import ChatClient, LLMError

log = logging.getLogger(__name__)

SemanticValidator = Callable[[Any], list[str]]

_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*(.*?)```", re.DOTALL)


class LLMResponseError(Exception):
    """Raised when the model never produced output that passes validation."""

    def __init__(self, stage: str, errors: list[str], raw_path: Path | None = None):
        self.stage = stage
        self.errors = errors
        self.raw_path = raw_path
        detail = "; ".join(errors[:5])
        hint = f" Raw responses saved to: {raw_path}" if raw_path else ""
        super().__init__(f"[{stage}] LLM response invalid after all retries: {detail}.{hint}")


@dataclass
class GenerationResult:
    data: Any
    attempts: int
    warnings: list[str] = field(default_factory=list)


def extract_json(text: str) -> Any:
    """Parse the JSON value contained in ``text``.

    Accepts a bare JSON document, or one wrapped in a ```json fence, or one
    surrounded by short chatter. Raises ``ValueError`` if nothing parses.
    The JSON itself is never "repaired": malformed JSON is rejected so the
    model is re-prompted instead.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("empty response")
    stripped = text.strip()

    candidates = [stripped]
    candidates += [m.strip() for m in _FENCE_RE.findall(stripped)]
    span = _outermost_json_span(stripped)
    if span:
        candidates.append(span)

    last_err: Exception | None = None
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError as exc:
            last_err = exc
    raise ValueError(f"response is not valid JSON ({last_err})")


def _outermost_json_span(text: str) -> str | None:
    """Return the first balanced {...} or [...] block, respecting strings."""
    start = None
    for i, ch in enumerate(text):
        if ch in "{[":
            start = i
            break
    if start is None:
        return None
    stack: list[str] = []
    in_string = False
    escaped = False
    pairs = {"{": "}", "[": "]"}
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in pairs:
            stack.append(pairs[ch])
        elif ch in "}]":
            if not stack or stack.pop() != ch:
                return None
            if not stack:
                return text[start:i + 1]
    return None


def schema_errors(data: Any, schema: dict) -> list[str]:
    """Return human-readable JSON Schema violations (empty list if valid)."""
    validator = Draft202012Validator(schema)
    errors = []
    for err in sorted(validator.iter_errors(data), key=lambda e: list(e.path)):
        location = "/".join(str(p) for p in err.path) or "<root>"
        errors.append(f"{location}: {err.message}")
    return errors[:15]


STRICT_RETRY_TEMPLATE = """Your previous response was REJECTED for these reasons:
{errors}

Produce the answer again and follow these rules strictly:
1. Output ONLY one raw JSON {kind} - no markdown, no code fences, no comments, no text before or after it.
2. Use double quotes for all keys and strings. No trailing commas. No NaN/Infinity.
3. Numbers must be plain JSON numbers (no currency symbols, no thousands separators, no units).
4. Include every required field with the correct type, and fix every problem listed above.
"""


def generate_json(
    client: ChatClient,
    messages: list[dict],
    *,
    schema: dict,
    stage: str,
    semantic_validator: SemanticValidator | None = None,
    normalizer: Callable[[Any], Any] | None = None,
    max_attempts: int = 3,
    max_tokens: int = 2048,
    temperature: float | None = None,
    log_dir: Path | None = None,
) -> GenerationResult:
    """Call the LLM until it returns JSON that passes schema + semantic checks.

    ``normalizer`` may canonicalise harmless formatting differences (e.g. enum
    casing) before validation; it must never invent content.
    """
    conversation = list(messages)
    kind = "array" if schema.get("type") == "array" else "object"
    all_errors: list[str] = []
    raw_path = _raw_log_path(log_dir, stage)

    for attempt in range(1, max_attempts + 1):
        # Lower the temperature on retries to make the model more deterministic.
        temp = temperature if attempt == 1 else 0.1
        # JSON mode guarantees an *object*; for array schemas rely on the prompt.
        raw = client.chat(conversation, temperature=temp, max_tokens=max_tokens,
                          json_mode=(kind == "object"))
        _append_raw(raw_path, stage, attempt, raw)

        errors: list[str]
        try:
            data = extract_json(raw)
        except ValueError as exc:
            errors = [str(exc)]
        else:
            if normalizer is not None:
                data = normalizer(data)
            errors = schema_errors(data, schema)
            if not errors and semantic_validator is not None:
                errors = semantic_validator(data)
            if not errors:
                log.info("[%s] valid JSON on attempt %d", stage, attempt)
                return GenerationResult(data=data, attempts=attempt)

        log.warning("[%s] attempt %d/%d rejected: %s", stage, attempt, max_attempts, "; ".join(errors[:5]))
        all_errors = errors
        conversation = list(messages) + [
            {"role": "assistant", "content": _truncate(raw, 6000)},
            {"role": "user", "content": STRICT_RETRY_TEMPLATE.format(
                errors="\n".join(f"- {e}" for e in errors[:10]), kind=kind)},
        ]

    raise LLMResponseError(stage, all_errors, raw_path)


def _truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + "\n...[truncated]"


def _raw_log_path(log_dir: Path | None, stage: str) -> Path | None:
    if log_dir is None:
        return None
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        return None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return log_dir / f"llm_{stage}_{stamp}.txt"


def _append_raw(path: Path | None, stage: str, attempt: int, raw: str) -> None:
    if path is None:
        return
    try:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(f"===== {stage} | attempt {attempt} | {datetime.now().isoformat(timespec='seconds')} =====\n")
            fh.write(raw if isinstance(raw, str) else repr(raw))
            fh.write("\n\n")
    except OSError as exc:  # logging must never break the pipeline
        log.debug("could not write raw LLM log: %s", exc)


__all__ = ["generate_json", "extract_json", "schema_errors", "GenerationResult",
           "LLMResponseError", "LLMError"]
