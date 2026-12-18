"""AI-Powered Cloud Cost Optimizer (LLM-driven).

Pipeline:
    project_description.txt
        -> (LLM) project_profile.json
        -> (LLM) mock_billing.json
        -> (Python analysis + LLM recommendations) cost_optimization_report.json
        -> optional HTML / Markdown export
"""

__version__ = "1.0.0"
