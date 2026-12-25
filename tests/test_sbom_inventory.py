"""SBOM/licence reconciliation and help-menu documentation checks."""

from __future__ import annotations

import csv
import importlib.util
from pathlib import Path

from ominis_src import __version__

ROOT = Path(__file__).resolve().parents[1]


def _load_inventory_tool():
    spec = importlib.util.spec_from_file_location(
        "sbom_inventory", ROOT / "tools" / "sbom_inventory.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_manifest_sbom_counts_are_reproducible_and_match_docs():
    tool = _load_inventory_tool()
    packages = tool.parse_requirements(ROOT)
    actions = tool.parse_workflow_actions(ROOT)
    assert len(packages) == 87
    assert len(actions) == 41
    assert len(packages) + len(actions) == 128

    sbom_md = (ROOT / "docs" / "SBOM.md").read_text(encoding="utf-8")
    assert "**87**" in sbom_md
    assert "**41**" in sbom_md
    assert "**128**" in sbom_md
    assert "24" in sbom_md and "25" in sbom_md
    passport = (ROOT / "docs" / "SOFTWARE_PASSPORT.md").read_text(encoding="utf-8")
    assert "24 at baseline" in passport
    assert "128 (87 package + 41 CI action refs)" in passport

    with (ROOT / "docs" / "SBOM.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 128
    assert sum(1 for row in rows if row["kind"] == "package") == 87
    assert sum(1 for row in rows if row["kind"] == "github-action") == 41
    assert all(row["license_observed"] != "NOT OBSERVED" for row in rows)

    licences = (ROOT / "docs" / "legal" / "THIRD_PARTY_LICENSES.md").read_text(
        encoding="utf-8")
    assert "GitHub Actions used by CI workflows" in licences
    assert "87" in licences and "16" in licences
    syft_config = (ROOT / ".syft.yaml").read_text(encoding="utf-8")
    assert "search-remote-licenses: true" in syft_config


def test_help_menu_document_has_real_screenshots():
    assert __version__ == "1.6.5"
    doc = (ROOT / "docs" / "HELP_MENU.md").read_text(encoding="utf-8")
    for name in ("help-menu-1.6.5.png", "help-menu-search-1.6.5.png",
                 "help-menu-plain-1.6.5.png", "help-menu-styled-1.6.5.png",
                 "ominis-osint-icon.png"):
        image = ROOT / "docs" / "screenshots" / name
        assert image.exists() and image.stat().st_size > 10_000
        assert name in doc
    transcript = (ROOT / "docs" / "screenshots" / "help-menu-1.6.5.txt").read_text(
        encoding="utf-8")
    assert "Version: 1.6.5" in transcript
    assert "Author : AnonCatalyst" in transcript
