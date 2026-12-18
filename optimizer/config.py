
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Hugging Face's OpenAI-compatible router endpoint (Inference Providers).
DEFAULT_BASE_URL = "https://router.huggingface.co/v1"
DEFAULT_MODEL = "meta-llama/Meta-Llama-3-8B-Instruct"


class ConfigError(Exception):
    """Raised when configuration is missing or invalid."""


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc
    if not minimum <= value <= maximum:
        raise ConfigError(f"{name} must be between {minimum} and {maximum}, got {value}")
    return value


def _env_float(name: str, default: float, minimum: float, maximum: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from exc
    if not minimum <= value <= maximum:
        raise ConfigError(f"{name} must be between {minimum} and {maximum}, got {value}")
    return value


@dataclass
class Settings:
    """Runtime settings for the optimizer."""

    api_token: str = ""
    base_url: str = DEFAULT_BASE_URL
    model: str = DEFAULT_MODEL
    temperature: float = 0.3
    request_timeout: int = 120
    max_llm_attempts: int = 3          # prompt-level retries (stricter prompt each time)
    max_http_retries: int = 3          # transport-level retries (429 / 5xx / timeouts)
    json_mode: bool = True             # send response_format={"type": "json_object"} when supported
    output_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "output")
    cloud_provider: str = "auto"       # auto | aws | azure | gcp

    def require_token(self) -> None:
        if not self.api_token:
            raise ConfigError(
                "No API token configured. Copy .env.example to .env and set HF_TOKEN "
                "(create one at https://huggingface.co/settings/tokens)."
            )

    def describe(self) -> dict:
        token = self.api_token
        masked = f"{token[:4]}...{token[-4:]}" if len(token) > 8 else ("set" if token else "NOT SET")
        return {
            "model": self.model,
            "base_url": self.base_url,
            "api_token": masked,
            "temperature": self.temperature,
            "max_llm_attempts": self.max_llm_attempts,
            "json_mode": self.json_mode,
            "cloud_provider": self.cloud_provider,
            "output_dir": str(self.output_dir),
        }


VALID_PROVIDERS = ("auto", "aws", "azure", "gcp")


def load_settings(env_file: Path | None = None) -> Settings:
    """Load settings from the environment (and a .env file if present)."""
    load_dotenv(env_file or PROJECT_ROOT / ".env", override=False)

    token = (os.getenv("HF_TOKEN") or os.getenv("LLM_API_KEY") or "").strip()
    provider = (os.getenv("CLOUD_PROVIDER") or "auto").strip().lower()
    if provider not in VALID_PROVIDERS:
        raise ConfigError(f"CLOUD_PROVIDER must be one of {VALID_PROVIDERS}, got {provider!r}")

    output_dir_raw = (os.getenv("OUTPUT_DIR") or "").strip()
    output_dir = Path(output_dir_raw).expanduser() if output_dir_raw else PROJECT_ROOT / "output"
    if not output_dir.is_absolute():
        output_dir = PROJECT_ROOT / output_dir

    return Settings(
        api_token=token,
        base_url=(os.getenv("LLM_BASE_URL") or DEFAULT_BASE_URL).strip().rstrip("/"),
        model=(os.getenv("LLM_MODEL") or DEFAULT_MODEL).strip(),
        temperature=_env_float("LLM_TEMPERATURE", 0.3, 0.0, 1.5),
        request_timeout=_env_int("LLM_TIMEOUT_SECONDS", 120, 5, 600),
        max_llm_attempts=_env_int("LLM_MAX_ATTEMPTS", 3, 1, 6),
        max_http_retries=_env_int("LLM_MAX_HTTP_RETRIES", 3, 0, 8),
        json_mode=_env_bool("LLM_JSON_MODE", True),
        output_dir=output_dir,
        cloud_provider=provider,
    )
