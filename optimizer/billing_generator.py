
from __future__ import annotations

from collections import Counter
from datetime import date
from pathlib import Path

from .llm_client import ChatClient
from .llm_json import GenerationResult, generate_json
from .normalize import normalize_billing_wrapper
from .prompts import billing_messages, budget_band
from .schemas import BILLING_WRAPPER_SCHEMA, REQUIRED_CATEGORIES

_PROVIDER_KEYWORDS = {
    "azure": ("azure", "microsoft"),
    "gcp": ("gcp", "google cloud", "google", "firebase", "cloud run", "bigquery"),
    "aws": ("aws", "amazon", "ec2", "lambda", "s3"),
}


class BudgetMissingError(ValueError):
    """Raised when no budget is available for budget-aware billing generation."""


def detect_provider(profile: dict, preferred: str = "auto") -> str:
    """Pick the cloud whose billing format to simulate."""
    if preferred in ("aws", "azure", "gcp"):
        return preferred
    stack = profile.get("tech_stack", {}) or {}
    hosting = " ".join(str(stack.get(k, "")) for k in ("hosting", "cloud", "cloud_provider", "infrastructure"))
    haystacks = [hosting.lower(), " ".join(str(v) for v in stack.values()).lower()]
    for text in haystacks:
        for provider, words in _PROVIDER_KEYWORDS.items():
            if any(w in text for w in words):
                return provider
    return "aws"


def previous_month(today: date | None = None) -> str:
    today = today or date.today()
    year, month = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    return f"{year:04d}-{month:02d}"


def make_billing_validator(budget: float, month: str):
    low, high, _ = budget_band(budget)

    def validate(data: dict) -> list[str]:
        records = data["records"]
        errors: list[str] = []
        categories = {r["category"] for r in records}
        missing = [c for c in REQUIRED_CATEGORIES if c not in categories]
        if missing:
            errors.append(f"missing required categories: {', '.join(missing)} - add line items for them")
        months = {r["month"] for r in records}
        if months != {month}:
            errors.append(f'every record must have "month": "{month}" (found {sorted(months)})')
        total = sum(float(r["cost_inr"]) for r in records)
        if budget and not (low <= total <= high):
            errors.append(
                f"sum of cost_inr is {total:,.0f} INR but must be between {low:,} and {high:,} INR "
                f"for a budget of {budget:,.0f} INR - scale the resources/costs accordingly"
            )
        if any(float(r["cost_inr"]) <= 0 for r in records):
            errors.append("every line item must have cost_inr > 0 (omit free items)")
        dupes = [rid for rid, n in Counter((r["resource_id"], r["usage_type"]) for r in records).items() if n > 1]
        if dupes:
            errors.append(f"duplicate line items (same resource_id and usage_type): {dupes[:3]}")
        return errors

    return validate


def generate_billing(client: ChatClient, profile: dict, *, provider: str = "auto",
                     month: str | None = None, max_attempts: int = 3,
                     log_dir: Path | None = None) -> tuple[GenerationResult, str]:
    """Generate 12-20 synthetic billing records for one month. Returns (result, provider)."""
    budget = profile.get("budget_inr_per_month")
    if not isinstance(budget, (int, float)) or budget <= 0:
        raise BudgetMissingError(
            "The project profile has no monthly budget. Add a budget to the description "
            "(e.g. 'Budget: 50,000 INR per month') or enter one when prompted."
        )
    provider = detect_provider(profile, provider)
    month = month or previous_month()

    result = generate_json(
        client,
        billing_messages(profile, provider, month, float(budget)),
        schema=BILLING_WRAPPER_SCHEMA,
        stage="billing",
        semantic_validator=make_billing_validator(float(budget), month),
        normalizer=normalize_billing_wrapper,
        max_attempts=max_attempts,
        max_tokens=3500,
        temperature=0.4,
        log_dir=log_dir,
    )
    records = []
    for r in result.data["records"]:
        ordered = {k: r[k] for k in ("month", "service", "resource_id", "region", "usage_type",
                                     "usage_quantity", "unit", "cost_inr", "desc", "category")}
        ordered["cloud_provider"] = r.get("cloud_provider") or provider.upper()
        records.append(ordered)
    result.data = records
    return result, provider
