"""Quality-of-life, branding and bug-fix tests for Ominis 1.5.4."""

import json
import types

import pytest

from ominis_src import (__version__, case, cli, report, username, wizard)


def test_branding_version_and_wizard_banner():
    assert __version__ == "1.6.1"
    assert "Identity Verification Engine" in wizard.BANNER
    assert "Web Hunter" not in wizard.BANNER
    desc = cli.build_parser().description or ""
    assert "Identity Verification Engine" in desc


def test_verify_aliases_and_new_flags_parse():
    args = cli.build_parser().parse_args(["verify", "acme"])
    assert args.command == "verify" and args.username == "acme"
    args = cli.build_parser().parse_args([
        "username", "acme", "--platform", "github", "--category", "dev",
        "--reliable-only", "--max-pages", "5"])
    assert args.platform == ["github"]
    assert args.category == ["dev"]
    assert args.reliable_only is True
    assert args.max_pages == 5
    args = cli.build_parser().parse_args(["search", "acme", "--verify"])
    assert args.username == ""
    args = cli.build_parser().parse_args(
        ["search", "acme", "--web", "--usr", "bob", "--max-pages", "3"])
    assert args.username == "bob" and args.max_pages == 3


def test_username_filters_are_applied_and_passed_to_runner(monkeypatch, tmp_path):
    captured = []
    outcome = username.UsernameReport(username="acme", hits=[])

    async def fake_run(name, platforms=None, **kwargs):
        captured.append((name, platforms, kwargs))
        return outcome

    monkeypatch.setattr(cli.username_mod, "run", fake_run)
    monkeypatch.setattr(cli.username_mod, "write", lambda *a, **k: {})
    code = cli.main([
        "username", "acme", "--platform", "github", "--category", "dev",
        "--reliable-only", "--max-pages", "4", "--quiet",
        "--out", str(tmp_path)])
    assert code == cli.EXIT_OK
    name, platforms, kwargs = captured[0]
    assert name == "acme" and platforms is None
    assert kwargs["platform_filter"] == ["github"]
    assert kwargs["categories"] == ["dev"]
    assert kwargs["reliable_only"] is True
    assert kwargs["max_pages"] == 4


def test_username_filters_reject_urls_file(tmp_path):
    path = tmp_path / "urls.txt"
    path.write_text("https://example.com/\n", encoding="utf-8")
    code = cli.main(["username", "acme", "--urls", str(path),
                     "--category", "dev", "--out", str(tmp_path)])
    assert code == cli.EXIT_USAGE


def _template_host(template):
    from urllib.parse import urlsplit
    probe = (str(template).replace("{u}", "placeholder")
             .replace("{username}", "placeholder"))
    return (urlsplit(probe).hostname or "").lower()


def _host_matches(host, domain):
    return host == domain or host.endswith("." + domain)


def test_filter_catalog_templates():
    reliable = username.filter_catalog_templates(reliable_only=True)
    assert len(reliable) >= 50
    assert "https://github.com/{u}" in reliable
    github = username.filter_catalog_templates(platform_filter=["github"])
    assert any(_host_matches(_template_host(url), "github.com") for url in github)
    dev = username.filter_catalog_templates(categories=["dev"])
    assert dev
    assert len(dev) < len(username.load_platforms()) + 1
    combined = username.filter_catalog_templates(
        categories=["dev"], platform_filter=["github"], reliable_only=True)
    assert combined == ["https://github.com/{u}"]
    assert username.filter_catalog_templates(platform_filter=["no-such-host-xyz"]) == []
    # A short platform token must not act as a substring match over every URL.
    x_platforms = username.filter_catalog_templates(platform_filter=["x"])
    assert len(x_platforms) < 100
    x_hosts = [_template_host(url) for url in x_platforms]
    assert any(_host_matches(host, "x.com") or _host_matches(host, "twitter.com")
               for host in x_hosts)
    assert not any(_host_matches(host, "mixcloud.com")
                   or _host_matches(host, "500px.com") for host in x_hosts)
    by_host = username.filter_catalog_templates(platform_filter=["github.com"])
    assert "https://github.com/{u}" in by_host
    by_hosts = [_template_host(url) for url in by_host]
    assert all(_host_matches(host, "github.com")
               or _host_matches(host, "github.io") for host in by_hosts)
    counts = username.catalog_categories()
    assert "dev" in counts and counts["dev"] > 0


def test_username_run_rejects_empty_filter_match(monkeypatch):
    async def fake_sweep(*args, **kwargs):
        return []
    monkeypatch.setattr(username, "_sweep_templates", fake_sweep)
    import asyncio
    with pytest.raises(ValueError, match="no platform sources match"):
        asyncio.run(username.run("acme", categories=["definitely-not-a-category"],
                                 web_search=False))


def test_report_html_cards_and_profile_handle_are_populated(tmp_path):
    outcome = report.SearchReport(
        query="Acme Corp",
        records=[report.SearchRecord(
            title="One", url="https://one.example/", engine="duckduckgo",
            status=200, final_url="https://one.example/", signal="metadata",
            detail="Handle found", matched=True, scanned=True, platform="GitHub",
            category="dev", confidence=90, handle="acme")],
        profiles=[{"platform": "GitHub", "profile_url": "https://github.com/acme",
                   "category": "dev", "handle": "acme", "source": "metadata",
                   "verified": True, "confidence": 90}])
    path = report.write_all(outcome, tmp_path, ("html",))["html"]
    html = path.read_text(encoding="utf-8")
    assert "Ominis Identity Verification Engine report" in html
    assert "Generated by Ominis Identity Verification Engine" in html
    assert '<span class="k">Verified</span><span class="v">1</span>' in html
    assert '<span class="k">Scanned</span><span class="v">1</span>' in html
    assert '<span class="k">Page matches</span><span class="v">1</span>' in html
    assert "<code>acme</code>" in html


def test_html_reports_do_not_link_javascript_urls(tmp_path):
    from ominis_src import orchestrator, page_inspector, report_writer
    bad = "javascript:alert(1)"
    rep = orchestrator.StructuredReport(
        username="acme", query="acme",
        records=[page_inspector.Evidence(
            query="acme", url=bad, final_url=bad, status=200,
            signal="profile_match", detail="test")])
    written = report_writer.write_report(rep, tmp_path, ("html",))
    html = open(written["html"], encoding="utf-8").read()
    assert "href='javascript:" not in html
    hit = username.Hit(username="acme", url=bad, status=200, title="x",
                       matched=True, match="metadata", signal="profile_match")
    out = username.UsernameReport(username="acme", hits=[hit])
    page = open(username.write(out, tmp_path, ("html",))["html"],
                encoding="utf-8").read()
    assert "href='javascript:" not in page


def test_figma_profiles_are_not_mislabeled_as_fediverse():
    from ominis_src import platforms
    detected = platforms.detect_profiles("https://www.figma.com/@torvalds")
    assert detected and detected[0]["platform"] == "Figma"


def test_config_from_env_expands_all_formats(monkeypatch):
    from ominis_src import config
    monkeypatch.setenv("OMINIS_FORMATS", "all")
    settings = config.Settings.from_env("acme")
    assert "jsonl" in settings.formats and "html" in settings.formats
    assert "all" not in settings.formats


def test_case_phone_normalization_is_simple_and_stable():
    assert case._norm_entity("phone", "+1 (415) 555-0100") == \
        ("phone", "+14155550100")
    assert case._norm_entity("phone", "0049 30 123456") == \
        ("phone", "004930123456")
    assert case._norm_entity("phone", "not a phone") is None


def test_doctor_reports_version_and_platform_catalog(monkeypatch, capsys):
    class FakeResp:
        status_code = 200

    class FakeClient:
        def __init__(self, *a, **k):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def get(self, url):
            return FakeResp()

    monkeypatch.setitem(__import__("sys").modules, "httpx",
                        types.SimpleNamespace(Client=FakeClient))
    rc = cli.main(["doctor", "--json"])
    out = capsys.readouterr().out
    assert rc == 0
    payload = json.loads(out)
    names = {check["name"]: check for check in payload["checks"]}
    assert names["version"]["detail"] == "1.6.1"
    assert names["platform_catalog"]["ok"] is True
    assert "sources" in names["platform_catalog"]["detail"]


def test_username_html_includes_metadata_and_branding(tmp_path):
    outcome = username.UsernameReport(username="acme", hits=[
        username.Hit(username="acme", url="https://a.example/acme", status=200,
                     title="Acme", matched=True, match="metadata",
                     platform="Example", category="social", confidence=75,
                     handle="acme", display_name="Acme Person", bio="A bio",
                     avatar_url="https://a.example/a.png", followers=10,
                     following=2, join_date="2020", location="NYC",
                     verified=True, external_links=["https://acme.example"],
                     signal="profile_match", detail="Handle found in title.")])
    written = username.write(outcome, tmp_path, ("html",))
    page = open(written["html"], encoding="utf-8").read()
    assert "Ominis Identity Verification Engine" in page
    assert "Acme Person" in page
    assert "Followers: 10" in page
    assert "Joined: 2020" in page
    assert "Location: NYC" in page
    assert "Links:" in page
    assert "Profile metadata" in page
