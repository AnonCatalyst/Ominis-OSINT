"""Backend bridge between the Qt window and the Ominis engine.

The window never talks to the network itself. Every run goes through
``ominis_src`` on a worker thread with its own event loop, so the interface
stays responsive and a run can be cancelled.
"""

from __future__ import annotations

import asyncio
import os
import stat
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QThread, Signal

from ominis_src import __version__, config, report, search, styxnet
from ominis_src import username as username_mod

MODE_SEARCH = "Web search"
MODE_USERNAME = "Username"
MODE_STYXNET = "StyxNet"
MODES = (MODE_SEARCH, MODE_USERNAME, MODE_STYXNET)

ENGINES = ("duckduckgo", "bing", "serpbase")
SCOPES = ("surface", "onion", "deep")


@dataclass
class InvestigationRequest:
    mode: str = MODE_SEARCH
    target: str = ""
    engines: tuple[str, ...] = ("duckduckgo", "bing")
    max_results: int = 25
    language: str = ""
    country: str = ""
    since: str = ""
    until: str = ""
    out_dir: Path = field(default_factory=lambda: Path("Results"))
    formats: tuple[str, ...] = ("txt", "json", "md")
    proxies: tuple[str, ...] = ()
    use_env_proxy: bool = False
    scan_pages: bool = True
    scan_limit: int = 10
    concurrency: int = 8
    timeout: float = 15.0
    include_all: bool = False
    username_categories: str = ""
    username_platforms: str = ""
    username_reliable_only: bool = False
    username_max_pages: int = 10
    styxnet_engines: int = 35
    styxnet_scopes: tuple[str, ...] = SCOPES
    styxnet_key: str = ""
    styxnet_endpoint: str = ""

    @property
    def is_username(self) -> bool:
        return self.mode == MODE_USERNAME

    @property
    def is_styxnet(self) -> bool:
        return self.mode == MODE_STYXNET


def _elapsed(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


def search_payload(outcome: report.SearchReport, paths: dict[str, str],
                   elapsed_ms: int) -> dict[str, Any]:
    return {
        "mode": MODE_STYXNET if outcome.styxnet else MODE_SEARCH,
        "target": outcome.query,
        "started": outcome.started,
        "elapsed_ms": elapsed_ms,
        "summary": outcome.summary(),
        "results": [asdict(record) for record in outcome.records],
        "profiles": outcome.profiles,
        "errors": list(outcome.errors),
        "paths": paths,
        "version": __version__,
    }


def username_payload(outcome: username_mod.UsernameReport,
                     paths: dict[str, str], elapsed_ms: int) -> dict[str, Any]:
    found = outcome.found
    errors = outcome.errors
    counts = outcome.signal_counts()
    summary = {
        "checked": len(outcome.hits),
        "found": len(found),
        "errors": len(errors),
        "elapsed_ms": elapsed_ms,
        "raw_results": int(outcome.raw_results),
        "deduplicated_results": len(outcome.dedup_results),
        "pages_fetched": int(outcome.pages_fetched),
        "signal_counts": counts,
        "engines_queried": list(outcome.engines_queried),
        "clusters": len(getattr(outcome, "clusters", None) or []),
        "pivots": len(getattr(outcome, "pivots", None) or []),
    }
    profile_rows = []
    for hit in found:
        profile_rows.append({
            "platform": hit.platform,
            "profile_url": hit.url,
            "url": hit.url,
            "final_url": hit.final_url or hit.url,
            "canonical_url": hit.canonical_url,
            "category": hit.category,
            "confidence": hit.confidence,
            "handle": hit.handle,
            "title": hit.title,
            "description": hit.description,
            "source": hit.match or "local",
            "match": hit.match,
            "signal": hit.signal,
            "detail": hit.detail,
            "status": hit.status,
            "verified": hit.matched,
            "account_verified": bool(hit.verified),
            "display_name": hit.display_name,
            "bio": hit.bio,
            "avatar_url": hit.avatar_url,
            "has_pfp": hit.has_pfp,
            "pfp_status": hit.pfp_status,
            "pfp_reason": hit.pfp_reason,
            "pfp_width": hit.pfp_width,
            "pfp_height": hit.pfp_height,
            "user_id": hit.user_id,
            "followers": hit.followers,
            "following": hit.following,
            "join_date": hit.join_date,
            "location": hit.location,
            "external_links": list(hit.external_links),
            "emails": list(hit.emails),
            "social_handles": dict(hit.social_handles),
            "engine": hit.engine,
            "source_engines": list(hit.source_engines),
            "fetched_at": hit.fetched_at,
            "content_sha256": hit.content_sha256,
        })
    return {
        "mode": MODE_USERNAME,
        "target": outcome.username,
        "started": outcome.started,
        "elapsed_ms": elapsed_ms,
        "summary": summary,
        "detections": outcome.detections(),
        "hits": [asdict(hit) for hit in outcome.hits],
        "profiles": profile_rows,
        "clusters": list(getattr(outcome, "clusters", None) or []),
        "pivots": list(getattr(outcome, "pivots", None) or []),
        "errors": [
            {"url": hit.url, "error": hit.error} for hit in errors
        ],
        "failures": list(getattr(outcome, "failures", None) or []),
        "notes": list(getattr(outcome, "notes", None) or []),
        "engines_queried": list(getattr(outcome, "engines_queried", None) or []),
        "paths": paths,
        "version": __version__,
    }


def build_settings(request: InvestigationRequest) -> config.Settings:
    styx = request.is_styxnet
    key = styxnet.load_key(request.styxnet_key) if styx else ""
    return config.Settings(
        query=request.target,
        engines=request.engines or config.DEFAULT_ENGINES,
        language=request.language,
        country=request.country,
        since=request.since,
        until=request.until,
        max_results=request.max_results,
        out_dir=Path(request.out_dir),
        formats=tuple(request.formats),
        proxies=tuple(request.proxies),
        use_env_proxy=request.use_env_proxy,
        scan_pages=request.scan_pages,
        scan_limit=request.scan_limit,
        timeout=request.timeout,
        styxnet=styx,
        styxnet_key=key,
        styxnet_endpoint=(request.styxnet_endpoint.strip()
                          or getattr(styxnet, "DEFAULT_ENDPOINT",
                                     "https://wintergate.org/styxnet/api")),
        styxnet_engines=request.styxnet_engines,
        styxnet_scopes=tuple(request.styxnet_scopes) or SCOPES,
    )


def check_output_path(request: InvestigationRequest) -> None:
    """Reject a report path that is an existing file before the network run."""
    if not request.formats:
        return
    target = Path(request.out_dir)
    if target.exists() and not target.is_dir():
        raise ValueError(f"Output path is not a directory: {target}")


async def execute_async(request: InvestigationRequest,
                        log: Callable[[str], None],
                        progress: Callable[[int, int], None],
                        update: Callable[[dict[str, Any]], None] | None = None,
                        cancel: Callable[[], bool] | None = None) -> dict[str, Any]:
    target = str(request.target or "").strip()
    if not target:
        raise ValueError("Enter a target first.")
    check_output_path(request)
    started = time.perf_counter()

    def emit(event: dict[str, Any]) -> None:
        if update is None:
            return
        try:
            update(event)
        except Exception:
            pass

    if request.is_username:
        categories = [part.strip() for part in
                      str(request.username_categories or "").split(",")
                      if part.strip()] or None
        platforms = [part.strip() for part in
                     str(request.username_platforms or "").split(",")
                     if part.strip()] or None
        if categories or platforms or request.username_reliable_only:
            total = len(username_mod.filter_catalog_templates(
                categories=categories, platform_filter=platforms,
                reliable_only=request.username_reliable_only))
        else:
            total = len(username_mod.load_platforms())
        done = 0

        def on_hit(hit: username_mod.Hit) -> None:
            nonlocal done
            done += 1
            if hit.found:
                label = f" ({hit.platform})" if hit.platform else ""
                log(f"match  {hit.url}{label}  [{hit.match or 'signal'}]")
            elif hit.error:
                log(f"error  {hit.url}  {hit.error}")
            progress(done, total)

        log(f"Verifying {target} across {total} platform sources and up to "
            f"{request.username_max_pages} live result page(s) ...")
        outcome = await username_mod.run(
            target, concurrency=request.concurrency,
            timeout=request.timeout, proxies=tuple(request.proxies),
            use_env_proxy=request.use_env_proxy, progress=on_hit,
            categories=categories, platform_filter=platforms,
            reliable_only=request.username_reliable_only,
            max_pages=request.username_max_pages)
        paths = username_mod.write(
            outcome, request.out_dir, request.formats,
            include_all=request.include_all)
        payload = username_payload(outcome, paths, _elapsed(started))
        log(f"Done: {payload['summary']['found']} matches out of "
            f"{payload['summary']['checked']} checked.")
        return payload

    settings = build_settings(request)
    if settings.styxnet:
        log(f"Searching via StyxNet for {target} ...")
    else:
        log(f"Searching {', '.join(settings.engines)} for {target} ...")
    seen = 0

    def on_result(result: Any) -> None:
        nonlocal seen
        seen += 1
        log(f"[{result.engine}] {result.title or result.url}")
        progress(seen, settings.max_results)

    if settings.proxy_enabled:
        if settings.proxies:
            log(f"Using {len(settings.proxies)} proxy endpoint(s).")
        else:
            log("Using the system proxy environment.")
    if settings.scan_pages:
        log(f"Inspecting up to {settings.scan_limit} result page(s) ...")

    def on_live(event: dict[str, Any]) -> None:
        if not settings.styxnet:
            return
        kind = str(event.get("type") or "")
        emit(event)
        if kind == "styx_start":
            total = int(event.get("engines_total") or 0)
            mode = str(event.get("mode") or "")
            cached = " (cached)" if event.get("cached") else ""
            log(f"StyxNet stream ready: {total} engine(s) planned{cached}"
                + (f" - {mode}" if mode else ""))
        elif kind == "styx_phase":
            message = str(event.get("msg") or event.get("phase") or "").strip()
            if message:
                log(f"StyxNet: {message}")
        elif kind == "styx_progress":
            checked = int(event.get("checked") or 0)
            total = int(event.get("total") or 0)
            results = int(event.get("results") or 0)
            eta = str(event.get("eta") or "").strip()
            eta_note = (f" | ETA {eta}"
                        if eta and eta not in {"-", "--", "n/a"}
                        and "estimating" not in eta.lower() else "")
            log(f"StyxNet: engines {checked}/{total} | "
                f"{results} live result(s){eta_note}")
        elif kind == "styx_profile":
            profile = event.get("profile") or {}
            if isinstance(profile, dict):
                log(f"profile  {profile.get('platform') or 'Candidate'}  "
                    f"{profile.get('profile_url') or ''}  [StyxNet candidate]")
        elif kind == "styx_self":
            note = str(event.get("note") or "").strip()
            if note:
                log(f"StyxNet: {note}")
        elif kind == "styx_complete":
            elapsed = int(event.get("elapsed_ms") or 0)
            log(f"StyxNet: stream complete - {int(event.get('results') or 0)} "
                f"result(s), {elapsed} ms. Writing reports ...")

    outcome = await search.run(settings, progress=on_result, live=on_live,
                               cancel=cancel)
    paths = search.write(outcome, settings)
    payload = search_payload(outcome, paths, _elapsed(started))
    for message in outcome.errors:
        log(f"warning  {message}")
    if not outcome.records and not outcome.profiles:
        log("No results. If a proxy is set, turn proxies off and retry; "
            "the activity log above lists each engine error.")
    if not request.formats:
        log("Raw view only: no report files were written.")
    if settings.styxnet and not outcome.records and not outcome.profiles:
        log("StyxNet returned nothing. Check the archive id in the summary.")
    log(f"Done: {payload['summary']['results']} results, "
        f"{payload['summary']['profiles']} profiles, "
        f"{payload['summary'].get('scanned', 0)} page(s) inspected.")
    return payload


def execute(request: InvestigationRequest,
            log: Callable[[str], None] = lambda _: None,
            progress: Callable[[int, int], None] = lambda *_: None) -> dict[str, Any]:
    return asyncio.run(execute_async(request, log, progress))


def friendly_error(exc: BaseException) -> str:
    text = str(exc).strip()
    if isinstance(exc, ValueError):
        return text or "The request was rejected."
    if isinstance(exc, styxnet.StyxNetError):
        return text
    if isinstance(exc, OSError):
        return f"Cannot write files: {text or exc}"
    return f"{type(exc).__name__}: {text or 'unexpected failure'}"


class InvestigationWorker(QThread):
    """Runs one investigation and reports back on the Qt signal bus."""

    log = Signal(str)
    progress = Signal(int, int)
    update = Signal(dict)
    finished = Signal(dict)
    failed = Signal(str)

    def __init__(self, request: InvestigationRequest,
                 parent: object | None = None) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        self.request = request
        self._loop: asyncio.AbstractEventLoop | None = None
        self._task: asyncio.Task | None = None
        self._cancelled = False

    def run(self) -> None:  # noqa: D102 - QThread entry point
        loop = asyncio.new_event_loop()
        self._loop = loop
        try:
            asyncio.set_event_loop(loop)
            self._task = loop.create_task(
                execute_async(self.request, self.log.emit,
                              self.progress.emit, self.update.emit,
                              lambda: self._cancelled))
            if self._cancelled:
                self._task.cancel()
            payload = loop.run_until_complete(self._task)
        except asyncio.CancelledError:
            self.failed.emit("Stopped by operator.")
        except BaseException as exc:  # the thread must never die silently
            self.failed.emit(friendly_error(exc))
        else:
            if not self._cancelled:
                self.finished.emit(payload)
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            except Exception:
                pass
            loop.close()
            self._loop = None
            self._task = None

    def cancel(self) -> None:
        self._cancelled = True
        loop, task = self._loop, self._task
        if loop is not None and task is not None and not loop.is_closed():
            try:
                loop.call_soon_threadsafe(task.cancel)
            except RuntimeError:
                pass


class DoctorWorker(QThread):
    finished = Signal(list)

    def run(self) -> None:
        self.finished.emit(doctor_checks())


def update_install_mode() -> str:
    """Return ``installed``, ``portable`` or ``source`` for this InsightHub."""
    from ominis_src import updater

    return updater.install_mode()


class UpdateCheckWorker(QThread):
    """Look for a newer InsightHub release without blocking the window."""

    finished = Signal(dict)
    failed = Signal(str)

    def __init__(self, current_version: str, use_env_proxy: bool = False,
                 parent: object | None = None) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        self.current_version = current_version
        self.use_env_proxy = use_env_proxy

    def run(self) -> None:  # noqa: D102 - QThread entry point
        from ominis_src import updater

        try:
            info = updater.check_workstation_update(
                self.current_version, use_env_proxy=self.use_env_proxy)
        except Exception as exc:
            self.failed.emit(str(exc))
        else:
            self.finished.emit(info.as_dict())


class UpdateDownloadWorker(QThread):
    """Download and verify the InsightHub installer or portable archive."""

    finished = Signal(dict)
    failed = Signal(str)
    progress = Signal(int, int)

    def __init__(self, info: dict[str, Any], mode: str,
                 use_env_proxy: bool = False,
                 parent: object | None = None) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        self.info = dict(info)
        self.mode = mode
        self.use_env_proxy = use_env_proxy

    def run(self) -> None:  # noqa: D102 - QThread entry point
        from ominis_src import updater

        try:
            parsed = updater.UpdateInfo.from_dict(self.info)
            prepared = updater.prepare_workstation_update(
                parsed, mode=self.mode, use_env_proxy=self.use_env_proxy,
                progress=lambda done, total: self.progress.emit(
                    int(done), int(total)))
        except Exception as exc:
            self.failed.emit(str(exc))
        else:
            self.finished.emit(prepared)


def apply_workstation_update(prepared: dict[str, Any]) -> Path:
    """Launch the detached helper that installs *prepared* after we exit."""
    from ominis_src import updater

    mode = str(prepared.get("mode") or "installed")
    app_dir = None
    if getattr(sys, "frozen", False):
        app_dir = Path(sys.executable).resolve().parent
    return updater.launch_update_helper(
        str(prepared.get("path") or ""), mode=mode, app_dir=app_dir,
        relaunch=True)


def doctor_checks() -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    checks.append({"label": "Ominis engine", "ok": True,
                   "detail": f"Identity Verification Engine {__version__}"})
    try:
        from . import __version__ as workstation_version
        checks.append({"label": "Workstation", "ok": True,
                       "detail": f"InsightHub version {workstation_version}"})
    except Exception as exc:
        checks.append({"label": "Workstation", "ok": False,
                       "detail": str(exc)})
    try:
        from ominis_src import case as case_mod
        graph_ok = callable(getattr(case_mod, "build_graph", None)) and \
            callable(getattr(case_mod, "add_payload", None))
        checks.append({"label": "Case workspace", "ok": graph_ok,
                       "detail": "local cases, bundles and entity graph" if graph_ok
                       else "case module is missing graph support"})
    except Exception as exc:
        checks.append({"label": "Case workspace", "ok": False,
                       "detail": str(exc)})
    try:
        catalog = username_mod.load_catalog()
        checks.append({
            "label": "Platform catalog", "ok": bool(catalog),
            "detail": f"{len(catalog)} sources across "
                      f"{len(username_mod.catalog_categories())} categories",
        })
    except Exception as exc:
        checks.append({"label": "Platform catalog", "ok": False,
                       "detail": str(exc)})
    checks.append({"label": "Python", "ok": True,
                   "detail": sys.version.split()[0]})
    for module in ("httpx", "bs4", "colorama", "validators"):
        try:
            __import__(module)
        except Exception as exc:
            checks.append({"label": f"import {module}", "ok": False,
                           "detail": str(exc)})
        else:
            checks.append({"label": f"import {module}", "ok": True,
                           "detail": "ok"})
    try:
        import ssl

        paths = ssl.get_default_verify_paths()
        checks.append({"label": "TLS CA bundle", "ok": True,
                       "detail": paths.cafile or paths.capath or "system store"})
    except Exception as exc:
        checks.append({"label": "TLS CA bundle", "ok": False,
                       "detail": str(exc)})
    # Never echo proxy values: they can embed credentials.
    proxy_names = sorted({
        name for name in os.environ
        if name.upper() in {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"}
        and os.environ.get(name, "").strip()
    })
    checks.append({
        "label": "Proxy environment",
        "ok": True,
        "detail": ("not set, direct connections"
                   if not proxy_names
                   else "set for " + ", ".join(proxy_names)
                   + " (ignored unless enabled)"),
    })
    try:
        import httpx

        with httpx.Client(timeout=8.0, follow_redirects=True,
                          trust_env=False) as client:
            response = client.get("https://example.com/")
        detail = f"HTTP {response.status_code}"
        checks.append({"label": "HTTPS check (direct)",
                       "ok": response.status_code < 400,
                       "detail": detail})
    except Exception as exc:
        detail = f"{type(exc).__name__}: {str(exc)[:140]}"
        checks.append({"label": "HTTPS check (direct)", "ok": False,
                       "detail": detail})
    key = styxnet.load_key()
    checks.append({
        "label": "StyxNet key",
        "ok": bool(key),
        "detail": f"saved, {len(key)} characters" if key else "not saved",
    })
    return checks


def key_file() -> Path:
    candidates = styxnet.key_candidates()
    return candidates[0]


def _shortcut_target() -> tuple[Path, str, Path]:
    """Return (target, arguments, working directory) for a shortcut."""
    exe = Path(sys.executable).resolve()
    if getattr(sys, "frozen", False):
        return exe, "", exe.parent
    pythonw = exe.with_name("pythonw.exe")
    target = pythonw if pythonw.is_file() else exe
    root = Path(__file__).resolve().parents[1]
    return target, "-m ominis_workstation", root


def shortcut_paths() -> tuple[Path, Path]:
    desktop = Path.home() / "Desktop"
    appdata = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    start_menu = appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    name = "InsightHub.lnk"
    return desktop / name, start_menu / name


def create_shortcuts() -> list[Path]:
    """Create Desktop and Start menu shortcuts for this executable.

    The installer does this already. This is the finish-the-install step for
    the portable build, and it is also useful after moving the folder.
    """
    if sys.platform != "win32":
        raise ValueError("Desktop shortcuts are only available on Windows.")
    target, arguments, workdir = _shortcut_target()
    created: list[Path] = []
    for path in shortcut_paths():
        path.parent.mkdir(parents=True, exist_ok=True)
        values = {
            "path": _ps_quote(str(path)),
            "target": _ps_quote(str(target)),
            "workdir": _ps_quote(str(workdir)),
            "args": _ps_quote(arguments),
            "icon": _ps_quote(f"{target},0"),
        }
        script = (
            "$shell = New-Object -ComObject WScript.Shell; "
            f"$link = $shell.CreateShortcut({values['path']}); "
            f"$link.TargetPath = {values['target']}; "
            f"$link.WorkingDirectory = {values['workdir']}; "
            f"$link.Arguments = {values['args']}; "
            f"$link.IconLocation = {values['icon']}; "
            "$link.Description = 'InsightHub - OSINT investigation desk'; "
            "$link.Save()"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=30,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            raise OSError(f"Could not create {path.name}: {detail[:200]}")
        created.append(path)
    return created


def _ps_quote(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def key_status() -> str:
    key = styxnet.load_key()
    if not key:
        return "No key saved"
    return f"Key saved ({len(key)} characters)"


def save_key(value: str) -> Path:
    key = str(value or "").strip()
    if not styxnet.is_valid_key_format(key):
        raise ValueError("That does not look like a StyxNet key (expected sgn_...) or a WIC Account API key (64 hex characters).")
    path = key_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(key, encoding="utf-8")
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass
    _restrict_windows_acl(path)
    return path


def clear_key() -> bool:
    removed = False
    for path in styxnet.key_candidates():
        try:
            path.unlink()
        except FileNotFoundError:
            continue
        except OSError:
            continue
        removed = True
    return removed


def _restrict_windows_acl(path: Path) -> None:
    """Best effort: keep the key file readable only by the current account."""
    if sys.platform != "win32":
        return
    import subprocess

    user = os.environ.get("USERNAME", "")
    if not user:
        return
    try:
        subprocess.run(
            ["icacls", str(path), "/inheritance:r",
             "/grant:r", f"{user}:F"],
            check=False, capture_output=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        pass
