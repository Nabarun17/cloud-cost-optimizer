
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DESCRIPTION_FILE = "project_description.txt"
PROFILE_FILE = "project_profile.json"
BILLING_FILE = "mock_billing.json"
REPORT_FILE = "cost_optimization_report.json"
HTML_REPORT_FILE = "cost_optimization_report.html"
MARKDOWN_REPORT_FILE = "cost_optimization_report.md"


class ArtifactError(Exception):
    """Raised when an artifact is missing or unreadable."""


@dataclass(frozen=True)
class Workspace:
    """Locations of all artifacts for one run."""

    root: Path

    @property
    def description(self) -> Path:
        return self.root / DESCRIPTION_FILE

    @property
    def profile(self) -> Path:
        return self.root / PROFILE_FILE

    @property
    def billing(self) -> Path:
        return self.root / BILLING_FILE

    @property
    def report(self) -> Path:
        return self.root / REPORT_FILE

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    def ensure(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)

    def clear_derived(self) -> None:
        """Remove artifacts derived from an older description."""
        for path in (self.profile, self.billing, self.report,
                     self.root / HTML_REPORT_FILE, self.root / MARKDOWN_REPORT_FILE):
            try:
                path.unlink()
            except FileNotFoundError:
                pass


def write_text(path: Path, text: str) -> None:
    _atomic_write(path, text)


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")  # tolerate BOM from Windows Notepad
    except FileNotFoundError as exc:
        raise ArtifactError(f"File not found: {path}") from exc
    except UnicodeDecodeError as exc:
        raise ArtifactError(f"{path} is not valid UTF-8 text") from exc


def write_json(path: Path, data: Any) -> None:
    _atomic_write(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def read_json(path: Path) -> Any:
    text = read_text(path)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ArtifactError(f"{path.name} is not valid JSON: {exc}") from exc


def _atomic_write(path: Path, text: str) -> None:
    """Write via a temp file + replace so a crash never leaves a half-written artifact."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
