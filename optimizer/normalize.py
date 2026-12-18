
from __future__ import annotations

import re
from typing import Any

from .schemas import BILLING_CATEGORIES, RECOMMENDATION_TYPES

_NUMBER_RE = re.compile(r"^[-+]?\d+(\.\d+)?$")


def to_number(value: Any) -> Any:
    """Convert clean numeric strings such as "1,200" or "₹ 900" to numbers."""
    if isinstance(value, bool) or not isinstance(value, str):
        return value
    cleaned = value.strip().replace(",", "").replace("₹", "").replace("INR", "").replace("Rs.", "").strip()
    if _NUMBER_RE.match(cleaned):
        number = float(cleaned)
        return int(number) if number.is_integer() else number
    return value


def canonical_token(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    return re.sub(r"[\s\-/]+", "_", value.strip().lower())


# ------------------------------------------------------------------ profile

def normalize_profile(data: Any) -> Any:
    if not isinstance(data, dict):
        return data
    data = dict(data)
    if "budget_inr_per_month" in data:
        data["budget_inr_per_month"] = to_number(data["budget_inr_per_month"])
    if "expected_monthly_users" in data:
        users = to_number(data["expected_monthly_users"])
        if isinstance(users, float) and users.is_integer():
            users = int(users)
        data["expected_monthly_users"] = users
    stack = data.get("tech_stack")
    if isinstance(stack, dict):
        fixed = {}
        for key, val in stack.items():
            if isinstance(val, list) and all(isinstance(v, str) for v in val):
                val = ", ".join(val)
            fixed[str(key).strip().lower().replace(" ", "_")] = val
        data["tech_stack"] = fixed
    nfr = data.get("non_functional_requirements")
    if isinstance(nfr, str):
        data["non_functional_requirements"] = [nfr] if nfr.strip() else []
    return data


# ------------------------------------------------------------------ billing

_CATEGORY_SYNONYMS = {
    "network": "networking", "networks": "networking", "cdn": "networking", "dns": "networking",
    "data_transfer": "networking", "bandwidth": "networking", "load_balancing": "networking",
    "db": "database", "databases": "database", "cache": "database",
    "observability": "monitoring", "logging": "monitoring", "logs": "monitoring", "metrics": "monitoring",
    "object_storage": "storage", "block_storage": "storage",
    "computing": "compute", "serverless": "compute", "containers": "compute",
    "messaging": "other", "security": "other", "analytics": "other", "email": "other",
}


def normalize_billing_record(record: Any) -> Any:
    if not isinstance(record, dict):
        return record
    record = dict(record)
    for key in ("usage_quantity", "cost_inr"):
        if key in record:
            record[key] = to_number(record[key])
    cat = canonical_token(record.get("category"))
    if isinstance(cat, str):
        cat = _CATEGORY_SYNONYMS.get(cat, cat)
        record["category"] = cat if cat in BILLING_CATEGORIES else record["category"]
    if isinstance(record.get("month"), str):
        record["month"] = record["month"].strip()[:7]
    return record


def normalize_billing_wrapper(data: Any) -> Any:
    # Accept a bare array too (models sometimes ignore the wrapper instruction).
    if isinstance(data, list):
        data = {"records": data}
    if isinstance(data, dict):
        records = data.get("records")
        if records is None:
            # e.g. {"billing": [...]} or {"line_items": [...]}
            lists = [v for v in data.values() if isinstance(v, list)]
            if len(lists) == 1:
                records = lists[0]
        if isinstance(records, list):
            data = {**data, "records": [normalize_billing_record(r) for r in records]}
    return data


# ------------------------------------------------------------------ recommendations

_REC_TYPE_SYNONYMS = {
    "rightsizing": "right_sizing", "right_size": "right_sizing", "downsizing": "right_sizing",
    "reserved": "reserved_instances", "reserved_instance": "reserved_instances",
    "committed_use": "reserved_instances", "committed_use_discount": "reserved_instances",
    "commitment": "reserved_instances", "savings_plans": "savings_plan",
    "spot": "spot_instances", "spot_instance": "spot_instances", "preemptible": "spot_instances",
    "opensource": "open_source", "self_hosted": "open_source", "open_source_alternative": "open_source",
    "alternative": "alternative_provider", "alternative_cloud": "alternative_provider",
    "provider_switch": "alternative_provider", "migration": "alternative_provider",
    "freetier": "free_tier", "auto_scaling": "autoscaling", "scaling": "autoscaling",
    "storage": "storage_tiering", "storage_optimization": "storage_tiering", "lifecycle": "storage_tiering",
    "cost_effective_storage": "cost_effective_storage", "cdn": "caching", "cache": "caching",
    "schedule": "scheduling", "log_retention": "optimization", "configuration": "optimization",
    "general": "optimization", "architectural": "architecture",
}

_LEVEL_SYNONYMS = {"med": "medium", "moderate": "medium", "mid": "medium", "very_low": "low",
                   "minimal": "low", "very_high": "high", "significant": "high"}


def normalize_recommendation(rec: Any) -> Any:
    if not isinstance(rec, dict):
        return rec
    rec = dict(rec)
    for key in ("current_cost", "potential_savings"):
        if key in rec:
            rec[key] = to_number(rec[key])
    rtype = canonical_token(rec.get("recommendation_type"))
    if isinstance(rtype, str):
        rtype = _REC_TYPE_SYNONYMS.get(rtype, rtype)
        if rtype in RECOMMENDATION_TYPES:
            rec["recommendation_type"] = rtype
    for key in ("implementation_effort", "risk_level"):
        level = canonical_token(rec.get(key))
        if isinstance(level, str):
            level = _LEVEL_SYNONYMS.get(level, level)
            if level in ("low", "medium", "high"):
                rec[key] = level
    if isinstance(rec.get("cloud_providers"), str):
        rec["cloud_providers"] = [p.strip() for p in rec["cloud_providers"].split(",") if p.strip()]
    return rec


def normalize_recommendations_response(data: Any) -> Any:
    if isinstance(data, list):
        data = {"recommendations": data}
    if isinstance(data, dict) and isinstance(data.get("recommendations"), list):
        data = {**data, "recommendations": [normalize_recommendation(r) for r in data["recommendations"]]}
    return data
