
from __future__ import annotations

import argparse
import logging
import sys
import textwrap
from pathlib import Path
from typing import Callable

from . import __version__
from .billing_generator import BudgetMissingError
from .config import VALID_PROVIDERS, ConfigError, Settings, load_settings
from .llm_client import ChatClient, LLMError
from .llm_json import LLMResponseError
from .pipeline import Pipeline
from .profile_extractor import DescriptionError
from .report_exporter import EXPORT_FORMATS, export_report, inr
from .storage import ArtifactError, read_text

InputFn = Callable[[str], str]
WIDTH = 78

# Errors that are shown to the user as a clear message instead of a traceback.
USER_ERRORS = (ConfigError, LLMError, LLMResponseError, ArtifactError, DescriptionError,
               BudgetMissingError, ValueError, OSError)


def _configure_console() -> None:
    # Avoid UnicodeEncodeError on legacy Windows code pages (cp1252/cp437).
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass


def _setup_logging(settings: Settings, verbose: bool = False) -> None:
    root = logging.getLogger()
    if any(getattr(h, "_ccopt", False) for h in root.handlers):
        return
    root.setLevel(logging.DEBUG)
    try:
        (settings.output_dir / "logs").mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(settings.output_dir / "logs" / "optimizer.log", encoding="utf-8")
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        fh._ccopt = True  # type: ignore[attr-defined]
        root.addHandler(fh)
    except OSError:
        pass
    sh = logging.StreamHandler(sys.stderr)
    sh.setLevel(logging.INFO if verbose else logging.ERROR)
    sh.setFormatter(logging.Formatter("  [%(levelname)s] %(message)s"))
    sh._ccopt = True  # type: ignore[attr-defined]
    root.addHandler(sh)
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def rule(char: str = "-") -> str:
    return char * WIDTH


def wrap(text: str, indent: str = "   ") -> str:
    return textwrap.fill(text, width=WIDTH, initial_indent=indent, subsequent_indent=indent)


class CostOptimizerCLI:
    MENU = [
        ("1", "Enter a new project description"),
        ("2", "Run Complete Cost Analysis"),
        ("3", "View Recommendations"),
        ("4", "Export Report"),
        ("5", "View project profile & cost summary"),
        ("6", "Settings (LLM / billing cloud provider)"),
        ("0", "Exit"),
    ]

    def __init__(self, settings: Settings, client: ChatClient | None = None,
                 input_fn: InputFn = input, out=None):
        self.settings = settings
        self.pipeline = Pipeline(settings, client=client)
        self.input = input_fn
        self.out = out or sys.stdout

    # ------------------------------------------------------------------ io
    def say(self, text: str = "") -> None:
        print(text, file=self.out)

    def ask(self, prompt: str) -> str:
        return self.input(prompt).strip()

    # ------------------------------------------------------------------ loop
    def run(self) -> int:
        self.say(rule("="))
        self.say(f" AI-Powered Cloud Cost Optimizer v{__version__}   (model: {self.settings.model})")
        self.say(rule("="))
        if not self.settings.api_token and self.pipeline._client is None:
            self.say(" ! HF_TOKEN is not set. Copy .env.example to .env and add your token before")
            self.say("   running an analysis (option 2).")
        actions = {"1": self.enter_description, "2": self.run_analysis, "3": self.view_recommendations,
                   "4": self.export, "5": self.view_summary, "6": self.settings_menu}
        while True:
            self.say()
            self._show_status()
            for key, label in self.MENU:
                self.say(f"  {key}. {label}")
            try:
                choice = self.ask("\nSelect an option: ")
            except (EOFError, KeyboardInterrupt):
                self.say("\nGoodbye.")
                return 0
            if choice in ("0", "q", "quit", "exit"):
                self.say("Goodbye.")
                return 0
            action = actions.get(choice)
            if action is None:
                self.say(f" ! '{choice}' is not a valid option. Enter a number from the menu.")
                continue
            try:
                action()
            except KeyboardInterrupt:
                self.say("\n ! Cancelled.")
            except EOFError:
                self.say("\nGoodbye.")
                return 0
            except USER_ERRORS as exc:
                logging.getLogger(__name__).debug("menu action failed", exc_info=True)
                self.say(f"\n ERROR: {exc}")

    def _show_status(self) -> None:
        ws = self.pipeline.workspace
        def mark(p: Path) -> str:
            return "x" if p.exists() else " "
        self.say(f" Artifacts in {ws.root}:")
        self.say(f"  [{mark(ws.description)}] description  [{mark(ws.profile)}] profile  "
                 f"[{mark(ws.billing)}] billing  [{mark(ws.report)}] report")
        self.say(rule())

    # ------------------------------------------------------------------ 1
    def enter_description(self) -> None:
        self.say("\nHow would you like to provide the project description?")
        self.say("  a. Type / paste it here")
        self.say("  b. Load it from a text file")
        choice = self.ask("Choice [a]: ").lower() or "a"
        if choice == "b":
            path = Path(self.ask("Path to .txt file: ").strip('"').strip("'")).expanduser()
            text = read_text(path)
        elif choice == "a":
            self.say("\nDescribe the project: what it does, expected users, tech stack, cloud, monthly budget")
            self.say("and any non-functional requirements. Type END on a new line when finished.\n")
            lines = []
            while True:
                try:
                    line = self.input("")
                except EOFError:
                    break
                if line.strip().upper() == "END":
                    break
                lines.append(line)
            text = "\n".join(lines)
        else:
            self.say(" ! Please choose 'a' or 'b'.")
            return
        saved = self.pipeline.save_description(text)
        self.say(f"\n Saved {len(saved)} characters to {self.pipeline.workspace.description}")
        self.say(" Previous profile/billing/report were cleared. Choose option 2 to analyse.")

    # ------------------------------------------------------------------ 2
    def run_analysis(self) -> None:
        self.pipeline.load_description()  # fail fast with a clear message
        if self.pipeline._client is None:
            self.settings.require_token()
        self.say()
        result = self.pipeline.run_all(progress=self.say, ask_budget=self._ask_budget)
        for w in result.warnings:
            self.say(f" note: {w}")
        self.say()
        self._print_cost_summary(result.report)
        self.say("\n Use option 3 to see the recommendations or option 4 to export the report.")

    def _ask_budget(self) -> float | None:
        self.say(" ! The description does not mention a monthly budget.")
        for _ in range(3):
            raw = self.ask(" Enter the monthly cloud budget in INR (blank to cancel): ").replace(",", "")
            if not raw:
                return None
            try:
                value = float(raw)
            except ValueError:
                self.say(" ! Please enter a number, e.g. 25000")
                continue
            if value > 0:
                return value
            self.say(" ! Budget must be greater than zero.")
        return None

    # ------------------------------------------------------------------ 3
    def view_recommendations(self) -> None:
        report = self.pipeline.load_report()
        s = report["summary"]
        self.say()
        self.say(rule("="))
        self.say(f" Recommendations for {report['project_name']}")
        self.say(rule("="))
        for i, r in enumerate(report["recommendations"], 1):
            self.say(f"\n {i}. {r['title']}")
            self.say(f"    Service: {r['service']}  |  Type: {r['recommendation_type']}  |  "
                     f"Effort: {r['implementation_effort']}  |  Risk: {r['risk_level']}")
            self.say(f"    Current: {inr(r['current_cost'])}  ->  Potential savings: {inr(r['potential_savings'])}/month")
            self.say(f"    Providers: {', '.join(r['cloud_providers'])}")
            self.say(wrap(r["description"], "    "))
            for n, step in enumerate(r["steps"], 1):
                self.say(textwrap.fill(step, WIDTH, initial_indent=f"      {n}) ", subsequent_indent="         "))
        self.say("\n" + rule())
        self.say(f" Total potential savings: {inr(s['total_potential_savings'])}/month "
                 f"({s['savings_percentage']}% of current spend); "
                 f"{s['high_impact_recommendations']} high-impact recommendation(s).")
        if report.get("overall_assessment"):
            self.say(wrap("Assessment: " + report["overall_assessment"], " "))

    # ------------------------------------------------------------------ 4
    def export(self) -> None:
        report = self.pipeline.load_report()
        try:
            profile = self.pipeline.load_profile()
        except ArtifactError:
            profile = None
        self.say("\nExport formats: 1) JSON artifacts  2) HTML report  3) Markdown report  4) All")
        choice = self.ask("Choice [4]: ") or "4"
        mapping = {"1": ["json"], "2": ["html"], "3": ["markdown"], "4": list(EXPORT_FORMATS)}
        formats = mapping.get(choice)
        if formats is None:
            self.say(" ! Please choose 1-4.")
            return
        default_dest = self.pipeline.workspace.root / "exports"
        raw = self.ask(f"Destination folder [{default_dest}]: ").strip('"').strip("'")
        dest = Path(raw).expanduser() if raw else default_dest
        written = export_report(self.pipeline.workspace, report, profile, formats, dest)
        self.say("\n Exported:")
        for path in written:
            self.say(f"   {path}")

    # ------------------------------------------------------------------ 5
    def view_summary(self) -> None:
        profile = self.pipeline.load_profile()
        self.say()
        self.say(rule("="))
        self.say(f" Project profile: {profile['name']}")
        self.say(rule("="))
        self.say(wrap(profile["description"], " "))
        self.say(f" Budget: {inr(profile.get('budget_inr_per_month'))} per month")
        stack = ", ".join(f"{k}={v}" for k, v in profile["tech_stack"].items())
        self.say(textwrap.fill("Tech stack: " + stack, WIDTH, initial_indent=" ", subsequent_indent="   "))
        nfr = profile.get("non_functional_requirements") or []
        self.say(textwrap.fill("Non-functional requirements: " + (", ".join(nfr) if nfr else "none stated"),
                               WIDTH, initial_indent=" ", subsequent_indent="   "))
        if self.pipeline.workspace.report.exists():
            self.say()
            self._print_cost_summary(self.pipeline.load_report())
        elif self.pipeline.workspace.billing.exists():
            billing = self.pipeline.load_billing()
            self.say(f"\n Billing: {len(billing)} records, total {inr(sum(r['cost_inr'] for r in billing))}")

    def _print_cost_summary(self, report: dict) -> None:
        a, s = report["analysis"], report["summary"]
        self.say(rule())
        self.say(f" Cost analysis - {report['project_name']} ({', '.join(a.get('billing_period', []))})")
        self.say(rule())
        width = max((len(k) for k in a["service_costs"]), default=10) + 2
        total = float(a["total_monthly_cost"]) or 1
        for svc, cost in a["service_costs"].items():
            bar = "#" * max(1, round(float(cost) / total * 30))
            flag = " (high cost)" if svc in a["high_cost_services"] else ""
            self.say(f"  {svc:<{width}}{inr(cost):>14}  {bar}{flag}")
        self.say(rule())
        self.say(f"  {'Total monthly cost':<{width}}{inr(a['total_monthly_cost']):>14}")
        self.say(f"  {'Budget':<{width}}{inr(a['budget']):>14}")
        if a.get("budget_variance") is not None:
            status = "OVER BUDGET" if a["is_over_budget"] else "within budget"
            self.say(f"  {'Variance':<{width}}{inr(a['budget_variance']):>14}  ({status})")
        self.say(f"  {'Potential savings':<{width}}{inr(s['total_potential_savings']):>14}  "
                 f"({s['savings_percentage']}%)")
        self.say(f"  {'Projected cost':<{width}}{inr(s.get('projected_monthly_cost')):>14}")

    # ------------------------------------------------------------------ 6
    def settings_menu(self) -> None:
        self.say()
        for key, value in self.settings.describe().items():
            self.say(f"  {key:<18}{value}")
        self.say("\n Change the cloud format used for synthetic billing?")
        raw = self.ask(f"  Provider {VALID_PROVIDERS} [keep '{self.settings.cloud_provider}']: ").lower()
        if raw:
            if raw not in VALID_PROVIDERS:
                self.say(f" ! Must be one of {VALID_PROVIDERS}.")
                return
            self.settings.cloud_provider = raw
            self.say(f"  Billing provider set to '{raw}' for this session "
                     "(set CLOUD_PROVIDER in .env to make it permanent).")


# ---------------------------------------------------------------------- argparse

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cost_optimizer.py",
                                     description="AI-Powered Cloud Cost Optimizer (LLM-driven).")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("-v", "--verbose", action="store_true", help="show retry/warning logs in the console")
    parser.add_argument("--output-dir", help="folder for artifacts (default: ./output or OUTPUT_DIR)")
    sub = parser.add_subparsers(dest="command")

    run = sub.add_parser("run", help="run the full pipeline non-interactively")
    run.add_argument("--input", "-i", required=True, help="path to a project description .txt file")
    run.add_argument("--provider", choices=VALID_PROVIDERS, help="cloud format for synthetic billing")
    run.add_argument("--budget", type=float, help="monthly budget (INR) to use if the description has none")
    run.add_argument("--export", nargs="*", choices=EXPORT_FORMATS, help="also export these formats")

    exp = sub.add_parser("export", help="export the last report")
    exp.add_argument("--format", "-f", nargs="+", choices=EXPORT_FORMATS, default=["html"])
    exp.add_argument("--dest", help="destination folder (default: <output>/exports)")

    chk = sub.add_parser("check", help="show configuration and optionally test the LLM connection")
    chk.add_argument("--ping", action="store_true", help="send a tiny JSON request to the LLM")
    return parser


def _cmd_run(args, settings: Settings, client: ChatClient | None) -> int:
    pipeline = Pipeline(settings, client=client)
    pipeline.save_description(read_text(Path(args.input)))
    if client is None:
        settings.require_token()
    result = pipeline.run_all(provider=args.provider, progress=print,
                              ask_budget=(lambda: args.budget) if args.budget else None)
    cli = CostOptimizerCLI(settings, client=client)
    cli.pipeline = pipeline
    print()
    cli._print_cost_summary(result.report)
    if args.export:
        written = export_report(pipeline.workspace, result.report, result.profile, args.export,
                                pipeline.workspace.root / "exports")
        print("\nExported:\n  " + "\n  ".join(str(p) for p in written))
    print(f"\nArtifacts written to {pipeline.workspace.root}")
    return 0


def _cmd_export(args, settings: Settings) -> int:
    pipeline = Pipeline(settings)
    report = pipeline.load_report()
    try:
        profile = pipeline.load_profile()
    except ArtifactError:
        profile = None
    dest = Path(args.dest) if args.dest else pipeline.workspace.root / "exports"
    for path in export_report(pipeline.workspace, report, profile, args.format, dest):
        print(path)
    return 0


def _cmd_check(args, settings: Settings, client: ChatClient | None) -> int:
    for key, value in settings.describe().items():
        print(f"{key:<18}{value}")
    if args.ping:
        from .llm_json import generate_json
        from .llm_client import OpenAICompatibleClient
        c = client or OpenAICompatibleClient(settings)
        result = generate_json(c, [{"role": "user", "content": 'Reply with exactly this JSON: {"status": "ok"}'}],
                               schema={"type": "object", "required": ["status"]}, stage="ping",
                               max_attempts=2, max_tokens=20)
        print(f"LLM connection OK: {result.data}")
    return 0


def main(argv: list[str] | None = None, client: ChatClient | None = None,
         input_fn: InputFn = input) -> int:
    _configure_console()
    args = build_parser().parse_args(argv)
    try:
        settings = load_settings()
        if args.output_dir:
            settings.output_dir = Path(args.output_dir).expanduser().resolve()
        _setup_logging(settings, args.verbose)
        if args.command == "run":
            return _cmd_run(args, settings, client)
        if args.command == "export":
            return _cmd_export(args, settings)
        if args.command == "check":
            return _cmd_check(args, settings, client)
        return CostOptimizerCLI(settings, client=client, input_fn=input_fn).run()
    except USER_ERRORS as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130
