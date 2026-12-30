"""Self-update automation for Ominis-OSINT and InsightHub.

The CLI (``ominis --update`` / ``ominis -up`` / ``ominis update``) checks the
published releases, compares them with the running engine version and upgrades
the installed package with pip. InsightHub uses the same module to look for a
newer ``insighthub-v*`` / ``workstation-v*`` release on GitHub, download the
Windows installer or portable archive, verify its SHA-256 checksum when one is
published, and hand off to a detached helper that waits for the app to exit,
runs the installer silently and relaunches the new build.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import __version__

PYPI_PROJECT = "ominis-osint-suite"
PYPI_JSON_URL = f"https://pypi.org/pypi/{PYPI_PROJECT}/json"
GITHUB_REPO = "AnonCatalyst/Ominis-OSINT"
GITHUB_RELEASES_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases"
USER_AGENT = f"Ominis-OSINT-Updater/{__version__}"

#: Release tags that ship InsightHub desktop builds (new name and the legacy
#: Workstation tag) so an older 1.2.x desktop can still discover 1.3.0+.
INSIGHTHUB_TAG_PREFIXES = ("insighthub-v", "workstation-v")

_VERSION_RE = re.compile(r"^[vV]?(\d+(?:\.\d+)*)")
_TAG_VERSION_RE = re.compile(r"^(\d+(?:\.\d+)*)$")
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class UpdateError(RuntimeError):
    """Raised when an update check, download or install step fails."""


# --------------------------------------------------------------------------
# version comparisons
# --------------------------------------------------------------------------
def version_key(value: str) -> tuple[int, ...]:
    """Return a comparable tuple for values like ``1.7.1`` or ``v1.7.1``."""
    match = _VERSION_RE.match(str(value or "").strip())
    if not match:
        raise ValueError(f"not a version: {value!r}")
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer(candidate: str, current: str) -> bool:
    """True when *candidate* is strictly newer than *current*."""
    left = version_key(candidate)
    right = version_key(current)
    width = max(len(left), len(right))
    left += (0,) * (width - len(left))
    right += (0,) * (width - len(right))
    return left > right


@dataclass
class UpdateInfo:
    """A published release compared against the running version."""

    current: str
    latest: str
    source: str = ""
    tag: str = ""
    url: str = ""
    notes: str = ""
    assets: list[dict[str, Any]] = field(default_factory=list)
    published_at: str = ""

    @property
    def available(self) -> bool:
        try:
            return is_newer(self.latest, self.current)
        except ValueError:
            return False

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["available"] = self.available
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "UpdateInfo":
        source = data if isinstance(data, dict) else {}
        assets = [dict(item) for item in (source.get("assets") or [])
                  if isinstance(item, dict)]
        return cls(
            current=str(source.get("current") or ""),
            latest=str(source.get("latest") or ""),
            source=str(source.get("source") or ""),
            tag=str(source.get("tag") or ""),
            url=str(source.get("url") or ""),
            notes=str(source.get("notes") or ""),
            assets=assets,
            published_at=str(source.get("published_at") or ""),
        )


# --------------------------------------------------------------------------
# HTTP helpers
# --------------------------------------------------------------------------
def _http_json(url: str, *, timeout: float = 10.0,
               use_env_proxy: bool = False) -> Any:
    try:
        import httpx
    except Exception as exc:  # pragma: no cover - httpx is a hard dependency
        raise UpdateError(f"httpx is not available: {exc}") from exc
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True,
                          trust_env=use_env_proxy, headers=headers) as client:
            response = client.get(url)
            response.raise_for_status()
            return response.json()
    except Exception as exc:
        raise UpdateError(f"could not reach {url}: {exc}") from exc


def fetch_text(url: str, *, timeout: float = 15.0,
               use_env_proxy: bool = False) -> str:
    try:
        import httpx
    except Exception as exc:  # pragma: no cover
        raise UpdateError(f"httpx is not available: {exc}") from exc
    headers = {"User-Agent": USER_AGENT}
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True,
                          trust_env=use_env_proxy, headers=headers) as client:
            response = client.get(url)
            response.raise_for_status()
            return response.text
    except Exception as exc:
        raise UpdateError(f"could not reach {url}: {exc}") from exc


def _clean_notes(text: str, limit: int = 12000) -> str:
    value = str(text or "").replace("\r\n", "\n").strip()
    if len(value) > limit:
        value = value[:limit].rstrip() + "\n..."
    return value


def _release_assets(release: dict[str, Any]) -> list[dict[str, Any]]:
    assets: list[dict[str, Any]] = []
    for item in release.get("assets") or []:
        if not isinstance(item, dict):
            continue
        digest = str(item.get("digest") or "")
        if digest.lower().startswith("sha256:"):
            digest = digest.split(":", 1)[1]
        assets.append({
            "name": str(item.get("name") or ""),
            "url": str(item.get("browser_download_url") or ""),
            "size": int(item.get("size") or 0),
            "sha256": digest.lower() if _SHA256_RE.match(digest) else "",
        })
    return assets


# --------------------------------------------------------------------------
# release lookups
# --------------------------------------------------------------------------
def latest_pypi(current: str = __version__, *, timeout: float = 10.0,
                use_env_proxy: bool = False) -> UpdateInfo:
    payload = _http_json(PYPI_JSON_URL, timeout=timeout,
                         use_env_proxy=use_env_proxy)
    if not isinstance(payload, dict):
        raise UpdateError("PyPI returned an unexpected response")
    info = payload.get("info") or {}
    latest = str(info.get("version") or "").strip()
    if not latest:
        raise UpdateError("PyPI response did not include a version")
    assets: list[dict[str, Any]] = []
    for item in payload.get("urls") or []:
        if not isinstance(item, dict):
            continue
        assets.append({
            "name": str(item.get("filename") or ""),
            "url": str(item.get("url") or ""),
            "size": int(item.get("size") or 0),
            "sha256": str((item.get("digests") or {}).get("sha256") or "").lower(),
        })
    return UpdateInfo(
        current=current,
        latest=latest,
        source="PyPI",
        tag=f"v{latest}",
        url=str(info.get("package_url")
                or f"https://pypi.org/project/{PYPI_PROJECT}/"),
        assets=assets,
    )


def _tag_version(tag: str, prefixes: tuple[str, ...]) -> tuple[int, ...] | None:
    for prefix in prefixes:
        if tag.startswith(prefix):
            tail = tag[len(prefix):]
            match = _TAG_VERSION_RE.match(tail)
            if match:
                return tuple(int(part) for part in match.group(1).split("."))
    return None


def _tag_version_text(tag: str, prefixes: tuple[str, ...]) -> str:
    for prefix in prefixes:
        if tag.startswith(prefix):
            return tag[len(prefix):]
    return tag


def latest_github_release(current: str = __version__, *,
                          prefixes: tuple[str, ...] = ("v",),
                          timeout: float = 10.0,
                          use_env_proxy: bool = False) -> UpdateInfo:
    """Return the highest published GitHub release matching *prefixes*."""
    url = f"{GITHUB_RELEASES_API}?per_page=50"
    payload = _http_json(url, timeout=timeout, use_env_proxy=use_env_proxy)
    if not isinstance(payload, list):
        raise UpdateError("GitHub returned an unexpected response")
    best: tuple[tuple[int, ...], dict[str, Any], str] | None = None
    for release in payload:
        if not isinstance(release, dict):
            continue
        if release.get("draft") or release.get("prerelease"):
            continue
        tag = str(release.get("tag_name") or "").strip()
        version = _tag_version(tag, prefixes)
        if version is None:
            continue
        if best is None or version > best[0]:
            best = (version, release, tag)
    if best is None:
        raise UpdateError(
            "no published release matched " + ", ".join(prefixes))
    _, release, tag = best
    return UpdateInfo(
        current=current,
        latest=_tag_version_text(tag, prefixes),
        source="GitHub",
        tag=tag,
        url=str(release.get("html_url") or
                f"https://github.com/{GITHUB_REPO}/releases/tag/{tag}"),
        notes=_clean_notes(release.get("body") or ""),
        assets=_release_assets(release),
        published_at=str(release.get("published_at") or ""),
    )


def check_cli_update(current: str | None = None, *, timeout: float = 10.0,
                     use_env_proxy: bool = False) -> UpdateInfo:
    """Find the newest engine release from PyPI and the GitHub feed.

    PyPI is authoritative when both sources agree because ``pip`` installs
    from the index. If a GitHub release is newer than PyPI (for example while
    an upload is still propagating), the GitHub wheel asset is used instead.
    """
    current = current or __version__
    pypi_info: UpdateInfo | None = None
    github_info: UpdateInfo | None = None
    errors: list[str] = []
    try:
        pypi_info = latest_pypi(current, timeout=timeout,
                                use_env_proxy=use_env_proxy)
    except UpdateError as exc:
        errors.append(str(exc))
    try:
        github_info = latest_github_release(
            current, prefixes=("v",), timeout=timeout,
            use_env_proxy=use_env_proxy)
    except UpdateError as exc:
        errors.append(str(exc))
    if pypi_info is not None and github_info is not None:
        try:
            if version_key(github_info.latest) > version_key(pypi_info.latest):
                return github_info
        except ValueError:
            pass
        return pypi_info
    if pypi_info is not None:
        return pypi_info
    if github_info is not None:
        return github_info
    raise UpdateError("; ".join(errors) or "update check failed")


def check_workstation_update(current: str, *, timeout: float = 10.0,
                             use_env_proxy: bool = False) -> UpdateInfo:
    """Return the newest InsightHub (or legacy Workstation) release."""
    return latest_github_release(
        current, prefixes=INSIGHTHUB_TAG_PREFIXES, timeout=timeout,
        use_env_proxy=use_env_proxy)


# --------------------------------------------------------------------------
# assets and checksums
# --------------------------------------------------------------------------
def find_asset(info: UpdateInfo, *suffixes: str) -> dict[str, Any] | None:
    """Return the first asset whose name ends with one of *suffixes*."""
    for suffix in suffixes:
        for asset in info.assets:
            name = str(asset.get("name") or "")
            if suffix and name.endswith(suffix):
                return asset
    return None


def parse_sums(text: str) -> dict[str, str]:
    """Parse a ``sha256sum``-style file into ``{filename: hash}``."""
    result: dict[str, str] = {}
    for line in str(text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) >= 2 and _SHA256_RE.match(parts[0]):
            name = parts[-1].lstrip("*").replace("\\", "/").rsplit("/", 1)[-1]
            result[name] = parts[0].lower()
    return result


def sha256_file(path: str | Path, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_file(url: str, dest: str | Path, *, expected_sha256: str = "",
                  timeout: float = 180.0, use_env_proxy: bool = False,
                  progress: Callable[[int, int], None] | None = None) -> Path:
    """Stream *url* to *dest*, verifying SHA-256 when *expected_sha256* is set."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    try:
        import httpx
    except Exception as exc:  # pragma: no cover
        raise UpdateError(f"httpx is not available: {exc}") from exc
    headers = {"User-Agent": USER_AGENT}
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True,
                          trust_env=use_env_proxy, headers=headers) as client:
            with client.stream("GET", url) as response:
                response.raise_for_status()
                total = int(response.headers.get("Content-Length") or 0)
                done = 0
                with part.open("wb") as handle:
                    for chunk in response.iter_bytes(chunk_size=1 << 16):
                        if not chunk:
                            continue
                        handle.write(chunk)
                        done += len(chunk)
                        if progress is not None:
                            try:
                                progress(done, total)
                            except Exception:
                                pass
    except UpdateError:
        raise
    except Exception as exc:
        try:
            part.unlink()
        except OSError:
            pass
        raise UpdateError(f"download failed: {exc}") from exc
    if expected_sha256:
        actual = sha256_file(part)
        if actual.lower() != str(expected_sha256).strip().lower():
            try:
                part.unlink()
            except OSError:
                pass
            raise UpdateError(
                f"checksum mismatch for {dest.name}: expected "
                f"{str(expected_sha256).lower()}, got {actual}")
    os.replace(part, dest)
    return dest


def _asset_checksum(info: UpdateInfo, asset: dict[str, Any], *,
                    timeout: float = 15.0,
                    use_env_proxy: bool = False) -> str:
    """Resolve the published SHA-256 for *asset*, or an empty string."""
    digest = str(asset.get("sha256") or "").strip().lower()
    if _SHA256_RE.match(digest):
        return digest
    sums_asset = None
    for candidate in info.assets:
        name = str(candidate.get("name") or "")
        if name.upper().startswith("SHA256SUMS") and candidate.get("url"):
            sums_asset = candidate
            break
    if sums_asset is None:
        return ""
    try:
        text = fetch_text(str(sums_asset["url"]), timeout=timeout,
                          use_env_proxy=use_env_proxy)
    except UpdateError:
        return ""
    return parse_sums(text).get(str(asset.get("name") or ""), "")


def provide_workstation_update_assets(
        info: UpdateInfo, *, mode: str = "installed") -> tuple[dict[str, Any], str]:
    """Return ``(win64-setup.exe|win64.zip asset, matching release asset)``."""
    if mode == "installed":
        wanted = "-win64-setup.exe"
    elif mode == "portable":
        wanted = "-win64.zip"
    else:
        raise UpdateError(
            "InsightHub self-update is only available for installed or "
            "portable Windows builds")
    asset = find_asset(info, wanted)
    if asset is None or not asset.get("url"):
        raise UpdateError(
            f"release {info.tag or info.latest} does not publish a {wanted} asset")
    return asset, wanted


def prepare_workstation_update(
        info: UpdateInfo, *, mode: str = "installed",
        dest_dir: str | Path | None = None,
        progress: Callable[[int, int], None] | None = None,
        use_env_proxy: bool = False,
        timeout: float = 180.0) -> dict[str, Any]:
    """Download and verify the InsightHub installer or portable archive."""
    asset, wanted = provide_workstation_update_assets(info, mode=mode)
    expected = _asset_checksum(info, asset, use_env_proxy=use_env_proxy)
    target_dir = Path(dest_dir) if dest_dir else (
        Path(tempfile.gettempdir()) / "InsightHub-updates" / info.latest)
    destination = target_dir / str(asset["name"])
    path = download_file(
        str(asset["url"]), destination, expected_sha256=expected,
        timeout=timeout, use_env_proxy=use_env_proxy, progress=progress)
    return {
        "path": str(path),
        "asset": str(asset["name"]),
        "sha256": sha256_file(path),
        "verified": bool(expected),
        "version": info.latest,
        "tag": info.tag,
        "mode": mode,
        "kind": wanted.lstrip("-"),
    }


# --------------------------------------------------------------------------
# CLI pip upgrade
# --------------------------------------------------------------------------
def cli_install_target(info: UpdateInfo) -> str:
    """Return the pip requirement used to reach *info.latest*."""
    if info.source == "GitHub":
        wheel = find_asset(info, ".whl")
        if wheel and wheel.get("url"):
            name = str(wheel.get("name") or "")
            if name.startswith("ominis_osint_suite-"):
                return str(wheel["url"])
    return f"{PYPI_PROJECT}=={info.latest}"


def cli_update_command(info: UpdateInfo,
                       python: str | None = None) -> list[str]:
    target = cli_install_target(info)
    command = [
        python or sys.executable, "-m", "pip", "install", "--upgrade",
        "--disable-pip-version-check", "--no-input",
    ]
    if target.startswith(("http://", "https://")):
        command.append("--force-reinstall")
    command.append(target)
    return command


def run_pip_upgrade(info: UpdateInfo, *, runner: Callable[..., Any] = subprocess.run,
                    stdout: Any = None, stderr: Any = None) -> int:
    """Upgrade the running environment with pip; return a process exit code."""
    out = sys.stdout if stdout is None else stdout
    err = sys.stderr if stderr is None else stderr
    command = cli_update_command(info)
    print(f"Updating Ominis-OSINT {info.current} -> {info.latest} "
          f"({info.source or 'release'})...", file=out)
    try:
        result = runner(command, capture_output=True, text=True)
    except OSError as exc:
        print(f"error: could not start pip: {exc}", file=err)
        return 1
    for stream in (getattr(result, "stdout", "") or "", getattr(result, "stderr", "") or ""):
        text = str(stream).strip()
        if text:
            print(text, file=out if stream is result.stdout else err)
    code = int(getattr(result, "returncode", 1))
    if code == 0:
        print(f"Updated to Ominis-OSINT {info.latest}. "
              f"Run 'ominis --version' in a new terminal to confirm.", file=out)
        return 0
    print(f"error: pip exited with code {code}; the update was not installed.",
          file=err)
    return 1


# --------------------------------------------------------------------------
# InsightHub install / helper
# --------------------------------------------------------------------------
def install_mode(executable: str | Path | None = None) -> str:
    """Return ``installed``, ``portable`` or ``source`` for this InsightHub."""
    if not getattr(sys, "frozen", False):
        return "source"
    exe = Path(executable or sys.executable).resolve()
    if (exe.parent / "unins000.exe").exists():
        return "installed"
    return "portable"


_UPDATE_HELPER_PS1 = r"""param(
  [int]$WaitPid,
  [string]$Payload,
  [string]$AppDir,
  [string]$Mode
)
$ErrorActionPreference = 'Stop'
$log = Join-Path $env:TEMP 'InsightHub-update.log'
function Write-Log([string]$Message) {
  try { Add-Content -Path $log -Value ("[{0}] {1}" -f (Get-Date -Format 's'), $Message) } catch {}
}
try {
  if ($WaitPid -gt 0) {
    try { Wait-Process -Id $WaitPid -Timeout 120 -ErrorAction SilentlyContinue } catch {}
  }
  Start-Sleep -Milliseconds 900
  Write-Log "Starting $Mode update with $Payload"
  if ($Mode -eq 'installed') {
    $proc = Start-Process -FilePath $Payload -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/CLOSEAPPLICATIONS','/RESTARTAPPLICATIONS' -PassThru -Wait
    Write-Log ("Installer exit code: " + $proc.ExitCode)
  } elseif ($Mode -eq 'portable') {
    $stage = Join-Path $env:TEMP ("InsightHub-stage-" + [guid]::NewGuid().ToString('N'))
    Expand-Archive -Path $Payload -DestinationPath $stage -Force
    $source = $stage
    if (-not (Test-Path (Join-Path $source 'InsightHub.exe'))) {
      $found = Get-ChildItem -Path $stage -Recurse -Filter 'InsightHub.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
      if ($found) { $source = $found.DirectoryName }
    }
    if (Test-Path (Join-Path $source 'InsightHub.exe')) {
      Copy-Item -Path (Join-Path $source '*') -Destination $AppDir -Recurse -Force
      Write-Log "Copied portable files into $AppDir"
    } else {
      Write-Log "InsightHub.exe was not found inside $Payload"
    }
    Remove-Item -Path $stage -Recurse -Force -ErrorAction SilentlyContinue
  }
  $exe = Join-Path $AppDir 'InsightHub.exe'
  if (Test-Path $exe) {
    Start-Process -FilePath $exe | Out-Null
    Write-Log "Relaunched $exe"
  }
} catch {
  Write-Log ("Update failed: " + $_.Exception.Message)
}
"""


def write_update_helper(*, directory: str | Path | None = None) -> Path:
    """Write the detached PowerShell helper and return its path."""
    folder = Path(directory) if directory else Path(tempfile.gettempdir())
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"insighthub-update-{int(time.time())}-{os.getpid()}.ps1"
    path.write_text(_UPDATE_HELPER_PS1, encoding="utf-8")
    return path


def launch_update_helper(payload_path: str | Path, *, mode: str = "installed",
                         app_dir: str | Path | None = None,
                         relaunch: bool = True, pid: int | None = None,
                         popen: Callable[..., Any] | None = None) -> Path:
    """Start the detached helper that installs *payload_path* after exit.

    The helper waits for this process to exit (so ``InsightHub.exe`` is no
    longer locked), runs the Inno Setup installer silently or copies the
    portable build into place, and relaunches InsightHub.
    """
    if sys.platform != "win32":
        raise UpdateError("InsightHub self-update is only supported on Windows")
    payload = Path(payload_path)
    if not payload.is_file():
        raise UpdateError(f"downloaded update was not found: {payload}")
    target_dir = Path(app_dir) if app_dir else (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False) else Path.cwd())
    helper = write_update_helper()
    command = [
        "powershell.exe", "-NoProfile", "-NonInteractive",
        "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
        "-File", str(helper),
        "-WaitPid", str(int(pid if pid is not None else os.getpid())),
        "-Payload", str(payload),
        "-AppDir", str(target_dir),
        "-Mode", str(mode),
    ]
    flags = (getattr(subprocess, "DETACHED_PROCESS", 0)
             | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
             | getattr(subprocess, "CREATE_NO_WINDOW", 0))
    launcher = subprocess.Popen if popen is None else popen
    launcher(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
             stderr=subprocess.DEVNULL, close_fds=True, creationflags=flags)
    return helper
