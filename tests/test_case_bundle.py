import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from ominis_src import case, case_bundle, cli
from ominis_src.case_bundle import create_bundle, verify_bundle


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
