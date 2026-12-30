"""Documentation center, Documenter station, document/case bundles and UI polish."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import zipfile
from pathlib import Path

import pytest

from ominis_src import case as case_mod
from ominis_src import case_bundle, doc_bundle


def _sample_payload(target: str = "acmelabs") -> dict:
    return {
        "mode": "Web search",
        "target": target,
        "summary": {"results": 1, "profiles": 1, "engines": ["duckduckgo"]},
        "results": [{
            "title": "acmelabs - GitHub",
            "url": "https://github.com/acmelabs",
            "engine": "duckduckgo",
            "snippet": "profile",
            "position": 1,
            "platform": "GitHub",
            "confidence": 95,
            "matched": True,
            "signal": "metadata",
        }],
        "profiles": [{
            "platform": "GitHub",
            "profile_url": "https://github.com/acmelabs",
            "handle": "acmelabs",
            "category": "dev",
            "confidence": 95,
            "source": "metadata",
            "match": "metadata",
            "signal": "metadata",
            "matched": True,
            "verified": True,
        }],
    }


# --------------------------------------------------------------------------
# document bundles (non-GUI)
# --------------------------------------------------------------------------
def test_document_bundle_roundtrip_and_path_safety(tmp_path):
    src = tmp_path / "docs"
    (src / "sub").mkdir(parents=True)
    (src / "a.md").write_text("# A\n\nhello", encoding="utf-8")
    (src / "sub" / "b.txt").write_text("plain text", encoding="utf-8")
    (src / "blob.bin").write_bytes(b"\x00\x01binary")
    bundle = src / "docs.zip"
    info = doc_bundle.create_documents_bundle(src, bundle)
    assert info["file_count"] == 3
    assert bundle.is_file() and info["size"] == bundle.stat().st_size
    inspected = doc_bundle.inspect_bundle(bundle)
    assert inspected["verified"] and inspected["manifest_ok"]
    assert len(inspected["entries"]) == 3 and not inspected["errors"]
    assert doc_bundle.read_bundle_text(bundle, "a.md").startswith("# A")
    assert doc_bundle.read_bundle_text(bundle, "blob.bin") is None

    dest = tmp_path / "extract"
    extracted = doc_bundle.extract_bundle(bundle, dest)
    assert sorted(extracted) == ["a.md", "blob.bin", "sub/b.txt"]
    assert (dest / "sub" / "b.txt").read_text(encoding="utf-8") == "plain text"
    # Existing files are kept unless overwrite=True.
    (dest / "a.md").write_text("keep", encoding="utf-8")
    assert doc_bundle.extract_bundle(bundle, dest, ["a.md"]) == []
    assert (dest / "a.md").read_text(encoding="utf-8") == "keep"
    assert doc_bundle.extract_bundle(bundle, dest, ["a.md"], overwrite=True) == ["a.md"]
    assert (dest / "a.md").read_text(encoding="utf-8").startswith("# A")

    for bad in ("../evil", "/abs/path", "C:\\x", "a/../../b", "..", ""):
        with pytest.raises(doc_bundle.BundleError):
            doc_bundle.safe_member_path(bad)


def test_document_bundle_detects_tamper_and_unlisted(tmp_path):
    src = tmp_path / "d"
    src.mkdir()
    (src / "x.txt").write_text("hello", encoding="utf-8")
    bundle = tmp_path / "b.zip"
    doc_bundle.create_documents_bundle(src, bundle)
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bundle) as source, zipfile.ZipFile(bad, "w") as target:
        for entry in source.infolist():
            data = source.read(entry.filename)
            if entry.filename == "files/x.txt":
                data = b"HELLO"
            target.writestr(entry.filename, data)
        target.writestr("files/extra.txt", b"extra")
    info = doc_bundle.inspect_bundle(bad)
    assert not info["verified"]
    rows = {row["path"]: row for row in info["entries"]}
    assert rows["x.txt"]["status"] == "Mismatch"
    assert info["unlisted"] == ["files/extra.txt"]
    out = tmp_path / "out"
    assert doc_bundle.extract_bundle(bad, out, ["x.txt"]) == []
    assert not (out / "x.txt").exists()


def test_document_bundle_rejects_unsafe_manifest_and_bad_archives(tmp_path):
    evil = tmp_path / "evil.zip"
    manifest = {
        "schema": doc_bundle.BUNDLE_SCHEMA,
        "created_at": "2026-12-30T00:00:00Z",
        "source": "evil",
        "files": [{"path": "../evil.txt", "size": 1, "sha256": "0" * 64}],
    }
    with zipfile.ZipFile(evil, "w") as archive:
        archive.writestr("bundle.json", json.dumps(manifest))
        archive.writestr("files/../../evil.txt", b"x")
    info = doc_bundle.inspect_bundle(evil)
    assert not info["verified"] and info["entries"] == [] and info["errors"]
    with pytest.raises(doc_bundle.BundleError):
        doc_bundle.extract_bundle(evil, tmp_path / "out")
    not_zip = tmp_path / "not.zip"
    not_zip.write_text("not a zip", encoding="utf-8")
    assert not doc_bundle.inspect_bundle(not_zip)["verified"]
    assert not doc_bundle.inspect_bundle(tmp_path / "missing.zip")["verified"]


# --------------------------------------------------------------------------
# case documents + case bundle support
# --------------------------------------------------------------------------
def test_attach_document_and_case_bundle_includes_documents(tmp_path):
    case_dir = tmp_path / "case1"
    case_mod.init_case(case_dir, name="Docs Case")
    doc = tmp_path / "brief.md"
    doc.write_text("# Brief\n\nhello evidence", encoding="utf-8")
    first = case_mod.attach_document(case_dir, doc, title="Brief")
    assert first["added"] is True
    assert first["entry"]["path"] == "documents/brief.md"
    assert first["entry"]["sha256"] == hashlib.sha256(doc.read_bytes()).hexdigest()
    assert (case_dir / "documents" / "brief.md").is_file()
    summary = case_mod.summary(case_mod.load_case(case_dir))
    assert summary["documents"] == 1
    assert case_mod.attach_document(case_dir, doc)["added"] is False
    # Same file name with different content gets its own unique copy.
    doc.write_text("# Brief v2\n\nchanged", encoding="utf-8")
    second = case_mod.attach_document(case_dir, doc)
    assert second["added"] is True
    assert second["entry"]["path"] == "documents/brief-2.md"

    bundle = tmp_path / "case1.zip"
    case_bundle.create_bundle(case_dir, bundle)
    result = case_bundle.verify_bundle(bundle)
    assert result["ok"], result
    with zipfile.ZipFile(bundle) as archive:
        names = archive.namelist()
        assert "documents/0001-brief.md" in names
        assert "documents/0002-brief-2.md" in names
        data = json.loads(archive.read("case.json"))
        assert [entry["path"] for entry in data["documents"]] == [
            "documents/0001-brief.md", "documents/0002-brief-2.md"]
        assert archive.read("documents/0001-brief.md") == \
            (case_dir / "documents" / "brief.md").read_bytes()

    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(bundle) as source, zipfile.ZipFile(tampered, "w") as target:
        for entry in source.infolist():
            content = source.read(entry.filename)
            if entry.filename.startswith("documents/"):
                content = content.replace(b"hello", b"HELLO")
            target.writestr(entry.filename, content)
    bad = case_bundle.verify_bundle(tampered)
    assert not bad["ok"]
    assert any("changed: documents/" in problem for problem in bad["problems"])

    detached = case_mod.detach_document(case_dir, "documents/brief-2.md")
    assert detached["documents"] == 1
    assert not (case_dir / "documents" / "brief-2.md").exists()
    assert case_mod.summary(case_mod.load_case(case_dir))["documents"] == 1
    with pytest.raises(ValueError):
        case_mod.detach_document(case_dir, "documents/nope.md")
    # CLI export still carries the attached documents list.
    exported = tmp_path / "export.json"
    import ominis_src.cli as cli
    assert cli.main(["case", "export", str(case_dir), "--out", str(exported)]) == 0
    payload = json.loads(exported.read_text(encoding="utf-8"))
    assert payload["case"]["documents"][0]["title"] == "Brief"


def test_security_hardening_for_bundles(tmp_path):
    bad = tmp_path / "huge.zip"
    manifest = {
        "schema": doc_bundle.BUNDLE_SCHEMA,
        "created_at": "2026-12-30T00:00:00Z",
        "source": "huge",
        "files": [{
            "path": "big.bin",
            "size": doc_bundle.MAX_BUNDLE_BYTES + 1,
            "sha256": "0" * 64,
        }],
    }
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("bundle.json", json.dumps(manifest))
    info = doc_bundle.inspect_bundle(bad)
    assert not info["verified"]
    assert any("out of range" in error for error in info["errors"])
    # A crafted case.json cannot make create_bundle read outside the case.
    case_dir = tmp_path / "evil-case"
    case_mod.init_case(case_dir)
    secret = tmp_path / "secret.txt"
    secret.write_text("top secret", encoding="utf-8")
    data = case_mod.load_case(case_dir)
    data["documents"] = [{
        "title": "x", "path": "../secret.txt",
        "sha256": hashlib.sha256(secret.read_bytes()).hexdigest(),
        "size": secret.stat().st_size,
    }]
    case_mod.save_case(case_dir, data)
    with pytest.raises(ValueError, match="invalid case document path"):
        case_bundle.create_bundle(case_dir, tmp_path / "evil.zip")


def test_extract_entities_captures_more_types():
    payload = {
        "profiles": [{
            "platform": "GitHub",
            "handle": "@acmelabs",
            "profile_url": "https://github.com/acmelabs",
            "bio": (
                "Contact ops@acmelabs.example or @acme_ops. Mirror 203.0.113.7 "
                "wallet bc1q" + "x" * 38 + " eth 0x" + "a" * 40
            ),
            "emails": ["hello@acmelabs.example"],
            "external_links": ["https://acmelabs.example/docs"],
            "user_id": "884219",
            "social_handles": {"mastodon": "https://mastodon.social/@acmelabs"},
        }],
        "results": [{
            "title": "Acme Labs",
            "url": "https://acmelabs.example/",
            "snippet": "IPv4 198.51.100.9 and @acme_ops",
        }],
    }
    entities = case_mod.extract_entities(payload)
    kinds = {ent["type"] for ent in entities}
    assert {"handle", "domain", "email", "url", "ip", "wallet", "user_id"} <= kinds
    values = {ent["value"] for ent in entities}
    assert "203.0.113.7" in values and "198.51.100.9" in values
    assert "acmelabs" in values and "acme_ops" in values
    assert any(value.startswith("btc:bc1q") for value in values)
    assert any(value.startswith("eth:0x") for value in values)
    assert "884219" in values
    graph = case_mod.build_graph({
        "observations": {"records": [], "profiles": [], "entities": entities,
                         "clusters": [], "pivots": []},
        "sources": [], "notes": [], "timeline": [], "name": "Entity Graph"})
    node_kinds = {node["kind"] for node in graph["nodes"]}
    assert {"ip", "wallet", "user_id"} <= node_kinds


# --------------------------------------------------------------------------
# GUI: Documentation / Documenter / Bundles
# --------------------------------------------------------------------------
pytest.importorskip("PySide6.QtCore", reason="PySide6 optional GUI dependency")

from PySide6.QtWidgets import QApplication  # noqa: E402

from ominis_workstation import bundle_ui, docs_ui  # noqa: E402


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


def test_documentation_panel_search_and_signal(qapp):
    panel = docs_ui.DocumentationPanel()
    assert panel.topics.count() == len(docs_ui.DOC_TOPICS) >= 8
    panel.search.setText("entity graph")
    assert 1 <= panel.topics.count() < len(docs_ui.DOC_TOPICS)
    assert "Graph" in panel.browser.toPlainText() or "graph" in panel.browser.toPlainText()
    panel.search.setText("zzzz-no-topic-match")
    assert panel.topics.count() == 1
    assert "No" in panel.browser.toPlainText()
    panel.search.clear()
    seen = []
    panel.documenterRequested.connect(lambda: seen.append(True))
    panel.documenter_btn.click()
    assert seen == [True]
    panel.set_documents_folder(Path.home())


def test_documenter_station_archive_editor_and_attach(qapp, tmp_path):
    folder = tmp_path / "docs"
    case_dir = tmp_path / "my-case"
    case_mod.init_case(case_dir, name="My Case")
    panel = docs_ui.DocumenterPanel(folder)
    assert [panel.tabs.tabText(i) for i in range(3)] == [
        "Document Archive", "Documenter", "Bundles"]
    panel.set_folder(folder)
    assert folder.is_dir()
    assert panel.editor.folder == folder and panel.bundles.source_folder == folder
    attached_events = []
    panel.caseDocumentAttached.connect(attached_events.append)
    panel.set_active_case(case_mod.case_path(case_dir))
    assert panel.editor.attach_btn.isEnabled()
    assert panel.archive.attach_btn.isEnabled()

    # Archive -> new document -> opens in the editor.
    created = panel.archive.new_document("case-note")
    assert created.exists() and created.name == "case-note.md"
    assert panel.tabs.currentWidget() is panel.editor
    tab = panel.editor._tab()
    assert tab is not None and tab.path == created.resolve()
    tab.editor.setPlainText("# Note\n\nInvestigation body\n")
    saved = panel.editor.save_tab(panel.editor.tabs.currentIndex())
    assert saved == created.resolve()
    assert "Investigation body" in created.read_text(encoding="utf-8")

    # Editor: new tab, filename + save, template and HTML export.
    tab2 = panel.editor.new_document()
    tab2.filename.setText("report")
    tab2.editor.setPlainText("# Report\n\n- finding one\n")
    saved2 = panel.editor.save_tab(panel.editor.tabs.indexOf(tab2))
    assert saved2 == (folder / "report.md").resolve() and saved2.exists()
    html_path = panel.editor.export_html(path=tmp_path / "report.html")
    assert html_path is not None and html_path.exists()
    html_text = html_path.read_text(encoding="utf-8").lower()
    assert "<html" in html_text and "finding one" in html_text
    tpl_tab = panel.editor.new_document()
    templated = panel.editor.insert_template("Timeline", panel.editor.tabs.indexOf(tpl_tab))
    assert "Timeline of Events" in templated.editor.toPlainText()
    # Exporting untrusted text/markdown must not emit raw script tags.
    evil_tab = panel.editor.new_document()
    evil_tab.filename.setText("untrusted")
    evil_tab.editor.setPlainText("<script>alert(1)</script>")
    evil_txt = panel.editor.export_html(
        panel.editor.tabs.indexOf(evil_tab), tmp_path / "untrusted.html")
    assert "<script>alert(1)</script>" not in evil_txt.read_text(encoding="utf-8").lower()
    evil_tab.kind.setCurrentText("md")
    evil_md = panel.editor.export_html(
        panel.editor.tabs.indexOf(evil_tab), tmp_path / "untrusted-md.html")
    assert "<script>alert(1)</script>" not in evil_md.read_text(encoding="utf-8").lower()

    # Archive preview and listing.
    panel.archive.refresh()
    assert panel.archive.tree.topLevelItemCount() >= 2
    panel.archive._select_path(saved2)
    assert "report.md" in panel.archive.preview_meta.text()
    assert "finding one" in panel.archive.preview.toPlainText()

    # Attach from editor and from archive.
    panel.editor.tabs.setCurrentWidget(tab2)
    attached = panel.editor.attach_current()
    assert attached and attached["added"] is True
    data = case_mod.load_case(case_dir)
    assert any(doc["title"] == "report" for doc in data["documents"])
    assert any(Path(evt).exists() for evt in attached_events)
    panel.archive._select_path(created)
    attached2 = panel.archive.attach_selected()
    assert attached2 and attached2["added"] is True
    assert case_mod.summary(case_mod.load_case(case_dir))["documents"] == 2

    # Archive folder navigation helpers.
    panel.archive.set_folder(folder, root=folder)
    sub = panel.archive.create_folder("Nested Notes")
    assert sub is not None and sub.is_dir()
    panel.archive.set_folder(sub, root=folder)
    assert panel.archive.up_btn.isEnabled()
    panel.archive.go_up()
    assert panel.archive.folder == folder


def test_bundle_panel_create_explore_extract_import_attach(qapp, tmp_path):
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "brief.md").write_text("# Brief\n\nbundled text", encoding="utf-8")
    (folder / "notes.txt").write_text("plain notes", encoding="utf-8")
    case_dir = tmp_path / "bundle-case"
    case_mod.init_case(case_dir, name="Bundle Case")
    panel = bundle_ui.BundlePanel(folder)
    panel.set_active_case(case_mod.case_path(case_dir))
    bundle = tmp_path / "docs-bundle.zip"
    created = panel.create_bundle(bundle)
    assert created is not None and created["file_count"] == 2
    assert panel._info is not None and panel._info["verified"] is True
    assert panel.tree.topLevelItemCount() == 2
    assert panel.attach_btn.isEnabled()
    # Preview a text entry.
    item = panel.tree.topLevelItem(0)
    panel.tree.setCurrentItem(item)
    selected = panel._selected_entry()
    assert selected is not None
    panel._update_preview()
    assert panel.preview.toPlainText() or panel.preview.toHtml()
    # Extract all and import into another folder.
    extracted = panel.extract_all(tmp_path / "extracted")
    assert sorted(extracted) == ["brief.md", "notes.txt"]
    assert (tmp_path / "extracted" / "notes.txt").read_text(encoding="utf-8") == "plain notes"
    imported = panel.import_to_documents(tmp_path / "imported")
    assert sorted(imported) == ["brief.md", "notes.txt"]
    assert (tmp_path / "imported" / "brief.md").is_file()
    # Attach the verified bundle entries to the active case.
    attached = panel.attach_to_case()
    assert len(attached) == 2
    assert case_mod.summary(case_mod.load_case(case_dir))["documents"] == 2
    # Verify toggles and loads cleanly; closing clears state.
    assert panel.verify_bundle(show_dialog=False) is True
    panel.close_bundle()
    assert panel._info is None and panel.tree.topLevelItemCount() == 0
    assert not panel.attach_btn.isEnabled()
    # A bundle missing from disk fails gracefully.
    assert panel.load_bundle(tmp_path / "missing.zip") is False


def test_main_window_new_tabs_settings_profiles_and_auto_case(qapp, monkeypatch, tmp_path):
    from ominis_src import styxnet
    from ominis_workstation import backend, main_window

    mem = MemorySettings()
    monkeypatch.setattr(main_window, "QSettings", lambda *a, **k: mem)
    monkeypatch.setattr(styxnet, "load_key", lambda explicit="": "")
    window = main_window.MainWindow()
    opened = []

    def fake_open_folder(path):
        target = Path(path)
        target.mkdir(parents=True, exist_ok=True)
        opened.append(target.resolve())
        return True

    monkeypatch.setattr(main_window, "open_folder", fake_open_folder)
    try:
        tabs = [window.tabs.tabText(i) for i in range(window.tabs.count())]
        assert tabs[-2:] == ["Documentation", "Documenter"]
        assert window.act_docs_center.text() == "Documentation center"
        assert window.act_documenter.text().startswith("Documenter")
        # Auto-create case toggle defaults to OFF.
        assert window.cases_panel.auto_add.isChecked() is False
        assert "Auto-create" in window.cases_panel.auto_add.text()

        # Profiles page derives rows from platform-tagged results/hits and
        # never shows a bare empty state.
        payload = {
            "mode": backend.MODE_SEARCH, "target": "Acme Labs",
            "elapsed_ms": 25,
            "summary": {"results": 1, "profiles": 0, "engines": ["bing"]},
            "results": [{
                "title": "acmelabs - GitHub", "url": "https://github.com/acmelabs",
                "engine": "bing", "position": 1, "platform": "GitHub",
                "confidence": 88, "matched": True, "signal": "metadata",
                "snippet": "profile",
            }],
            "profiles": [], "paths": {}, "errors": [],
        }
        workspace = tmp_path / "ws"
        window.cases_panel.set_workspace(workspace)
        window._on_finished(payload)
        assert window._active_case == ""
        assert list(workspace.glob("*/case.json")) == []   # toggle off: no auto case
        assert window.profiles_table.rowCount() == 1
        assert "1 detected profile(s)" in window.profiles_caption.text()
        assert "1 confirmed by page evidence" in window.profiles_caption.text()
        # Copy selection works (Ctrl+C helper on DataTable).
        window.results_table.selectRow(0)
        copied = window.results_table.copy_selection()
        assert "acmelabs - GitHub" in copied
        # Profiles table retains the subtle platform highlight.
        window.profiles_table.selectRow(0)
        platform_cell = window.profiles_table.item(0, 0)
        assert platform_cell is not None and platform_cell.font().bold()

        # Empty-profile payload gets a helpful caption.
        window._on_finished({
            "mode": backend.MODE_SEARCH, "target": "nothing", "elapsed_ms": 5,
            "summary": {"results": 0, "profiles": 0, "engines": ["bing"]},
            "results": [], "profiles": [], "paths": {}, "errors": [],
        })
        assert "0 profiles detected" in window.profiles_caption.text()

        # Open report folder: with no payload it opens the configured output
        # folder (and creates it); with a payload it opens the report folder.
        out_dir = tmp_path / "Reports Out"
        opened.clear()
        window.payload = None
        window.case_panel.out_dir.setText(str(out_dir))
        window.open_output()
        assert opened == [out_dir.resolve()] and out_dir.is_dir()
        report_file = tmp_path / "run" / "result.json"
        report_file.parent.mkdir(parents=True)
        report_file.write_text("{}", encoding="utf-8")
        window.payload = {"paths": {"json": str(report_file)}}
        window.open_output()
        assert opened[-1] == report_file.parent.resolve()

        # Toggle ON with no active case auto-creates a case and adds the run.
        window.payload = None
        window.cases_panel.auto_add.setChecked(True)
        window._on_finished(payload)
        cases = list(workspace.glob("*/case.json"))
        assert len(cases) == 1
        assert window._active_case.endswith("case.json")
        stored = case_mod.load_case(cases[0])
        assert len(stored["observations"]["records"]) == 1
        assert window.cases_panel.documents_list.count() == 1  # placeholder only

        # Attach a document from the Cases panel; it links and emits.
        doc = tmp_path / "case-note.md"
        doc.write_text("# Case note\n", encoding="utf-8")
        attached_events = []
        window.cases_panel.caseDocumentAttached.connect(attached_events.append)
        window.cases_panel.attach_documents([doc])
        assert case_mod.summary(case_mod.load_case(cases[0]))["documents"] == 1
        assert attached_events
        assert window.cases_panel.documents_list.count() == 1
        entry = window.cases_panel.documents_list.item(0).data(
            main_window.Qt.ItemDataRole.UserRole)
        assert isinstance(entry, dict) and entry["path"] == "documents/case-note.md"
        # Case bundle includes the attached document and verifies.
        bundle_path = tmp_path / "case-with-docs.zip"
        window.cases_panel.active_case = str(cases[0])
        assert window.cases_panel.bundle_case(bundle_path)
        verify = case_bundle.verify_bundle(bundle_path)
        assert verify["ok"], verify
        with zipfile.ZipFile(bundle_path) as archive:
            assert any(name.startswith("documents/") for name in archive.namelist())

        # Documenter attach flows into the same case and refreshes the panel.
        window.documenter_panel.set_folder(tmp_path / "docs2")
        window.documenter_panel.set_active_case(str(cases[0]))
        dt = window.documenter_panel.editor.new_document()
        dt.filename.setText("extra")
        dt.editor.setPlainText("# Extra\n")
        assert window.documenter_panel.editor.attach_current() is not None
        assert case_mod.summary(case_mod.load_case(cases[0]))["documents"] == 2

        # Settings dialog captures and persists more preferences.
        dialog = main_window.SettingsDialog(
            None, settings=mem, auto_check=True,
            documents_folder=str(tmp_path / "docs3"),
            styxnet_endpoint="", styxnet_engines=35,
            styxnet_scopes=("surface", "onion", "deep"),
            auto_add=True, out_dir=str(tmp_path / "out2"))
        dialog.out_dir_edit.setText(str(tmp_path / "out3"))
        dialog.auto_add_box.setChecked(False)
        dialog.auto_check_box.setChecked(False)
        dialog.docs_edit.setText(str(tmp_path / "docs4"))
        dialog.endpoint_edit.setText("https://example.invalid/styxnet/api")
        dialog.engines_spin.setValue(12)
        dialog.scope_boxes["onion"].setChecked(False)
        dialog._save_and_accept()
        assert mem.data["run/out_dir"] == str(tmp_path / "out3")
        assert mem.data["cases/auto_add"] is False
        assert mem.data["updates/auto_check"] is False
        assert mem.data["documents/folder"] == str(tmp_path / "docs4")
        assert mem.data["styxnet/endpoint"] == "https://example.invalid/styxnet/api"
        assert mem.data["run/styxnet_engines"] == 12
        assert mem.data["run/scopes"] == "surface,deep"
        # Custom StyxNet endpoint flows into the backend settings.
        monkeypatch.setattr(styxnet, "load_key", lambda explicit="": "sgn_" + "a" * 40)
        window._styxnet_endpoint = "https://example.invalid/styxnet/api"
        window.mode.setCurrentText(backend.MODE_STYXNET)
        window.target.setText("octocat")
        request = window._build_request()
        assert request.styxnet_endpoint == "https://example.invalid/styxnet/api"
        built = backend.build_settings(request)
        assert built.styxnet_endpoint == "https://example.invalid/styxnet/api"
    finally:
        window._pending_update = None
        window.close()
