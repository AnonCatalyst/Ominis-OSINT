import json

from ominis_src import case, cli, report


def _sample_payload():
    return {
        "schema": "ominis.report/2",
        "summary": {"query": "Acme Corp", "tool": "ominis-osint", "tool_version": "1.4.0"},
        "detections": {},
        "results": [
            {
                "title": "One",
                "url": "https://one.example/",
                "engine": "duckduckgo",
                "snippet": "Contact info@acme.test +1 415 555 0100",
                "position": 1,
                "status": 200,
                "final_url": "https://one.example/",
                "signal": "metadata",
                "detail": "meta",
                "matched": True,
                "scanned": True,
                "platform": "GitHub",
                "category": "dev",
                "confidence": 90,
                "handle": "acme",
                "page_title": "Acme",
                "page_description": "Acme page",
                "error": "",
            }
        ],
        "profiles": [
            {
                "platform": "GitHub",
                "profile_url": "https://github.com/acme",
                "category": "dev",
                "handle": "acme",
                "source": "metadata",
                "verified": True,
                "confidence": 90,
            }
        ],
        "entities": [],
        "captures": [],
    }


def test_case_init_add_show_report(tmp_path):
    case_dir = tmp_path / "investigation"
    data = case.init_case(case_dir, name="Acme Investigation")
    assert (case_dir / "case.json").is_file()
    assert data["name"] == "Acme Investigation"

    report_path = tmp_path / "Acme-Corp.json"
    report_path.write_text(json.dumps(_sample_payload()), encoding="utf-8")

    result = case.add_report(case_dir, report_path, label="initial")
    assert result["added_records"] == 1
    assert result["added_profiles"] == 1
    assert result["added_entities"] >= 1  # email/phone/domain/handle

    loaded = case.load_case(case_dir)
    summ = case.summary(loaded)
    assert summ["sources"] == 1
    assert summ["records"] == 1
    assert summ["profiles"] == 1
    assert summ["entities"] >= 1

    merged = case.build_report(loaded)
    paths = report.write_all(merged, tmp_path / "exports", ("json", "md", "html", "jsonl"))
    assert paths["json"].is_file()
    payload = json.loads(paths["json"].read_text(encoding="utf-8"))
    assert payload["summary"]["query"] == "case:Acme Investigation"
    assert len(payload["results"]) == 1
    assert len(payload["profiles"]) == 1


def test_case_imports_clusters_pivots_and_forensic_fields(tmp_path):
    case_dir = tmp_path / "identity"
    case.init_case(case_dir, name="Identity Case")
    payload = _sample_payload()
    payload["profiles"][0].update({
        "join_date": "2020-01-01", "fetched_at": "2026-12-16T00:00:00+00:00",
        "content_sha256": "a" * 64,
        "social_handles": {"twitter.com": "acme"},
        "external_links": ["https://acme.example"],
    })
    payload["results"][0].update({
        "fetched_at": "2026-12-16T00:00:00+00:00", "content_sha256": "b" * 64,
        "canonical_url": "https://one.example/",
    })
    payload["clusters"] = [{
        "cluster_id": 1, "size": 2, "confidence": 84,
        "profiles": [
            {"platform": "GitHub", "profile_url": "https://github.com/acme"},
            {"platform": "GitLab", "profile_url": "https://gitlab.com/acme"},
        ],
        "reasons": [{"kind": "email", "value": "acme@example.org",
                     "weight": 4, "profiles": ["https://github.com/acme"]}],
    }]
    payload["pivots"] = [{
        "kind": "email", "value": "acme@example.org",
        "platform": "GitHub", "source_profile": "https://github.com/acme",
    }]
    rp = tmp_path / "username-acme.json"
    rp.write_text(json.dumps(payload), encoding="utf-8")
    first = case.add_report(case_dir, rp, label="username:acme")
    assert first["added_clusters"] == 1
    assert first["added_pivots"] == 1
    second = case.add_report(case_dir, rp, label="duplicate")
    assert second["added_clusters"] == 0
    assert second["added_pivots"] == 0

    loaded = case.load_case(case_dir)
    summ = case.summary(loaded)
    assert summ["clusters"] == 1 and summ["pivots"] == 1
    profile = loaded["observations"]["profiles"][0]
    assert profile["fetched_at"] == "2026-12-16T00:00:00+00:00"
    assert profile["content_sha256"] == "a" * 64
    assert profile["join_date"] == "2020-01-01"
    assert profile["social_handles"] == {"twitter.com": "acme"}
    record = loaded["observations"]["records"][0]
    assert record["content_sha256"] == "b" * 64
    assert record["canonical_url"] == "https://one.example/"

    exported = case.case_report_payload(loaded)
    assert exported["clusters"] and exported["clusters"][0]["cluster_id"] == 1
    assert exported["pivots"] and exported["pivots"][0]["value"] == "acme@example.org"
    pivots = case.suggest_pivots(loaded)
    email_pivots = [p for p in pivots if p["kind"] == "email"
                    and p["value"] == "acme@example.org"]
    assert email_pivots
    assert "verified metadata" in email_pivots[0]["reason"]


def test_case_dedupes_records_profiles_entities(tmp_path):
    case_dir = tmp_path / "case"
    case.init_case(case_dir, name="Dedup")
    rp = tmp_path / "r.json"
    rp.write_text(json.dumps(_sample_payload()), encoding="utf-8")
    case.add_report(case_dir, rp)
    case.add_report(case_dir, rp)
    loaded = case.load_case(case_dir)
    summ = case.summary(loaded)
    assert summ["sources"] == 2
    assert summ["records"] == 1
    assert summ["profiles"] == 1
    # entities deduped by type+value
    values = [(e["type"], e["value"]) for e in loaded["observations"]["entities"]]
    assert len(values) == len(set(values))


def test_case_note(tmp_path):
    case_dir = tmp_path / "case"
    case.init_case(case_dir)
    case.add_note(case_dir, "Check registrar history")
    loaded = case.load_case(case_dir)
    assert loaded["notes"][0]["text"] == "Check registrar history"
    assert any(ev["event"] == "note.add" for ev in loaded["timeline"])


def test_case_open_and_list(tmp_path):
    root = tmp_path / "cases"
    a = root / "a"
    b = root / "b"
    case.init_case(a, name="Case A")
    case.init_case(b, name="Case B")
    opened = case.open_case(a)
    assert opened.get("last_opened_at")
    items = case.list_cases(root)
    names = {i["name"] for i in items}
    assert names == {"Case A", "Case B"}
    assert all("path" in i for i in items)


def test_cli_case_commands(tmp_path, capsys):
    case_dir = tmp_path / "mycase"
    report_path = tmp_path / "Acme.json"
    report_path.write_text(json.dumps(_sample_payload()), encoding="utf-8")

    rc = cli.main(["case", "init", str(case_dir), "--name", "Acme Case"])
    assert rc == 0
    assert "case:" in capsys.readouterr().out.lower()

    rc = cli.main(["case", "add", str(case_dir), str(report_path)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "+1 records" in out

    rc = cli.main(["case", "show", str(case_dir), "--json"])
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert rc == 0
    assert payload["name"] == "Acme Case"
    assert payload["records"] == 1

    rc = cli.main(["case", "report", str(case_dir), "--format", "json,md", "--out", str(tmp_path / "exports")])
    out = capsys.readouterr().out
    assert rc == 0
    assert "json:" in out
    assert (tmp_path / "exports" / "case-Acme-Case.json").is_file()

    rc = cli.main(["case", "pivots", str(case_dir), "--json"])
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert rc == 0
    assert payload["case"] == "Acme Case"
    assert any(p["kind"] == "username" and p["value"] == "acme" for p in payload["pivots"])

    rc = cli.main(["case", "export", str(case_dir), "--out", str(tmp_path / "exports" / "full.case.json")])
    out = capsys.readouterr().out
    assert rc == 0
    exported = json.loads((tmp_path / "exports" / "full.case.json").read_text(encoding="utf-8"))
    assert exported["case"]["name"] == "Acme Case"
    assert exported["summary"]["query"] == "case:Acme Case"
