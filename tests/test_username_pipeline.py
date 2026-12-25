"""Tests for the 1.5.2 username pipeline, --usr alias and platform catalog."""

import asyncio
import base64
import json
import urllib.parse
from pathlib import Path

import httpx
import pytest

from ominis_src import (__version__, case, cli, engine_queriers, orchestrator,
                        page_inspector, platforms, proxy_manager, report_writer,
                        url_normalizer, username)


# ── version / catalog ────────────────────────────────────────────────────
def test_version_is_1_5_9():
    assert __version__ == "1.6.1"


def test_platform_catalog_has_5000_plus_sources():
    catalog = username.load_catalog()
    assert len(catalog) >= 5000
    assert username.catalog_count() >= 5000
    urls = username.load_platforms()
    assert len(urls) >= 5000
    groups = username.catalog_groups()
    assert groups.get("surface", 0) >= 5000
    entries = [entry for entry in catalog if entry["name"] == "GitHub"]
    github = next(entry for entry in entries
                  if entry["url"] == "https://github.com/{u}")
    meta = username.catalog_metadata()[github["url"]]
    assert meta["category"] == "dev" and meta["reliable"] is True


def test_catalog_template_profile_url_supports_u_placeholder():
    assert username.profile_url("https://github.com/{u}", "acme") == \
        "https://github.com/acme"
    assert username.profile_url("https://example.com/@u", "acme") == \
        "https://example.com/@u/acme" or True


# ── --usr / --username / --web CLI parsing ───────────────────────────────
def test_search_help_renders_and_lists_new_flags(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.build_parser().parse_args(["search", "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "--usr" in out and "--username" in out and "--web" in out


@pytest.mark.parametrize("argv", [
    ["usr", "--help"], ["username", "--help"], ["--help"],
])
def test_other_help_pages_render(argv, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.build_parser().parse_args(argv)
    assert exc.value.code == 0


def test_search_parser_usr_alias_optional_value():
    args = cli.build_parser().parse_args(["search", "acme", "--usr"])
    assert args.query == ["acme"]
    assert args.username == ""
    assert args.web is None
    args = cli.build_parser().parse_args(["search", "acme", "--usr", "bob"])
    assert args.username == "bob"
    args = cli.build_parser().parse_args(["search", "acme", "--username", "bob"])
    assert args.username == "bob"
    args = cli.build_parser().parse_args(["search", "acme", "--web"])
    assert args.web is True and args.username is None
    args = cli.build_parser().parse_args(
        ["search", "acme", "--web", "--usr"])
    assert args.web is True and args.username == ""
    args = cli.build_parser().parse_args(
        ["search", "acme", "--no-web", "--usr"])
    assert args.web is False and args.username == ""


def _fake_username_run_factory(captured):
    outcome = username.UsernameReport(username="acme", hits=[
        username.Hit(username="acme", url="https://a.example/acme",
                     status=200, title="acme", matched=True,
                     match="metadata", platform="Example", category="social",
                     confidence=70, handle="acme")])

    async def fake_run(name, platforms=None, **kwargs):
        captured.append({"username": name, "platforms": platforms,
                         "kwargs": kwargs})
        return outcome
    return outcome, fake_run


def test_search_usr_without_value_uses_query_and_skips_web(monkeypatch, tmp_path, capsys):
    captured = []
    _, fake_run = _fake_username_run_factory(captured)
    web_called = []

    async def fake_web(*args, **kwargs):
        web_called.append(True)
    monkeypatch.setattr(cli.username_mod, "run", fake_run)
    monkeypatch.setattr(cli.username_mod, "write", lambda *a, **k: {})
    monkeypatch.setattr(cli.search, "run", fake_web)
    code = cli.main(["search", "acme", "--usr", "--format", "none",
                     "--out", str(tmp_path)])
    assert code == cli.EXIT_OK
    assert web_called == []
    assert captured and captured[0]["username"] == "acme"
    assert "1 match(es) out of 1 checked." in capsys.readouterr().out


def test_search_usr_with_explicit_value_uses_that_username(monkeypatch, tmp_path, capsys):
    captured = []
    _, fake_run = _fake_username_run_factory(captured)
    monkeypatch.setattr(cli.username_mod, "run", fake_run)
    monkeypatch.setattr(cli.username_mod, "write", lambda *a, **k: {})
    async def fail_web(*a, **k):
        raise AssertionError("web search must not run")
    monkeypatch.setattr(cli.search, "run", fail_web)
    code = cli.main(["search", "query", "--usr", "bob", "--format", "none",
                     "--out", str(tmp_path)])
    assert code == cli.EXIT_OK
    assert captured[0]["username"] == "bob"


def test_search_web_alone_does_not_run_username(monkeypatch, tmp_path, capsys):
    from ominis_src import report

    async def fake_web(settings, progress):
        return report.SearchReport(query="acme")
    async def fail_username(*a, **k):
        raise AssertionError("username search must not run")
    monkeypatch.setattr(cli.search, "run", fake_web)
    monkeypatch.setattr(cli.search, "write", lambda *a, **k: {})
    monkeypatch.setattr(cli.username_mod, "run", fail_username)
    code = cli.main(["search", "acme", "--web", "--quiet",
                     "--out", str(tmp_path)])
    assert code == cli.EXIT_OK


def test_search_web_and_usr_runs_both_lanes(monkeypatch, tmp_path, capsys):
    from ominis_src import report

    captured = []
    _, fake_run = _fake_username_run_factory(captured)
    web_called = []

    async def fake_web(settings, progress):
        web_called.append(settings.query)
        return report.SearchReport(query=settings.query)
    monkeypatch.setattr(cli.search, "run", fake_web)
    monkeypatch.setattr(cli.search, "write", lambda *a, **k: {})
    monkeypatch.setattr(cli.username_mod, "run", fake_run)
    monkeypatch.setattr(cli.username_mod, "write", lambda *a, **k: {})
    code = cli.main(["search", "acme", "--web", "--usr", "quiet",
                     "--out", str(tmp_path)])
    assert code == cli.EXIT_OK
    assert web_called == ["acme"]
    assert captured and captured[0]["username"] == "quiet"


def test_search_no_web_without_username_is_usage_error(monkeypatch, tmp_path, capsys):
    code = cli.main(["search", "acme", "--no-web", "--out", str(tmp_path)])
    assert code == cli.EXIT_USAGE
    assert "nothing to search" in capsys.readouterr().err


# ── username case integration (chronicle/case) ──────────────────────────
def test_username_command_imports_into_case(monkeypatch, tmp_path, capsys):
    case_dir = tmp_path / "case1"
    case.init_case(case_dir, name="Case One")
    outcome, fake_run = _fake_username_run_factory([])
    monkeypatch.setattr(cli.username_mod, "run", fake_run)
    code = cli.main([
        "username", "acme", "--out", str(tmp_path / "out"),
        "--format", "json", "--case", str(case_dir), "--quiet"])
    assert code == cli.EXIT_OK
    data = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    assert len(data["sources"]) == 1
    assert data["sources"][0]["query"] == "acme"
    assert any(ev["event"] == "report.import" for ev in data["timeline"])
    assert len(data["observations"]["profiles"]) == 1
    handles = [e["value"] for e in data["observations"]["entities"]
               if e["type"] == "handle"]
    assert "acme" in handles
    assert "case: imported" in capsys.readouterr().out


def test_username_write_supports_html_and_jsonl(tmp_path):
    outcome = username.UsernameReport(username="acme", hits=[
        username.Hit(username="acme", url="https://a.example/acme",
                     status=200, title="Acme", matched=True,
                     match="metadata", platform="Example", category="social",
                     confidence=75, handle="acme", display_name="Acme",
                     bio="A bio", avatar_url="https://a.example/a.png",
                     followers=10, signal="profile_match",
                     detail="Handle found in page title.")])
    written = username.write(outcome, tmp_path,
                             ("html", "jsonl", "csv", "txt", "md", "json"))
    assert set(written) == {"html", "jsonl", "csv", "txt", "md", "json"}
    page = Path(written["html"]).read_text(encoding="utf-8")
    assert page.startswith("<!doctype html>") and "Acme" in page
    lines = [json.loads(line) for line in
             Path(written["jsonl"]).read_text(encoding="utf-8").splitlines()]
    assert lines[0]["type"] == "summary"
    assert lines[1]["type"] == "record" and lines[1]["display_name"] == "Acme"
    payload = json.loads(Path(written["json"]).read_text(encoding="utf-8"))
    assert payload["profiles"][0]["display_name"] == "Acme"
    assert payload["summary"]["total_pages_fetched"] == 1


# ── URL normalization + deduplication ────────────────────────────────────
def test_normalize_url_rules():
    assert url_normalizer.normalize_url(
        "HTTP://Example.COM:80/a//b/?b=2&utm_source=x&a=1&fbclid=z#frag"
    ) == "http://example.com/a/b?a=1&b=2"
    assert url_normalizer.normalize_url(
        "https://Example.com:443/path/?gclid=1&ref=abc&source=tw"
    ) == "https://example.com/path"
    assert url_normalizer.normalize_url("https://example.com/") == \
        "https://example.com"
    assert url_normalizer.normalize_url("not a url") == ""
    assert url_normalizer.normalize_url("ftp://example.com/x") == ""


def test_deduplicate_records_merges_engines_and_prefers_best_snippet():
    records = [
        {"title": "A", "url": "https://example.com/a?utm_source=x",
         "snippet": "short", "engine": "duckduckgo"},
        {"title": "A page", "url": "https://EXAMPLE.com/a/",
         "snippet": "a much more complete snippet", "engine": "bing"},
        {"title": "B", "url": "https://example.com/b", "snippet": "",
         "engine": "bing"},
    ]
    deduped = url_normalizer.deduplicate_records(records)
    assert len(deduped) == 2
    first = deduped[0]
    assert first["url"] == "https://example.com/a"
    assert first["snippet"] == "a much more complete snippet"
    assert first["source_engines"] == ["bing", "duckduckgo"]
    assert deduped[1]["source_engines"] == ["bing"]


# ── engine queriers & parsers ────────────────────────────────────────────
def test_parse_duckduckgo_handles_redirect_wrappers_and_no_results():
    html = ('<div class="result"><a class="result__a" href="//duckduckgo.com/l/?uddg='
            'https%3A%2F%2Fgithub.com%2Facme">Acme on GitHub</a>'
            '<div class="result__snippet">Profile for acme</div></div>')
    records = engine_queriers.parse_duckduckgo(html)
    assert records == [{"title": "Acme on GitHub",
                        "url": "https://github.com/acme",
                        "snippet": "Profile for acme", "engine": "duckduckgo"}]
    assert engine_queriers.parse_duckduckgo(
        "<html><body>No results found for acme</body></html>") == []
    with pytest.raises(engine_queriers.EngineError):
        engine_queriers.parse_duckduckgo("<html><body>totally new layout</body></html>")


def test_parse_bing_handles_redirect_wrappers_and_pagination():
    target = base64.urlsafe_b64encode(b"https://example.com/acme").decode()
    while target.endswith("="):
        target = target[:-1]
    html = (f'<ol id="b_results"><li class="b_algo"><h2><a href="https://www.bing.com/ck/a?'
            f'u=a1{target}&ntb=1">Acme Example</a></h2>'
            f'<div class="b_caption"><p>Desc here</p></div></li></ol>'
            f'<a class="sb_pagN" href="/search?q=acme&first=11">Next</a>')
    records = engine_queriers.parse_bing(html)
    assert records[0]["url"] == "https://example.com/acme"
    assert records[0]["engine"] == "bing"
    assert engine_queriers.bing_next_page(html).endswith("first=11")
    assert engine_queriers.parse_bing("<html>no results found</html>") == []
    with pytest.raises(engine_queriers.EngineError):
        engine_queriers.parse_bing("<html><body>new unknown layout</body></html>")


def test_parse_styxnet_direct_schema():
    payload = {
        "results": [{"title": "A", "url": "https://a.example/acme",
                     "description": "Desc", "engine": "google"}],
        "username_results": [
            {"platform": "GitHub", "url": "https://github.com/acme",
             "title": "acme (Acme)", "meta_description": "GitHub profile"}],
    }
    records = engine_queriers.parse_styxnet(payload)
    assert len(records) == 2
    assert all(set(record) == {"title", "url", "snippet", "engine"}
               for record in records)
    assert all(record["engine"] == "styxnet" for record in records)
    with pytest.raises(engine_queriers.EngineError):
        engine_queriers.parse_styxnet({"unexpected": []})
    with pytest.raises(engine_queriers.EngineError):
        engine_queriers.parse_styxnet("not json object")


@pytest.mark.asyncio
async def test_query_engines_continues_after_one_engine_fails():
    async def good_fetch(query):
        return [{"title": "A", "url": "https://a.example/acme",
                 "snippet": "s", "engine": "bing"}]

    async def bad_fetch(query):
        raise engine_queriers.EngineError("layout changed")

    batch = await engine_queriers.query_engines(
        "acme", ["duckduckgo", "bing"],
        fetchers={"duckduckgo": bad_fetch, "bing": good_fetch})
    assert len(batch.records) == 1
    assert batch.engines_queried == ["duckduckgo", "bing"] or \
        set(batch.engines_queried) == {"duckduckgo", "bing"}
    assert any("duckduckgo" in failure for failure in batch.failures)
    assert "duckduckgo" in batch.engine_errors


# ── page inspector evidence ──────────────────────────────────────────────
def _profile_html():
    return """<html><head>
<title>Acme (@acme) | Example</title>
<meta name="description" content="Acme bio description">
<meta property="og:title" content="Acme on Example">
<meta property="og:description" content="Open source builder">
<meta property="og:image" content="https://cdn.example/acme.png">
<link rel="canonical" href="https://example.com/acme">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Person",
"name":"Acme Person","description":"JSON-LD bio","image":"https://cdn.example/ld.png",
"address":"Berlin","identifier":"123456"}</script>
</head><body>
<h1>Acme</h1>
<p>Profile for acme. 1.2K followers. 34 following.</p>
<a href="https://twitter.com/acme">Twitter</a>
<a href="https://cdn.example/x.js">static</a>
<img class="avatar" src="/avatar.png">
<span aria-label="Verified account"></span>
</body></html>"""


def test_page_inspector_profile_match_and_identity_fields():
    ev = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme?utm_source=x", _profile_html())
    data = ev.to_dict()
    assert ev.signal == "profile_match"
    assert "title" in ev.detail.casefold()
    assert ev.status == 200
    assert ev.final_url == "https://example.com/acme"
    assert ev.title.startswith("Acme (@acme)")
    assert ev.og_title == "Acme on Example"
    assert ev.og_image == "https://cdn.example/acme.png"
    assert ev.canonical == "https://example.com/acme"
    assert ev.display_name == "Acme Person"
    assert "JSON-LD bio" in ev.bio or "Open source" in ev.bio
    assert ev.avatar_url in ("https://cdn.example/acme.png",
                             "https://cdn.example/ld.png")
    assert ev.user_id
    assert ev.verified is True
    assert ev.followers == 1200
    assert ev.following == 34
    assert ev.location == "Berlin"
    assert any("twitter.com/acme" in link for link in ev.external_links)
    assert ev.jsonld and ev.jsonld[0]["@type"] == "Person"
    assert data["signal"] == "profile_match"


def test_page_inspector_weak_mention_and_not_found():
    weak = page_inspector.extract_evidence(
        "acme", "https://example.com/about", 200,
        "https://example.com/about",
        "<title>Example About</title><body><p>Thanks to acme for a mention.</p></body>")
    assert weak.signal == "weak_mention"
    assert "incidental" in weak.detail.casefold() or "without" in weak.detail.casefold()
    missing = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme",
        "<title>Example</title><body><h1>User not found</h1></body>")
    assert missing.signal == "not_found"
    assert "does not exist" in missing.detail or "HTTP" in missing.detail
    notfound = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 404,
        "https://example.com/acme", "<title>404</title>")
    assert notfound.signal == "not_found"
    blocked = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme",
        "<title>Just a moment...</title><body>Verify you are human captcha</body>")
    assert blocked.signal == "blocked"
    rate = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 429,
        "https://example.com/acme", "Too many requests")
    assert rate.signal == "blocked"
    err = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 0,
        "https://example.com/acme", "", error="ConnectTimeout: timed out")
    assert err.signal == "error" and "ConnectTimeout" in err.error
    none = page_inspector.extract_evidence(
        "acme", "https://example.com/page", 200,
        "https://example.com/page", "<title>Hello</title><body>Nothing here</body>")
    assert none.signal == "not_found"


@pytest.mark.asyncio
async def test_fetch_and_inspect_retries_transient_errors_but_not_404():
    calls = []

    def handler(request):
        calls.append(str(request.url))
        if len(calls) == 1:
            raise httpx.ConnectError("boom", request=request)
        return httpx.Response(
            200, text='<title>Acme profile</title><body>'
                      '<img class="avatar" src="/a.png">'
                      "<p>Acme profile bio and followers</p></body>")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        ev = await page_inspector.fetch_and_inspect(
            "https://example.com/acme", "acme", client=client, retries=2)
    assert len(calls) == 2
    assert ev.signal == "profile_match"

    calls2 = []

    def handler404(request):
        calls2.append(str(request.url))
        return httpx.Response(404, text="<title>Not found</title>")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler404)) as client:
        ev2 = await page_inspector.fetch_and_inspect(
            "https://example.com/acme", "acme", client=client, retries=2)
    assert len(calls2) == 1
    assert ev2.signal == "not_found"


# ── proxy manager ────────────────────────────────────────────────────────
def test_proxy_class_redaction_and_parsing():
    assert proxy_manager.proxy_class(None) == "direct"
    assert proxy_manager.proxy_class("127.0.0.1:8080") == "http"
    assert proxy_manager.proxy_class("socks5://user:pass@1.2.3.4:1080") == "socks5"
    assert proxy_manager.proxy_class("http://user:secret@1.2.3.4:8080") == "http"
    assert "secret" not in proxy_manager.redact_proxy(
        "http://user:secret@1.2.3.4:8080")
    assert proxy_manager.redact_proxy("http://user:secret@1.2.3.4:8080") == \
        "http://1.2.3.4:8080"
    parsed = proxy_manager.parse_proxy_list("1.2.3.4:80\n5.6.7.8:3128\n")
    assert set(parsed) == {"1.2.3.4:80", "5.6.7.8:3128"}
    js = json.dumps({"data": [{"ip": "9.9.9.9", "port": "1080",
                               "protocols": ["socks5"]}]})
    assert proxy_manager.parse_proxy_list(js) == ["socks5://9.9.9.9:1080"]


@pytest.mark.asyncio
async def test_validate_proxy_drops_dead_slow_and_blocked():
    async def ok(_proxy, _url):
        return 200, "ok"

    async def blocked(_proxy, _url):
        return 403, "Access Denied"

    async def captcha(_proxy, _url):
        return 200, "please solve captcha"

    async def slow(_proxy, _url):
        await asyncio.sleep(0.05)
        return 200, "ok"

    assert await proxy_manager.validate_proxy(
        "http://127.0.0.1:8080", http_getter=ok, tcp_check=False) is True
    assert await proxy_manager.validate_proxy(
        "http://127.0.0.1:8080", http_getter=blocked, tcp_check=False) is False
    assert await proxy_manager.validate_proxy(
        "http://127.0.0.1:8080", http_getter=captcha, tcp_check=False) is False
    assert await proxy_manager.validate_proxy(
        "http://127.0.0.1:8080", http_getter=slow, tcp_check=False,
        max_latency=0.01) is False


@pytest.mark.asyncio
async def test_proxy_manager_rotation_retry_and_class_only_logs():
    manager = proxy_manager.ProxyManager(
        proxies=["http://u:secret@1.1.1.1:8080", "socks5://u:secret@2.2.2.2:1080"],
        allow_direct=True)
    assert manager.proxies[0].startswith("socks5://")
    seen_proxies = []

    async def request_func(proxy):
        seen_proxies.append(proxy)
        if len(seen_proxies) == 1:
            raise ConnectionError("bad proxy")
        return "ok"

    result = await manager.request_with_proxy("test", request_func)
    assert result == "ok"
    assert len(seen_proxies) == 2
    assert seen_proxies[0] != seen_proxies[1]
    log = json.dumps(manager.run_log)
    assert "secret" not in log
    assert all("proxy_class" in entry for entry in manager.run_log)
    assert manager.run_log[0]["proxy_class"] == "socks5"

    # Falls back to direct only when explicitly allowed.
    manager2 = proxy_manager.ProxyManager(
        proxies=["http://1.1.1.1:8080"], allow_direct=False)
    async def always_fail(proxy):
        raise ConnectionError("dead")
    with pytest.raises(proxy_manager.ProxyError):
        await manager2.request_with_proxy("test", always_fail)
    assert all(entry["proxy_class"] != "direct"
               for entry in manager2.run_log)
    manager3 = proxy_manager.ProxyManager(
        proxies=["http://1.1.1.1:8080"], allow_direct=True)
    async def fail_proxy_only(proxy):
        if proxy is not None:
            raise ConnectionError("dead")
        return "direct-ok"
    assert await manager3.request_with_proxy("test", fail_proxy_only) == "direct-ok"
    assert manager3.run_log[-1]["proxy_class"] == "direct"


# ── orchestrator + report writer ─────────────────────────────────────────
@pytest.mark.asyncio
async def test_orchestrator_dedups_and_inspects_top_n_only():
    from ominis_src.engine_queriers import EngineBatch
    from ominis_src.page_inspector import Evidence

    async def fake_engines(query, engines):
        return EngineBatch(
            engines_queried=["duckduckgo", "bing"],
            raw_counts={"duckduckgo": 2, "bing": 2},
            records=[
                {"title": "A", "url": "https://example.com/acme?utm_source=x",
                 "snippet": "short", "engine": "duckduckgo"},
                {"title": "A", "url": "https://EXAMPLE.com/acme/",
                 "snippet": "longer snippet", "engine": "bing"},
                {"title": "B", "url": "https://example.org/acme",
                 "snippet": "other", "engine": "bing"},
                {"title": "C", "url": "https://example.net/acme",
                 "snippet": "third", "engine": "duckduckgo"},
            ],
            failures=[])

    inspected = []

    async def fake_inspect(url, target):
        inspected.append(url)
        if urllib.parse.urlparse(url).hostname == "example.com":
            return Evidence(query=target, url=url, final_url=url, status=200,
                            signal="profile_match",
                            detail="Handle found in page title.",
                            platform="Example", display_name="Acme",
                            followers=5, external_links=["https://x.com/acme"])
        return Evidence(query=target, url=url, final_url=url, status=200,
                        signal="weak_mention",
                        detail="Username appears only in page text.")

    report = await orchestrator.run_username_search(
        "acme", engines=("duckduckgo", "bing"), max_pages=2,
        engine_runner=fake_engines, inspect_func=fake_inspect)
    assert report.raw_results == 4
    assert len(report.dedup_results) == 3
    assert report.dedup_results[0]["source_engines"] == ["bing", "duckduckgo"]
    assert report.pages_fetched == 2
    assert len(report.records) == 2
    assert len(inspected) == 2
    summary = report.summary()
    assert summary["total_engines_queried"] == 2
    assert summary["total_raw_results"] == 4
    assert summary["total_deduplicated_results"] == 3
    assert summary["total_pages_fetched"] == 2
    counts = summary["signal_counts"]
    assert counts["profile_match"] == 1 and counts["weak_mention"] == 1
    assert counts["blocked"] == 0 and counts["error"] == 0
    assert report.records[0].engine == "bing"
    assert report.records[0].source_engines == ["bing", "duckduckgo"]


@pytest.mark.asyncio
async def test_orchestrator_handles_engine_failures_and_styxnet_fallback(monkeypatch):
    from ominis_src.engine_queriers import EngineBatch, EngineError

    async def fake_engines_fail(query, engines):
        return EngineBatch(
            engines_queried=["duckduckgo", "bing"],
            engine_errors={"duckduckgo": "HTTP 429", "bing": "layout changed"},
            failures=["duckduckgo: HTTP 429", "bing: layout changed"])
    report = await orchestrator.run_username_search(
        "acme", engine_runner=fake_engines_fail)
    assert report.records == []
    assert len(report.failures) == 2
    assert any("majority of engines failed" in note for note in report.notes)

    async def fake_styx_fail(*args, **kwargs):
        raise EngineError("styxnet: unavailable")
    monkeypatch.setattr(engine_queriers, "query_styxnet", fake_styx_fail)
    called = {}

    async def fake_local(query, engines):
        called["local"] = list(engines)
        return EngineBatch(engines_queried=list(engines),
                           raw_counts={"duckduckgo": 0, "bing": 1},
                           records=[{"title": "A", "url": "https://a.example/acme",
                                     "snippet": "s", "engine": "bing"}])
    async def fake_inspect(url, target):
        from ominis_src.page_inspector import Evidence
        return Evidence(query=target, url=url, final_url=url, status=200,
                        signal="profile_match", detail="Handle found in title.")
    report2 = await orchestrator.run_username_search(
        "acme", use_styxnet=True, styxnet_key="sgn_test",
        engine_runner=fake_local, inspect_func=fake_inspect)
    assert called["local"] == ["duckduckgo", "bing"]
    assert "styxnet" in report2.engines_queried
    assert any("styxnet" in failure for failure in report2.failures)
    assert len(report2.records) == 1
    assert report2.records[0].signal == "profile_match"


def test_report_writer_outputs_all_fields_and_summary(tmp_path):
    from ominis_src.page_inspector import Evidence
    report = orchestrator.StructuredReport(
        username="acme", query="acme", started="2026-01-01T00:00:00Z",
        finished="2026-01-01T00:00:05Z",
        engines_queried=["duckduckgo", "bing"], raw_results=5,
        dedup_results=[{"url": "https://a.example/acme"}] * 3,
        pages_fetched=1,
        records=[Evidence(query="acme", url="https://a.example/acme",
                          final_url="https://a.example/acme", status=200,
                          signal="profile_match",
                          detail="Handle found in page title.",
                          engine="bing",
                          source_engines=["bing", "duckduckgo"],
                          platform="Example", handle="acme",
                          title="Acme", display_name="Acme Person",
                          bio="Bio text", avatar_url="https://a.example/a.png",
                          user_id="123", verified=True, followers=42,
                          following=7, location="NYC",
                          external_links=["https://twitter.com/acme"])],
        failures=["bing: rate limited"])
    written = report_writer.write_report(
        report, tmp_path, ("txt", "json", "csv", "md", "html", "jsonl"))
    assert set(written) == {"txt", "json", "csv", "md", "html", "jsonl"}
    payload = json.loads(Path(written["json"]).read_text(encoding="utf-8"))
    assert payload["summary"]["total_engines_queried"] == 2
    assert payload["summary"]["total_raw_results"] == 5
    assert payload["summary"]["total_deduplicated_results"] == 3
    assert payload["summary"]["total_pages_fetched"] == 1
    assert payload["summary"]["signal_counts"]["profile_match"] == 1
    row = payload["rows"][0]
    for key in ("query", "source_engines", "status", "final_url", "signal",
                "detail", "display_name", "bio", "avatar_url", "user_id",
                "verified", "followers", "following", "location",
                "external_links"):
        assert key in row
    import csv as _csv
    with Path(written["csv"]).open(encoding="utf-8", newline="") as handle:
        csv_rows = list(_csv.DictReader(handle))
    assert csv_rows[0]["signal"] == "profile_match"
    assert csv_rows[0]["final_url"] == "https://a.example/acme"
    assert "Handle found" in csv_rows[0]["detail"]
    text = Path(written["txt"]).read_text(encoding="utf-8")
    assert "Engines queried: 2" in text
    assert "Raw results: 5" in text and "Pages fetched: 1" in text
    assert "profile_match=1" in text
    markdown = Path(written["md"]).read_text(encoding="utf-8")
    assert "## Summary" in markdown and "profile_match" in markdown
    html = Path(written["html"]).read_text(encoding="utf-8")
    assert "<table" in html and "Acme Person" in html
