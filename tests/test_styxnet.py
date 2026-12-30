"""StyxNet client: key loading, normalisation, transport and local limits."""

from __future__ import annotations

import json
import time

import httpx
import pytest

from ominis_src import styxnet


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    monkeypatch.setenv("OMINIS_STYXNET_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.delenv(styxnet.KEY_ENV, raising=False)
    monkeypatch.delenv("OMINIS_STYXNET_KEY", raising=False)
    return tmp_path / "state"


def _write_state(directory, requests=(), lease=None):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "styxnet-usage.json").write_text(
        json.dumps({"requests": list(requests), "lease": lease}),
        encoding="utf-8")


def test_key_precedence_explicit_then_environment_then_file(tmp_path, monkeypatch):
    saved = tmp_path / "styxnet-key.txt"
    saved.write_text("sgn_from_file\n", encoding="utf-8")
    monkeypatch.setattr(styxnet, "key_candidates", lambda: [saved])

    assert styxnet.load_key("sgn_explicit") == "sgn_explicit"
    monkeypatch.setenv(styxnet.KEY_ENV, "sgn_environment")
    assert styxnet.load_key() == "sgn_environment"
    monkeypatch.delenv(styxnet.KEY_ENV)
    monkeypatch.setenv("OMINIS_STYXNET_KEY", "sgn_ominis")
    assert styxnet.load_key() == "sgn_ominis"
    monkeypatch.delenv("OMINIS_STYXNET_KEY")
    assert styxnet.load_key() == "sgn_from_file"


def test_key_file_with_a_bom_is_still_a_key(tmp_path, monkeypatch):
    saved = tmp_path / "styxnet-key.txt"
    saved.write_text("sgn_with_bom\n", encoding="utf-8-sig")
    monkeypatch.setattr(styxnet, "key_candidates", lambda: [saved])
    assert styxnet.load_key() == "sgn_with_bom"


def test_key_source_names_the_source_without_exposing_the_key(
        tmp_path, monkeypatch):
    saved = tmp_path / "styxnet-key.txt"
    saved.write_text("sgn_from_file\n", encoding="utf-8")
    monkeypatch.setattr(styxnet, "key_candidates", lambda: [saved])

    assert styxnet.key_source("sgn_explicit") == (
        "sgn_explicit", "--styxnet-key")
    monkeypatch.setenv(styxnet.KEY_ENV, "sgn_environment")
    assert styxnet.key_source() == (
        "sgn_environment", "STYXNET_ACCESS_KEY (environment)")
    monkeypatch.delenv(styxnet.KEY_ENV)
    monkeypatch.setenv("OMINIS_STYXNET_KEY", "sgn_ominis")
    assert styxnet.key_source() == (
        "sgn_ominis", "OMINIS_STYXNET_KEY (environment)")
    monkeypatch.delenv("OMINIS_STYXNET_KEY")
    assert styxnet.key_source() == ("sgn_from_file", str(saved))


def test_appdata_key_is_a_fallback_after_the_userprofile_file(
        tmp_path, monkeypatch):
    home = tmp_path / "home"
    appdata = tmp_path / "appdata"
    monkeypatch.setattr(styxnet.Path, "home", classmethod(lambda cls: home))
    monkeypatch.setenv("APPDATA", str(appdata))

    appdata_key = appdata / "ominis" / styxnet.KEY_FILE
    appdata_key.parent.mkdir(parents=True)
    appdata_key.write_text("sgn_appdata\n", encoding="utf-8")
    home_key = home / ".config" / "ominis" / styxnet.KEY_FILE

    assert styxnet.key_candidates() == [home_key, appdata_key]
    # The first file is absent, so the APPDATA copy is used.
    assert styxnet.key_source() == ("sgn_appdata", str(appdata_key))

    home_key.parent.mkdir(parents=True)
    home_key.write_text("sgn_home\n", encoding="utf-8")
    assert styxnet.key_source() == ("sgn_home", str(home_key))


def test_key_validation_refuses_an_empty_or_foreign_key():
    with pytest.raises(styxnet.StyxNetError, match="needs a key"):
        styxnet.search("acme", key="")
    with pytest.raises(styxnet.StyxNetError, match="sgn_"):
        styxnet.search("acme", key="secret")
    wic_key = "0123456789abcdef" * 4
    assert styxnet._check_key(wic_key) == wic_key
    assert styxnet.is_wic_key(wic_key) is True
    assert styxnet.key_kind(wic_key) == "WIC Account key"
    assert styxnet.key_kind("sgn_test") == "StyxNet key"
    assert styxnet.is_wic_key("0123456789abcdef" * 3) is False
    assert styxnet.is_valid_key_format("sgn_test") is True


def test_wic_account_key_is_sent_as_bearer(monkeypatch):
    wic_key = "0123456789abcdef" * 4
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json={"engines_used": [], "results": []})

    monkeypatch.setattr(styxnet.httpx, "Client", _client_factory(handler))
    answer = styxnet.search("acme", key=wic_key)
    assert answer.query == "acme"
    assert seen["auth"] == "Bearer " + wic_key


def test_rate_limiter_shares_one_lease_per_machine():
    lease = styxnet._reserve_slot(10)
    try:
        with pytest.raises(styxnet.StyxNetRateLimited, match="already running"):
            styxnet._reserve_slot(10)
    finally:
        styxnet._release_slot(lease)

    # The completed search still counts, so the next one must wait.
    with pytest.raises(styxnet.StyxNetRateLimited, match="cooldown"):
        styxnet._reserve_slot(10)


def test_rate_limiter_allows_the_next_search_after_the_interval(isolated_state):
    _write_state(isolated_state, [time.time() - styxnet.MIN_INTERVAL - 1])
    lease = styxnet._reserve_slot(10)
    styxnet._release_slot(lease)


def test_rate_limiter_enforces_hourly_and_daily_caps(isolated_state):
    now = time.time()
    hourly = [now - 11 - index for index in range(styxnet.MAX_PER_HOUR)]
    _write_state(isolated_state, hourly)
    with pytest.raises(styxnet.StyxNetRateLimited, match="hourly limit"):
        styxnet._reserve_slot(10)

    daily = [now - 900 - index * 240 for index in range(styxnet.MAX_PER_DAY)]
    _write_state(isolated_state, daily)
    with pytest.raises(styxnet.StyxNetRateLimited, match="daily limit"):
        styxnet._reserve_slot(10)


def test_rate_limiter_honours_an_expired_lease(isolated_state):
    _write_state(isolated_state, [], {
        "id": "old", "pid": 1, "expires": time.time() - 1})
    lease = styxnet._reserve_slot(10)
    styxnet._release_slot(lease)


_REAL_CLIENT = httpx.Client


def _client_factory(handler):
    def factory(**kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return _REAL_CLIENT(**kwargs)

    return factory


def test_search_normalises_results_and_filters_dead_profiles(monkeypatch):
    seen = {}

    def handler(request):
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        seen["key"] = request.headers.get("Authorization")
        return httpx.Response(200, json={
            "query": "acme",
            "engines_used": ["duckduckgo", "bing"],
            "elapsed_ms": 42,
            "archive": {"id": "arc-1"},
            "results": [
                {"title": "Acme", "url": "https://acme.example/",
                 "description": "official", "engine": "duckduckgo"},
                {"title": "Broken", "url": "not-a-url"},
                {"title": "Other", "url": "https://other.example/"},
            ],
            "username_results": [
                {"platform": "Nintendo", "url":
                 "https://www.reddit.com/user/acme",
                 "title": "acme (u/acme) - Reddit", "category": "gaming",
                 "confidence": 55},
                {"platform": "Reddit", "url":
                 "https://www.reddit.com/user/generic",
                 "title": "Reddit", "confidence": 55},
                {"platform": "Tumblr", "url":
                 "https://www.tumblr.com/blog/acme",
                 "title": "Register - Login", "confidence": 70},
                {"platform": "OP.GG", "url":
                 "https://op.gg/lol/summoners/search?q=acme",
                 "title": "acme search results", "confidence": 55},
                {"platform": "Gettr", "url": "https://gettr.com/user/acme",
                 "title": "acme on GETTR", "category": "social",
                 "confidence": 90},
                {"platform": "TopCoder", "url":
                 "https://www.topcoder.com/members/acme",
                 "title": "Topcoder", "confidence": 55},
                {"platform": "Niftygateway", "url":
                 "https://niftygateway.com/profile/acme",
                 "title": "acme does not exits on Nifty Gateway"},
                {"platform": "Twitch Clips", "url":
                 "https://www.twitch.tv/acme/clips",
                 "title": "acme Clips - Twitch", "confidence": 55},
                {"platform": "Wattpad", "url":
                 "https://www.wattpad.com/user/acme/videos",
                 "title": "acme videos", "confidence": 55},
                {"platform": "Xbox", "url":
                 "https://www.xbox.com/en-US/play/user/acme",
                 "title": "View acme's profile | Xbox", "confidence": 55},
                {"platform": "X", "url": "https://x.com/acme",
                 "title": "acme (@acme) / X", "confidence": 80},
                {"platform": "Twitter/X", "url": "https://twitter.com/acme",
                 "title": "acme (@acme) / X", "confidence": 100},
                {"platform": "Old", "url": "https://old.example/acme",
                 "title": "Page not found"},
                {"platform": "Gone", "url": "https://gone.example/acme",
                 "status": 404},
                {"platform": "GitHub", "url": "https://github.com/acme",
                 "title": "acme on GitHub", "category": "dev",
                 "confidence": 90},
                {"platform": "GitHub", "url": "https://github.com/acme/",
                 "title": "acme on GitHub"},
            ],
        })

    monkeypatch.setattr(styxnet.httpx, "Client", _client_factory(handler))
    answer = styxnet.search("acme", key="sgn_test", max_engines=12,
                            res_limit=25, scopes=("surface", "onion"))

    assert answer.query == "acme"
    assert answer.engines_used == 2
    assert answer.elapsed_ms == 42
    assert answer.archive_id == "arc-1"
    assert [item["url"] for item in answer.results] == [
        "https://acme.example/", "https://other.example/"]
    assert answer.results[0]["snippet"] == "official"
    # Dead profiles, login walls and search pages are dropped; the channel
    # subpage is canonicalised to the channel; strongest lead first.
    assert [item["platform"] for item in answer.profiles] == [
        "GitHub", "Reddit", "X (Twitter)", "Twitch", "Xbox", "Gettr"]
    by_name = {item["platform"]: item for item in answer.profiles}
    assert by_name["Reddit"]["profile_url"] == (
        "https://www.reddit.com/user/acme")
    assert by_name["Twitch"]["profile_url"] == "https://www.twitch.tv/acme"
    assert by_name["Gettr"]["source"] == "styxnet"
    assert by_name["Gettr"]["confidence"] <= 60
    assert seen["path"].endswith("/search/stream")
    assert seen["key"] == "Bearer sgn_test"
    assert seen["body"]["query"] == "acme"
    assert seen["body"]["scopes"] == ["surface", "onion"]
    assert seen["body"]["max_engines"] == 12
    assert seen["body"]["res_limit"] == 25


def test_search_unescapes_titles_and_accepts_a_numeric_engine_count(monkeypatch):
    def handler(request):
        return httpx.Response(200, json={
            "engines_used": 7,
            "results": [
                {"title": "acme&#x27;s page", "url": "https://acme.example/"},
            ],
        })

    monkeypatch.setattr(styxnet.httpx, "Client", _client_factory(handler))
    answer = styxnet.search("acme", key="sgn_test")
    assert answer.engines_used == 7
    assert answer.results[0]["title"] == "acme's page"


def test_search_surfaces_a_rejected_key(monkeypatch):
    monkeypatch.setattr(styxnet.httpx, "Client", _client_factory(
        lambda request: httpx.Response(401, json={"error": "bad key"})))
    with pytest.raises(styxnet.StyxNetError, match="rejected"):
        styxnet.search("acme", key="sgn_revoked")


def test_search_retries_server_errors_once(monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(500, text="trouble")
        return httpx.Response(200, json={"results": []})

    monkeypatch.setattr(styxnet.httpx, "Client", _client_factory(handler))
    monkeypatch.setattr(styxnet.time, "sleep", lambda _: None)
    answer = styxnet.search("acme", key="sgn_test")
    assert answer.results == []
    assert len(calls) == 2


def test_search_rejects_unexpected_payloads(monkeypatch):
    monkeypatch.setattr(styxnet.httpx, "Client", _client_factory(
        lambda request: httpx.Response(200, text="not json")))
    with pytest.raises(styxnet.StyxNetError, match="non-JSON"):
        styxnet.search("acme", key="sgn_test")

    monkeypatch.setattr(styxnet, "MIN_INTERVAL", 0.0)
    monkeypatch.setattr(styxnet.httpx, "Client", _client_factory(
        lambda request: httpx.Response(200, json=[])))
    with pytest.raises(styxnet.StyxNetError, match="unexpected"):
        styxnet.search("acme", key="sgn_test")


@pytest.mark.parametrize("kwargs,message", [
    ({"max_engines": 0}, "max_engines"),
    ({"max_engines": styxnet.MAX_ENGINES + 1}, "max_engines"),
    ({"res_limit": 0}, "res_limit"),
    ({"scopes": ()}, "scope"),
    ({"scopes": ("surface", "bogus")}, "scope"),
    ({"endpoint": "ftp://styxnet.example/api"}, "endpoint"),
])
def test_search_validates_its_arguments(kwargs, message):
    with pytest.raises(styxnet.StyxNetError, match=message):
        styxnet.search("acme", key="sgn_test", **kwargs)


def test_key_file_accepts_comments_quotes_and_env_style(
        tmp_path, monkeypatch):
    saved = tmp_path / "styxnet-key.txt"
    saved.write_text(
        "# saved key\n\n"
        'export STYXNET_ACCESS_KEY="sgn_quoted"\n',
        encoding="utf-8-sig",
    )
    monkeypatch.setattr(styxnet, "key_candidates", lambda: [saved])
    assert styxnet.load_key() == "sgn_quoted"


def test_state_reader_tolerates_corrupt_fields(tmp_path):
    state_file = tmp_path / "state.json"
    state_file.write_text(json.dumps({"requests": None, "lease": "broken"}),
                          encoding="utf-8")
    assert styxnet._read_state(state_file) == {"requests": [], "lease": None}

    state_file.write_text(json.dumps({
        "requests": [1, "x", True, float("nan"), 2.5],
        "lease": {},
    }), encoding="utf-8")
    parsed = styxnet._read_state(state_file)
    assert parsed["requests"] == [1.0, 2.5]
    assert parsed["lease"] == {}


def test_write_state_wraps_os_errors(tmp_path):
    with pytest.raises(styxnet.StyxNetError, match="state file"):
        styxnet._write_state(tmp_path / "missing" / "state.json", {})


def test_usage_status_reports_quota_cooldown_and_lease(isolated_state):
    now = time.time()
    _write_state(
        isolated_state,
        [now - 2, now - 1800, now - 2 * 86400 - 1],
        {"id": "lease", "pid": 1, "expires": now + 25},
    )
    quota = styxnet.usage_status(now=now)
    assert quota["hour_used"] == 2
    assert quota["hour_limit"] == styxnet.MAX_PER_HOUR
    assert quota["hour_remaining"] == styxnet.MAX_PER_HOUR - 2
    assert quota["day_used"] == 2
    assert quota["day_limit"] == styxnet.MAX_PER_DAY
    assert quota["cooldown_seconds"] == 8
    assert quota["lease_seconds"] == 25


def test_search_rate_limit_uses_retry_after(monkeypatch):
    monkeypatch.setattr(styxnet.httpx, "Client", _client_factory(
        lambda request: httpx.Response(
            429, headers={"Retry-After": "30"}, json={"error": "slow"})))
    with pytest.raises(styxnet.StyxNetRateLimited) as exc:
        styxnet.search("acme", key="sgn_test")
    assert exc.value.retry_after == 30
    assert "rate limit" in str(exc.value).lower()


def test_search_wraps_client_construction_errors(monkeypatch):
    class BrokenClient:
        def __init__(self, *args, **kwargs):
            raise ValueError("bad endpoint")

    monkeypatch.setattr(styxnet.httpx, "Client", BrokenClient)
    with pytest.raises(styxnet.StyxNetError, match="request failed"):
        styxnet.search("acme", key="sgn_test")


def _sse_response(events):
    chunks = []
    for event, data in events:
        chunks.append(f"event: {event}\ndata: {json.dumps(data)}\n\n")
    return httpx.Response(
        200, headers={"content-type": "text/event-stream",
                      "cache-control": "no-cache, no-transform"},
        content="".join(chunks).encode("utf-8"))


def test_streaming_search_emits_progress_results_and_profiles(monkeypatch):
    seen = {}
    events_seen = []
    results_seen = []
    profiles_seen = []
    sse = [
        ("start", {"engines_total": 3, "mode": "capped broad coverage",
                   "cached": False}),
        ("phase", {"phase": "engines", "msg": "Engaging 3 engines"}),
        ("progress", {"checked": 1, "total": 3, "results": 2,
                      "eta": "12s", "engine": "e1", "elapsed_ms": 100}),
        ("results_batch", {
            "engine": "e1", "count": 2, "total_so_far": 2,
            "results": [
                {"title": "Acme", "url": "https://acme.example/",
                 "snippet": "official", "engine": "e1"},
                {"title": "Broken template",
                 "url": "https://example.org/?q={q}",
                 "snippet": "acme", "engine": "e1"},
            ]}),
        ("username_result", {
            "platform": "GitHub", "url": "https://github.com/acme",
            "title": "acme on GitHub", "category": "dev",
            "confidence": 90}),
        ("heartbeat", {"elapsed_seconds": 1.0}),
        ("phase", {"phase": "ranking", "msg": "Ranking results"}),
        ("complete", {
            "query": "acme",
            "results": [{"title": "Acme final",
                         "url": "https://acme.example/",
                         "snippet": "final", "engine": "e1"}],
            # No username_results here: the live username_result must survive.
            "username_results": [],
            "engines_used": [{"name": "e1"}, {"name": "e2"}],
            "elapsed_ms": 1234, "archive": {"id": "arc-stream"},
        }),
    ]

    def handler(request):
        seen["path"] = request.url.path
        seen["accept"] = request.headers.get("Accept")
        seen["encoding"] = request.headers.get("Accept-Encoding")
        return _sse_response(sse)

    monkeypatch.setattr(styxnet.httpx, "Client", _client_factory(handler))
    answer = styxnet.search(
        "acme", key="sgn_test", max_engines=12, res_limit=25,
        scopes=("surface", "onion"),
        on_event=events_seen.append,
        on_result=results_seen.append,
        on_profile=profiles_seen.append)

    assert seen["path"].endswith("/search/stream")
    assert "text/event-stream" in seen["accept"]
    assert seen["encoding"] == "identity"
    assert answer.query == "acme"
    assert answer.engines_used == 2
    assert answer.elapsed_ms == 1234
    assert answer.archive_id == "arc-stream"
    assert [item["url"] for item in answer.results] == [
        "https://acme.example/"]
    assert answer.results[0]["snippet"] == "final"
    # Live preview callback never receives unexpanded URL templates.
    assert [item["url"] for item in results_seen] == [
        "https://acme.example/"]
    assert [p["platform"] for p in profiles_seen] == ["GitHub"]
    assert answer.profiles[0]["profile_url"] == "https://github.com/acme"
    kinds = [event.get("type") for event in events_seen]
    assert kinds[:4] == ["start", "phase", "progress", "results_batch"] or \
        {"start", "phase", "progress", "batch", "heartbeat",
         "complete"} <= set(kinds)
    progress = next(e for e in events_seen if e.get("type") == "progress")
    assert progress["eta_seconds"] == 12.0
    assert progress["checked"] == 1 and progress["total"] == 3
    assert "complete" in kinds


def test_streaming_error_and_truncated_stream_raise(monkeypatch):
    monkeypatch.setattr(styxnet, "MIN_INTERVAL", 0.0)
    monkeypatch.setattr(styxnet.httpx, "Client", _client_factory(
        lambda request: _sse_response([("error", {"error": "boom"})])))
    with pytest.raises(styxnet.StyxNetError, match="boom"):
        styxnet.search("acme", key="sgn_test")

    monkeypatch.setattr(styxnet.httpx, "Client", _client_factory(
        lambda request: _sse_response([("start", {"engines_total": 1})])))
    with pytest.raises(styxnet.StyxNetError, match="before completion"):
        styxnet.search("acme", key="sgn_test")


def test_streaming_cancel_check_stops_events_and_raises(monkeypatch):
    events_seen = []
    profiles_seen = []
    sse = [
        ("start", {"engines_total": 2, "mode": "test", "cached": False}),
        ("username_result", {"platform": "GitHub",
                             "url": "https://github.com/acme",
                             "title": "acme on GitHub"}),
        ("complete", {"query": "acme", "results": [],
                      "username_results": [], "engines_used": []}),
    ]
    monkeypatch.setattr(styxnet.httpx, "Client", _client_factory(
        lambda request: _sse_response(sse)))
    with pytest.raises(styxnet.StyxNetCancelled):
        styxnet.search(
            "acme", key="sgn_test",
            on_event=events_seen.append,
            on_profile=profiles_seen.append,
            cancel_check=lambda: len(events_seen) >= 1)
    assert [event.get("type") for event in events_seen] == ["start"]
    assert profiles_seen == []


def test_legacy_stream_404_falls_back_to_blocking_search(monkeypatch):
    seen_paths = []

    def handler(request):
        seen_paths.append(request.url.path)
        if request.url.path.endswith("/search/stream"):
            return httpx.Response(404, json={"error": "not found"})
        return httpx.Response(200, json={
            "engines_used": ["e1"], "elapsed_ms": 7, "results": [
                {"title": "Acme", "url": "https://acme.example/"}],
            "username_results": []})

    monkeypatch.setattr(styxnet.httpx, "Client", _client_factory(handler))
    answer = styxnet.search("acme", key="sgn_test")
    assert seen_paths == ["/styxnet/api/search/stream",
                          "/styxnet/api/search"]
    assert answer.engines_used == 1
    assert answer.results[0]["url"] == "https://acme.example/"


def test_eta_parser_handles_server_formats():
    assert styxnet._parse_eta_seconds("16s") == 16.0
    assert styxnet._parse_eta_seconds("1m 4s") == 64.0
    assert styxnet._parse_eta_seconds("500ms") == 0.5
    assert styxnet._parse_eta_seconds("—") is None
    assert styxnet._parse_eta_seconds("estimating…") is None
    assert styxnet._parse_eta_seconds(None) is None


@pytest.mark.parametrize("item", [
    {"platform": "Search page", "title": "acme search results",
     "url": "https://stackoverflow.com/users/filter?search=acme",
     "confidence": 80},
    {"platform": "Activity", "title": "acme's submissions",
     "url": "https://news.ycombinator.com/submitted?id=acme",
     "confidence": 88},
    {"platform": "Telegram Dump", "title": "Telegram: Contact @acme",
     "url": "https://t.me/s/acme", "confidence": 88},
    {"platform": "Search", "title": "acme - Search",
     "url": "https://example.org/find/acme?q=acme", "confidence": 80},
    {"platform": "Template", "title": "acme",
     "url": "https://example.org/user/{q}", "confidence": 90},
    {"platform": "npm", "title": "acme.js repository",
     "url": "https://github.com/SamyPesse/acme.js", "confidence": 60},
    {"platform": "npm", "title": "acme repository",
     "url": "https://github.com/example/acme", "confidence": 60},
    {"platform": "Unknown", "title": "acme",
     "url": "https://unknown.example/acme.js", "confidence": 60},
])
def test_credible_profile_rejects_search_pages_and_templates(item):
    assert styxnet._credible_profile(item, "acme") is None
