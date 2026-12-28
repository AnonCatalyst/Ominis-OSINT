"""Renovate configuration guardrails.

`config:recommended` extends `:dependencyDashboard`, so the dashboard must be
disabled explicitly. Otherwise Renovate recreates/reopens the Dependency
Dashboard issue whenever a scheduled update is waiting (issue #141).
Dependency update PRs still open normally.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_renovate_dependency_dashboard_is_disabled():
    config = json.loads((ROOT / "renovate.json").read_text(encoding="utf-8"))
    assert config["extends"] == ["config:recommended"]
    assert config["dependencyDashboard"] is False
    assert config["enabledManagers"] == ["pip-compile"]
    assert "requirements" in config["pip-compile"]["managerFilePatterns"][0]


def test_renovate_workflow_uses_checked_in_config():
    workflow = (ROOT / ".github" / "workflows" / "renovate.yml").read_text(encoding="utf-8")
    assert "configurationFile: renovate.json" in workflow
