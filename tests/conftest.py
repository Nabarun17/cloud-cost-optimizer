
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from optimizer.config import Settings  # noqa: E402


class FakeChatClient:
    model = "fake/test-model"

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls: list[list[dict]] = []

    def chat(self, messages, *, temperature=None, max_tokens=2048, json_mode=None):
        self.calls.append(messages)
        if not self.replies:
            raise AssertionError("FakeChatClient ran out of scripted replies")
        reply = self.replies.pop(0)
        return reply if isinstance(reply, str) else json.dumps(reply)


DESCRIPTION = (
    "We are building a food delivery app for 10,000 users per month.\n"
    "Budget: Rs 50,000 per month.\n"
    "Tech stack: Node.js backend, PostgreSQL database, object storage for images, monitoring, "
    "and basic analytics. Hosted on AWS.\n"
    "Non-functional requirements: scalability, cost efficiency, uptime monitoring."
)

PROFILE = {
    "name": "Food Delivery App",
    "budget_inr_per_month": 50000,
    "description": "A scalable food delivery platform serving about 10,000 monthly users.",
    "tech_stack": {"backend": "nodejs", "database": "postgresql", "storage": "object storage",
                   "monitoring": "basic uptime monitoring", "analytics": "basic analytics", "hosting": "aws"},
    "non_functional_requirements": ["Scalability", "Cost efficiency", "Uptime monitoring"],
    "expected_monthly_users": 10000,
}

MONTH = "2026-11"


def _rec(service, rid, usage_type, qty, unit, cost, desc, category):
    return {"month": MONTH, "service": service, "resource_id": rid, "region": "ap-south-1",
            "usage_type": usage_type, "usage_quantity": qty, "unit": unit, "cost_inr": cost,
            "desc": desc, "category": category, "cloud_provider": "AWS"}


BILLING_RECORDS = [
    _rec("EC2", "i-api-01", "Linux on-demand t3.large", 730, "hours", 6200, "Node.js API server 1", "compute"),
    _rec("EC2", "i-api-02", "Linux on-demand t3.large", 730, "hours", 6200, "Node.js API server 2", "compute"),
    _rec("EC2", "i-worker-01", "Linux on-demand t3.medium", 730, "hours", 3100, "Order worker (mostly idle)", "compute"),
    _rec("Lambda", "fn-notify", "Requests", 3.2, "million requests", 900, "Push notifications", "compute"),
    _rec("RDS", "db-postgres-main", "db.m5.large Multi-AZ", 730, "hours", 11800, "PostgreSQL primary", "database"),
    _rec("RDS", "db-postgres-main", "Provisioned storage gp2", 200, "GB-month", 2100, "DB storage", "database"),
    _rec("S3", "food-images-bucket", "Standard storage", 600, "GB-month", 1150, "Menu images", "storage"),
    _rec("S3", "food-images-bucket", "PUT/GET requests", 12, "million requests", 600, "Image requests", "storage"),
    _rec("EBS", "vol-api", "gp2 volumes", 300, "GB-month", 2000, "API server volumes", "storage"),
    _rec("CloudFront", "cdn-images", "Data transfer out", 900, "GB", 3700, "Image CDN", "networking"),
    _rec("Elastic Load Balancing", "alb-api", "ALB hours + LCU", 730, "hours", 2100, "API load balancer", "networking"),
    _rec("Data Transfer", "egress", "Inter-AZ transfer", 400, "GB", 700, "Cross-AZ traffic", "networking"),
    _rec("Route 53", "zone-main", "Hosted zone + queries", 5, "million queries", 250, "DNS", "networking"),
    _rec("CloudWatch", "logs-all", "Log ingestion + storage", 150, "GB", 2300, "Logs kept forever", "monitoring"),
    _rec("CloudWatch", "metrics", "Custom metrics", 120, "metrics", 900, "Custom metrics", "monitoring"),
    _rec("SES", "ses-main", "Emails sent", 80000, "emails", 650, "Order emails", "other"),
]  # total = 44650


def service_cost(service):
    return sum(r["cost_inr"] for r in BILLING_RECORDS if r["service"] == service)


def _r(title, service, savings, rtype, providers, effort="low", risk="low"):
    return {"title": title, "service": service, "current_cost": service_cost(service),
            "potential_savings": savings, "recommendation_type": rtype,
            "description": f"{title} to reduce the monthly cost of {service} without hurting reliability.",
            "implementation_effort": effort, "risk_level": risk,
            "steps": ["Analyse current usage", "Apply the change in staging", "Roll out and monitor"],
            "cloud_providers": providers}


RECOMMENDATIONS = {
    "recommendations": [
        _r("Buy 1-year reserved instances for API servers", "EC2", 4500, "reserved_instances", ["AWS", "Azure", "GCP"]),
        _r("Right-size RDS and use a single-AZ replica for dev", "RDS", 4200, "right_sizing", ["AWS", "Azure", "GCP"], "medium", "medium"),
        _r("Self-host PostgreSQL on a reserved VM", "RDS", 3000, "open_source", ["Open Source", "AWS"], "high", "medium"),
        _r("Shorten CloudWatch log retention / use Grafana Loki", "CloudWatch", 1500, "open_source", ["Open Source", "AWS"]),
        _r("Move cold images to S3 Infrequent Access", "S3", 500, "storage_tiering", ["AWS", "GCP"]),
        _r("Switch EBS gp2 to gp3", "EBS", 400, "optimization", ["AWS"]),
        _r("Use Cloudflare free CDN tier", "CloudFront", 2500, "free_tier", ["Cloudflare", "AWS"], "medium", "low"),
    ],
    "overall_assessment": "The bill is within budget but compute and database dominate spend.",
}


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(api_token="test-token", output_dir=tmp_path / "out", max_llm_attempts=3,
                    model="fake/test-model")


@pytest.fixture
def happy_replies():
    return [PROFILE, {"records": BILLING_RECORDS}, RECOMMENDATIONS]
