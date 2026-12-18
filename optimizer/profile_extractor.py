
from __future__ import annotations

from pathlib import Path

from .llm_client import ChatClient
from .llm_json import GenerationResult, generate_json
from .normalize import normalize_profile
from .prompts import profile_messages
from .schemas import PROFILE_SCHEMA

MIN_DESCRIPTION_CHARS = 20
MAX_DESCRIPTION_CHARS = 8000


class DescriptionError(ValueError):
    """Raised for empty / unusable project descriptions."""


def validate_description(text: str) -> str:
    """Basic input validation of the user's free-form description."""
    if text is None:
        raise DescriptionError("Project description is empty.")
    cleaned = text.strip()
    if len(cleaned) < MIN_DESCRIPTION_CHARS:
        raise DescriptionError(
            f"Project description is too short ({len(cleaned)} chars). Describe the project, "
            f"tech stack and monthly budget in at least {MIN_DESCRIPTION_CHARS} characters."
        )
    if len(cleaned) > MAX_DESCRIPTION_CHARS:
        raise DescriptionError(
            f"Project description is too long ({len(cleaned)} chars, max {MAX_DESCRIPTION_CHARS})."
        )
    if not any(ch.isalpha() for ch in cleaned):
        raise DescriptionError("Project description must contain words, not just numbers/symbols.")
    return cleaned


def _semantic_checks(profile: dict) -> list[str]:
    errors = []
    if not profile.get("name", "").strip():
        errors.append("name must not be blank")
    for role, tech in profile.get("tech_stack", {}).items():
        if not str(tech).strip():
            errors.append(f"tech_stack.{role} must not be blank")
    budget = profile.get("budget_inr_per_month")
    if isinstance(budget, (int, float)) and budget > 100_000_000:
        errors.append("budget_inr_per_month looks unrealistic (> 10 crore INR / month); re-check the conversion")
    return errors


def extract_profile(client: ChatClient, description: str, *, max_attempts: int = 3,
                    log_dir: Path | None = None) -> GenerationResult:
    """Ask the LLM to turn a free-form description into a validated profile."""
    description = validate_description(description)
    result = generate_json(
        client,
        profile_messages(description),
        schema=PROFILE_SCHEMA,
        stage="profile",
        semantic_validator=_semantic_checks,
        normalizer=normalize_profile,
        max_attempts=max_attempts,
        max_tokens=800,
        temperature=0.1,
        log_dir=log_dir,
    )
    profile = result.data
    # Canonical key order matching the assignment example; extra keys preserved.
    ordered = {
        "name": profile["name"].strip(),
        "budget_inr_per_month": profile["budget_inr_per_month"],
        "description": profile["description"].strip(),
        "tech_stack": profile["tech_stack"],
        "non_functional_requirements": profile["non_functional_requirements"],
    }
    for key, value in profile.items():
        ordered.setdefault(key, value)
    result.data = ordered
    if ordered["budget_inr_per_month"] is None:
        result.warnings.append("No budget was found in the description.")
    return result
