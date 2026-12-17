"""Tests for email validation, classification, DNS/Gravatar/probes and CLI."""

import asyncio
import json
from pathlib import Path

from urllib.parse import urlsplit

import httpx
import pytest

from ominis_src import cli, email_intel, email_probes


# ── syntax and classification (no network) ──────────────────────────────
def test_email_syntax_valid_types_and_canonicalization():
    free = email_intel.validate_email_syntax("User.Name+tag@Gmail.com")
    assert free.valid and free.syntax_ok
    assert free.kind == "free"
    assert free.address == "User.Name+tag@gmail.com"
    assert free.normalized == "user.name+tag@gmail.com"
    assert free.canonical == "username@gmail.com"
    assert free.plus_tag == "tag"
    assert {"free_provider", "plus_addressed"} <= set(free.flags)

    role = email_intel.validate_email_syntax("admin@gmail.com")
    assert role.valid and role.kind == "role"
    assert {"role_account", "free_provider"} <= set(role.flags)

    corporate = email_intel.validate_email_syntax("alice@acme-corp.com")
    assert corporate.valid and corporate.kind == "corporate"
    assert "corporate_domain" in corporate.flags

    disposable = email_intel.validate_email_syntax("x@mailinator.com")
    assert disposable.valid and disposable.kind == "disposable"
    assert "disposable" in disposable.flags

    display = email_intel.validate_email_syntax("Alice Example <alice@example.com>")
    assert display.valid
    assert display.display_name == "Alice Example"
    assert display.address == "alice@example.com"


def test_email_idn_and_typo_suggestion():
    idn = email_intel.validate_email_syntax("user@bücher.example")
    assert idn.valid
    assert idn.domain_ascii == "xn--bcher-kva.example"
    assert "idn_domain" in idn.flags
    typo = email_intel.validate_email_syntax("alice@gmial.com")
    assert typo.valid
    assert typo.typo_suggestion == "alice@gmail.com"
    assert "typo_suspected" in typo.flags


@pytest.mark.parametrize("raw", [
    "", "no-at-sign", "a@@example.com", "a b@example.com", "a..b@example.com",
    ".alice@example.com", "alice.@example.com", "alice@-example.com",
    "alice@example-.com", "alice@example", "alice@example.c",
    "alice@example.123", "alice@exa mple.com", "a" * 65 + "@example.com",
    "alice@[127.0.0.1]", "ali\u00e7e@example.com",
])
def test_email_invalid_syntaxes(raw):
    report = email_intel.validate_email_syntax(raw)
    assert report.valid is False
    assert report.syntax_ok is False
    assert report.kind == "invalid"
    assert report.reasons


def test_split_email_inputs_multi_addresses_and_display_names():
    values = email_intel.split_email_inputs([
        "Alice <alice@example.com>, bob@example.com; carol@example.com",
        "dave@example.com\nAlice <alice@example.com>",
    ])
    assert values == [
        "Alice <alice@example.com>", "bob@example.com",
        "carol@example.com", "dave@example.com",
    ]


# ── DNS/MX provider resolution ───────────────────────────────────────────
def _dns_transport(google=None, cloudflare=None, calls=None):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if calls is not None:
            calls.append(url)
        parts = urlsplit(url)
        if parts.hostname == "dns.google":
            if isinstance(google, Exception):
                raise google
            return google if google is not None else httpx.Response(500, request=request)
        if parts.hostname == "cloudflare-dns.com":
            if isinstance(cloudflare, Exception):
                raise cloudflare
            return cloudflare if cloudflare is not None else httpx.Response(500, request=request)
        return httpx.Response(404, request=request)
    return httpx.MockTransport(handler)


def test_dns_mx_provider_and_platform_link():
    google = httpx.Response(200, json={
        "Status": 0,
        "Answer": [
            {"type": 15, "data": "20 alt2.aspmx.l.google.com."},
            {"type": 15, "data": "10 aspmx.l.google.com."},
            {"type": 1, "data": "1.2.3.4"},
        ]})
    report = asyncio.run(email_intel.verify_email_async(
        "alice@acme.com", check_dns=True, check_gravatar=False,
        check_probes=False, transport=_dns_transport(google=google)))
    assert report.valid
    assert report.dns_checked and report.deliverable is True
    assert report.mx_records == ["aspmx.l.google.com", "alt2.aspmx.l.google.com"]
    assert report.mail_provider == "Google Workspace / Gmail"
    assert report.mail_provider_url == "https://mail.google.com"
    assert "has_mx" in report.flags
    assert any(link["kind"] == "webmail" and link["platform"] == "Google Workspace / Gmail"
               for link in report.platform_links)


def test_dns_cloudflare_fallback_no_mx_and_error():
    cf = httpx.Response(200, json={
        "Status": 0,
        "Answer": [{"type": 15, "data": "10 mail.protection.outlook.com."}]})
    report = asyncio.run(email_intel.verify_email_async(
        "alice@corp.com", check_dns=True, check_gravatar=False,
        check_probes=False, transport=_dns_transport(cloudflare=cf)))
    assert report.mail_provider == "Microsoft 365 / Outlook"
    assert report.deliverable is True

    empty = httpx.Response(200, json={"Status": 0})
    no_mx = asyncio.run(email_intel.verify_email_async(
        "alice@nomx.example", check_dns=True, check_gravatar=False,
        check_probes=False, transport=_dns_transport(google=empty)))
    assert no_mx.deliverable is False
    assert "no_mx" in no_mx.flags

    broken = _dns_transport(google=httpx.ConnectError("down"),
                            cloudflare=httpx.ConnectError("down"))
    failed = asyncio.run(email_intel.verify_email_async(
        "alice@down.example", check_dns=True, check_gravatar=False,
        check_probes=False, transport=broken))
    assert failed.deliverable is None
    assert failed.dns_error
    assert "dns_error" in failed.flags


# ── Gravatar public profile ──────────────────────────────────────────────
def test_gravatar_profile_linking_and_registration_check():
    email = "alice@example.com"
    digest = email_intel.gravatar_hash(email)
    assert len(digest) == 64
    payload = {"entry": [{
        "displayName": "Alice Example",
        "profileUrl": "https://gravatar.com/alice",
        "preferredUsername": "alice",
        "aboutMe": "Builder",
        "thumbnailUrl": "https://0.gravatar.com/avatar/x",
        "accounts": [
            {"shortname": "github", "url": "https://github.com/alice",
             "username": "alice", "verified": True},
            {"shortname": "twitter", "url": "https://twitter.com/alice",
             "username": "alice", "verified": False},
        ],
    }]}
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if str(request.url) == f"https://gravatar.com/{digest}.json":
            return httpx.Response(200, json=payload, request=request)
        return httpx.Response(404, request=request)

    report = asyncio.run(email_intel.verify_email_async(
        email, check_dns=False, check_gravatar=True, check_probes=False,
        transport=httpx.MockTransport(handler)))
    assert report.gravatar_checked and report.gravatar_found
    assert report.gravatar["display_name"] == "Alice Example"
    assert report.gravatar["profile_url"] == "https://gravatar.com/alice"
    assert "gravatar_found" in report.flags
    platforms = {link["platform"] for link in report.platform_links}
    assert {"Gravatar", "github", "twitter"} <= platforms
    grav_check = [c for c in report.registration_checks
                  if c["name"] == "gravatar"][0]
    assert grav_check["status"] == "registered" and grav_check["exists"] is True
    assert calls == [f"https://gravatar.com/{digest}.json"]


def test_gravatar_not_found_and_error_are_not_false_positives():
    def handler404(request):
        return httpx.Response(404, request=request)

    missing = asyncio.run(email_intel.verify_email_async(
        "nobody@example.com", check_dns=False, check_gravatar=True,
        check_probes=False, transport=httpx.MockTransport(handler404)))
    assert missing.gravatar_checked and not missing.gravatar_found
    row = missing.registration_checks[0]
    assert row["exists"] is False and row["status"] == "not_registered"

    def handler500(request):
        return httpx.Response(500, text="error", request=request)

    broken = asyncio.run(email_intel.verify_email_async(
        "nobody@example.com", check_dns=False, check_gravatar=True,
        check_probes=False, transport=httpx.MockTransport(handler500)))
    assert broken.gravatar_checked and not broken.gravatar_found
    row = broken.registration_checks[0]
    assert row["exists"] is None and row["status"] == "unknown"
    assert any("Gravatar check" in reason for reason in broken.reasons)


# ── registration probes (Holehe-inspired, read-only public APIs) ────────
def _probe_transport(github_response=None, proton_response=None, calls=None,
                     github_exc=None, proton_exc=None):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if calls is not None:
            calls.append(url)
        parts = urlsplit(url)
        if parts.hostname == "api.github.com" and parts.path == "/search/commits":
            if github_exc:
                raise github_exc
            return github_response or httpx.Response(
                200, json={"total_count": 0, "items": []}, request=request)
        if parts.hostname == "api.protonmail.ch" and parts.path == "/pks/lookup":
            if proton_exc:
                raise proton_exc
            return proton_response or httpx.Response(404, request=request)
        return httpx.Response(404, request=request)
    return httpx.MockTransport(handler)


def test_github_commit_probe_registered_and_strict_parsing():
    github = httpx.Response(200, json={
        "total_count": 1,
        "items": [{
            "author": {"login": "alice", "html_url": "https://github.com/alice"},
            "html_url": "https://github.com/org/repo/commit/abc123",
            "repository": {"full_name": "org/repo"},
        }],
    })
    report = asyncio.run(email_intel.verify_email_async(
        "alice@example.com", check_dns=False, check_gravatar=False,
        check_probes=True, transport=_probe_transport(github_response=github)))
    gh = [c for c in report.registration_checks if c["name"] == "github_commits"][0]
    assert gh["exists"] is True and gh["status"] == "registered"
    assert gh["rate_limit"] is False
    assert gh["others"]["total_commits"] == 1
    assert "registration_found" in report.flags
    links = [link for link in report.platform_links if link["platform"] == "GitHub"]
    assert links and links[0]["url"] == "https://github.com/alice"
    assert links[0]["kind"] == "account" and links[0]["handle"] == "alice"
    proton = [c for c in report.registration_checks if c["name"] == "proton_keyserver"][0]
    assert proton["status"] == "skipped" and proton["exists"] is None


def test_github_commit_probe_rate_limit_and_unknown_are_not_false_positives():
    limited = httpx.Response(403, headers={"x-ratelimit-remaining": "0"},
                             json={"message": "API rate limit exceeded"})
    report = asyncio.run(email_intel.verify_email_async(
        "alice@example.com", check_dns=False, check_gravatar=False,
        check_probes=True, transport=_probe_transport(github_response=limited)))
    gh = [c for c in report.registration_checks if c["name"] == "github_commits"][0]
    assert gh["exists"] is None and gh["status"] == "rate_limited"
    assert gh["rate_limit"] is True
    assert "probe_rate_limited" in report.flags

    # Commit references email but GitHub did not expose an author account.
    unlinked = httpx.Response(200, json={
        "total_count": 1,
        "items": [{"author": None,
                   "html_url": "https://github.com/org/repo/commit/def456",
                   "commit": {"author": {"email": "alice@example.com"}}}],
    })
    report2 = asyncio.run(email_intel.verify_email_async(
        "alice@example.com", check_dns=False, check_gravatar=False,
        check_probes=True, transport=_probe_transport(github_response=unlinked)))
    gh2 = [c for c in report2.registration_checks if c["name"] == "github_commits"][0]
    assert gh2["exists"] is None and gh2["status"] == "unknown"
    assert "registration_found" not in report2.flags

    error = httpx.Response(500, text="boom")
    report3 = asyncio.run(email_intel.verify_email_async(
        "alice@example.com", check_dns=False, check_gravatar=False,
        check_probes=True, transport=_probe_transport(github_response=error)))
    gh3 = [c for c in report3.registration_checks if c["name"] == "github_commits"][0]
    assert gh3["exists"] is None and gh3["status"] == "unknown"


def test_proton_keyserver_probe_only_for_proton_domains():
    pgp = httpx.Response(200, text="-----BEGIN PGP PUBLIC KEY BLOCK-----\nabc")
    calls = []
    report = asyncio.run(email_intel.verify_email_async(
        "alice@protonmail.com", check_dns=False, check_gravatar=False,
        check_probes=True,
        transport=_probe_transport(proton_response=pgp, calls=calls)))
    proton = [c for c in report.registration_checks if c["name"] == "proton_keyserver"][0]
    assert proton["exists"] is True and proton["status"] == "registered"
    assert any(urlsplit(c).hostname == "api.protonmail.ch"
               and urlsplit(c).path == "/pks/lookup" for c in calls)
    links = [link for link in report.platform_links if link["platform"] == "Proton Mail"]
    assert links and links[0]["kind"] == "public_key"

    # Non-Proton domain never calls the keyserver and stays skipped.
    calls2 = []
    report2 = asyncio.run(email_intel.verify_email_async(
        "alice@example.com", check_dns=False, check_gravatar=False,
        check_probes=True, transport=_probe_transport(calls=calls2)))
    assert not any(urlsplit(url).hostname == "api.protonmail.ch"
                   for url in calls2)
    proton2 = [c for c in report2.registration_checks if c["name"] == "proton_keyserver"][0]
    assert proton2["status"] == "skipped"

    missing = httpx.Response(404)
    report3 = asyncio.run(email_intel.verify_email_async(
        "alice@proton.me", check_dns=False, check_gravatar=False,
        check_probes=True, transport=_probe_transport(proton_response=missing)))
    proton3 = [c for c in report3.registration_checks if c["name"] == "proton_keyserver"][0]
    assert proton3["exists"] is False and proton3["status"] == "not_registered"


def test_custom_email_probes_and_link_callbacks():
    async def custom_probe(email, client):
        return {"exists": True, "status": "registered",
                "details": "Custom probe says registered",
                "links": [{"platform": "AcmeSocial",
                           "url": "https://acmesocial.example/alice",
                           "kind": "account", "handle": "alice"}]}

    def legacy_probe(report, client):
        return {"platform": "LegacyLink", "url": "https://legacy.example/alice",
                "kind": "profile", "detail": "legacy probe"}

    probe = email_probes.EmailProbe(
        "acme", "AcmeSocial", "acmesocial.example", "register",
        check=custom_probe)
    report = asyncio.run(email_intel.verify_email_async(
        "alice@example.com", check_dns=False, check_gravatar=False,
        check_probes=False, registration_probes=[probe],
        probes=[legacy_probe], transport=_probe_transport()))
    row = [c for c in report.registration_checks if c["name"] == "acme"][0]
    assert row["exists"] is True and row["status"] == "registered"
    platforms = {link["platform"] for link in report.platform_links}
    assert {"AcmeSocial", "LegacyLink"} <= platforms
    assert report.probes_checked == 1


def test_hibp_optional_api_key_lookup():
    breaches = [{
        "Name": "ExampleBreach", "Title": "Example Breach",
        "Domain": "example.com", "BreachDate": "2024-01-01",
        "PwnCount": 100, "DataClasses": ["Email addresses"],
    }]
    seen = []

    def handler(request):
        seen.append((str(request.url), request.headers.get("hibp-api-key")))
        return httpx.Response(200, json=breaches, request=request)

    report = asyncio.run(email_intel.verify_email_async(
        "alice@example.com", check_dns=False, check_gravatar=False,
        check_probes=False, check_hibp=True, hibp_api_key="test-key",
        transport=httpx.MockTransport(handler)))
    assert report.hibp_checked and len(report.breaches) == 1
    assert report.breaches[0]["name"] == "ExampleBreach"
    assert "breaches_found" in report.flags
    assert seen and seen[0][1] == "test-key"
    assert any(link["kind"] == "breach" and link["platform"] == "ExampleBreach"
               for link in report.platform_links)

    # Without a key no HIBP request is made.
    seen2 = []
    def handler2(request):
        seen2.append(str(request.url))
        return httpx.Response(200, json=[], request=request)
    report2 = asyncio.run(email_intel.verify_email_async(
        "alice@example.com", check_dns=False, check_gravatar=False,
        check_probes=False, check_hibp=True, hibp_api_key="",
        transport=httpx.MockTransport(handler2)))
    assert report2.hibp_checked is False and not seen2


# ── reports / SDK / CLI ──────────────────────────────────────────────────
def test_email_reports_written_and_multi_sdk(tmp_path):
    async def probe(email, client):
        return {"exists": True, "status": "registered",
                "details": "ok", "links": []}
    probe_obj = email_probes.EmailProbe("p", "Probe", "probe.example",
                                        check=probe)
    reports = asyncio.run(email_intel.verify_emails_async(
        ["alice@example.com, bob@example.com"], batch_concurrency=2,
        check_dns=False, check_gravatar=False, check_probes=False,
        registration_probes=[probe_obj], transport=_probe_transport()))
    assert [r.address for r in reports] == ["alice@example.com", "bob@example.com"]
    written = email_intel.write_reports(
        reports, tmp_path, ("json", "txt", "md", "html", "jsonl"))
    assert set(written) == {"json", "txt", "md", "html", "jsonl"}
    # Last report overwrites per-format path mapping but files for both exist.
    files = list(tmp_path.iterdir())
    assert len(files) >= 10
    data = json.loads(Path(written["json"]).read_text(encoding="utf-8"))
    assert data["address"] == "bob@example.com"
    assert data["registration_checks"][0]["name"] == "p"
    md = Path(written["md"]).read_text(encoding="utf-8")
    assert "Registration/account probes" in md
    txt = Path(written["txt"]).read_text(encoding="utf-8")
    assert "Registration/account probes" in txt


def test_sdk_email_helpers_use_injected_transport():
    from ominis_engine import (VerificationEngine, verify_email,
                               verify_email_async, verify_emails)
    github = httpx.Response(200, json={
        "total_count": 1,
        "items": [{"author": {"login": "alice",
                              "html_url": "https://github.com/alice"},
                   "html_url": "https://github.com/o/r/commit/1",
                   "repository": {"full_name": "o/r"}}],
    })
    transport = _probe_transport(github_response=github)
    engine = VerificationEngine(transport=transport)
    report = engine.verify_email(
        "alice@example.com", check_dns=False, check_gravatar=False,
        check_probes=True)
    assert report.valid and any(c["exists"] is True
                                for c in report.registration_checks)
    report2 = asyncio.run(verify_email_async(
        "alice@example.com", check_dns=False, check_gravatar=False,
        check_probes=True, transport=transport))
    assert report2.registration_checks
    report3 = verify_email("alice@example.com", check_dns=False,
                           check_gravatar=False, check_probes=False,
                           transport=transport)
    assert report3.valid and report3.registration_checks == []
    reports = verify_emails(["alice@example.com", "bob@example.com"],
                            check_dns=False, check_gravatar=False,
                            check_probes=False, transport=transport)
    assert [r.address for r in reports] == ["alice@example.com", "bob@example.com"]
    from ominis_engine import verify_emails_async
    reports2 = asyncio.run(verify_emails_async(
        ["alice@example.com", "bob@example.com"], check_dns=False,
        check_gravatar=False, check_probes=False, transport=transport))
    assert [r.address for r in reports2] == ["alice@example.com", "bob@example.com"]


def test_cli_email_and_search_email_flag_multi_no_network(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    rc = cli.main([
        "email", "--no-dns", "--no-gravatar", "--no-probes", "--json",
        "alice@example.com", "admin@gmail.com", "not-an-email",
    ])
    out = capsys.readouterr().out
    assert rc == cli.EXIT_OK
    payload = json.loads(out)
    assert len(payload["emails"]) == 3
    by_input = {item["input"]: item for item in payload["emails"]}
    assert by_input["alice@example.com"]["valid"] is True
    assert by_input["admin@gmail.com"]["kind"] == "role"
    assert by_input["not-an-email"]["valid"] is False

    rc = cli.main([
        "search", "--email", "alice@example.com", "bob@example.com",
        "--no-dns", "--no-gravatar", "--no-probes", "--format", "none",
    ])
    out = capsys.readouterr().out
    assert rc == cli.EXIT_OK
    assert "alice@example.com" in out and "bob@example.com" in out
    assert not list(tmp_path.glob("Results/*"))

    rc = cli.main([
        "search", "--email", "carol@example.com,dave@example.com",
        "--no-dns", "--no-gravatar", "--no-probes", "--format", "none",
    ])
    out = capsys.readouterr().out
    assert rc == cli.EXIT_OK
    assert "carol@example.com" in out and "dave@example.com" in out

    rc = cli.main([
        "email", "--no-dns", "--no-gravatar", "--no-probes",
        "--out", str(tmp_path / "out"), "--format", "json,txt",
        "erin@example.com",
    ])
    out = capsys.readouterr().out
    assert rc == cli.EXIT_OK
    assert "json:" in out and "txt:" in out
    written_json = list((tmp_path / "out").glob("*.json"))
    written_txt = list((tmp_path / "out").glob("*.txt"))
    assert written_json and written_txt
    assert "erin@example.com" in written_json[0].read_text(encoding="utf-8")
