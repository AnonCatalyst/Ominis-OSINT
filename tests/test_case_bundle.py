import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from ominis_src import case, case_bundle, cli
from ominis_src.case_bundle import create_bundle, verify_bundle


def _rewrite_zip(source, target, *, skip=(), replace=None, extra=None):
    replace = replace or {}
    extra = extra or {}
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(target, "w") as output:
        for name in original.namelist():
            if name in skip:
                continue
            output.writestr(name, replace[name] if name in replace else original.read(name))
        for name, content in extra.items():
            output.writestr(name, content)


@pytest.fixture
def workspace(tmp_path):
    folder = tmp_path / "case"
    case.init_case(folder)
    source = tmp_path / "original.json"
    source.write_bytes(b'{"results":[]}')
    case.add_report(folder, source)
    return folder, source, tmp_path / "case.zip"


def test_portability_and_same_size_change(workspace, capsys):
    folder, source, bundle = workspace
    assert cli.main(["case", "bundle", str(folder), "--out", str(bundle)]) == 0
    with zipfile.ZipFile(bundle) as archive:
        data = json.loads(archive.read("case.json"))
        assert data["sources"][0]["path"] == "sources/0001.json"
        assert archive.read("sources/0001.json") == source.read_bytes()
    source.unlink()
    assert cli.main(["case", "verify", str(bundle)]) == 0
    changed = bundle.with_name("changed.zip")
    with zipfile.ZipFile(bundle) as original, zipfile.ZipFile(changed, "w") as output:
        for name in original.namelist():
            content = original.read(name)
            if name == "sources/0001.json":
                content = content.replace(b"results", b"records")
            output.writestr(name, content)
    assert cli.main(["case", "verify", str(changed)]) == 1
    assert "changed: sources/0001.json" in capsys.readouterr().out


def test_protect_inputs_and_aliases(workspace):
    folder, source, bundle = workspace
    bundle.hardlink_to(source)
    for path in (folder / "case.json", source, bundle):
        before = path.read_bytes()
        with pytest.raises(ValueError, match="overwrite"):
            create_bundle(folder, path)
        assert path.read_bytes() == before


def test_failed_export_preserves_previous_bundle(workspace, capsys):
    folder, source, bundle = workspace
    create_bundle(folder, bundle)
    before = bundle.read_bytes()
    source.write_bytes(b"{}")
    with pytest.raises(ValueError, match="changed since import"):
        create_bundle(folder, bundle)
    source.unlink()
    assert cli.main(["case", "bundle", str(folder), "--out", str(bundle)]) == 1
    assert source.name in capsys.readouterr().err
    assert bundle.read_bytes() == before


def test_changed_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "case"
    case.init_case(folder)
    Path("input.json").write_bytes(b"{}")
    case.add_report(folder, "input.json")
    monkeypatch.chdir(folder)
    Path("input.json").write_bytes(b'{"other":true}')
    assert verify_bundle(create_bundle(folder, "test.zip"))["ok"]


def test_reader_sees_previous_case_until_publish(workspace, monkeypatch):
    folder, _, bundle = workspace
    replace = Path.replace

    def before_publish(staged, target):
        if target == (folder / "case.json").resolve():
            assert not case.load_case(folder)["notes"]
            create_bundle(folder, bundle)
        return replace(staged, target)

    monkeypatch.setattr(Path, "replace", before_publish)
    case.add_note(folder, "updated")
    assert case.load_case(folder)["notes"]
    assert verify_bundle(bundle)["ok"]


@pytest.mark.parametrize("content", [None, b"[]", b"null", b"{}"])
def test_missing_or_invalid_case(tmp_path, content):
    path = tmp_path / "bad.zip"
    files = []
    with zipfile.ZipFile(path, "w") as archive:
        if content is not None:
            archive.writestr("case.json", content)
            files.append({"path": "case.json", "size": len(content),
                          "sha256": hashlib.sha256(content).hexdigest()})
        archive.writestr("manifest.json", json.dumps({"schema": case_bundle.SCHEMA, "files": files}))
    assert not verify_bundle(path)["ok"]


def test_invalid_manifest(tmp_path):
    path = tmp_path / "bad.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("manifest.json", "[]")
    assert not verify_bundle(path)["ok"]


@pytest.mark.parametrize("limit", ["MAX_REPORT", "MAX_CASE", "MAX_MANIFEST"])
def test_uncompressed_limits(workspace, monkeypatch, limit):
    folder, _, bundle = workspace
    create_bundle(folder, bundle)
    monkeypatch.setattr(case_bundle, limit, 1)
    assert not verify_bundle(bundle)["ok"]
    with pytest.raises(ValueError, match="size limit"):
        create_bundle(folder, bundle)


def test_verify_reports_missing_and_unexpected_entries(workspace):
    folder, _, bundle = workspace
    create_bundle(folder, bundle)

    missing = bundle.with_name("missing-entry.zip")
    _rewrite_zip(bundle, missing, skip=("sources/0001.json",))
    result = verify_bundle(missing)
    assert not result["ok"]
    assert "missing: sources/0001.json" in result["problems"]

    extra = bundle.with_name("unexpected-entry.zip")
    _rewrite_zip(bundle, extra, extra={"notes.txt": b"unlisted"})
    result = verify_bundle(extra)
    assert not result["ok"]
    assert any(problem.startswith("unexpected:") and "notes.txt" in problem
               for problem in result["problems"])


def test_verify_cross_checks_case_sources_against_manifest(workspace):
    folder, _, bundle = workspace
    create_bundle(folder, bundle)
    with zipfile.ZipFile(bundle) as original:
        data = json.loads(original.read("case.json"))
        manifest = json.loads(original.read("manifest.json"))
    data["sources"][0]["sha256"] = "0" * 64
    case_content = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()
    for entry in manifest["files"]:
        if entry["path"] == "case.json":
            entry["sha256"] = hashlib.sha256(case_content).hexdigest()
            entry["size"] = len(case_content)
    manifest_content = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode()
    mismatched = bundle.with_name("mismatched-sources.zip")
    _rewrite_zip(bundle, mismatched, replace={
        "case.json": case_content,
        "manifest.json": manifest_content,
    })
    result = verify_bundle(mismatched)
    assert not result["ok"]
    assert any("invalid case source" in problem for problem in result["problems"])


@pytest.mark.parametrize("files", [
    [{"path": "../case.json", "sha256": "0" * 64, "size": 0}],
    [{"path": "sources/1.json", "sha256": "0" * 64, "size": 0}],
    [{"path": "case.json", "sha256": "0" * 64, "size": 0},
     {"path": "case.json", "sha256": "0" * 64, "size": 0}],
])
def test_manifest_rejects_unsafe_or_duplicate_paths(tmp_path, files):
    path = tmp_path / "bad.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("manifest.json", json.dumps({
            "schema": case_bundle.SCHEMA, "files": files}))
    result = verify_bundle(path)
    assert not result["ok"]
    assert result["problems"]


def test_empty_case_bundle_creates_parent_and_verifies(tmp_path):
    folder = tmp_path / "empty"
    case.init_case(folder)
    bundle = tmp_path / "nested" / "out" / "empty.zip"
    assert create_bundle(folder, bundle) == bundle
    assert verify_bundle(bundle) == {"ok": True, "problems": []}
    with zipfile.ZipFile(bundle) as archive:
        assert sorted(archive.namelist()) == ["case.json", "manifest.json"]
        assert json.loads(archive.read("case.json"))["sources"] == []


def test_legacy_relative_report_resolves_against_case_directory(tmp_path, monkeypatch):
    folder = tmp_path / "case"
    case.init_case(folder)
    legacy = folder / "legacy.json"
    legacy.write_bytes(b'{"results": []}')
    data = case.load_case(folder)
    data["sources"] = [{
        "path": "legacy.json",
        "sha256": hashlib.sha256(legacy.read_bytes()).hexdigest(),
        "imported_at": "2026-01-01T00:00:00Z",
        "query": "",
        "label": "legacy",
    }]
    case.save_case(folder, data)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    bundle = elsewhere / "legacy.zip"
    assert create_bundle(folder, bundle) == bundle
    assert verify_bundle(bundle) == {"ok": True, "problems": []}
    with zipfile.ZipFile(bundle) as archive:
        imported = json.loads(archive.read("case.json"))
        assert imported["sources"][0]["path"] == "sources/0001.json"


@pytest.mark.parametrize("kind", ["missing", "not-zip", "empty-zip"])
def test_verify_handles_unreadable_bundles(tmp_path, kind):
    path = tmp_path / "bundle.zip"
    if kind == "not-zip":
        path.write_bytes(b"not a zip archive")
    elif kind == "empty-zip":
        with zipfile.ZipFile(path, "w"):
            pass
    result = verify_bundle(path)
    assert result["ok"] is False
    assert result["problems"]


def test_cli_verify_success_and_failure_output(workspace, tmp_path, capsys):
    folder, _, bundle = workspace
    create_bundle(folder, bundle)
    assert cli.main(["case", "verify", str(bundle)]) == 0
    assert capsys.readouterr().out.strip() == "bundle verified"

    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not a zip archive")
    assert cli.main(["case", "verify", str(bad)]) == 1
    captured = capsys.readouterr()
    assert captured.out.strip()
    assert "bundle verified" not in captured.out
    assert "Traceback" not in captured.err
