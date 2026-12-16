"""Tests for cross-profile correlation, pivot extraction and forensic fields."""

import asyncio
import hashlib
import json
from pathlib import Path

import httpx

from ominis_src import (correlate, orchestrator, page_inspector, report_writer,
                        username, validation)


def _profile(platform, url, **extra):
    row = {
        "platform": platform,
        "profile_url": url,
        "handle": extra.pop("handle", "acme"),
        "display_name": extra.pop("display_name", ""),
        "bio": extra.pop("bio", ""),
        "avatar_url": extra.pop("avatar_url", ""),
        "external_links": extra.pop("external_links", []),
        "emails": extra.pop("emails", []),
        "social_handles": extra.pop("social_handles", {}),
        "signal": "profile_match",
        "confidence": 92,
    }
    row.update(extra)
    return row


# ── clustering ───────────────────────────────────────────────────────────
def test_shared_email_clusters_profiles():
    clusters = correlate.build_clusters([
        _profile("GitHub", "https://github.com/acme",
                 emails=["acme@example.org"]),
        _profile("GitLab", "https://gitlab.com/acme",
                 emails=["ACME@example.org"]),
        _profile("Reddit", "https://reddit.com/u/acme",
                 emails=["other@example.org"]),
    ])
    assert len(clusters) == 1
    cluster = clusters[0]
    assert cluster["size"] == 2
    assert {p["platform"] for p in cluster["profiles"]} == {"GitHub", "GitLab"}
    assert any(reason["kind"] == "email" for reason in cluster["reasons"])
    assert cluster["confidence"] >= 80


def test_shared_avatar_path_clusters_but_placeholder_avatar_does_not():
    clusters = correlate.build_clusters([
        _profile("GitHub", "https://github.com/acme",
                 avatar_url="https://cdn.example/u/42.png?size=64"),
        _profile("GitLab", "https://gitlab.com/acme",
                 avatar_url="https://cdn.example/u/42.png?size=256"),
    ])
    assert len(clusters) == 1
    assert any(r["kind"] == "avatar" for r in clusters[0]["reasons"])

    placeholders = correlate.build_clusters([
        _profile("GitHub", "https://github.com/acme",
                 avatar_url="https://cdn.example/static/default-avatar.png"),
        _profile("GitLab", "https://gitlab.com/acme",
                 avatar_url="https://cdn.example/static/default-avatar.png"),
    ])
    assert placeholders == []


def test_shared_external_link_and_display_name_bio_clusters():
    by_link = correlate.build_clusters([
        _profile("GitHub", "https://github.com/acme",
                 external_links=["https://acme.example/"]),
        _profile("Mastodon", "https://mastodon.social/@acme",
                 external_links=["https://www.acme.example"]),
    ])
    assert len(by_link) == 1
    assert any(r["kind"] == "external_link" for r in by_link[0]["reasons"])

    by_text = correlate.build_clusters([
        _profile("GitHub", "https://github.com/acme",
                 display_name="Acme Person", bio="Open source security builder"),
        _profile("GitLab", "https://gitlab.com/acme",
                 display_name="Acme Person", bio="Open source security builder"),
    ])
    assert len(by_text) == 1
    kinds = {r["kind"] for r in by_text[0]["reasons"]}
    assert kinds == {"display_name", "bio"}
    assert by_text[0]["confidence"] >= 80


def test_cross_linked_social_handle_clusters_via_twitter_host_hint():
    clusters = correlate.build_clusters([
        _profile("X (Twitter)", "https://x.com/acme", handle="acme"),
        _profile("GitHub", "https://github.com/acme", handle="acme",
                 social_handles={"twitter.com": "acme"}),
    ])
    assert len(clusters) == 1
    assert any(r["kind"] == "social_link" for r in clusters[0]["reasons"])


def test_social_link_handles_accept_url_values_and_placeholder_avatars():
    at_cluster = correlate.build_clusters([
        _profile("X (Twitter)", "https://x.com/acme", handle="acme"),
        _profile("GitHub", "https://github.com/acme", handle="acme",
                 social_handles={"twitter.com": "@acme"}),
    ])
    assert len(at_cluster) == 1 and at_cluster[0]["size"] == 2

    url_cluster = correlate.build_clusters([
        _profile("Mastodon", "https://mastodon.social/@acme", handle="acme"),
        _profile("GitLab", "https://gitlab.com/acme", handle="acme",
                 social_handles={"mastodon.social":
                                 "https://mastodon.social/@acme"}),
    ])
    assert len(url_cluster) == 1 and url_cluster[0]["size"] == 2
    assert any(r["kind"] == "social_link" for r in url_cluster[0]["reasons"])

    # A real avatar whose img class happens to include "icon" is still valid
    # structural evidence (only placeholder source URLs are excluded).
    assert validation.profile_structure_score(
        '<img class="avatar icon" src="/u/123.jpg">'
        "<p>12 followers</p>", "12 followers") == 2


def test_no_false_clustering_for_generic_or_unrelated_profiles():
    assert correlate.build_clusters([
        _profile("One", "https://one.example/acme", display_name="Profile",
                 bio="Hello"),
        _profile("Two", "https://two.example/acme", display_name="Profile",
                 bio="Hello"),
    ]) == []
    assert correlate.build_clusters([
        _profile("One", "https://one.example/acme", handle="acme",
                 display_name="Acme", emails=["a@example.org"]),
        _profile("Two", "https://two.example/other", handle="other",
                 display_name="Other", emails=["b@example.org"]),
    ]) == []
    # Duplicate URL rows are one profile, not a cluster of two.
    assert correlate.build_clusters([
        _profile("One", "https://one.example/acme"),
        _profile("One", "https://one.example/acme/"),
    ]) == []


# ── pivots ───────────────────────────────────────────────────────────────
def test_pivots_dedupe_and_exclude_searched_username():
    rows = [
        _profile("GitHub", "https://github.com/acme", handle="acme",
                 emails=["acme@example.org", "acme@example.org"],
                 external_links=["https://acme.example/site",
                                 "https://acme.example/site"],
                 social_handles={"twitter.com": "acme",
                                 "github.com": "acme"}),
        _profile("GitLab", "https://gitlab.com/acme", handle="acme",
                 emails=["ACME@example.org"],
                 external_links=["https://acme.example/blog"],
                 social_handles={"mastodon.social": "acme_alt"}),
        _profile("Bad", "javascript:alert(1)", external_links=["javascript:x"]),
    ]
    pivots = correlate.suggest_pivots(rows, searched_username="acme")
    values = [(p["kind"], p["value"]) for p in pivots]
    assert all(not (kind == "username" and value == "acme")
               for kind, value in values)
    assert ("email", "acme@example.org") in values
    assert ("domain", "acme.example") in values
    # Emails also yield their domain as a pivot.
    assert ("domain", "example.org") in values
    assert ("url", "https://acme.example/site") in values
    assert ("username", "acme_alt") in values
    # Dedupe is case-insensitive.
    assert len([v for v in values if v[0] == "email"]) == 1
    assert not any(value.startswith("javascript:") for _, value in values)


def test_pivots_respect_limit_and_sources():
    rows = [_profile("GitHub", "https://github.com/acme", handle="acme",
                     emails=[f"user{i}@example.org" for i in range(5)],
                     external_links=[f"https://site{i}.example" for i in range(5)])]
    pivots = correlate.suggest_pivots(rows, limit=4)
    assert len(pivots) == 4
    assert all(p["source_profile"] == "https://github.com/acme" for p in pivots)


# ── username.run integration + report serialization ─────────────────────
def test_username_run_populates_clusters_pivots_and_reports(tmp_path, monkeypatch):
    async def fake_sweep(username_name, templates, **kwargs):
        return [
            username.Hit(
                username=username_name, url="https://github.com/acme",
                status=200, matched=True, match="metadata",
                platform="GitHub", category="dev", confidence=90,
                handle="acme", signal="profile_match",
                detail="Handle found in page title.",
                display_name="Acme Person", bio="Open source builder",
                avatar_url="https://cdn.example/u/42.png",
                emails=["acme@example.org"],
                external_links=["https://acme.example"],
                social_handles={"twitter.com": "acme"},
                fetched_at="2026-12-16T00:00:00+00:00",
                content_sha256="a" * 64,
            ),
            username.Hit(
                username=username_name, url="https://gitlab.com/acme",
                status=200, matched=True, match="metadata",
                platform="GitLab", category="dev", confidence=90,
                handle="acme", signal="profile_match",
                detail="Handle found in page title.",
                display_name="Acme Person",
                avatar_url="https://cdn.example/u/42.png?size=64",
                emails=["acme@example.org"],
            ),
        ]

    monkeypatch.setattr(username, "_sweep_templates", fake_sweep)
    outcome = asyncio.run(username.run(
        "acme", platforms=["https://github.com/{u}", "https://gitlab.com/{u}"],
        web_search=False))
    assert len(outcome.found) == 2
    assert len(outcome.clusters) == 1
    assert outcome.clusters[0]["size"] == 2
    assert outcome.summary()["clusters"] == 1
    assert outcome.summary()["pivots"] == len(outcome.pivots) > 0
    assert all(p["value"] != "acme" for p in outcome.pivots
               if p["kind"] == "username")

    written = username.write(outcome, tmp_path,
                             ("json", "jsonl", "csv", "md", "txt", "html"))
    payload = json.loads(Path(written["json"]).read_text(encoding="utf-8"))
    assert payload["clusters"] == outcome.clusters
    assert payload["pivots"] == outcome.pivots
    assert payload["profiles"][0]["fetched_at"] == "2026-12-16T00:00:00+00:00"
    assert payload["profiles"][0]["content_sha256"] == "a" * 64
    html = Path(written["html"]).read_text(encoding="utf-8")
    assert "Identity clusters" in html and "Suggested pivots" in html
    assert "Content SHA-256" in html
    md = Path(written["md"]).read_text(encoding="utf-8")
    assert "## Identity clusters" in md and "## Suggested pivots" in md
    txt = Path(written["txt"]).read_text(encoding="utf-8")
    assert "Identity clusters" in txt and "Suggested pivots" in txt
    jsonl = Path(written["jsonl"]).read_text(encoding="utf-8").splitlines()
    types = {json.loads(line)["type"] for line in jsonl}
    assert "clusters" in types and "pivots" in types
    header = Path(written["csv"]).read_text(encoding="utf-8").splitlines()[0]
    assert "fetched_at" in header and "content_sha256" in header


# ── forensic evidence fields ─────────────────────────────────────────────
def test_forensic_timestamp_and_hash_on_evidence_and_hits():
    body = "<title>Acme (@acme) | Example</title><body><h1>Acme</h1><p>acme</p></body>"
    ev = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme", body)
    assert ev.fetched_at
    assert ev.content_sha256 == hashlib.sha256(body.encode("utf-8")).hexdigest()

    # Rejected pages still carry provenance when a response body was received.
    rejected = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 404,
        "https://example.com/acme", "not found")
    assert rejected.signal == "not_found"
    assert rejected.content_sha256 == hashlib.sha256(b"not found").hexdigest()

    hit = username._hit_from_evidence(ev)
    assert hit.fetched_at == ev.fetched_at
    assert hit.content_sha256 == ev.content_sha256


def test_check_one_records_forensic_hash_and_timestamp():
    html = ("<title>Acme (@acme) | Example</title><body>"
            "<img class='avatar' src='/a.png'><p>Acme profile, 12 followers</p>"
            "</body>")
    def handler(request):
        return httpx.Response(200, text=html, request=request)
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await username.check_one(client, "acme", "https://example.com/")
    hit = asyncio.run(run())
    assert hit.found is True
    assert hit.fetched_at
    assert hit.content_sha256 == hashlib.sha256(html.encode("utf-8")).hexdigest()


# ── orchestrator/report-writer correlation parity ────────────────────────
def test_structured_report_and_writer_include_correlation(tmp_path):
    evidence = [
        page_inspector.Evidence(
            query="acme", url="https://github.com/acme",
            final_url="https://github.com/acme", status=200,
            signal="profile_match", detail="Handle found in page title.",
            platform="GitHub", handle="acme", display_name="Acme Person",
            emails=["acme@example.org"], fetched_at="2026-12-16T00:00:00+00:00",
            content_sha256="b" * 64),
        page_inspector.Evidence(
            query="acme", url="https://gitlab.com/acme",
            final_url="https://gitlab.com/acme", status=200,
            signal="profile_match", detail="Handle found in page title.",
            platform="GitLab", handle="acme",
            emails=["acme@example.org"], external_links=["https://acme.example"]),
    ]
    rep = orchestrator.StructuredReport(
        username="acme", query="acme", records=evidence, pages_fetched=2)
    data = rep.to_dict()
    assert len(data["clusters"]) == 1
    assert data["clusters"][0]["size"] == 2
    assert any(p["value"] == "acme@example.org" for p in data["pivots"])
    written = report_writer.write_report(
        rep, tmp_path, ("json", "jsonl", "csv", "md", "txt", "html"))
    payload = json.loads(Path(written["json"]).read_text(encoding="utf-8"))
    assert payload["clusters"] and payload["pivots"]
    assert payload["rows"][0]["content_sha256"] == "b" * 64
    md = Path(written["md"]).read_text(encoding="utf-8")
    assert "## Identity clusters" in md and "## Suggested pivots" in md
    txt = Path(written["txt"]).read_text(encoding="utf-8")
    assert "Identity cluster" in txt and "Suggested pivots" in txt
    html = Path(written["html"]).read_text(encoding="utf-8")
    assert "Identity clusters" in html and "Content SHA-256" in html
    csv_text = Path(written["csv"]).read_text(encoding="utf-8")
    assert "fetched_at" in csv_text.splitlines()[0]
