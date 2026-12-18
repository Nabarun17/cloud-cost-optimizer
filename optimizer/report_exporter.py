
from __future__ import annotations

import html
import shutil
from pathlib import Path

from .storage import (BILLING_FILE, DESCRIPTION_FILE, HTML_REPORT_FILE, MARKDOWN_REPORT_FILE,
                      PROFILE_FILE, REPORT_FILE, Workspace, write_text)

EXPORT_FORMATS = ("json", "html", "markdown")


def inr(value) -> str:
    if value is None:
        return "n/a"
    return f"INR {float(value):,.0f}"


def _e(value) -> str:
    return html.escape(str(value), quote=True)


_CSS = """
:root{--ink:#1d2330;--muted:#5d6575;--line:#e3e6ec;--bg:#f6f7f9;--card:#fff;--accent:#2b5fd9;
--good:#1a7f4b;--bad:#b42318;--warn:#a15c07}
*{box-sizing:border-box}body{margin:0;font:15px/1.55 "Segoe UI",system-ui,-apple-system,Arial,sans-serif;
color:var(--ink);background:var(--bg)}main{max-width:1040px;margin:0 auto;padding:32px 20px 60px}
h1{font-size:28px;margin:0 0 4px}h2{font-size:19px;margin:36px 0 12px}.muted{color:var(--muted)}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-top:20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.card .label{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}
.card .value{font-size:22px;font-weight:600;margin-top:4px}.bad{color:var(--bad)}.good{color:var(--good)}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th,td{text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);background:#fafbfc}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.bar{height:8px;border-radius:4px;background:var(--accent);min-width:2px}
.rec{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin-bottom:12px}
.rec h3{margin:0 0 6px;font-size:16px}.tags span{display:inline-block;font-size:12px;padding:2px 8px;border-radius:999px;
background:#eef2fb;color:#2a3f73;margin:0 6px 6px 0}.tags span.low{background:#e7f5ee;color:var(--good)}
.tags span.medium{background:#fdf3e3;color:var(--warn)}.tags span.high{background:#fdecea;color:var(--bad)}
.rec ol{margin:8px 0 0;padding-left:20px}.assessment{background:var(--card);border-left:4px solid var(--accent);
padding:12px 16px;border-radius:6px}footer{margin-top:40px;font-size:12px;color:var(--muted)}
@media print{body{background:#fff}.card,.rec,table{break-inside:avoid}}
"""


def render_html(report: dict, profile: dict | None = None) -> str:
    a = report["analysis"]
    s = report["summary"]
    total = float(a["total_monthly_cost"]) or 1.0
    over = a.get("is_over_budget")
    variance = a.get("budget_variance")
    var_class = "bad" if over else "good"
    var_text = "n/a" if variance is None else (f"+{inr(variance)} over" if variance > 0 else f"{inr(abs(variance))} under")

    rows = []
    largest = max((float(c) for c in a["service_costs"].values()), default=1.0) or 1.0
    for svc, cost in a["service_costs"].items():
        pct = float(cost) / total * 100
        bar = float(cost) / largest * 100
        flag = " &#9888;" if svc in a.get("high_cost_services", {}) else ""
        rows.append(f"<tr><td>{_e(svc)}{flag}</td><td class='num'>{inr(cost)}</td><td class='num'>{pct:.1f}%</td>"
                    f"<td style='width:40%'><div class='bar' style='width:{bar:.1f}%'></div></td></tr>")

    cat_rows = "".join(
        f"<tr><td>{_e(cat.title())}</td><td class='num'>{inr(cost)}</td><td class='num'>{float(cost)/total*100:.1f}%</td></tr>"
        for cat, cost in a.get("costs_by_category", {}).items())

    recs = []
    for i, r in enumerate(report["recommendations"], 1):
        steps = "".join(f"<li>{_e(step)}</li>" for step in r["steps"])
        providers = ", ".join(_e(p) for p in r["cloud_providers"])
        recs.append(f"""
<div class="rec"><h3>{i}. {_e(r['title'])}</h3>
<div class="tags"><span>{_e(r['service'])}</span><span>{_e(r['recommendation_type'].replace('_', ' '))}</span>
<span class="{_e(r['implementation_effort'])}">effort: {_e(r['implementation_effort'])}</span>
<span class="{_e(r['risk_level'])}">risk: {_e(r['risk_level'])}</span></div>
<p>{_e(r['description'])}</p>
<p><strong>Current:</strong> {inr(r['current_cost'])} &nbsp;|&nbsp; <strong>Potential savings:</strong>
<span class="good">{inr(r['potential_savings'])}/month</span> &nbsp;|&nbsp; <strong>Providers:</strong> {providers}</p>
<ol>{steps}</ol></div>""")

    profile_html = ""
    if profile:
        stack = ", ".join(f"{_e(k)}: {_e(v)}" for k, v in profile.get("tech_stack", {}).items())
        nfr = ", ".join(_e(n) for n in profile.get("non_functional_requirements", [])) or "none stated"
        profile_html = f"""<h2>Project profile</h2><table>
<tr><th>Description</th><td>{_e(profile.get('description', ''))}</td></tr>
<tr><th>Tech stack</th><td>{stack}</td></tr><tr><th>Non-functional requirements</th><td>{nfr}</td></tr></table>"""

    assessment = report.get("overall_assessment")
    assessment_html = f"<h2>Overall assessment</h2><div class='assessment'>{_e(assessment)}</div>" if assessment else ""
    meta = report.get("metadata", {})
    projected = s.get("projected_monthly_cost")

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cost Optimization Report - {_e(report['project_name'])}</title><style>{_CSS}</style></head>
<body><main>
<h1>{_e(report['project_name'])}</h1>
<div class="muted">Cloud cost optimization report &middot; billing period {_e(', '.join(a.get('billing_period', [])))}
&middot; generated {_e(report.get('generated_at', ''))}</div>
<div class="cards">
<div class="card"><div class="label">Monthly cost</div><div class="value">{inr(a['total_monthly_cost'])}</div></div>
<div class="card"><div class="label">Budget</div><div class="value">{inr(a.get('budget'))}</div></div>
<div class="card"><div class="label">Budget variance</div><div class="value {var_class}">{var_text}</div></div>
<div class="card"><div class="label">Potential savings</div><div class="value good">{inr(s['total_potential_savings'])}
<span class="muted" style="font-size:14px">({s['savings_percentage']}%)</span></div></div>
<div class="card"><div class="label">Projected cost</div><div class="value">{inr(projected)}</div></div>
</div>
{assessment_html}
{profile_html}
<h2>Cost by service</h2>
<table><tr><th>Service</th><th class="num">Monthly cost</th><th class="num">Share</th><th></th></tr>{''.join(rows)}</table>
<p class="muted">&#9888; = high-cost service (&ge; 15% of the monthly bill)</p>
<h2>Cost by category</h2>
<table><tr><th>Category</th><th class="num">Monthly cost</th><th class="num">Share</th></tr>{cat_rows}</table>
<h2>Recommendations ({s['recommendations_count']}, {s['high_impact_recommendations']} high impact)</h2>
{''.join(recs)}
<p class="muted">{_e(s.get('savings_note', ''))}</p>
<footer>Generated by AI-Powered Cloud Cost Optimizer &middot; model: {_e(meta.get('llm_model', 'n/a'))}
&middot; billing format: {_e(str(meta.get('billing_cloud_provider', 'n/a')).upper())}. Billing data is synthetic.</footer>
</main></body></html>
"""


def render_markdown(report: dict) -> str:
    a = report["analysis"]
    s = report["summary"]
    lines = [f"# Cost Optimization Report: {report['project_name']}", "",
             f"*Billing period:* {', '.join(a.get('billing_period', []))}  ",
             f"*Generated:* {report.get('generated_at', '')}", "",
             "## Summary", "",
             "| Metric | Value |", "|---|---|",
             f"| Total monthly cost | {inr(a['total_monthly_cost'])} |",
             f"| Budget | {inr(a.get('budget'))} |",
             f"| Budget variance | {inr(a.get('budget_variance'))} |",
             f"| Over budget | {a.get('is_over_budget')} |",
             f"| Potential savings | {inr(s['total_potential_savings'])} ({s['savings_percentage']}%) |",
             f"| Projected monthly cost | {inr(s.get('projected_monthly_cost'))} |", ""]
    if report.get("overall_assessment"):
        lines += ["## Overall assessment", "", report["overall_assessment"], ""]
    lines += ["## Cost by service", "", "| Service | Monthly cost |", "|---|---:|"]
    lines += [f"| {svc} | {inr(cost)} |" for svc, cost in a["service_costs"].items()]
    lines += ["", "## Recommendations", ""]
    for i, r in enumerate(report["recommendations"], 1):
        lines += [f"### {i}. {r['title']}", "",
                  f"- **Service:** {r['service']}  |  **Type:** {r['recommendation_type']}",
                  f"- **Current cost:** {inr(r['current_cost'])}  |  **Potential savings:** {inr(r['potential_savings'])}",
                  f"- **Effort:** {r['implementation_effort']}  |  **Risk:** {r['risk_level']}",
                  f"- **Cloud providers:** {', '.join(r['cloud_providers'])}", "",
                  r["description"], ""]
        lines += [f"{n}. {step}" for n, step in enumerate(r["steps"], 1)]
        lines.append("")
    return "\n".join(lines)


def export_report(workspace: Workspace, report: dict, profile: dict | None, formats: list[str],
                  destination: Path | None = None) -> list[Path]:
    """Write the requested formats; returns the created file paths."""
    unknown = [f for f in formats if f not in EXPORT_FORMATS]
    if unknown:
        raise ValueError(f"Unknown export format(s): {unknown}. Choose from {EXPORT_FORMATS}.")
    dest = destination or workspace.root
    dest.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    if "json" in formats:
        for name in (DESCRIPTION_FILE, PROFILE_FILE, BILLING_FILE, REPORT_FILE):
            src = workspace.root / name
            if src.exists():
                target = dest / name
                if src.resolve() != target.resolve():
                    shutil.copyfile(src, target)
                written.append(target)
    if "html" in formats:
        path = dest / HTML_REPORT_FILE
        write_text(path, render_html(report, profile))
        written.append(path)
    if "markdown" in formats:
        path = dest / MARKDOWN_REPORT_FILE
        write_text(path, render_markdown(report))
        written.append(path)
    return written
