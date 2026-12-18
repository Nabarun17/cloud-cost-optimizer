import copy

import pytest

from optimizer import billing_generator
from optimizer.billing_generator import BudgetMissingError, detect_provider, generate_billing, previous_month
from optimizer.cost_analyzer import build_report, compute_analysis
from optimizer.llm_json import LLMResponseError
from optimizer.profile_extractor import DescriptionError, extract_profile, validate_description
from tests.conftest import BILLING_RECORDS, DESCRIPTION, MONTH, PROFILE, RECOMMENDATIONS, FakeChatClient


# ----------------------------------------------------------------- profile

def test_profile_extraction_uses_llm_and_orders_keys():
    client = FakeChatClient([PROFILE])
    result = extract_profile(client, DESCRIPTION)
    assert list(result.data)[:5] == ["name", "budget_inr_per_month", "description", "tech_stack",
                                     "non_functional_requirements"]
    assert result.data["budget_inr_per_month"] == 50000
    assert DESCRIPTION.strip() in client.calls[0][1]["content"]


def test_profile_normalizes_string_budget_and_list_values():
    raw = copy.deepcopy(PROFILE)
    raw["budget_inr_per_month"] = "50,000"
    raw["tech_stack"]["Frontend"] = ["react", "tailwind"]
    result = extract_profile(FakeChatClient([raw]), DESCRIPTION)
    assert result.data["budget_inr_per_month"] == 50000
    assert result.data["tech_stack"]["frontend"] == "react, tailwind"


def test_profile_invalid_llm_output_fails_clearly():
    bad = {"name": "X"}  # missing required fields every time
    with pytest.raises(LLMResponseError, match="profile"):
        extract_profile(FakeChatClient([bad, bad, bad]), DESCRIPTION, max_attempts=3)


def test_profile_null_budget_produces_warning():
    raw = dict(PROFILE, budget_inr_per_month=None)
    result = extract_profile(FakeChatClient([raw]), DESCRIPTION)
    assert result.warnings


@pytest.mark.parametrize("text", ["", "   ", "short", "1234567890 1234567890 12345", "x" * 9000])
def test_description_validation(text):
    with pytest.raises(DescriptionError):
        validate_description(text)


# ----------------------------------------------------------------- billing

def test_billing_generation_valid(monkeypatch):
    monkeypatch.setattr(billing_generator, "previous_month", lambda: MONTH)
    result, provider = generate_billing(FakeChatClient([{"records": BILLING_RECORDS}]), PROFILE)
    assert provider == "aws" and 12 <= len(result.data) <= 20
    assert {r["category"] for r in result.data} >= {"compute", "database", "storage", "networking", "monitoring"}


def test_billing_accepts_bare_array_and_category_synonyms(monkeypatch):
    monkeypatch.setattr(billing_generator, "previous_month", lambda: MONTH)
    records = copy.deepcopy(BILLING_RECORDS)
    for r in records:
        if r["category"] == "networking":
            r["category"] = "Network"
        r["cost_inr"] = str(r["cost_inr"])
    result, _ = generate_billing(FakeChatClient([records]), PROFILE)
    assert all(isinstance(r["cost_inr"], (int, float)) for r in result.data)


def test_billing_retries_when_category_missing_or_over_budget(monkeypatch):
    monkeypatch.setattr(billing_generator, "previous_month", lambda: MONTH)
    no_monitoring = [r for r in BILLING_RECORDS if r["category"] != "monitoring"]
    too_expensive = [dict(r, cost_inr=r["cost_inr"] * 3) for r in BILLING_RECORDS]
    client = FakeChatClient([{"records": no_monitoring}, {"records": too_expensive}, {"records": BILLING_RECORDS}])
    result, _ = generate_billing(client, PROFILE)
    assert result.attempts == 3
    assert "monitoring" in client.calls[1][-1]["content"]
    assert "must be between" in client.calls[2][-1]["content"]


def test_billing_rejects_too_few_records(monkeypatch):
    monkeypatch.setattr(billing_generator, "previous_month", lambda: MONTH)
    few = BILLING_RECORDS[:5]
    with pytest.raises(LLMResponseError):
        generate_billing(FakeChatClient([{"records": few}] * 3), PROFILE)


def test_billing_requires_budget():
    with pytest.raises(BudgetMissingError):
        generate_billing(FakeChatClient([]), dict(PROFILE, budget_inr_per_month=None))


@pytest.mark.parametrize("hosting,expected", [("aws", "aws"), ("Microsoft Azure", "azure"),
                                              ("Google Cloud Run", "gcp"), ("on-prem", "aws")])
def test_detect_provider(hosting, expected):
    profile = dict(PROFILE, tech_stack={"backend": "python", "hosting": hosting})
    assert detect_provider(profile) == expected
    assert detect_provider(profile, "gcp") == "gcp"


def test_provider_specific_prompt(monkeypatch):
    monkeypatch.setattr(billing_generator, "previous_month", lambda: MONTH)
    client = FakeChatClient([{"records": BILLING_RECORDS}])
    generate_billing(client, PROFILE, provider="azure")
    prompt = client.calls[0][1]["content"]
    assert "Microsoft Azure" in prompt and "centralindia" in prompt


def test_previous_month():
    from datetime import date
    assert previous_month(date(2026, 1, 15)) == "2025-12"
    assert previous_month(date(2026, 7, 1)) == "2026-06"


# ----------------------------------------------------------------- analysis & recommendations

def test_compute_analysis_numbers():
    a = compute_analysis(PROFILE, BILLING_RECORDS)
    assert a["total_monthly_cost"] == 44650
    assert a["service_costs"]["EC2"] == 15500
    assert a["budget_variance"] == 44650 - 50000
    assert a["is_over_budget"] is False
    assert "EC2" in a["high_cost_services"] and "RDS" in a["high_cost_services"]
    assert sum(a["service_costs"].values()) == a["total_monthly_cost"]


def test_compute_analysis_multi_month_average():
    two_months = BILLING_RECORDS + [dict(r, month="2026-10") for r in BILLING_RECORDS]
    a = compute_analysis(PROFILE, two_months)
    assert a["total_monthly_cost"] == 44650 and a["billing_period"] == ["2026-10", "2026-11"]


def test_build_report_structure_and_summary():
    report = build_report(FakeChatClient([RECOMMENDATIONS]), PROFILE, BILLING_RECORDS, provider="aws")
    assert report["project_name"] == "Food Delivery App"
    assert 6 <= len(report["recommendations"]) <= 10
    savings = [r["potential_savings"] for r in report["recommendations"]]
    assert savings == sorted(savings, reverse=True)
    s = report["summary"]
    # RDS savings 4200+3000=7200 < 13900 so no cap; total = sum of all savings
    assert s["total_potential_savings"] == 4500 + 4200 + 3000 + 1500 + 500 + 400 + 2500
    assert s["projected_monthly_cost"] == 44650 - s["total_potential_savings"]
    assert s["recommendations_count"] == 7
    assert s["high_impact_recommendations"] == 1  # only the 4500 saving is >= 10% of 44650
    assert report["overall_assessment"]


def test_recommendations_retry_on_bad_numbers_and_missing_open_source():
    bad = copy.deepcopy(RECOMMENDATIONS)
    bad["recommendations"][0]["potential_savings"] = 999999        # exceeds current cost
    no_oss = copy.deepcopy(RECOMMENDATIONS)
    for r in no_oss["recommendations"]:
        if r["recommendation_type"] == "open_source":
            r["recommendation_type"] = "optimization"
    client = FakeChatClient([bad, no_oss, RECOMMENDATIONS])
    report = build_report(client, PROFILE, BILLING_RECORDS)
    assert report["metadata"]["recommendation_attempts"] == 3
    assert "exceeds current_cost" in client.calls[1][-1]["content"]
    assert "open_source" in client.calls[2][-1]["content"]


def test_recommendations_reject_unknown_service():
    bad = copy.deepcopy(RECOMMENDATIONS)
    bad["recommendations"][0]["service"] = "Kubernetes"
    with pytest.raises(LLMResponseError, match="not a billed service"):
        build_report(FakeChatClient([bad] * 3), PROFILE, BILLING_RECORDS)


def test_recommendation_enum_normalization_and_service_matching():
    data = copy.deepcopy(RECOMMENDATIONS)
    data["recommendations"][0]["recommendation_type"] = "Reserved Instances"
    data["recommendations"][0]["service"] = "amazon ec2"
    data["recommendations"][1]["risk_level"] = "Moderate"
    data["recommendations"][4]["recommendation_type"] = "cost-effective_storage"
    report = build_report(FakeChatClient([data]), PROFILE, BILLING_RECORDS)
    rec = next(r for r in report["recommendations"] if r["title"].startswith("Buy 1-year"))
    assert rec["recommendation_type"] == "reserved_instances" and rec["service"] == "EC2"
