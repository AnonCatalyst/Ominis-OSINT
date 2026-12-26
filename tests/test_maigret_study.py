"""Regression tests for the Maigret 2026-12 falsification study deliverables."""

import csv
import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from ominis_src import username

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "docs" / "approach" / "audits" / "maigret-2026-12"
DATA = AUDIT / "data"
NEG = AUDIT / "negative-dataset"

pytestmark = pytest.mark.skipif(
    not (DATA / "validation-summary-final.json").exists(),
    reason="Maigret 2026-12 study data is not included in source distributions",
)


def _summary():
    return json.loads((DATA / "validation-summary-final.json").read_text(encoding="utf-8"))


def test_study_package_and_checksums():
    for name in ("README.md", "MAIGRET-VALIDATION-STUDY.md",
                 "MAIGRET-VALIDATION-STUDY.pdf", "SHA256SUMS.txt"):
        path = AUDIT / name
        assert path.exists() and path.stat().st_size > 1000, name
    assert (AUDIT / "MAIGRET-VALIDATION-STUDY.pdf").read_bytes()[:5] == b"%PDF-"
    lines = [ln for ln in (AUDIT / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) >= 20
    for line in lines:
        digest, rel = line.split("  ", 1)
        target = ROOT / rel
        assert target.exists(), rel
        assert hashlib.sha256(target.read_bytes()).hexdigest() == digest, rel
    # the published harness copies must not hard-code the study machine's paths
    for script in (ROOT / "tools" / "maigret_study").glob("maigret_*.py"):
        text = script.read_text(encoding="utf-8")
        assert "C:\\Users\\zerop" not in text, script.name


def test_final_dataset_closure_and_accepted_split():
    s = _summary()
    assert s["maigret_total_site_keys"] == 30130
    assert s["testable"] == 29484 and s["untestable"] == 646
    assert s["closure"]["closed"] is True
    tax = dict(s["taxonomy_counts"])
    assert tax.get("untestable") == 646
    assert sum(v for k, v in tax.items() if k != "untestable") == 29484
    assert s["accepted_total"] == tax.get("accepted", 0) + tax.get("accepted_after_multiuser_rescue", 0)
    split = s["acceptance_split"]
    assert split["accepted_both_checks_total"] == s["accepted_total"]
    with (DATA / "validation-results-final.csv").open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 30130
    accepted = [r for r in rows if r.get("accepted") == "True"]
    assert len(accepted) == s["accepted_total"]
    for col in ("claimed_profile_match", "unclaimed_control_ran",
                "unclaimed_not_found", "accepted_both_checks"):
        assert all(r[col] == "True" for r in accepted), col
    for col in ("claimed_content_sha256", "claimed_fetched_at",
                "unclaimed_content_sha256", "unclaimed_fetched_at"):
        assert all((r[col] or "").strip() for r in accepted), col
    # blocked / errored rows are never folded into a rejected bucket
    for r in rows:
        bucket = r.get("taxonomy_bucket") or ""
        if bucket in ("blocked_unverified", "error_unverified"):
            assert not bucket.startswith("rejected_")


def test_catalog_matches_merge_summary():
    s = _summary()
    merge = json.loads((DATA / "merge-summary.json").read_text(encoding="utf-8"))
    catalog = json.loads((ROOT / "ominis_src" / "platform_catalog.json").read_text(encoding="utf-8"))
    assert catalog["count"] == len(catalog["platforms"]) == merge["merged_total"]
    assert merge["merged_total"] == merge["base_catalog"] + merge["added"]
    assert s["accepted_for_merge_total"] == s["accepted_new_merge_eligible"] == merge["accepted_new"]
    assert username.catalog_count() == catalog["count"]
    for p in catalog["platforms"]:
        assert set(p) == {"name", "url", "category", "search_url", "group", "reliable"}
        assert p["url"].startswith(("http://", "https://"))


def test_merge_integrity_and_base_backup():
    """The pre-merge 5,110-catalog backup is intact and every merged entry passes schema/dedupe checks."""
    backup_path = DATA / "platform_catalog-base-5110.json"
    base = json.loads(backup_path.read_text(encoding="utf-8"))
    catalog = json.loads((ROOT / "ominis_src" / "platform_catalog.json").read_text(encoding="utf-8"))
    assert base["count"] == len(base["platforms"]) == 5110
    assert hashlib.sha256(backup_path.read_bytes()).hexdigest() == \
        "6a752d78214a18f9ce2b787fe6a58ae46e30fe868060e341e506f3ca19680a37"
    base_plats = base["platforms"]
    merged = catalog["platforms"]
    assert merged[:5110] == base_plats  # base entries are byte-for-value preserved at the head
    added = merged[5110:]
    assert len(added) == 7390 and catalog["count"] == len(merged) == 12500
    keys = {"name", "url", "category", "search_url", "group", "reliable"}
    assert all(set(p) == keys for p in added)
    assert all(p["url"].startswith(("http://", "https://")) and "{u}" in p["url"] for p in added)
    added_urls = [p["url"].lower() for p in added]
    assert len(set(added_urls)) == len(added) == 7390
    assert not (set(added_urls) & {p["url"].lower() for p in base_plats})
    assert len({p["url"].lower() for p in merged}) == 12322
    assert len({p["name"].casefold() for p in added}) == len(added)
    assert not ({p["name"].casefold() for p in added} & {p["name"].casefold() for p in base_plats})
    # loader: catalog + 155 legacy urls.txt templates not in the catalog
    assert username.catalog_count() == 12500
    assert len(username.load_platforms()) == 12477
    integrity = json.loads((DATA / "merge-integrity-167.json").read_text(encoding="utf-8"))
    assert integrity["ok"] is True and integrity["failed_checks"] == []
    smoke = json.loads((DATA / "merge-live-smoke-167.json").read_text(encoding="utf-8"))
    assert smoke["sample_size"] >= 24
    assert smoke["accepted_input_templates_in_catalog"] == 7390
    assert smoke["confirmed"] >= 25
    assert (DATA / "merge-live-smoke-167.json").stat().st_size > 1000


def test_negative_dataset_is_separate_and_unverified_safe():
    s = _summary()
    neg = json.loads((NEG / "negative_summary.json").read_text(encoding="utf-8"))
    con = sqlite3.connect(str(NEG / "maigret_negative.sqlite"))
    try:
        n = con.execute("SELECT COUNT(*) FROM negative_sources").fetchone()[0]
        classes = dict(con.execute(
            "SELECT negative_class, COUNT(*) FROM negative_sources GROUP BY negative_class").fetchall())
    finally:
        con.close()
    assert n == neg["negative_total"]
    assert classes == dict(neg["negative_classes"])
    assert neg["testable"] == 29484 and neg["untestable"] == 646
    assert neg["negative_total"] + neg["positive_excluded_total"] == 30130
    assert "accepted" not in classes and "accepted_after_multiuser_rescue" not in classes
    assert classes.get("blocked_unverified", 0) == dict(s["taxonomy_counts"]).get("blocked_unverified", 0)
    assert classes.get("error_unverified", 0) == dict(s["taxonomy_counts"]).get("error_unverified", 0)
    assert "untestable" in classes
    csv_rows = len((NEG / "NEGATIVE_DATASET.csv").read_text(encoding="utf-8-sig").splitlines()) - 1
    jsonl_rows = sum(1 for ln in (NEG / "NEGATIVE_DATASET.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip())
    assert csv_rows == jsonl_rows == n
    assert (NEG / "README.md").read_text(encoding="utf-8")


def test_retry_and_hard_phase_gates():
    s = _summary()
    rs = s["retry_summary"]
    assert rs["retried"] == 17246
    assert (rs["moved_to_accepted"] + rs["moved_to_rejected"]
            + rs["stayed_blocked_unverified"] + rs["stayed_error_unverified"]) == rs["retried"]
    hp = s["hard_phase_summary"]
    assert hp["total_untestable"] == 646
    assert hp["attempted"] == 645 and hp["structurally_untestable"] == 1
    assert hp["structurally_untestable_names"] == ["Byond"]
    assert hp["accepted_new_merge_eligible"] <= hp["accepted_total"]
    # audit conflicts are disclosed and never silently dropped
    audit = s.get("audit_summary", {})
    assert audit.get("tested", 0) == audit.get("targets", -1)
    assert audit.get("consistent", 0) + audit.get("conflicts", 0) == audit.get("tested", 0)
