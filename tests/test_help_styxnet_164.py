"""Branded help, onboarding docs and CLI StyxNet forwarding for 1.6.4."""

from __future__ import annotations

import pytest

from ominis_src import branding, cli, config, orchestrator, styxnet, username


def _clear_styxnet_env(monkeypatch):
    for name in ("STYXNET_ACCESS_KEY", "OMINIS_STYXNET_KEY", "OMINIS_STYXNET",
                 "OMINIS_STYXNET_STATE_DIR", "OMINIS_PLAIN_HELP",
                 "OMINIS_ASCII_ART", "OMINIS_STYXNET_ENDPOINT"):
        monkeypatch.delenv(name, raising=False)


def test_branding_banner_has_ascii_art_author_version_and_support():
    banner = branding.help_banner("9.9.9", ascii_art=True)
    assert "___" in banner
    assert "O M I N I S" in banner
    assert "AnonCatalyst" in banner
    assert "WinterGate Intelligence Collective" in banner
    assert "Version: 9.9.9" in banner
    assert "https://discord.gg/Rh2mzmMjMp" in banner

    plain = branding.help_banner("9.9.9", ascii_art=False)
    assert "___" not in plain
    assert "O M I N I S" in plain
    assert "AnonCatalyst" in plain


def test_arch_linux_detection_and_plain_help_fallback(monkeypatch):
    assert branding._os_release_fields(
        'ID="arch"\nID_LIKE="archlinux"\n') == {
            "id": "arch", "id_like": "archlinux"}

    monkeypatch.setattr(branding.platform, "system", lambda: "Linux")
    monkeypatch.setattr(branding.Path, "exists", lambda self: False)
    monkeypatch.setattr(
        branding.Path, "read_text",
        lambda self, **kwargs: 'NAME="Arch Linux"\nID=arch\n')
    assert branding._is_arch_linux() is True
    assert branding.ascii_art_enabled({}) is False

    monkeypatch.setattr(
        branding.Path, "read_text",
        lambda self, **kwargs: 'ID=ubuntu\nID_LIKE=debian\n')
    assert branding._is_arch_linux() is False
    assert branding.ascii_art_enabled({}) is True
    assert branding.ascii_art_enabled({"OMINIS_PLAIN_HELP": "1"}) is False
    assert branding.ascii_art_enabled({"TERM": "dumb"}) is False
    assert branding.ascii_art_enabled(
        {"OMINIS_ASCII_ART": "1"}) is True
    assert branding.ascii_art_enabled(
        {"OMINIS_ASCII_ART": "1", "OMINIS_PLAIN_HELP": "1"}) is False


def test_top_level_and_subcommand_help_print_banner(monkeypatch, capsys):
    _clear_styxnet_env(monkeypatch)
    monkeypatch.setattr(branding, "_is_arch_linux", lambda: False)
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "O M I N I S" in out
    assert "AnonCatalyst" in out
    assert "usage: ominis" in out
    assert "docs/COMMANDS.md" in out

    with pytest.raises(SystemExit) as exc:
        cli.main(["search", "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "usage: ominis search" in out
    assert "AnonCatalyst" in out
    assert "StyxNet" in out


def test_arch_linux_help_uses_plain_header(monkeypatch, capsys):
    _clear_styxnet_env(monkeypatch)
    monkeypatch.setattr(branding, "_is_arch_linux", lambda: True)
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "___" not in out
    assert "O M I N I S" in out
    assert "AnonCatalyst" in out


def test_help_subcommand_resolves_commands_and_rejects_unknown(
        monkeypatch, capsys):
    _clear_styxnet_env(monkeypatch)
    assert cli.main(["help", "case", "init"]) == 0
    out = capsys.readouterr().out
    assert "usage: ominis case init" in out
    assert "AnonCatalyst" in out

    assert cli.main(["help", "search"]) == 0
    assert "usage: ominis search" in capsys.readouterr().out

    assert cli.main(["help", "does-not-exist"]) == cli.EXIT_USAGE
    assert "unknown help topic" in capsys.readouterr().err


def test_username_command_passes_styxnet_options(monkeypatch, tmp_path, capsys):
    _clear_styxnet_env(monkeypatch)
    captured = {}
    outcome = username.UsernameReport(username="acme", hits=[])

    async def fake_run(name, platforms=None, **kwargs):
        captured.update(kwargs)
        return outcome

    monkeypatch.setattr(cli.username_mod, "run", fake_run)
    monkeypatch.setattr(cli.username_mod, "write", lambda *args, **kwargs: {})
    code = cli.main([
        "username", "acme", "--styxnet", "--styxnet-key", "sgn_test",
        "--styxnet-engines", "12", "--styxnet-scopes", "surface,deep",
        "--max-results", "7", "--quiet", "--format", "none",
        "--out", str(tmp_path)])
    assert code == cli.EXIT_OK
    assert captured["use_styxnet"] is True
    assert captured["styxnet_key"] == "sgn_test"
    assert captured["styxnet_engines"] == 12
    assert captured["styxnet_scopes"] == ("surface", "deep")
    assert captured["max_results"] == 7


def test_username_styxnet_missing_key_is_a_usage_error(monkeypatch, capsys):
    _clear_styxnet_env(monkeypatch)
    monkeypatch.setattr(cli.username_mod, "config_styxnet_key", lambda: "")
    called = []

    async def fake_run(*args, **kwargs):
        called.append(True)

    monkeypatch.setattr(cli.username_mod, "run", fake_run)
    code = cli.main(["username", "acme", "--styxnet", "--format", "none"])
    assert code == cli.EXIT_USAGE
    assert called == []
    assert "needs a key" in capsys.readouterr().err


def test_search_username_lane_forwards_styxnet_engines_and_scopes(
        monkeypatch, tmp_path, capsys):
    _clear_styxnet_env(monkeypatch)
    captured = {}
    outcome = username.UsernameReport(username="acme", hits=[])

    async def fake_run(name, platforms=None, **kwargs):
        captured.update(kwargs)
        return outcome

    monkeypatch.setattr(cli.username_mod, "run", fake_run)
    monkeypatch.setattr(cli.username_mod, "write", lambda *args, **kwargs: {})
    code = cli.main([
        "search", "acme", "--usr", "--styxnet", "--styxnet-key", "sgn_test",
        "--styxnet-engines", "8", "--styxnet-scopes", "surface", "--quiet",
        "--format", "none", "--out", str(tmp_path)])
    assert code == cli.EXIT_OK
    assert captured["use_styxnet"] is True
    assert captured["styxnet_engines"] == 8
    assert captured["styxnet_scopes"] == ("surface",)


@pytest.mark.asyncio
async def test_username_run_forwards_styxnet_limits(monkeypatch):
    captured = {}

    async def fake_orchestrator(name, **kwargs):
        captured.update(kwargs)
        return orchestrator.StructuredReport(username=name, query=name)

    monkeypatch.setattr(orchestrator, "run_username_search", fake_orchestrator)
    await username.run(
        "acme", include_catalog=False, web_search=True, use_styxnet=True,
        styxnet_key="sgn_test", styxnet_engines=9,
        styxnet_scopes=("surface",), max_results=5)
    assert captured["use_styxnet"] is True
    assert captured["styxnet_engines"] == 9
    assert captured["styxnet_scopes"] == ("surface",)
    assert captured["max_results"] == 5


def test_styxnet_settings_reject_unknown_scopes_and_bad_endpoint():
    with pytest.raises(ValueError, match="unknown StyxNet scope"):
        config.Settings(
            query="acme", styxnet=True, styxnet_key="sgn_test",
            styxnet_scopes=("surface", "clearnet"))
    with pytest.raises(ValueError, match="styxnet_endpoint"):
        config.Settings(
            query="acme", styxnet=True, styxnet_key="sgn_test",
            styxnet_endpoint="ftp://wintergate.org/styxnet/api")
