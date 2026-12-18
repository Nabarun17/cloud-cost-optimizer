import io
import json

import pytest

from optimizer import billing_generator
from optimizer.cli import CostOptimizerCLI, main
from optimizer.llm_client import LLMError, OpenAICompatibleClient
from optimizer.pipeline import Pipeline
from optimizer.report_exporter import render_html, render_markdown
from optimizer.schemas import BILLING_SCHEMA, PROFILE_SCHEMA, REPORT_SCHEMA
from optimizer.llm_json import schema_errors
from tests.conftest import DESCRIPTION, MONTH, PROFILE, FakeChatClient


@pytest.fixture(autouse=True)
def fixed_month(monkeypatch):
    monkeypatch.setattr(billing_generator, "previous_month", lambda: MONTH)


def scripted_input(lines):
    it = iter(lines)

    def _input(prompt=""):
        try:
            return next(it)
        except StopIteration:
            raise EOFError
    return _input


def test_pipeline_end_to_end_writes_valid_artifacts(settings, happy_replies):
    pipeline = Pipeline(settings, client=FakeChatClient(happy_replies))
    pipeline.save_description(DESCRIPTION)
    result = pipeline.run_all()
    ws = pipeline.workspace
    for path in (ws.description, ws.profile, ws.billing, ws.report):
        assert path.exists(), path
    assert not schema_errors(json.loads(ws.profile.read_text(encoding="utf-8")), PROFILE_SCHEMA)
    assert not schema_errors(json.loads(ws.billing.read_text(encoding="utf-8")), BILLING_SCHEMA)
    assert not schema_errors(json.loads(ws.report.read_text(encoding="utf-8")), REPORT_SCHEMA)
    assert result.attempts == {"profile": 1, "billing": 1, "recommendations": 1}
    assert pipeline.load_report()["analysis"]["total_monthly_cost"] == 44650


def test_new_description_clears_stale_artifacts(settings, happy_replies):
    pipeline = Pipeline(settings, client=FakeChatClient(happy_replies))
    pipeline.save_description(DESCRIPTION)
    pipeline.run_all()
    pipeline.save_description(DESCRIPTION + " Also add a chat feature.")
    assert not pipeline.workspace.report.exists() and not pipeline.workspace.profile.exists()


def test_pipeline_asks_for_budget_when_missing(settings):
    from tests.conftest import BILLING_RECORDS, RECOMMENDATIONS
    client = FakeChatClient([dict(PROFILE, budget_inr_per_month=None), {"records": BILLING_RECORDS}, RECOMMENDATIONS])
    pipeline = Pipeline(settings, client=client)
    pipeline.save_description(DESCRIPTION)
    result = pipeline.run_all(ask_budget=lambda: 50000)
    assert result.profile["budget_inr_per_month"] == 50000
    assert "budget_source" in json.loads(pipeline.workspace.profile.read_text(encoding="utf-8"))


def test_interactive_menu_full_flow(settings, happy_replies, tmp_path):
    out = io.StringIO()
    export_dir = tmp_path / "exp"
    inputs = ["1", "a", *DESCRIPTION.splitlines(), "END",
              "2", "3", "5", "4", "4", str(export_dir), "9", "0"]
    cli = CostOptimizerCLI(settings, client=FakeChatClient(happy_replies),
                           input_fn=scripted_input(inputs), out=out)
    assert cli.run() == 0
    text = out.getvalue()
    assert "Saved" in text and "Step 3/3" in text
    assert "Recommendations for Food Delivery App" in text
    assert "Total monthly cost" in text and "within budget" in text
    assert "not a valid option" in text
    for name in ("cost_optimization_report.html", "cost_optimization_report.md",
                 "cost_optimization_report.json", "mock_billing.json", "project_profile.json",
                 "project_description.txt"):
        assert (export_dir / name).exists(), name


def test_menu_errors_are_friendly(settings):
    out = io.StringIO()
    cli = CostOptimizerCLI(settings, client=FakeChatClient([]), input_fn=scripted_input(["2", "3", "0"]), out=out)
    cli.run()
    text = out.getvalue()
    assert "ERROR: No project description yet" in text
    assert "ERROR: No report yet" in text


def test_menu_reports_llm_failure_clearly(settings):
    out = io.StringIO()
    client = FakeChatClient(["garbage", "garbage", "garbage"])
    inputs = ["1", "a", *DESCRIPTION.splitlines(), "END", "2", "0"]
    CostOptimizerCLI(settings, client=client, input_fn=scripted_input(inputs), out=out).run()
    assert "LLM response invalid after all retries" in out.getvalue()


def test_load_description_from_file(settings, tmp_path):
    f = tmp_path / "desc.txt"
    f.write_text("\ufeff" + DESCRIPTION, encoding="utf-8")  # BOM like Windows Notepad
    out = io.StringIO()
    cli = CostOptimizerCLI(settings, client=FakeChatClient([]),
                           input_fn=scripted_input(["1", "b", f'"{f}"', "0"]), out=out)
    cli.run()
    assert cli.pipeline.workspace.description.read_text(encoding="utf-8").startswith("We are building")


def test_noninteractive_run_command(settings, happy_replies, tmp_path, monkeypatch):
    f = tmp_path / "desc.txt"
    f.write_text(DESCRIPTION, encoding="utf-8")
    monkeypatch.setenv("HF_TOKEN", "x")
    code = main(["--output-dir", str(tmp_path / "o"), "run", "-i", str(f), "--export", "html"],
                client=FakeChatClient(happy_replies))
    assert code == 0
    assert (tmp_path / "o" / "exports" / "cost_optimization_report.html").exists()


def test_html_and_markdown_escape_content(settings, happy_replies):
    pipeline = Pipeline(settings, client=FakeChatClient(happy_replies))
    pipeline.save_description(DESCRIPTION)
    report = pipeline.run_all().report
    report["recommendations"][0]["title"] = "<script>alert(1)</script>"
    page = render_html(report, PROFILE)
    assert "<script>alert" not in page and "&lt;script&gt;" in page
    assert page.startswith("<!DOCTYPE html>")
    assert "## Recommendations" in render_markdown(report)


# ----------------------------------------------------------------- HTTP client

class FakeResponse:
    def __init__(self, status, payload=None, text=""):
        self.status_code = status
        self._payload = payload
        self.text = text or json.dumps(payload or {})

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.payloads = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.payloads.append(dict(json))
        return self.responses.pop(0)


def ok(content):
    return FakeResponse(200, {"choices": [{"message": {"content": content}}]})


def test_client_retries_on_429_then_succeeds(settings, monkeypatch):
    monkeypatch.setattr("optimizer.llm_client.time.sleep", lambda s: None)
    session = FakeSession([FakeResponse(429, text="rate limited"), FakeResponse(503, text="loading"), ok('{"a":1}')])
    client = OpenAICompatibleClient(settings, session=session)
    assert client.chat([{"role": "user", "content": "x"}]) == '{"a":1}'
    assert session.payloads[0]["model"] == settings.model


def test_client_falls_back_when_json_mode_rejected(settings):
    session = FakeSession([FakeResponse(400, text="response_format is not supported"), ok("{}")])
    client = OpenAICompatibleClient(settings, session=session)
    client.chat([{"role": "user", "content": "x"}])
    assert "response_format" in session.payloads[0] and "response_format" not in session.payloads[1]


def test_client_auth_error_is_clear(settings):
    client = OpenAICompatibleClient(settings, session=FakeSession([FakeResponse(401, text="bad token")]))
    with pytest.raises(LLMError, match="Authentication failed"):
        client.chat([{"role": "user", "content": "x"}])


def test_client_requires_token(settings):
    from optimizer.config import ConfigError
    settings.api_token = ""
    with pytest.raises(ConfigError, match="HF_TOKEN"):
        OpenAICompatibleClient(settings)
