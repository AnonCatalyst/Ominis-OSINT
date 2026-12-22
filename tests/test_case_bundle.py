import json
import zipfile

from ominis_src import case, cli
from ominis_src.case_bundle import create_bundle, verify_bundle


def test_bundle_is_portable_and_detects_changes(tmp_path):
    case_dir = tmp_path / "investigation"
    case.init_case(case_dir, name="Example")
    source = tmp_path / "original.json"
    source.write_text(json.dumps({"summary": {"query": "example"}, "results": []}), encoding="utf-8")
    case.add_report(case_dir, source)
    bundle = create_bundle(case_dir, tmp_path / "case.zip")
    assert verify_bundle(bundle) == {"ok": True, "problems": []}
    with zipfile.ZipFile(bundle) as archive:
        packaged_case = json.loads(archive.read("case.json"))
        assert packaged_case["sources"][0]["path"] == "sources/0001.json"
        assert archive.read("sources/0001.json") == source.read_bytes()

    source.unlink()
    assert verify_bundle(bundle)["ok"]
    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(bundle) as original, zipfile.ZipFile(tampered, "w") as changed:
        for name in original.namelist():
            content = original.read(name)
            changed.writestr(name, b"changed" if name == "sources/0001.json" else content)
    result = verify_bundle(tampered)
    assert not result["ok"]
    assert "changed: sources/0001.json" in result["problems"]
    assert cli.main(["case", "verify", str(tampered)]) == 1


def test_bundle_rejects_changed_source(tmp_path):
    case_dir = tmp_path / "investigation"
    case.init_case(case_dir)
    source = tmp_path / "report.json"
    source.write_text('{"results": []}', encoding="utf-8")
    case.add_report(case_dir, source)
    source.write_text('{"results": [1]}', encoding="utf-8")
    try:
        create_bundle(case_dir, tmp_path / "case.zip")
    except ValueError as exc:
        assert "changed since import" in str(exc)
    else:
        raise AssertionError("changed report was bundled")
