"""InsightHub 1.3.x / Ominis 1.7.x: cases, graph, CLI graph, live cancel."""

from __future__ import annotations

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

import pytest

from ominis_src import case as case_mod
from ominis_src import cli


def _sample_payload(target: str = "octocat") -> dict:
    return {
        "mode": "StyxNet",
        "target": target,
        "summary": {"results": 1, "profiles": 1},
        "results": [{
            "title": "Octocat on GitHub",
            "url": "https://github.com/octocat",
            "engine": "styxnet",
            "snippet": "octocat profile",
            "platform": "GitHub",
            "confidence": 90,
        }],
        "profiles": [{
            "platform": "GitHub",
            "profile_url": "https://github.com/octocat",
            "handle": "octocat",
            "category": "dev",
            "confidence": 90,
            "source": "styxnet",
            "emails": ["octo@example.com"],
            "external_links": ["https://octocat.example/"],
        }],
    }


def test_add_payload_persists_source_snapshot_and_builds_graph(tmp_path):
    case_dir = tmp_path / "Demo Case"
    case_mod.init_case(case_dir, name="Demo Case")
    result = case_mod.add_payload(case_dir, _sample_payload(), label="InsightHub test")
    assert result["added_records"] == 1
    assert result["added_profiles"] == 1
    assert result["added_entities"] >= 3
    assert Path(result["source"]["path"]).exists()
    assert result["source"]["path"].endswith(".json")
    data = case_mod.load_case(case_dir)
    assert data["sources"][0]["label"] == "InsightHub test"
    # Importing the same payload twice must deduplicate observations.
    again = case_mod.add_payload(case_dir, _sample_payload(), label="again")
    assert again["added_records"] == 0
    assert again["added_profiles"] == 0
    graph = case_mod.build_graph(data)
    assert graph["schema"] == "ominis.case.graph/1"
    kinds = {node["kind"] for node in graph["nodes"]}
    assert {"profile", "handle", "domain", "email", "record"} <= kinds
    relations = {edge["relation"] for edge in graph["edges"]}
    assert {"profile", "handle", "domain", "email"} <= relations
    assert graph["stats"]["nodes"] == len(graph["nodes"])
    assert graph["stats"]["edges"] == len(graph["edges"])


def test_cli_case_graph_html_and_json_and_timeline(tmp_path, capsys):
    case_dir = tmp_path / "cli-case"
    assert cli.main(["case", "init", str(case_dir), "--name", "CLI Case"]) == 0
    report_path = tmp_path / "report.json"
    report_path.write_text(json.dumps(_sample_payload()), encoding="utf-8")
    assert cli.main(["case", "add", str(case_dir), str(report_path)]) == 0
    capsys.readouterr()
    html_out = tmp_path / "graph.html"
    assert cli.main(["case", "graph", str(case_dir), "--format", "html",
                     "--out", str(html_out)]) == 0
    out = capsys.readouterr().out
    assert "html:" in out and "nodes" in out
    page = html_out.read_text(encoding="utf-8")
    assert "InsightHub Graph" in page
    marker = "const GRAPH = "
    assert marker in page
    start = page.index(marker) + len(marker)
    end = page.index(";\n", start)
    embedded = json.loads(page[start:end])
    assert any(node.get("value") == "octocat" for node in embedded["nodes"])
    assert any(node.get("kind") == "domain" and node.get("value") == "github.com"
               for node in embedded["nodes"])
    json_out = tmp_path / "graph.json"
    assert cli.main(["case", "graph", str(case_dir), "--format", "json",
                     "--out", str(json_out)]) == 0
    graph = json.loads(json_out.read_text(encoding="utf-8"))
    assert graph["schema"] == "ominis.case.graph/1"
    assert any(n.get("value") == "octocat" for n in graph["nodes"])
    capsys.readouterr()
    assert cli.main(["case", "timeline", str(case_dir)]) == 0
    timeline_out = capsys.readouterr().out
    assert "report.import" in timeline_out


def test_case_add_accepts_utf8_bom_reports(tmp_path):
    # Windows PowerShell 5.1 writes UTF-8 with a BOM; imports must accept it.
    case_dir = tmp_path / "bom-case"
    case_mod.init_case(case_dir, name="BOM Case")
    report = tmp_path / "bom-report.json"
    report.write_text(json.dumps(_sample_payload()), encoding="utf-8-sig")
    result = case_mod.add_report(case_dir, report, label="bom")
    assert result["added_records"] == 1
    assert result["added_profiles"] == 1
    assert result["added_entities"] >= 3


def test_build_graph_handles_cluster_and_empty_case(tmp_path):
    empty = case_mod.init_case(tmp_path / "empty", name="Empty")
    graph = case_mod.build_graph(empty)
    assert graph["nodes"] == [] and graph["edges"] == []
    data = case_mod.load_case(tmp_path / "empty")
    data["observations"]["clusters"] = [{
        "label": "Octo cluster",
        "members": [],
        "reasons": [{"kind": "email", "value": "octo@example.com"}],
    }]
    graph = case_mod.build_graph(data)
    kinds = {n["kind"] for n in graph["nodes"]}
    assert "cluster" in kinds and "email" in kinds
    assert any(e["relation"] == "reason" for e in graph["edges"])


pytest.importorskip("PySide6.QtCore", reason="PySide6 optional GUI dependency")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402


class MemorySettings:
    def __init__(self, *args, **kwargs):
        self.data: dict[str, object] = {}

    def value(self, key, default=None, type=None):
        value = self.data.get(key, default)
        if value is None:
            return default
        if type is bool:
            if isinstance(value, bool):
                return value
            return str(value).strip().lower() in {"1", "true", "yes", "on"}
        if type is int:
            try:
                return int(value)
            except (TypeError, ValueError):
                return default
        if type is str:
            return str(value)
        return value

    def setValue(self, key, value):
        self.data[key] = value

    def restoreGeometry(self, *_args):
        return None

    def saveGeometry(self):
        return b""


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app
    app.quit()


def test_insighthub_window_cases_graph_and_pivot(qapp, monkeypatch, tmp_path):
    from ominis_src import styxnet
    from ominis_workstation import backend, main_window, theme

    monkeypatch.setattr(main_window, "QSettings", MemorySettings)
    monkeypatch.setattr(styxnet, "load_key", lambda explicit="": "sgn_" + "a" * 40)
    window = main_window.MainWindow()
    window.setStyleSheet(theme.STYLESHEET)
    try:
        assert window.windowTitle().startswith("InsightHub")
        brand_icons = [label for label in window.findChildren(QLabel)
                       if label.objectName() == "BrandIcon"]
        assert brand_icons and not brand_icons[0].pixmap().isNull()
        tabs = [window.tabs.tabText(i) for i in range(window.tabs.count())]
        assert tabs[:3] == ["Overview", "Cases", "Graph"]
        assert "Results" in tabs and "Profiles" in tabs
        workspace = tmp_path / "workspace"
        window.cases_panel.set_workspace(workspace)
        case_dir = workspace / "demo"
        window.cases_panel.workspace = workspace
        case_mod.init_case(case_dir, name="Demo Case")
        window.cases_panel.refresh()
        assert window.cases_panel.table.rowCount() == 1
        assert window.cases_panel.activate_case(case_dir)
        assert window._active_case.endswith("case.json")
        assert "Demo" in window.case_pill.text()
        # No graph nodes yet.
        assert window.graph_view._scene.node_items == {}
        # Add a completed run via auto-add path.
        payload = backend.search_payload(
            _fake_search_report(), {}, 25)
        window.cases_panel.add_current_run(payload, label="test")
        window._refresh_graph()
        assert len(window.graph_view._scene.node_items) >= 3
        assert len(window.graph_view._scene.edge_items) >= 2
        assert "nodes" in window.graph_caption.text()
        # Graph node selection populates the Inspector.
        node_item = next(iter(window.graph_view._scene.node_items.values()))
        window.graph_view._scene.clearSelection()
        node_item.setSelected(True)
        window._on_graph_node_selected(dict(node_item.node))
        assert "GRAPH NODE" in " ".join(
            label.text() for label in window.inspector.body.findChildren(type(window.status_label)))
        # Pivot request loads target/mode.
        window._on_pivot_requested("username", "octocat")
        assert window.target.text() == "octocat"
        assert window.mode.currentText() == backend.MODE_USERNAME
        assert window.tabs.currentWidget() is window.overview
        # Graph filter + PNG export.
        window.graph_search.setText("octocat")
        window._apply_graph_filter()
        png = tmp_path / "graph.png"
        window.graph_view.export_png(png, 800, 500)
        assert png.exists() and png.stat().st_size > 1000
        # Add note through panel.
        window.cases_panel.note_input.setText("Follow up on GitHub profile")
        window.cases_panel.add_note()
        data = case_mod.load_case(case_dir)
        assert any("Follow up" in n.get("text", "") for n in data["notes"])
        # Timeline sub-tab has events.
        assert "note.add" in window.cases_panel.timeline_view.toPlainText()
    finally:
        window.close()


def test_inspector_marks_styxnet_candidates(qapp):
    from ominis_workstation.widgets import Inspector

    inspector = Inspector()
    inspector.show_result({
        "title": "acmelabs - Overview - GitHub",
        "url": "https://github.com/acmelabs",
        "engine": "styxnet",
        "position": 1,
        "profile_platform": "GitHub",
        "signal": "styxnet",
        "status": 200,
        "snippet": "candidate profile",
    })
    labels = " ".join(label.text() for label in inspector.findChildren(QLabel))
    assert "CANDIDATE PROFILE" in labels
    assert "StyxNet candidate" in labels
    # Page-verified results still show the detected-profile heading.
    inspector.show_result({
        "title": "acmelabs - Overview - GitHub",
        "url": "https://github.com/acmelabs",
        "engine": "styxnet",
        "position": 1,
        "profile_platform": "GitHub",
        "signal": "metadata",
        "status": 200,
    })
    labels = " ".join(label.text() for label in inspector.findChildren(QLabel))
    assert "DETECTED PROFILE" in labels and "Page metadata" in labels


def _fake_search_report():
    from ominis_src import report

    outcome = report.SearchReport(query="octocat", engines=["styxnet"])
    outcome.styxnet = True
    outcome.engines = ["styxnet"]
    outcome.records = [report.SearchRecord(
        title="Octocat on GitHub", url="https://github.com/octocat",
        engine="styxnet", snippet="profile", position=1,
        platform="GitHub", category="dev", confidence=90)]
    outcome.profiles = [{
        "platform": "GitHub", "profile_url": "https://github.com/octocat",
        "handle": "octocat", "category": "dev", "confidence": 90,
        "source": "styxnet",
    }]
    outcome.styxnet_meta = {"engines": 1, "elapsed_ms": 10, "archive_id": ""}
    return outcome


def test_window_on_finished_auto_adds_to_active_case(qapp, monkeypatch, tmp_path):
    from ominis_src import styxnet
    from ominis_workstation import backend, main_window

    monkeypatch.setattr(main_window, "QSettings", MemorySettings)
    monkeypatch.setattr(styxnet, "load_key", lambda explicit="": "")
    window = main_window.MainWindow()
    try:
        workspace = tmp_path / "ws"
        window.cases_panel.set_workspace(workspace)
        case_dir = workspace / "auto"
        window.cases_panel.workspace = workspace
        case_mod.init_case(case_dir, name="Auto Case")
        window.cases_panel.refresh()
        window.cases_panel.activate_case(case_dir)
        window.cases_panel.auto_add.setChecked(True)
        payload = backend.search_payload(_fake_search_report(), {}, 15)
        window._on_finished(payload)
        data = case_mod.load_case(case_dir)
        assert len(data["observations"]["records"]) == 1
        assert len(data["observations"]["profiles"]) == 1
        assert len(window.graph_view._scene.node_items) >= 2
    finally:
        window.close()
