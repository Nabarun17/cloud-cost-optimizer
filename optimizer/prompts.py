
from __future__ import annotations

import json

from .schemas import BILLING_CATEGORIES, RECOMMENDATION_TYPES

SYSTEM_JSON = (
    "You are a precise backend service that only ever responds with a single valid JSON value. "
    "Never include markdown, code fences, explanations or any text outside the JSON."
)

# --------------------------------------------------------------------------- profile

PROFILE_PROMPT = """Extract a structured project profile from the project description below.

Return ONE JSON object with exactly these keys:
- "name": short, human-friendly project name (title case, max 8 words). Invent a fitting one if none is given.
- "budget_inr_per_month": monthly cloud budget in Indian Rupees as a plain number.
    * "50k" means 50000, "1.5 lakh" means 150000, "Rs 3,000" means 3000.
    * If the budget is given in another currency, convert it to INR (1 USD = 83 INR, 1 EUR = 90 INR, 1 GBP = 105 INR).
    * If the budget is yearly, divide by 12. If no budget is mentioned at all, use null.
- "description": 1-2 sentence neutral summary of what is being built and for whom (include scale, e.g. user counts, if stated).
- "tech_stack": object mapping a lowercase role to the technology, using only technologies that are mentioned or clearly implied.
    Typical roles: "frontend", "backend", "database", "cache", "storage", "proxy", "hosting", "queue", "monitoring", "analytics", "cdn", "auth", "ml".
    Values are short lowercase strings (e.g. "react", "nodejs", "postgresql", "aws").
- "non_functional_requirements": array of short strings (e.g. "Scalability", "High availability", "Cost efficiency"). Use [] if none are stated or clearly implied.
- "expected_monthly_users": integer if a user count/traffic level is stated, otherwise null.

Example output for "Hi, I want to build a market analysis tool for e-commerce using React, Node.js and MongoDB on AWS behind Nginx. Budget 3000 per month.":
{{"name": "Ecommerce Market Analysis Tool", "budget_inr_per_month": 3000, "description": "A market analysis tool that tracks the highest-selling e-commerce products each month.", "tech_stack": {{"frontend": "react", "backend": "nodejs", "database": "mongodb", "proxy": "nginx", "hosting": "aws"}}, "non_functional_requirements": [], "expected_monthly_users": null}}

PROJECT DESCRIPTION:
\"\"\"
{description}
\"\"\"

Respond with the JSON object only."""


def profile_messages(description: str) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_JSON},
        {"role": "user", "content": PROFILE_PROMPT.format(description=description.strip())},
    ]


# --------------------------------------------------------------------------- billing

PROVIDER_HINTS = {
    "aws": {
        "label": "AWS",
        "regions": "ap-south-1 (Mumbai), ap-south-2 (Hyderabad)",
        "services": ("EC2, Lambda, ECS/Fargate (compute); RDS, Aurora, DynamoDB, DocumentDB (database); "
                     "S3, EBS (storage); CloudFront, Elastic Load Balancing, Data Transfer, Route 53, NAT Gateway (networking); "
                     "CloudWatch, X-Ray (monitoring); SES, SQS, Cognito (other)"),
        "resource_ids": "i-<name>-01, db-<name>, <name>-bucket, arn-style or short ids",
    },
    "azure": {
        "label": "Microsoft Azure",
        "regions": "centralindia (Pune), southindia (Chennai)",
        "services": ("Virtual Machines, App Service, Azure Functions, AKS (compute); Azure Database for PostgreSQL/MySQL, "
                     "Azure SQL Database, Cosmos DB (database); Blob Storage, Managed Disks (storage); Azure Front Door, "
                     "Azure CDN, Load Balancer, Bandwidth, Azure DNS (networking); Azure Monitor, Log Analytics, "
                     "Application Insights (monitoring); Azure Cache for Redis, Service Bus (other)"),
        "resource_ids": "/subscriptions/.../resourceGroups/<rg>/... or short names like vm-<name>-01",
    },
    "gcp": {
        "label": "Google Cloud Platform",
        "regions": "asia-south1 (Mumbai), asia-south2 (Delhi)",
        "services": ("Compute Engine, Cloud Run, Cloud Functions, GKE (compute); Cloud SQL, Firestore, AlloyDB (database); "
                     "Cloud Storage, Persistent Disk (storage); Cloud CDN, Cloud Load Balancing, Network Egress, Cloud DNS "
                     "(networking); Cloud Monitoring, Cloud Logging (monitoring); Memorystore, Pub/Sub (other)"),
        "resource_ids": "projects/<project>/instances/<name> or short names like gce-<name>-01",
    },
}

BILLING_PROMPT = """You generate realistic synthetic monthly cloud billing data for cost-analysis testing.

PROJECT PROFILE:
{profile_json}

TARGET CLOUD: {provider_label}
- Use real {provider_label} service names, e.g. {services}.
- Use realistic {provider_label} regions in India: {regions}.
- resource_id style: {resource_ids}.
- Map each technology in tech_stack to the service that would really host it (e.g. a self-managed database on a VM is compute + block storage; a managed database is a database service).

REQUIREMENTS:
1. Produce between 14 and 18 line items (never fewer than 12, never more than 20) for the single billing month "{month}".
2. Every one of these categories must appear at least once: compute, database, storage, networking, monitoring. "other" is optional.
3. Each line item is an object with exactly these keys:
   "month" (string "{month}"), "service" (string), "resource_id" (string), "region" (string),
   "usage_type" (string, e.g. "Linux on-demand t3.medium", "Storage GB-month", "Data transfer out"),
   "usage_quantity" (number), "unit" (string, e.g. "hours", "GB-month", "GB", "requests", "million requests"),
   "cost_inr" (number, cost in INR for this line), "desc" (short description of what the resource is for),
   "category" (one of {categories}), "cloud_provider" (string "{provider_label}").
4. Costs must be consistent with usage and realistic {provider_label} India pricing converted to INR (1 USD = 83 INR). A full month of an always-on instance is about 730 hours.
5. BUDGET AWARENESS: the monthly budget is {budget_text}. The SUM of all cost_inr values must be between {low} and {high} INR (aim for about {target} INR), so that the bill is realistic for this budget and leaves room for optimisation. Size the resources so they genuinely fit this budget; tiny budgets mean small instances and few resources.
6. Include some realistic inefficiencies that a cost optimiser could find (e.g. an over-provisioned or idle instance, on-demand pricing for steady workloads, logs kept too long, non-tiered storage).

Return ONE JSON object of the form {{"records": [ ...line items... ]}} and nothing else."""


def budget_band(budget: float | None) -> tuple[int, int, int]:
    """Acceptable (low, high, target) monthly totals for synthetic billing."""
    if not budget or budget <= 0:
        return 0, 0, 0
    return int(budget * 0.6), int(budget * 1.35), int(budget * 0.95)


def billing_messages(profile: dict, provider: str, month: str, budget_for_billing: float) -> list[dict]:
    hints = PROVIDER_HINTS[provider]
    low, high, target = budget_band(budget_for_billing)
    budget_text = f"{budget_for_billing:,.0f} INR per month"
    prompt = BILLING_PROMPT.format(
        profile_json=json.dumps(profile, indent=2, ensure_ascii=False),
        provider_label=hints["label"],
        services=hints["services"],
        regions=hints["regions"],
        resource_ids=hints["resource_ids"],
        month=month,
        categories=", ".join(f'"{c}"' for c in BILLING_CATEGORIES),
        budget_text=budget_text,
        low=low, high=high, target=target,
    )
    return [{"role": "system", "content": SYSTEM_JSON}, {"role": "user", "content": prompt}]


# --------------------------------------------------------------------------- recommendations

RECOMMENDATION_PROMPT = """You are a senior FinOps / cloud cost optimisation consultant. Analyse this project's monthly cloud bill and produce actionable cost optimisation recommendations.

PROJECT PROFILE:
{profile_json}

COMPUTED COST ANALYSIS (authoritative numbers, INR per month):
{analysis_json}

BILLING LINE ITEMS:
{billing_json}

RULES:
1. Produce between 6 and 10 recommendations, ordered from highest to lowest potential_savings.
2. "service" must be exactly one of these billed service names: {service_names}.
3. "current_cost" must equal that service's cost in service_costs above.
4. "potential_savings" must be a realistic monthly INR amount and must NOT exceed current_cost. Be conservative and specific (e.g. "reserved instances save ~30-40%%" ).
5. Recommendations MUST be multi-cloud:
   - include at least one recommendation that replaces a paid managed service with an open-source / self-hosted alternative (recommendation_type "open_source", cloud_providers may include "Open Source"),
   - include at least one free-tier or alternative-provider option ("free_tier" or "alternative_provider"),
   - across all recommendations, mention equivalent options on at least two of AWS, Azure and GCP.
6. Cover different services and techniques (right-sizing, commitments/reserved, spot/preemptible, storage tiering, caching/CDN, scheduling, log retention, serverless, ...). Avoid duplicates.
7. Respect the non-functional requirements: do not recommend changes that would break them; reflect real risk in "risk_level".
8. Each recommendation is an object with exactly these keys:
   "title" (string), "service" (string), "current_cost" (number), "potential_savings" (number),
   "recommendation_type" (one of {rec_types}),
   "description" (1-3 sentences explaining what to change and why it saves money),
   "implementation_effort" ("low" | "medium" | "high"), "risk_level" ("low" | "medium" | "high"),
   "steps" (array of 3-5 concrete implementation steps),
   "cloud_providers" (array, e.g. ["AWS", "Azure", "GCP"], ["Open Source"], ["DigitalOcean"]).
9. Also include "overall_assessment": 2-3 sentences summarising the cost situation versus the budget and the top priorities.

Return ONE JSON object of the form {{"recommendations": [...], "overall_assessment": "..."}} and nothing else."""


def recommendation_messages(profile: dict, analysis: dict, billing: list[dict]) -> list[dict]:
    compact_billing = [
        {k: r.get(k) for k in ("service", "category", "usage_type", "usage_quantity", "unit", "cost_inr", "desc")}
        for r in billing
    ]
    prompt = RECOMMENDATION_PROMPT.format(
        profile_json=json.dumps(profile, indent=2, ensure_ascii=False),
        analysis_json=json.dumps({
            "total_monthly_cost": analysis["total_monthly_cost"],
            "budget": analysis["budget"],
            "budget_variance": analysis["budget_variance"],
            "is_over_budget": analysis["is_over_budget"],
            "service_costs": analysis["service_costs"],
            "high_cost_services": analysis["high_cost_services"],
            "costs_by_category": analysis.get("costs_by_category", {}),
        }, indent=2),
        billing_json=json.dumps(compact_billing, ensure_ascii=False),
        service_names=", ".join(f'"{s}"' for s in analysis["service_costs"]),
        rec_types=", ".join(f'"{t}"' for t in RECOMMENDATION_TYPES),
    )
    # The literal %% above is only for readability in the template.
    prompt = prompt.replace("%%", "%")
    return [{"role": "system", "content": SYSTEM_JSON}, {"role": "user", "content": prompt}]
