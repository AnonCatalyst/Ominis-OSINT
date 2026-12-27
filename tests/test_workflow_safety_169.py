"""Workflow safety regression tests (1.6.9).

A cancelled required check on a commit (e.g. Workstation Windows/headless Qt
cancelled mid-run when another push/PR event touched the same branch) leaves
the commit and release PR blocked even though the code passed elsewhere.
Tests must never cancel in-progress runs.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"


def test_tests_workflow_never_cancels_required_checks():
    text = (WORKFLOWS / "tests.yml").read_text(encoding="utf-8")
    assert "Workstation (Windows, headless Qt)" in text
    assert "QT_QPA_PLATFORM: offscreen" in text
    assert "cancel-in-progress: false" in text
    assert "cancel-in-progress: true" not in text
    assert ("group: tests-${{ github.workflow }}-${{ github.event_name }}-"
            "${{ github.ref }}-${{ github.sha }}") in text


def test_no_workflow_cancels_in_progress_required_checks():
    offenders = []
    for path in sorted(WORKFLOWS.glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("cancel-in-progress:") and stripped.split(":", 1)[1].strip().lower() != "false":
                offenders.append((path.name, stripped))
    assert not offenders, offenders
