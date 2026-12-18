
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable

from .billing_generator import BudgetMissingError, generate_billing
from .config import Settings
from .cost_analyzer import build_report
from .llm_client import ChatClient, OpenAICompatibleClient
from .llm_json import schema_errors
from .profile_extractor import extract_profile, validate_description
from .schemas import BILLING_SCHEMA, PROFILE_SCHEMA, REPORT_SCHEMA
from .storage import ArtifactError, Workspace, read_json, read_text, write_json, write_text

log = logging.getLogger(__name__)

ProgressFn = Callable[[str], None]
BudgetPromptFn = Callable[[], float | None]


@dataclass
class RunResult:
    profile: dict
    billing: list[dict]
    report: dict
    provider: str
    warnings: list[str] = field(default_factory=list)
    attempts: dict = field(default_factory=dict)


class Pipeline:
    def __init__(self, settings: Settings, client: ChatClient | None = None,
                 workspace: Workspace | None = None):
        self.settings = settings
        self._client = client
        self.workspace = workspace or Workspace(settings.output_dir)
        self.workspace.ensure()

    @property
    def client(self) -> ChatClient:
        if self._client is None:
            self._client = OpenAICompatibleClient(self.settings)
        return self._client

    # ------------------------------------------------------------ description
    def save_description(self, text: str) -> str:
        cleaned = validate_description(text)
        self.workspace.clear_derived()
        write_text(self.workspace.description, cleaned + "\n")
        return cleaned

    def load_description(self) -> str:
        if not self.workspace.description.exists():
            raise ArtifactError("No project description yet. Use option 1 to enter one.")
        return validate_description(read_text(self.workspace.description))

    # ------------------------------------------------------------ stages
    def run_profile(self) -> tuple[dict, list[str], int]:
        result = extract_profile(self.client, self.load_description(),
                                 max_attempts=self.settings.max_llm_attempts, log_dir=self.workspace.logs)
        write_json(self.workspace.profile, result.data)
        return result.data, result.warnings, result.attempts

    def run_billing(self, profile: dict, provider: str | None = None) -> tuple[list[dict], str, int]:
        result, used_provider = generate_billing(
            self.client, profile, provider=provider or self.settings.cloud_provider,
            max_attempts=self.settings.max_llm_attempts, log_dir=self.workspace.logs)
        write_json(self.workspace.billing, result.data)
        return result.data, used_provider, result.attempts

    def run_report(self, profile: dict, billing: list[dict], provider: str | None = None) -> dict:
        report = build_report(self.client, profile, billing, provider=provider,
                              max_attempts=self.settings.max_llm_attempts, log_dir=self.workspace.logs,
                              model_name=self.settings.model)
        errors = schema_errors(report, REPORT_SCHEMA)
        if errors:  # defensive: our own assembly must satisfy the published schema
            raise ArtifactError(f"Assembled report failed schema validation: {errors}")
        write_json(self.workspace.report, report)
        return report

    def run_all(self, *, provider: str | None = None, progress: ProgressFn | None = None,
                ask_budget: BudgetPromptFn | None = None) -> RunResult:
        say = progress or (lambda msg: None)
        warnings: list[str] = []

        say("Step 1/3: extracting project profile with the LLM ...")
        profile, w, profile_attempts = self.run_profile()
        warnings += w
        say(f"  -> {self.workspace.profile.name} saved (attempts: {profile_attempts})")

        if not isinstance(profile.get("budget_inr_per_month"), (int, float)) or profile["budget_inr_per_month"] <= 0:
            budget = ask_budget() if ask_budget else None
            if not budget or budget <= 0:
                raise BudgetMissingError(
                    "No monthly budget found in the description. Add one (e.g. 'Budget: 50000 INR per month').")
            profile["budget_inr_per_month"] = budget
            profile["budget_source"] = "entered by user (not found in description)"
            write_json(self.workspace.profile, profile)

        say("Step 2/3: generating synthetic billing with the LLM ...")
        billing, used_provider, billing_attempts = self.run_billing(profile, provider)
        say(f"  -> {self.workspace.billing.name} saved: {len(billing)} records, "
            f"{used_provider.upper()} format (attempts: {billing_attempts})")

        say("Step 3/3: analysing costs and generating recommendations with the LLM ...")
        report = self.run_report(profile, billing, used_provider)
        say(f"  -> {self.workspace.report.name} saved "
            f"(attempts: {report['metadata']['recommendation_attempts']})")

        return RunResult(profile, billing, report, used_provider, warnings, {
            "profile": profile_attempts, "billing": billing_attempts,
            "recommendations": report["metadata"]["recommendation_attempts"]})

    # ------------------------------------------------------------ loading
    def load_profile(self) -> dict:
        data = read_json(self.workspace.profile)
        errors = schema_errors(data, PROFILE_SCHEMA)
        if errors:
            raise ArtifactError(f"{self.workspace.profile.name} is invalid: {errors[:3]}")
        return data

    def load_billing(self) -> list[dict]:
        data = read_json(self.workspace.billing)
        errors = schema_errors(data, BILLING_SCHEMA)
        if errors:
            raise ArtifactError(f"{self.workspace.billing.name} is invalid: {errors[:3]}")
        return data

    def load_report(self) -> dict:
        if not self.workspace.report.exists():
            raise ArtifactError("No report yet. Run option 2 (Run Complete Cost Analysis) first.")
        data = read_json(self.workspace.report)
        errors = schema_errors(data, REPORT_SCHEMA)
        if errors:
            raise ArtifactError(f"{self.workspace.report.name} is invalid: {errors[:3]}")
        return data
