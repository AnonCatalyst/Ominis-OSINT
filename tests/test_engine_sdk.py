"""Tests for the embeddable Ominis Verification Engine SDK (ominis_engine)."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest

import ominis_engine
from ominis_engine import (ConfigError, InvalidUsernameError, Source,
                           VerificationEngine, available_platforms,
                           build_clusters, inspect_html, parse_json_report,
                           suggest_pivots, verify_username,
                           verify_username_async, verify_usernames)


def _profile_page(handle, *, email="acme@example.org", platform="Example"):
    return (
        f'<title>{handle.title()} (@{handle}) | {platform}</title>'
        '<meta property="og:title" content="' + handle.title() + ' on ' + platform + ' ">'
        '<meta name="description" content="Profile for ' + handle + '">'
        '<body><h1>' + handle.title() + ' Person</h1>'
        '<p>Profile for ' + handle + '. 1.2K followers. 34 following.</p>'
        '<img class="avatar" src="https://cdn.example/u/42.png">'
        '<a href="mailto:' + email + '">Email</a>'
        '</body></html>')


def _transport(responses):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url in responses:
            status, body, ctype = responses[url]
            return httpx.Response(status, text=body, headers={
                "content-type": ctype}, request=request)
        return httpx.Response(404, text="not found", request=request)
    return httpx.MockTransport(handler)


def test_sdk_exports_and_metadata():
    assert ominis_engine.__version__
    assert ominis_engine.SCHEMA == "ominis.verification/1"
    platforms = available_platforms(platform_filter=["github"], reliable_only=True)
    assert any("github.com/{u}" in entry["url"] for entry in platforms)
    parsed = parse_json_report('{"ok": true}')
    assert parsed["ok"] is True
    with pytest.raises(ValueError):
        parse_json_report("[]")


def test_custom_sources_end_to_end_with_transport_and_correlation(tmp_path):
    responses = {
        "https://one.example/acme": (200, _profile_page("acme", platform="One"), "text/html"),
        "https://two.example/acme": (200, _profile_page("acme", platform="Two"), "text/html"),
    }
    events = []
    engine = VerificationEngine(transport=_transport(responses),
                                on_event=events.append)
    result = engine.verify_username(
        "acme",
        sources=[Source("One", "https://one.example/{u}", "social"),
                 Source("Two", "https://two.example/{u}", "social")],
        emit_hits=True,
    )
    data = result.to_dict()
    assert data["schema"] == "ominis.verification/1"
    assert data["engine"] == "ominis-verification-engine"
    assert len(result.profiles) == 2
    assert {profile.platform for profile in result.profiles} == {"One", "Two"}
    assert all(profile.matched for profile in result.profiles)
    assert all(profile.signal == "profile_match" for profile in result.profiles)
    assert result.profiles[0].fetched_at and len(result.profiles[0].content_sha256) == 64
    assert len(result.clusters) == 1
    assert result.clusters[0]["size"] == 2
    assert any(p["kind"] == "email" for p in result.pivots)
    assert result.plugin_findings == []
    assert [e["event"] for e in events][0] == "verify.start"
    assert "hit" in {e["event"] for e in events}
    assert events[-1]["event"] == "verify.complete"
    assert events[-1]["found"] == 2
    # JSON round-trip and report writing via the result wrapper.
    decoded = json.loads(result.to_json())
    assert decoded["profiles"][0]["url"]
    written = result.write(str(tmp_path), ("json", "md", "html"))
    payload = json.loads(Path(written["json"]).read_text(encoding="utf-8"))
    assert payload["clusters"] and payload["pivots"]
    assert len(result.by_signal("profile_match")) == 2
    assert result.map(lambda p: p.handle) == ["acme", "acme"]
    assert set(result.to_dict(include_all=True)["hits"][0]) >= {"signal", "detail"}


def test_plugin_callbacks_and_exception_isolation():
    responses = {"https://one.example/acme": (
        200, _profile_page("acme", platform="One"), "text/html")}
    seen = []

    def plugin(result):
        seen.append(result.username)
        return {"source": "sdk-test", "count": len(result.profiles)}

    def broken_plugin(result):
        raise RuntimeError("plugin failed")

    def bad_event(event):
        raise RuntimeError("event failed")

    engine = VerificationEngine(transport=_transport(responses),
                                plugins=[plugin, broken_plugin],
                                on_event=bad_event)
    result = engine.verify_username(
        "acme", sources=[Source("One", "https://one.example/{u}")])
    assert seen == ["acme"]
    assert result.plugin_findings == [{"source": "sdk-test", "count": 1}]


def test_verify_usernames_batch_preserves_order_and_isolates_errors():
    def handler(request):
        url = str(request.url)
        handle = url.rsplit("/", 1)[-1]
        if handle == "bad..name":
            return httpx.Response(404, text="missing", request=request)
        return httpx.Response(200, text=_profile_page(handle, platform="One"),
                              request=request)

    transport = httpx.MockTransport(handler)
    engine = VerificationEngine(transport=transport)
    results = engine.verify_usernames(
        ["alice", "bob"], batch_concurrency=2,
        sources=[Source("One", "https://one.example/{u}")])
    assert [r.username for r in results] == ["alice", "bob"]
    assert all(len(r.profiles) == 1 for r in results)
    with pytest.raises(InvalidUsernameError):
        engine.verify_username("../etc", sources=[Source("One", "https://one.example/{u}")])


def test_module_level_helpers_and_configuration_errors():
    responses = {"https://one.example/acme": (
        200, _profile_page("acme", platform="One"), "text/html")}
    result = verify_username(
        "acme", sources=[Source("One", "https://one.example/{u}")],
        transport=_transport(responses), web_search=False)
    assert len(result.profiles) == 1
    async_result = asyncio.run(verify_username_async(
        "acme", sources=["https://one.example/{u}"],
        transport=_transport(responses), web_search=False))
    assert len(async_result.profiles) == 1
    batch = verify_usernames(
        ["acme"], sources=["https://one.example/{u}"],
        transport=_transport(responses), web_search=False)
    assert len(batch) == 1 and batch[0].username == "acme"

    with pytest.raises(ConfigError):
        VerificationEngine(concurrency=0)
    with pytest.raises(ConfigError):
        VerificationEngine(timeout=0)
    with pytest.raises(ConfigError):
        verify_username("acme", sources=[], transport=_transport(responses))
    with pytest.raises(ConfigError):
        verify_username("acme", platforms=[], transport=_transport(responses))


def test_local_html_inspection_and_correlation_helpers_need_no_network():
    good = inspect_html(
        _profile_page("acme", platform="One"),
        "acme", url="https://one.example/acme")
    assert good["signal"] == "profile_match"
    assert good["display_name"]
    assert good["emails"] == ["acme@example.org"]
    bad = inspect_html(
        "<title>Search results for acme</title><body>acme</body>",
        "acme", url="https://one.example/acme")
    assert bad["signal"] == "not_found"
    assert "search results" in bad["detail"]

    profiles = [
        {"platform": "One", "profile_url": "https://one.example/acme",
         "handle": "acme", "emails": ["acme@example.org"]},
        {"platform": "Two", "profile_url": "https://two.example/acme",
         "handle": "acme", "emails": ["acme@example.org"]},
    ]
    clusters = build_clusters(profiles)
    assert len(clusters) == 1 and clusters[0]["size"] == 2
    pivots = suggest_pivots(profiles, searched_username="acme")
    assert any(p["kind"] == "email" for p in pivots)
    assert any(p["kind"] == "domain" and p["value"] == "example.org"
               for p in pivots)
