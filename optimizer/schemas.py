
from __future__ import annotations

EFFORT_LEVELS = ["low", "medium", "high"]

BILLING_CATEGORIES = ["compute", "database", "storage", "networking", "monitoring", "other"]
REQUIRED_CATEGORIES = ["compute", "database", "storage", "networking", "monitoring"]

RECOMMENDATION_TYPES = [
    "right_sizing",
    "reserved_instances",
    "savings_plan",
    "spot_instances",
    "free_tier",
    "open_source",
    "alternative_provider",
    "serverless",
    "autoscaling",
    "storage_tiering",
    "cost_effective_storage",
    "caching",
    "scheduling",
    "optimization",
    "architecture",
]

_NON_EMPTY_STRING = {"type": "string", "minLength": 1}
_NON_NEG_NUMBER = {"type": "number", "minimum": 0}

PROFILE_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "ProjectProfile",
    "type": "object",
    "required": ["name", "budget_inr_per_month", "description", "tech_stack",
                 "non_functional_requirements"],
    "properties": {
        "name": {"type": "string", "minLength": 2, "maxLength": 120},
        "budget_inr_per_month": {"type": ["number", "null"], "minimum": 0},
        "description": {"type": "string", "minLength": 10},
        "tech_stack": {
            "type": "object",
            "minProperties": 1,
            "additionalProperties": {"type": "string"},
        },
        "non_functional_requirements": {"type": "array", "items": _NON_EMPTY_STRING},
        "expected_monthly_users": {"type": ["integer", "null"], "minimum": 0},
    },
}

BILLING_RECORD_SCHEMA = {
    "type": "object",
    "required": ["month", "service", "resource_id", "region", "usage_type",
                 "usage_quantity", "unit", "cost_inr", "desc", "category"],
    "properties": {
        "month": {"type": "string", "pattern": r"^\d{4}-(0[1-9]|1[0-2])$"},
        "service": _NON_EMPTY_STRING,
        "resource_id": _NON_EMPTY_STRING,
        "region": _NON_EMPTY_STRING,
        "usage_type": _NON_EMPTY_STRING,
        "usage_quantity": _NON_NEG_NUMBER,
        "unit": _NON_EMPTY_STRING,
        "cost_inr": _NON_NEG_NUMBER,
        "desc": _NON_EMPTY_STRING,
        "category": {"type": "string", "enum": BILLING_CATEGORIES},
        "cloud_provider": {"type": "string"},
    },
}

BILLING_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "MockBilling",
    "type": "array",
    "minItems": 12,
    "maxItems": 20,
    "items": BILLING_RECORD_SCHEMA,
}

# The model is asked for an object wrapper so that JSON mode (which only
# guarantees objects) can be used; the records are unwrapped afterwards.
BILLING_WRAPPER_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "required": ["records"],
    "properties": {"records": BILLING_SCHEMA},
}

RECOMMENDATION_SCHEMA = {
    "type": "object",
    "required": ["title", "service", "current_cost", "potential_savings",
                 "recommendation_type", "description", "implementation_effort",
                 "risk_level", "steps", "cloud_providers"],
    "properties": {
        "title": {"type": "string", "minLength": 5},
        "service": _NON_EMPTY_STRING,
        "current_cost": _NON_NEG_NUMBER,
        "potential_savings": _NON_NEG_NUMBER,
        "recommendation_type": {"type": "string", "enum": RECOMMENDATION_TYPES},
        "description": {"type": "string", "minLength": 15},
        "implementation_effort": {"type": "string", "enum": EFFORT_LEVELS},
        "risk_level": {"type": "string", "enum": EFFORT_LEVELS},
        "steps": {"type": "array", "minItems": 2, "maxItems": 8, "items": _NON_EMPTY_STRING},
        "cloud_providers": {"type": "array", "minItems": 1, "items": _NON_EMPTY_STRING},
    },
}

RECOMMENDATIONS_RESPONSE_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "required": ["recommendations"],
    "properties": {
        "recommendations": {"type": "array", "minItems": 6, "maxItems": 10,
                            "items": RECOMMENDATION_SCHEMA},
        "overall_assessment": {"type": "string"},
    },
}

REPORT_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "CostOptimizationReport",
    "type": "object",
    "required": ["project_name", "analysis", "recommendations", "summary"],
    "properties": {
        "project_name": _NON_EMPTY_STRING,
        "analysis": {
            "type": "object",
            "required": ["total_monthly_cost", "budget", "budget_variance", "service_costs",
                         "high_cost_services", "is_over_budget"],
            "properties": {
                "total_monthly_cost": _NON_NEG_NUMBER,
                "budget": {"type": ["number", "null"]},
                "budget_variance": {"type": ["number", "null"]},
                "service_costs": {"type": "object", "additionalProperties": _NON_NEG_NUMBER},
                "high_cost_services": {"type": "object", "additionalProperties": _NON_NEG_NUMBER},
                "is_over_budget": {"type": ["boolean", "null"]},
            },
        },
        "recommendations": {"type": "array", "minItems": 6, "maxItems": 10,
                            "items": RECOMMENDATION_SCHEMA},
        "summary": {
            "type": "object",
            "required": ["total_potential_savings", "savings_percentage",
                         "recommendations_count", "high_impact_recommendations"],
            "properties": {
                "total_potential_savings": _NON_NEG_NUMBER,
                "savings_percentage": _NON_NEG_NUMBER,
                "recommendations_count": {"type": "integer", "minimum": 0},
                "high_impact_recommendations": {"type": "integer", "minimum": 0},
            },
        },
    },
}
