
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .llm_client import ChatClient
from .llm_json import generate_json
from .normalize import normalize_recommendations_response
from .prompts import recommendation_messages
from .schemas import RECOMMENDATIONS_RESPONSE_SCHEMA

HIGH_COST_SHARE = 0.15        # a service is "high cost" if it is >= 15% of the bill
HIGH_IMPACT_SHARE = 0.10      # a recommendation is "high impact" if it saves >= 10% of the bill
MAJOR_CLOUDS = ("aws", "azure", "gcp")


def _r(value: float) -> float | int:
    rounded = round(float(value), 2)
    return int(rounded) if rounded.is_integer() else rounded


def compute_analysis(profile: dict, billing: list[dict]) -> dict:
    """Aggregate billing into the analysis block of the report."""
    if not billing:
        raise ValueError("mock_billing.json contains no records")
    months = sorted({r["month"] for r in billing})
    n_months = len(months)

    by_service: dict[str, float] = defaultdict(float)
    by_category: dict[str, float] = defaultdict(float)
    by_region: dict[str, float] = defaultdict(float)
    for rec in billing:
        cost = float(rec["cost_inr"]) / n_months   # monthly average if several months
        by_service[rec["service"]] += cost
        by_category[rec.get("category", "other")] += cost
        by_region[rec.get("region", "unknown")] += cost

    total = sum(by_service.values())
    service_costs = {k: _r(v) for k, v in sorted(by_service.items(), key=lambda kv: -kv[1])}
    high_cost = {k: v for k, v in service_costs.items() if total and v / total >= HIGH_COST_SHARE}
    if not high_cost and service_costs:  # always flag at least the top service
        top = next(iter(service_costs))
        high_cost = {top: service_costs[top]}

    budget = profile.get("budget_inr_per_month")
    has_budget = isinstance(budget, (int, float)) and budget > 0
    return {
        "total_monthly_cost": _r(total),
        "budget": budget if has_budget else None,
        "budget_variance": _r(total - budget) if has_budget else None,
        "service_costs": service_costs,
        "high_cost_services": high_cost,
        "is_over_budget": (total > budget) if has_budget else None,
        "budget_utilization_pct": _r(total / budget * 100) if has_budget else None,
        "costs_by_category": {k: _r(v) for k, v in sorted(by_category.items(), key=lambda kv: -kv[1])},
        "costs_by_region": {k: _r(v) for k, v in sorted(by_region.items(), key=lambda kv: -kv[1])},
        "billing_period": months,
        "billing_records": len(billing),
        "currency": "INR",
    }


def _match_service(name: str, service_costs: dict) -> str | None:
    if name in service_costs:
        return name
    lowered = name.strip().lower()
    for svc in service_costs:
        if svc.lower() == lowered:
            return svc
    for svc in service_costs:  # "Amazon EC2" vs "EC2"
        if svc.lower() in lowered or lowered in svc.lower():
            return svc
    return None


def make_recommendation_validator(analysis: dict):
    service_costs = analysis["service_costs"]

    def validate(data: dict) -> list[str]:
        errors: list[str] = []
        recs = data["recommendations"]
        titles = set()
        types = set()
        providers_mentioned = set()
        for i, rec in enumerate(recs):
            where = f"recommendations/{i} ({rec['title'][:40]})"
            svc = _match_service(rec["service"], service_costs)
            if svc is None:
                errors.append(f'{where}: service "{rec["service"]}" is not a billed service; '
                              f'use one of {list(service_costs)}')
                continue
            actual = float(service_costs[svc])
            if abs(float(rec["current_cost"]) - actual) > max(1.0, 0.10 * actual):
                errors.append(f"{where}: current_cost {rec['current_cost']} must equal the service cost {actual}")
            if float(rec["potential_savings"]) > actual + 0.01:
                errors.append(f"{where}: potential_savings {rec['potential_savings']} exceeds current_cost {actual}")
            if float(rec["potential_savings"]) <= 0:
                errors.append(f"{where}: potential_savings must be greater than 0")
            key = rec["title"].strip().lower()
            if key in titles:
                errors.append(f"{where}: duplicate title")
            titles.add(key)
            types.add(rec["recommendation_type"])
            for p in rec["cloud_providers"]:
                p_low = p.lower()
                if "google" in p_low or "gcp" in p_low:
                    providers_mentioned.add("gcp")
                elif "azure" in p_low or "microsoft" in p_low:
                    providers_mentioned.add("azure")
                elif "aws" in p_low or "amazon" in p_low:
                    providers_mentioned.add("aws")
        if "open_source" not in types:
            errors.append('add at least one recommendation with recommendation_type "open_source" '
                          "(an open-source / self-hosted alternative to a paid service)")
        if not types & {"free_tier", "alternative_provider"}:
            errors.append('add at least one recommendation with recommendation_type "free_tier" or "alternative_provider"')
        if len(providers_mentioned) < 2:
            errors.append("recommendations must be multi-cloud: cloud_providers across recommendations must "
                          "include at least two of AWS, Azure, GCP")
        return errors

    return validate


def summarize(analysis: dict, recommendations: list[dict]) -> dict:
    total = float(analysis["total_monthly_cost"])
    per_service: dict[str, float] = defaultdict(float)
    for rec in recommendations:
        per_service[rec["service"]] += float(rec["potential_savings"])
    gross = sum(per_service.values())
    # Overlapping recommendations on the same service cannot save more than the service costs.
    capped = sum(min(saving, float(analysis["service_costs"].get(svc, saving)))
                 for svc, saving in per_service.items())
    projected = max(total - capped, 0.0)
    budget = analysis.get("budget")
    return {
        "total_potential_savings": _r(capped),
        "savings_percentage": _r(capped / total * 100) if total else 0,
        "recommendations_count": len(recommendations),
        "high_impact_recommendations": sum(
            1 for r in recommendations if total and float(r["potential_savings"]) >= HIGH_IMPACT_SHARE * total),
        "gross_potential_savings": _r(gross),
        "projected_monthly_cost": _r(projected),
        "projected_within_budget": (projected <= budget) if budget else None,
        "savings_note": ("total_potential_savings caps overlapping recommendations at each service's "
                         "current cost; gross_potential_savings is the uncapped sum."),
    }


def build_report(client: ChatClient, profile: dict, billing: list[dict], *, provider: str | None = None,
                 max_attempts: int = 3, log_dir: Path | None = None, model_name: str | None = None) -> dict:
    """Run analysis + LLM recommendations and assemble the final report."""
    analysis = compute_analysis(profile, billing)
    result = generate_json(
        client,
        recommendation_messages(profile, analysis, billing),
        schema=RECOMMENDATIONS_RESPONSE_SCHEMA,
        stage="recommendations",
        semantic_validator=make_recommendation_validator(analysis),
        normalizer=normalize_recommendations_response,
        max_attempts=max_attempts,
        max_tokens=4000,
        temperature=0.3,
        log_dir=log_dir,
    )

    recommendations = []
    for rec in result.data["recommendations"]:
        svc = _match_service(rec["service"], analysis["service_costs"])
        current = analysis["service_costs"][svc]
        recommendations.append({
            "title": rec["title"].strip(),
            "service": svc,
            "current_cost": current,
            "potential_savings": _r(min(float(rec["potential_savings"]), float(current))),
            "recommendation_type": rec["recommendation_type"],
            "description": rec["description"].strip(),
            "implementation_effort": rec["implementation_effort"],
            "risk_level": rec["risk_level"],
            "steps": [s.strip() for s in rec["steps"]],
            "cloud_providers": rec["cloud_providers"],
        })
    recommendations.sort(key=lambda r: -float(r["potential_savings"]))

    return {
        "project_name": profile["name"],
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "analysis": analysis,
        "recommendations": recommendations,
        "summary": summarize(analysis, recommendations),
        "overall_assessment": (result.data.get("overall_assessment") or "").strip(),
        "metadata": {
            "llm_model": model_name or getattr(client, "model", "unknown"),
            "billing_cloud_provider": provider,
            "recommendation_attempts": result.attempts,
        },
    }
