"""Settings, environment parsing and proxy files."""

import os
from pathlib import Path

import pytest

from ominis_src import config


def test_defaults_keep_proxies_off():
    settings = config.Settings(query="acme")
    assert settings.proxies == ()
    assert settings.proxy_enabled is False
    assert settings.use_env_proxy is False
    assert settings.engines == ("duckduckgo", "bing")
    assert settings.formats == ("txt", "json")
    assert settings.verify_tls is True
    assert settings.scan_pages is True
    assert settings.scan_limit == 10


@pytest.mark.parametrize("value,expected", [
    ("", ("duckduckgo", "bing")),
    (None, ("duckduckgo", "bing")),
    ("duckduckgo", ("duckduckgo",)),
    ("duckduckgo, bing", ("duckduckgo", "bing")),
    ("duckduckgo,serpbase", ("duckduckgo", "serpbase")),
])
def test_parse_engines(value, expected):
    assert config.parse_engines(value) == expected


def test_parse_engines_rejects_unknown_names():
    with pytest.raises(ValueError, match="unknown engine"):
        config.parse_engines("google")


@pytest.mark.parametrize("value,expected", [
    ("", ""),
    (None, ""),
    ("2026-01-31", "2026-01-31"),
])
def test_parse_date(value, expected):
    assert config.parse_date(value) == expected


@pytest.mark.parametrize("value", ["31-01-2026", "2026-13-01", "yesterday"])
def test_parse_date_rejects_other_formats(value):
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        config.parse_date(value)


def test_settings_validate_ranges():
    with pytest.raises(ValueError, match="query"):
        config.Settings(query="   ")
    with pytest.raises(ValueError, match="max_results"):
        config.Settings(query="acme", max_results=0)
    with pytest.raises(ValueError, match="timeout"):
        config.Settings(query="acme", timeout=0)
    with pytest.raises(ValueError, match="output format"):
        config.Settings(query="acme", formats=("xml",))


def test_settings_reject_a_reversed_date_range():
    with pytest.raises(ValueError, match="since"):
        config.Settings(query="acme", since="2026-12-31",
                        until="2024-01-01")


def test_settings_page_size_is_bounded():
    assert config.Settings(query="acme", max_results=1).page_size == 10
    assert config.Settings(query="acme", max_results=1000).page_size == 200


def test_scan_limit_is_bounded():
    assert config.Settings(query="acme", scan_limit=1).scan_limit == 1
    assert config.Settings(query="acme", scan_limit=1000).scan_limit == 1000
    for value in (0, 1001):
        with pytest.raises(ValueError, match="scan_limit"):
            config.Settings(query="acme", scan_limit=value)


def test_from_env_reads_omins_variables(monkeypatch):
    monkeypatch.setenv("OMINIS_ENGINES", "bing,serpbase")
    monkeypatch.setenv("OMINIS_LANGUAGE", "en")
    monkeypatch.setenv("OMINIS_COUNTRY", "US")
    monkeypatch.setenv("OMINIS_SINCE", "2026-01-01")
    monkeypatch.setenv("OMINIS_MAX_RESULTS", "25")
    monkeypatch.setenv("OMINIS_PROXY_POOL", "127.0.0.1:8080, socks5://127.0.0.1:1080 ")
    monkeypatch.setenv("SERPBASE_API_KEY", "key-from-env")
    monkeypatch.setenv("OMINIS_FORMATS", "json,md")
    monkeypatch.setenv("OMINIS_TIMEOUT", "5")
    settings = config.Settings.from_env("acme")
    assert settings.engines == ("bing", "serpbase")
    assert settings.language == "en"
    assert settings.country == "US"
    assert settings.since == "2026-01-01"
    assert settings.max_results == 25
    assert settings.proxies == ("127.0.0.1:8080", "socks5://127.0.0.1:1080")
    assert settings.serpbase_key == "key-from-env"
    assert settings.formats == ("json", "md")
    assert settings.timeout == 5.0


def test_from_env_ignores_empty_overrides(monkeypatch):
    monkeypatch.setenv("OMINIS_ENGINES", "bing")
    settings = config.Settings.from_env("acme", engines=None, language="de")
    assert settings.engines == ("bing",)
    assert settings.language == "de"


def test_from_env_reads_serpbase_endpoint_override(monkeypatch):
    monkeypatch.setenv("OMINIS_SERPBASE_ENDPOINT", "https://search.internal.example/api")
    monkeypatch.setattr(config.styxnet_api, "key_candidates", lambda: [])
    settings = config.Settings.from_env("acme")
    assert settings.serpbase_endpoint == "https://search.internal.example/api"
    assert settings.serpbase_key == ""
    assert settings.styxnet_key == ""


def test_serpbase_endpoint_cannot_be_empty():
    with pytest.raises(ValueError, match="serpbase_endpoint"):
        config.Settings(query="acme", serpbase_endpoint="   ")


def test_env_secret_has_no_builtin_default(monkeypatch):
    monkeypatch.delenv("SERPBASE_API_KEY", raising=False)
    monkeypatch.delenv("OMINIS_SERPBASE_KEY", raising=False)
    assert config.env_secret("SERPBASE_API_KEY", "OMINIS_SERPBASE_KEY") == ""
    monkeypatch.setenv("OMINIS_SERPBASE_KEY", "runtime-value")
    assert config.env_secret("SERPBASE_API_KEY", "OMINIS_SERPBASE_KEY") == "runtime-value"


def test_from_env_reads_proxy_and_scan_flags(monkeypatch):
    monkeypatch.setenv("OMINIS_USE_ENV_PROXY", "true")
    monkeypatch.setenv("OMINIS_SCAN_PAGES", "0")
    monkeypatch.setenv("OMINIS_SCAN_LIMIT", "4")
    settings = config.Settings.from_env("acme")
    assert settings.use_env_proxy is True
    assert settings.proxy_enabled is True
    assert settings.scan_pages is False
    assert settings.scan_limit == 4


@pytest.mark.parametrize("name,value", [
    ("OMINIS_MAX_RESULTS", "many"),
    ("OMINIS_TIMEOUT", "soon"),
    ("OMINIS_STYXNET_ENGINES", "lots"),
])
def test_from_env_reports_the_offending_variable(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=name):
        config.Settings.from_env("acme")


def test_styxnet_is_off_by_default_and_needs_a_key_when_enabled():
    settings = config.Settings(query="acme")
    assert settings.styxnet is False
    assert settings.styxnet_engines == 35
    assert settings.styxnet_endpoint == "https://wintergate.org/styxnet/api"

    with pytest.raises(ValueError, match="needs a key"):
        config.Settings(query="acme", styxnet=True)
    with pytest.raises(ValueError, match="sgn_"):
        config.Settings(query="acme", styxnet=True, styxnet_key="secret")

    enabled = config.Settings(query="acme", styxnet=True,
                              styxnet_key="sgn_test")
    assert enabled.styxnet is True


def test_styxnet_settings_accept_wic_account_key():
    wic_key = "0123456789abcdef" * 4
    enabled = config.Settings(query="acme", styxnet=True, styxnet_key=wic_key)
    assert enabled.styxnet is True
    assert enabled.styxnet_key == wic_key


@pytest.mark.parametrize("kwargs,message", [
    ({"styxnet_engines": 0}, "styxnet_engines"),
    ({"styxnet_engines": 201}, "styxnet_engines"),
    ({"styxnet_scopes": ()}, "scope"),
])
def test_styxnet_settings_validate_ranges(kwargs, message):
    with pytest.raises(ValueError, match=message):
        config.Settings(query="acme", styxnet=True, styxnet_key="sgn_test",
                        **kwargs)


def test_from_env_reads_styxnet_variables(monkeypatch):
    monkeypatch.setenv("OMINIS_STYXNET", "1")
    monkeypatch.setenv("OMINIS_STYXNET_KEY", "sgn_from_env")
    monkeypatch.setenv("OMINIS_STYXNET_ENGINES", "12")
    monkeypatch.setenv("OMINIS_STYXNET_SCOPES", "surface,deep")
    settings = config.Settings.from_env("acme")
    assert settings.styxnet is True
    assert settings.styxnet_key == "sgn_from_env"
    assert settings.styxnet_engines == 12
    assert settings.styxnet_scopes == ("surface", "deep")


def test_load_proxy_file_skips_comments_and_blanks(tmp_path):
    path = tmp_path / "proxies.txt"
    path.write_text("# comment\n\n127.0.0.1:8080\n  socks5://127.0.0.1:1080  # inline\n",
                    encoding="utf-8")
    assert config.load_proxy_file(path) == (
        "127.0.0.1:8080", "socks5://127.0.0.1:1080")


def test_load_proxy_file_drops_a_bom(tmp_path):
    path = tmp_path / "proxies.txt"
    path.write_text("127.0.0.1:8080\nsocks5://127.0.0.1:1080\n",
                    encoding="utf-8-sig")
    assert config.load_proxy_file(path) == (
        "127.0.0.1:8080", "socks5://127.0.0.1:1080")


def test_load_proxy_file_rejects_an_empty_list(tmp_path):
    path = tmp_path / "proxies.txt"
    path.write_text("# only a comment\n\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no proxy endpoints"):
        config.load_proxy_file(path)


def test_load_proxy_file_requires_a_file(tmp_path):
    with pytest.raises(ValueError, match="no proxy file"):
        config.load_proxy_file(tmp_path / "missing.txt")
