"""Updater automation: CLI --update/-up, release checks and InsightHub restart flow."""

from __future__ import annotations

import hashlib
import io
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ominis_src import __version__ as CURRENT_VERSION
from ominis_src import cli, updater


def _asset(name, url="https://example.invalid/asset", sha256="", size=1):
    return {"name": name, "url": url, "sha256": sha256, "size": size}


def _info(**overrides):
    data = dict(
        current=CURRENT_VERSION,
        latest="1.8.0",
        source="PyPI",
        tag="v1.8.0",
        url="https://github.com/AnonCatalyst/Ominis-OSINT/releases/tag/v1.8.0",
        notes="Release notes",
        assets=[],
    )
    data.update(overrides)
    return updater.UpdateInfo(**data)


# --------------------------------------------------------------------------
# version handling
# --------------------------------------------------------------------------
def test_version_compare_and_update_available():
    assert updater.version_key("v1.7.1") == (1, 7, 1)
    assert updater.version_key("1.7.1-rc1") == (1, 7, 1)
    assert updater.is_newer("1.7.2", "1.7.1")
    assert updater.is_newer("1.10.0", "1.9.9")
    assert updater.is_newer("2.0", "1.9.9")
    assert not updater.is_newer("1.7.1", "1.7.1")
    assert not updater.is_newer("1.7.0", "1.7.1")
    assert _info().available is True
    assert _info(latest="1.7.1").available is False
    with pytest.raises(ValueError):
        updater.version_key("not-a-version")


def test_update_info_roundtrip():
    info = _info(assets=[_asset("InsightHub-1.8.0-win64-setup.exe")])
    assert updater.UpdateInfo.from_dict(info.as_dict()) == info
    assert updater.UpdateInfo.from_dict({}).available is False


# --------------------------------------------------------------------------
# release lookups
# --------------------------------------------------------------------------
def test_latest_github_release_picks_highest_insighthub_tag(monkeypatch):
    releases = [
        {"tag_name": "v9.9.9", "draft": False, "prerelease": False,
         "body": "engine release only"},
        {"tag_name": "insighthub-v1.4.0", "draft": True, "prerelease": False},
        {"tag_name": "insighthub-v1.9.0-rc1", "draft": False, "prerelease": False},
        {"tag_name": "insighthub-v1.3.1", "draft": False, "prerelease": False,
         "html_url": "https://example.invalid/ih131", "body": "Bug fixes",
         "published_at": "2026-12-31T00:00:00Z",
         "assets": [
             {"name": "InsightHub-1.3.1-win64-setup.exe",
              "browser_download_url": "https://example.invalid/setup.exe",
              "size": 42, "digest": "sha256:" + "a" * 64},
             {"name": "SHA256SUMS-workstation-1.3.1.txt",
              "browser_download_url": "https://example.invalid/sums.txt",
              "size": 100},
         ]},
        {"tag_name": "workstation-v1.3.0", "draft": False, "prerelease": False,
         "assets": []},
        {"tag_name": "insighthub-v1.3.1", "draft": False, "prerelease": True},
    ]
    monkeypatch.setattr(updater, "_http_json", lambda url, **kw: releases)
    info = updater.check_workstation_update("1.3.0")
    assert info.latest == "1.3.1" and info.tag == "insighthub-v1.3.1"
    assert info.available is True and info.source == "GitHub"
    assert info.notes == "Bug fixes" and info.url == "https://example.invalid/ih131"
    setup = updater.find_asset(info, "-win64-setup.exe")
    assert setup["sha256"] == "a" * 64
    assert updater.find_asset(info, "-win64.zip") is None


def test_latest_github_release_rejects_unknown_or_empty_feeds(monkeypatch):
    monkeypatch.setattr(updater, "_http_json", lambda url, **kw: [])
    with pytest.raises(updater.UpdateError):
        updater.latest_github_release("1.7.1", prefixes=("v",))
    monkeypatch.setattr(
        updater, "_http_json",
        lambda url, **kw: [{"tag_name": "v1.8.0", "draft": False,
                            "prerelease": False}])
    with pytest.raises(updater.UpdateError):
        updater.latest_github_release("1.3.0", prefixes=("insighthub-v",))


def test_latest_pypi_parses_files_and_version(monkeypatch):
    payload = {
        "info": {"version": "1.8.0", "package_url": "https://pypi.org/project/x/"},
        "urls": [{"filename": "ominis_osint_suite-1.8.0-py3-none-any.whl",
                  "url": "https://files.example/w.whl", "size": 12,
                  "digests": {"sha256": "f" * 64}}],
    }
    monkeypatch.setattr(updater, "_http_json", lambda url, **kw: payload)
    info = updater.latest_pypi("1.7.1")
    assert info.latest == "1.8.0" and info.source == "PyPI"
    assert info.available is True
    assert info.assets[0]["sha256"] == "f" * 64
    monkeypatch.setattr(updater, "_http_json", lambda url, **kw: {"info": {}})
    with pytest.raises(updater.UpdateError):
        updater.latest_pypi("1.7.1")


def test_check_cli_update_prefers_newer_github_over_pypi(monkeypatch):
    pypi = _info(latest="1.7.1", source="PyPI", tag="v1.7.1")
    gh = _info(
        latest="1.8.0", source="GitHub", tag="v1.8.0",
        assets=[_asset("ominis_osint_suite-1.8.0-py3-none-any.whl",
                       "https://example.invalid/ominis_osint_suite-1.8.0-py3-none-any.whl")])
    monkeypatch.setattr(updater, "latest_pypi", lambda *a, **k: pypi)
    monkeypatch.setattr(updater, "latest_github_release", lambda *a, **k: gh)
    info = updater.check_cli_update("1.7.1")
    assert info.source == "GitHub" and info.latest == "1.8.0"
    assert updater.cli_install_target(info).endswith(".whl")
    cmd = updater.cli_update_command(info, python="python")
    assert "--force-reinstall" in cmd and cmd[-1].endswith(".whl")
    # When PyPI is at least as new, PyPI wins and pip installs the pinned name.
    pypi_new = _info(latest="1.8.0", source="PyPI", tag="v1.8.0")
    monkeypatch.setattr(updater, "latest_pypi", lambda *a, **k: pypi_new)
    info = updater.check_cli_update("1.7.1")
    assert info.source == "PyPI"
    assert updater.cli_install_target(info) == "ominis-osint-suite==1.8.0"
    cmd = updater.cli_update_command(info, python="python")
    assert "--force-reinstall" not in cmd and cmd[-1] == "ominis-osint-suite==1.8.0"


def test_check_cli_update_falls_back_and_reports_errors(monkeypatch):
    def fail(*_args, **_kwargs):
        raise updater.UpdateError("offline")

    monkeypatch.setattr(updater, "latest_pypi", fail)
    monkeypatch.setattr(updater, "latest_github_release", fail)
    with pytest.raises(updater.UpdateError) as caught:
        updater.check_cli_update("1.7.1")
    assert "offline" in str(caught.value)
    gh = _info(latest="1.7.2", source="GitHub", assets=[])
    monkeypatch.setattr(updater, "latest_github_release", lambda *a, **k: gh)
    info = updater.check_cli_update("1.7.1")
    assert info.latest == "1.7.2"
    assert updater.cli_install_target(info) == "ominis-osint-suite==1.7.2"


# --------------------------------------------------------------------------
# pip upgrade
# --------------------------------------------------------------------------
def test_run_pip_upgrade_success_and_failure():
    info = _info(latest="1.8.0")
    seen = []

    def ok_runner(command, **kwargs):
        seen.append((command, kwargs))
        return SimpleNamespace(returncode=0, stdout="Successfully installed",
                               stderr="")

    out, err = io.StringIO(), io.StringIO()
    assert updater.run_pip_upgrade(info, runner=ok_runner,
                                   stdout=out, stderr=err) == 0
    assert seen[0][0][-1] == "ominis-osint-suite==1.8.0"
    assert "--upgrade" in seen[0][0] and "--no-input" in seen[0][0]
    assert seen[0][1]["capture_output"] is True
    assert "Updated to Ominis-OSINT 1.8.0" in out.getvalue()
    assert "Successfully installed" in out.getvalue()

    def bad_runner(command, **kwargs):
        return SimpleNamespace(returncode=1, stdout="", stderr="ERROR: no network")

    out, err = io.StringIO(), io.StringIO()
    assert updater.run_pip_upgrade(info, runner=bad_runner,
                                   stdout=out, stderr=err) == 1
    assert "ERROR: no network" in err.getvalue()
    assert "pip exited with code 1" in err.getvalue()


# --------------------------------------------------------------------------
# CLI entry points: --update, -up, update
# --------------------------------------------------------------------------
@pytest.mark.parametrize("argv", [["--update"], ["-up"], ["update"]])
def test_cli_update_flags_call_automation(argv, monkeypatch, capsys):
    info = _info(latest="1.8.0")
    calls = {}

    def fake_upgrade(update_info, **kwargs):
        calls["info"] = update_info
        return 0

    monkeypatch.setattr(updater, "check_cli_update", lambda current, **kw: info)
    monkeypatch.setattr(updater, "run_pip_upgrade", fake_upgrade)
    assert cli.main(list(argv)) == 0
    out = capsys.readouterr().out
    assert f"Update available: Ominis-OSINT {CURRENT_VERSION} -> 1.8.0" in out
    assert calls["info"] is info


def test_cli_update_passes_lookup_options(monkeypatch, capsys):
    seen = {}
    info = _info(latest=CURRENT_VERSION)

    def fake_check(current, **kwargs):
        seen["current"] = current
        seen.update(kwargs)
        return info

    monkeypatch.setattr(updater, "check_cli_update", fake_check)
    assert cli.main(["update", "--timeout", "4", "--use-env-proxy"]) == 0
    assert seen == {"current": CURRENT_VERSION, "timeout": 4.0,
                    "use_env_proxy": True}
    assert "up to date" in capsys.readouterr().out


def test_cli_update_reports_up_to_date(monkeypatch, capsys):
    info = _info(latest=CURRENT_VERSION)
    monkeypatch.setattr(updater, "check_cli_update", lambda *a, **k: info)
    monkeypatch.setattr(updater, "run_pip_upgrade",
                        lambda *a, **k: pytest.fail("pip must not run"))
    assert cli.main(["--update"]) == 0
    out = capsys.readouterr().out
    assert f"Ominis-OSINT {CURRENT_VERSION} is up to date" in out


def test_cli_update_handles_network_and_pip_failures(monkeypatch, capsys):
    def offline(*_args, **_kwargs):
        raise updater.UpdateError("offline network")

    monkeypatch.setattr(updater, "check_cli_update", offline)
    assert cli.main(["-up"]) == 1
    assert "could not check for updates: offline network" in capsys.readouterr().err

    info = _info(latest="1.8.0")
    monkeypatch.setattr(updater, "check_cli_update", lambda *a, **k: info)
    monkeypatch.setattr(updater, "run_pip_upgrade", lambda *a, **k: 1)
    assert cli.main(["update"]) == 1


def test_cli_help_lists_update_flag(capsys):
    with pytest.raises(SystemExit) as caught:
        cli.build_parser().parse_args(["--help"])
    assert caught.value.code == 0
    out = capsys.readouterr().out
    assert "--update" in out and "-up" in out
    assert cli.main(["help", "update"]) == 0
    out = capsys.readouterr().out
    assert "ominis update" in out


# --------------------------------------------------------------------------
# checksums, assets and InsightHub helper
# --------------------------------------------------------------------------
def test_parse_sums_and_checksum_helpers(tmp_path):
    text = (
        "# checksums\n"
        + "b" * 64 + "  InsightHub-1.3.1-win64-setup.exe\n"
        + "c" * 64 + " *dist/other.zip\n"
        + "\nnot a checksum line\n"
    )
    sums = updater.parse_sums(text)
    assert sums["InsightHub-1.3.1-win64-setup.exe"] == "b" * 64
    assert sums["other.zip"] == "c" * 64
    path = tmp_path / "blob.bin"
    path.write_bytes(b"hello world")
    assert updater.sha256_file(path) == hashlib.sha256(b"hello world").hexdigest()


def test_prepare_workstation_update_uses_sums_and_modes(tmp_path, monkeypatch):
    info = _info(
        latest="1.3.1", tag="insighthub-v1.3.1", source="GitHub",
        assets=[
            _asset("InsightHub-1.3.1-win64-setup.exe",
                   "https://example.invalid/setup.exe"),
            _asset("InsightHub-1.3.1-win64.zip",
                   "https://example.invalid/portable.zip"),
            _asset("SHA256SUMS-workstation-1.3.1.txt",
                   "https://example.invalid/sums.txt"),
        ])
    monkeypatch.setattr(
        updater, "fetch_text",
        lambda url, **kw: ("d" * 64) + "  InsightHub-1.3.1-win64-setup.exe\n")
    calls = []

    def fake_download(url, dest, *, expected_sha256="", **kwargs):
        calls.append((url, Path(dest).name, expected_sha256))
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_bytes(b"payload")
        return Path(dest)

    monkeypatch.setattr(updater, "download_file", fake_download)
    prepared = updater.prepare_workstation_update(
        info, mode="installed", dest_dir=tmp_path)
    assert prepared["asset"] == "InsightHub-1.3.1-win64-setup.exe"
    assert prepared["verified"] is True and prepared["mode"] == "installed"
    assert prepared["sha256"] == hashlib.sha256(b"payload").hexdigest()
    assert calls[0] == ("https://example.invalid/setup.exe",
                        "InsightHub-1.3.1-win64-setup.exe", "d" * 64)
    portable = updater.prepare_workstation_update(
        info, mode="portable", dest_dir=tmp_path)
    assert portable["asset"] == "InsightHub-1.3.1-win64.zip"
    assert portable["verified"] is False
    with pytest.raises(updater.UpdateError):
        updater.prepare_workstation_update(info, mode="source", dest_dir=tmp_path)
    missing = _info(latest="1.3.2", tag="insighthub-v1.3.2", assets=[])
    with pytest.raises(updater.UpdateError):
        updater.prepare_workstation_update(missing, mode="installed",
                                            dest_dir=tmp_path)


def test_install_mode_detection(monkeypatch, tmp_path):
    monkeypatch.setattr(updater.sys, "frozen", False, raising=False)
    assert updater.install_mode() == "source"
    monkeypatch.setattr(updater.sys, "frozen", True, raising=False)
    exe = tmp_path / "InsightHub.exe"
    exe.write_bytes(b"")
    assert updater.install_mode(exe) == "portable"
    (tmp_path / "unins000.exe").write_bytes(b"")
    assert updater.install_mode(exe) == "installed"


def test_write_update_helper_contains_silent_install_and_restart(tmp_path):
    helper = updater.write_update_helper(directory=tmp_path)
    text = helper.read_text(encoding="utf-8")
    assert "Wait-Process" in text and "/VERYSILENT" in text
    assert "/CLOSEAPPLICATIONS" in text
    assert "Expand-Archive" in text and "Start-Process -FilePath $exe" in text


def test_launch_update_helper_builds_detached_powershell(tmp_path, monkeypatch):
    payload = tmp_path / "InsightHub-1.3.1-win64-setup.exe"
    payload.write_bytes(b"stub")
    helper = tmp_path / "helper.ps1"
    helper.write_text("# helper", encoding="utf-8")
    captured = {}

    def fake_popen(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return SimpleNamespace(pid=1234)

    monkeypatch.setattr(updater, "write_update_helper",
                        lambda directory=None: helper)
    monkeypatch.setattr(updater.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(updater.sys, "platform", "win32")
    path = updater.launch_update_helper(
        payload, mode="installed", app_dir=tmp_path / "app", pid=4321)
    assert path == helper
    command = captured["command"]
    assert command[0] == "powershell.exe" and "-WaitPid" in command
    assert "4321" in command and "-Mode" in command and "installed" in command
    assert str(payload) in command and str(tmp_path / "app") in command
    assert captured["kwargs"]["close_fds"] is True


def test_launch_update_helper_rejects_missing_payload(tmp_path, monkeypatch):
    monkeypatch.setattr(updater.sys, "platform", "win32")
    with pytest.raises(updater.UpdateError):
        updater.launch_update_helper(tmp_path / "missing.exe", app_dir=tmp_path)


# --------------------------------------------------------------------------
# InsightHub update UI flow (headless Qt)
# --------------------------------------------------------------------------
pytest.importorskip("PySide6.QtCore", reason="PySide6 optional GUI dependency")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialog, QPushButton  # noqa: E402


class MemorySettings:
    def __init__(self, *args, **kwargs):
        self.data: dict[str, object] = {}

    def value(self, key, default=None, type=None):
        value = self.data.get(key, default)
        if value is None:
            return default
        if type is bool:
            if isinstance(value, bool):
                return value
            return str(value).strip().lower() in {"1", "true", "yes", "on"}
        if type is int:
            try:
                return int(value)
            except (TypeError, ValueError):
                return default
        if type is str:
            return str(value)
        return value

    def setValue(self, key, value):
        self.data[key] = value

    def restoreGeometry(self, *_args):
        return None

    def saveGeometry(self):
        return b""


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app
    app.quit()


def _button(dialog, text):
    for button in dialog.findChildren(QPushButton):
        if button.text() == text:
            return button
    raise AssertionError(f"button {text!r} not found")


def test_update_dialog_modes(qapp):
    from ominis_workstation import main_window

    info = _info(latest="1.3.1", current="1.3.0", tag="insighthub-v1.3.1",
                 notes="Fixes").as_dict()
    installed = main_window.UpdateDialog(info, "installed")
    assert installed.start_update is False
    _button(installed, "Update now").click()
    assert installed.start_update is True
    assert installed.result() == QDialog.DialogCode.Accepted

    portable = main_window.UpdateDialog(info, "portable")
    assert _button(portable, "Update now").text() == "Update now"

    source = main_window.UpdateDialog(info, "source")
    texts = [button.text() for button in source.findChildren(QPushButton)]
    assert "Update now" not in texts
    assert "Open release page" in texts and "Later" in texts


def test_update_ready_dialog_restart_and_exit(qapp):
    from ominis_workstation import main_window

    ready = main_window.UpdateReadyDialog("1.3.1", True)
    _button(ready, "Restart now").click()
    assert ready.restart_now is True and ready.exit_without_update is False
    assert ready.result() == QDialog.DialogCode.Accepted

    later = main_window.UpdateReadyDialog("1.3.1", True)
    _button(later, "Later").click()
    assert later.restart_now is False and later.result() == QDialog.DialogCode.Rejected

    exiting = main_window.UpdateReadyDialog("1.3.1", False, allow_exit=True)
    _button(exiting, "Exit without installing").click()
    assert exiting.exit_without_update is True and exiting.restart_now is False
    assert exiting.result() == QDialog.DialogCode.Rejected


def test_update_workers_emit_results(monkeypatch, tmp_path):
    from ominis_workstation import backend

    info = _info(latest="1.3.1", current="1.3.0", tag="insighthub-v1.3.1")
    monkeypatch.setattr(
        updater, "check_workstation_update",
        lambda current, **kw: info)
    check = backend.UpdateCheckWorker("1.3.0")
    got = {}
    check.finished.connect(lambda payload: got.setdefault("info", payload))
    check.failed.connect(lambda message: got.setdefault("error", message))
    check.run()
    assert got["info"]["latest"] == "1.3.1" and got["info"]["available"] is True

    monkeypatch.setattr(
        updater, "check_workstation_update",
        lambda current, **kw: (_ for _ in ()).throw(updater.UpdateError("down")))
    failing = backend.UpdateCheckWorker("1.3.0")
    failing.failed.connect(lambda message: got.setdefault("failure", message))
    failing.run()
    assert got["failure"] == "down"

    monkeypatch.setattr(
        updater, "prepare_workstation_update",
        lambda parsed, **kw: {"path": str(tmp_path / "x.exe"),
                              "version": parsed.latest, "mode": kw.get("mode"),
                              "verified": True})
    download = backend.UpdateDownloadWorker(info.as_dict(), "installed")
    prepared = {}
    download.finished.connect(lambda payload: prepared.update(payload))
    download.run()
    assert prepared["version"] == "1.3.1" and prepared["verified"] is True


def test_insighthub_update_flow_offers_restart(qapp, monkeypatch, tmp_path):
    from ominis_src import styxnet
    from ominis_workstation import backend, main_window

    monkeypatch.setattr(main_window, "QSettings", MemorySettings)
    monkeypatch.setattr(styxnet, "load_key", lambda explicit="": "")
    monkeypatch.setattr(backend, "update_install_mode", lambda: "installed")

    class FakeSignal:
        def __init__(self):
            self.slots = []

        def connect(self, slot):
            self.slots.append(slot)

        def emit(self, *args):
            for slot in list(self.slots):
                slot(*args)

    class FakeDownloadWorker:
        last = None

        def __init__(self, info, mode, use_env_proxy=False, parent=None):
            self.info, self.mode = info, mode
            self.progress = FakeSignal()
            self.finished = FakeSignal()
            self.failed = FakeSignal()
            FakeDownloadWorker.last = self

        def isRunning(self):
            return False

        def start(self):
            pass

    class FakeCheckDialog:
        def __init__(self, info, mode="installed", parent=None):
            self.info, self.mode = info, mode
            self.start_update = True

        def exec(self):
            return QDialog.DialogCode.Accepted

    class FakeReadyDialog:
        choose = "later"
        instances = []

        def __init__(self, version, verified=False, parent=None, *,
                     allow_exit=False):
            self.version, self.verified = version, verified
            self.allow_exit = allow_exit
            self.restart_now = False
            self.exit_without_update = False
            FakeReadyDialog.instances.append(self)

        def exec(self):
            if FakeReadyDialog.choose == "restart":
                self.restart_now = True
                return QDialog.DialogCode.Accepted
            if FakeReadyDialog.choose == "exit":
                self.exit_without_update = True
            return QDialog.DialogCode.Rejected

    monkeypatch.setattr(main_window, "UpdateDialog", FakeCheckDialog)
    monkeypatch.setattr(main_window, "UpdateReadyDialog", FakeReadyDialog)
    monkeypatch.setattr(backend, "UpdateDownloadWorker", FakeDownloadWorker)

    window = main_window.MainWindow()
    applied = []
    monkeypatch.setattr(backend, "apply_workstation_update",
                        lambda prepared: applied.append(prepared))
    quit_calls = []
    monkeypatch.setattr(window, "_finish_for_update",
                        lambda: quit_calls.append(True))
    try:
        info = _info(current="1.3.0", latest="1.3.1",
                     tag="insighthub-v1.3.1").as_dict()
        info["available"] = True
        window._on_update_checked(info)
        # Check dialog accepted -> download worker started.
        assert FakeDownloadWorker.last is not None
        assert FakeDownloadWorker.last.mode == "installed"
        prepared = {"path": str(tmp_path / "InsightHub-1.3.1-win64-setup.exe"),
                    "version": "1.3.1", "verified": True, "mode": "installed"}
        FakeDownloadWorker.last.finished.emit(prepared)

        # Download finished: restart is offered, user chose Later, so nothing
        # is applied yet and the update stays pending.
        assert applied == [] and quit_calls == []
        assert window._pending_update == prepared
        assert window.update_pill.text() == "Restart to update"
        assert not window.update_pill.isHidden()
        assert window.act_apply_update.isVisible()
        assert "1.3.1" in window.act_apply_update.text()
        assert FakeReadyDialog.instances[-1].version == "1.3.1"
        assert FakeReadyDialog.instances[-1].verified is True

        # Help > Restart to update prompts again; choosing Restart now applies
        # the prepared update and quits so the helper can install + relaunch.
        FakeReadyDialog.choose = "restart"
        window.check_for_updates()
        assert applied == [prepared]
        assert quit_calls == [True]
        assert window._pending_update is None
        assert window._update_restarting is True

        # Silent check only updates the pill/status, never opens a dialog.
        window._update_restarting = False
        window.status_label.setText("Ready")
        window._update_silent = True
        FakeReadyDialog.instances.clear()
        window._on_update_checked(info)
        assert FakeReadyDialog.instances == []
        assert window.update_pill.text() == "Update 1.3.1"
        assert "Update available" in window.status_label.text()

        # Closing with a pending update asks Restart / Later / Exit without
        # installing; choosing Exit discards the pending update.
        window._pending_update = dict(prepared)
        class _DummyEvent:
            ignored = False
            accepted = False
            def ignore(self):
                self.ignored = True
            def accept(self):
                self.accepted = True
        FakeReadyDialog.choose = "exit"
        event = _DummyEvent()
        window.closeEvent(event)
        assert event.accepted and window._pending_update is None
    finally:
        window._pending_update = None
        window.close()
