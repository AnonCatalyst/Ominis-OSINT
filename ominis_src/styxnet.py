"""StyxNet search client.

``ominis search "query" --styxnet`` sends the query to WinterGate's StyxNet
service instead of scraping DuckDuckGo and Bing. StyxNet aggregates its own
engine pool and also returns the platform hits its username lane found for the
query, so the report keeps the same shape.

Only the search endpoint is used. Access is free during the preview, but a key
is required. Both StyxNet access keys (``sgn_...``) and WIC Account API keys /
login tokens (64 hexadecimal characters) are accepted. The key is never written
to a report or printed:

1. ``--styxnet-key KEY`` (highest priority)
2. ``STYXNET_ACCESS_KEY`` in the environment
3. ``OMINIS_STYXNET_KEY`` in the environment
4. ``~/.config/ominis/styxnet-key.txt``
   (``%USERPROFILE%\\.config\\ominis\\styxnet-key.txt`` on Windows)
5. ``%APPDATA%\\ominis\\styxnet-key.txt`` when that first file is absent
"""

from __future__ import annotations

import json
import math
import os
import re
import time
import urllib.parse
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import httpx

from . import platforms, utils

DEFAULT_ENDPOINT = "https://wintergate.org/styxnet/api"
SERVICE_URL = "https://wintergate.org/styxnet/"
SUPPORT_URL = "https://discord.gg/Rh2mzmMjMp"
KEY_ENV = "STYXNET_ACCESS_KEY"
KEY_FILE = "styxnet-key.txt"
DEFAULT_SCOPES = ("surface", "onion", "deep")
WIC_KEY_RE = re.compile(r"^[0-9a-fA-F]{64}$")

#: Client-side courtesy limits. They apply to every terminal on this machine,
#: not just the current process, and cannot be switched off from the CLI. The
#: service also enforces its own limits; these exist so a local user does not
#: accidentally flood a shared free service.
MIN_INTERVAL = 10.0          # seconds between two searches
MAX_PER_HOUR = 20            # searches in any rolling hour
MAX_PER_DAY = 100            # searches in any rolling day
MAX_ENGINES = 200            # cap one request so "mass" cannot hammer the pool
LEASE_GRACE = 30.0           # extra seconds before an abandoned lease expires
LOCK_TIMEOUT = 5.0
LOCK_STALE = 30.0

ROTATION_NOTE = (
    "StyxNet access is free during the preview, but it is rate limited. "
    "Wait for the cooldown shown above and try again."
)

ACCESS_NOTE = (
    "StyxNet access is free during the preview, but it needs a key. Provide a "
    "StyxNet access key (sgn_...) or a WIC Account API key / login token "
    "(64 hex characters). Join the WinterGate Discord at "
    f"{SUPPORT_URL} and request access from AnonCatalyst, then "
    "provide the key in any one of these places: --styxnet-key KEY, "
    "STYXNET_ACCESS_KEY, OMINIS_STYXNET_KEY, "
    "~/.config/ominis/styxnet-key.txt "
    "(%USERPROFILE%\\.config\\ominis\\styxnet-key.txt on Windows), or "
    "%APPDATA%\\ominis\\styxnet-key.txt. Nothing else is required; "
    "--styxnet is still the switch that sends the search there."
)

#: Result titles that mean the platform answered with an error page.
_MISSING_MARKERS = (
    "404", "not found", "page not found", "does not exist", "doesn't exist",
    "does not exits", "doesn't exits", "no longer exists",
    "no longer available", "user not found", "profile not found",
    "community :: error", "invalid address", "invalid user", "not a valid",
    "не существует", "не найден", "не найдена", "страница не найдена",
)

#: A live page can still be a login wall or a search page. These markers keep
#: the service's username lane from turning those pages into "profiles".
_GATE_MARKERS = (
    "login", "log in", "sign in", "signin", "sign up", "signup",
    "register", "registration", "create an account", "account page",
    "visitor system", "privacy gate", "one moment", "just a moment",
    "cloudflare", "access denied", "captcha", "verify you are human",
    "search results", "search for", "memberlist", "login required",
    "enable javascript", "javascript is disabled", "enter your password",
    "вход", "регистрация",
)

#: Path segments that identify site pages rather than a person's profile.
#: Only consulted when the curated registry does not already recognise the URL.
_PROFILE_RESERVED = frozenset({
    "login", "log-in", "signin", "sign-in", "signup", "sign-up",
    "register", "registration", "auth", "search", "explore", "discover",
    "settings", "help", "about", "terms", "privacy", "password", "reset",
    "verify", "captcha", "account", "accounts",
    # Subpages of a profile that StyxNet's username lane sometimes returns as
    # if they were the profile itself.
    "clips", "videos", "followers", "following", "schedule", "store",
    "posts", "media", "reels", "stories", "photos", "playlists",
    "comments", "replies",
    # Search/filter/list endpoints from broad username-hunting templates.
    "filter", "filters", "submitted", "submissions", "posted", "searchpage",
    "find", "browse", "directory", "memberlist", "members", "people",
})

#: Query-string keys that indicate a search/filter page rather than a profile.
_SEARCH_QUERY_KEYS = frozenset({
    "search", "q", "query", "query_string", "keyword", "keywords", "author",
    "username", "user", "filter", "term", "text", "find", "s", "wd",
    "searchterm", "name", "member", "u",
})

_QUERY_SPLIT = re.compile(r"[^A-Za-z0-9_.-]+")


class StyxNetError(RuntimeError):
    """StyxNet could not answer; the caller decides whether to continue."""


@dataclass
class StyxNetAnswer:
    query: str
    results: list[dict[str, Any]] = field(default_factory=list)
    profiles: list[dict[str, Any]] = field(default_factory=list)
    engines_used: int = 0
    elapsed_ms: int = 0
    archive_id: str = ""


def key_candidates() -> list[Path]:
    """Places the CLI looks for a saved key, in order.

    ``Path.home()`` is ``%USERPROFILE%`` on Windows, so the first entry is the
    same ``~/.config`` path on every platform. ``%APPDATA%`` is the fallback
    when that file is absent or empty.
    """
    paths = [Path.home() / ".config" / "ominis" / KEY_FILE]
    appdata = os.environ.get("APPDATA")
    if appdata:
        paths.append(Path(appdata) / "ominis" / KEY_FILE)
    return paths


def _read_key_file(path: Path) -> str:
    """Read one key from a file, tolerating BOM, comments and env-style lines."""
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("export "):
            line = line[7:].strip()
        if "=" in line:
            name, value = line.split("=", 1)
            if name.strip().upper() in {
                    KEY_ENV, "OMINIS_STYXNET_KEY", "STYXNET_KEY"}:
                line = value.strip()
        return line.strip().strip('"').strip("'").strip()
    return ""


def key_source(explicit: str = "") -> tuple[str, str]:
    """Return ``(key, source)`` without ever exposing the key in the source.

    The source is safe to print: it names the argument, environment variable,
    or file that supplied the key, so ``ominis doctor`` can say whether a key
    is ready without echoing the secret.
    """
    if explicit and explicit.strip():
        return explicit.strip(), "--styxnet-key"
    for name in (KEY_ENV, "OMINIS_STYXNET_KEY"):
        environment = os.environ.get(name, "").strip()
        if environment:
            return environment, f"{name} (environment)"
    for path in key_candidates():
        # utf-8-sig accepts a BOM from a Windows editor; a leading BOM
        # would otherwise hide the key prefix and reject a valid key.
        value = _read_key_file(path)
        if value:
            return value, str(path)
    return "", ""


def load_key(explicit: str = "") -> str:
    """Return the first key found, or an empty string."""
    return key_source(explicit)[0]


def is_wic_key(key: str) -> bool:
    """True for a WIC Account API key / login token (64 hex characters)."""
    return bool(WIC_KEY_RE.fullmatch(str(key or "").strip()))


def key_kind(key: str) -> str:
    """Return a human-readable key kind without exposing the key."""
    value = str(key or "").strip()
    if is_wic_key(value):
        return "WIC Account key"
    if value.startswith("sgn_"):
        return "StyxNet key"
    return "unrecognized key"


def is_valid_key_format(key: str) -> bool:
    """Accept a legacy StyxNet key or a WIC Account API key."""
    value = str(key or "").strip()
    return bool(value) and (value.startswith("sgn_") or is_wic_key(value))


def _check_key(key: str) -> str:
    value = (key or "").strip()
    if not value:
        raise StyxNetError(ACCESS_NOTE)
    if not is_valid_key_format(value):
        raise StyxNetError(
            "that does not look like a StyxNet access key (expected sgn_...) "
            "or a WIC Account API key (64 hex characters); " + ACCESS_NOTE)
    return value


def _text(value: Any) -> str:
    """Decode entities and strip invisible padding from remote text."""
    return utils.clean_text(value)


def _number(value: Any) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def _clean_url(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    url = value.strip()
    return url if url.startswith(("http://", "https://")) else ""


def _looks_missing(title: str, description: str) -> bool:
    text = f"{title} {description}".casefold()
    return any(marker in text for marker in _MISSING_MARKERS)


def _looks_gated(title: str, description: str) -> bool:
    text = f"{title} {description}".casefold()
    return any(marker in text for marker in _GATE_MARKERS)


def _mentions_query(text: str, query: str) -> bool:
    """True when a word from the query appears as a whole word."""
    if not text or not query:
        return False
    for token in _QUERY_SPLIT.split(str(query)):
        if len(token) < 3:
            continue
        pattern = (rf"(?<![A-Za-z0-9_.-]){re.escape(token)}"
                   rf"(?![A-Za-z0-9_.-])")
        if re.search(pattern, text, re.IGNORECASE):
            return True
    return False


def _reserved_path(url: str) -> bool:
    path = urllib.parse.urlsplit(url).path.casefold()
    segments = {part for part in re.split(r"[^a-z0-9-]+", path) if part}
    return bool(segments & _PROFILE_RESERVED)


def _tail_mentions_query(url: str, query: str) -> bool:
    """True when the URL's final path segment contains a query word.

    StyxNet's username lane sometimes labels a search/filter page or channel
    subpage as the profile itself. A real profile URL ends with the handle, so
    only the last path segment is trusted here; known platforms that carry the
    handle in a query parameter (for example Hacker News ``user?id=``) are
    already recognised by ``platforms.detect_profiles`` before this fallback.
    """
    parts = urllib.parse.urlsplit(url)
    segments = [part for part in parts.path.split("/") if part]
    tail = segments[-1] if segments else ""
    normalized = re.sub(r"[^a-z0-9]", "", tail.casefold())
    if not normalized:
        return False
    for token in _QUERY_SPLIT.split(str(query)):
        token = re.sub(r"[^a-z0-9]", "", token.casefold())
        # Exact tail match prevents repo/file names such as "octocat.js"
        # from being mistaken for an unknown platform's profile handle.
        if len(token) >= 3 and normalized == token:
            return True
    return False


def _credible_profile(item: dict[str, Any], query: str) -> dict[str, Any] | None:
    """Validate one StyxNet username candidate before trusting it.

    The service's search response includes a username lane that can return
    login walls, site search pages, and human/bot 404s. A candidate is kept
    only when the URL is a known profile shape and its visible text mentions
    the query, or when the text clearly names the query on a non-reserved URL.
    """
    url = _clean_url(item.get("url"))
    if not url:
        return None
    if "{q}" in url:
        return None
    if _number(item.get("status")) >= 400:
        return None
    title = _text(item.get("title"))
    description = _text(item.get("meta_description")
                        or item.get("description") or "")
    if _looks_missing(title, description) or _looks_gated(title, description):
        return None
    if not _mentions_query(f"{title} {description}", query):
        return None

    parsed = urllib.parse.urlsplit(url)
    host = (parsed.hostname or "").casefold()
    path = parsed.path.casefold()
    if host in {"t.me", "telegram.me", "www.t.me"} and path.startswith("/s/"):
        return None

    detected = platforms.detect_profiles(url)
    if detected:
        chosen = detected[0]
        return {
            "platform": str(chosen.get("platform") or "StyxNet"),
            "profile_url": str(chosen.get("profile_url") or url),
            "category": str(chosen.get("category") or "other"),
            "confidence": _number(chosen.get("confidence")) or 50,
            "title": title,
            "source": "styxnet",
        }

    if _reserved_path(url):
        return None
    # A registered platform host that did not match that platform's profile
    # shape is a repo, article or other non-profile page, not a new platform.
    if platforms.is_known_host(url):
        return None
    # Unknown platform shapes: reject search/filter endpoints even when they
    # echo the handle in a query parameter.
    query_keys = {key.casefold() for key, _ in
                  urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)}
    if query_keys & _SEARCH_QUERY_KEYS:
        return None
    if not _tail_mentions_query(url, query):
        return None
    if not _mentions_query(title, query):
        return None
    confidence = _number(item.get("confidence")) or 40
    return {
        "platform": _text(item.get("platform")) or "StyxNet",
        "profile_url": utils.canonical_url(url) or url,
        "category": _text(item.get("category")) or "other",
        # The service's label is not independently verified, so cap it.
        "confidence": min(confidence, 60),
        "title": title,
        "source": "styxnet",
    }


def _normalise_results(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, list):
        return []
    results: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        url = _clean_url(item.get("url") or item.get("link"))
        if not url or "{q}" in url:
            continue
        title = _text(item.get("title") or item.get("name") or url)
        description = _text(item.get("description") or item.get("snippet") or "")
        results.append({
            "title": title,
            "url": url,
            "snippet": description,
            "engine": str(item.get("engine") or "styxnet"),
            "platform": str(item.get("platform") or ""),
            "confidence": item.get("confidence") or item.get("_confidence") or "",
            "category": str(item.get("category") or ""),
        })
    return results


def _normalise_profiles(payload: Any,
                        query: str = "") -> list[dict[str, Any]]:
    if not isinstance(payload, list):
        return []
    profiles: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in payload:
        if not isinstance(item, dict):
            continue
        profile = _credible_profile(item, query)
        if not profile:
            continue
        key = platforms.profile_key(profile)
        if key in seen:
            continue
        seen.add(key)
        profiles.append(profile)
    # A caller that prints the answer directly should see the strongest lead
    # first, exactly like the search report does.
    profiles.sort(key=lambda profile: (
        -_number(profile.get("confidence")),
        str(profile.get("platform") or "").casefold(),
        str(profile.get("profile_url") or "")))
    return profiles


def _request(client: httpx.Client, method: str, path: str,
             **kwargs: Any) -> httpx.Response:
    last: Exception | None = None
    for attempt in range(2):
        try:
            response = client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            last = exc
        else:
            if response.status_code < 500:
                return response
            last = StyxNetError(f"StyxNet returned HTTP {response.status_code}")
            response.close()
        if attempt == 0:
            time.sleep(2)
    raise StyxNetError(f"StyxNet request failed: {last}") from None


def _retry_after_seconds(response: httpx.Response, default: float = 60.0) -> int:
    raw = str(response.headers.get("Retry-After", "") or "").strip()
    try:
        return max(1, int(math.ceil(float(raw))))
    except (TypeError, ValueError):
        return max(1, int(round(default)))


class StyxNetRateLimited(StyxNetError):
    """A local courtesy limit said no; ``retry_after`` is in seconds."""

    def __init__(self, message: str, retry_after: float = 0.0) -> None:
        super().__init__(message)
        self.retry_after = max(0, int(round(retry_after)))


class StyxNetCancelled(Exception):
    """The caller asked to stop a streaming search (e.g. Workstation Stop)."""


def _state_dir() -> Path:
    override = os.environ.get("OMINIS_STYXNET_STATE_DIR", "").strip()
    return Path(override) if override else Path.home() / ".config" / "ominis"


def _state_paths() -> tuple[Path, Path, Path]:
    directory = _state_dir()
    return (directory, directory / "styxnet-usage.json",
            directory / "styxnet.lock")


class _Lock:
    """A small cross-process lock that works on Windows and POSIX."""

    def __init__(self, path: Path, timeout: float = LOCK_TIMEOUT) -> None:
        self.path = path
        self.timeout = timeout
        self.held = False

    def __enter__(self) -> "_Lock":
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                descriptor = os.open(self.path,
                                     os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                try:
                    age = time.time() - os.path.getmtime(self.path)
                except OSError:
                    age = 0.0
                if age > LOCK_STALE:
                    try:
                        os.unlink(self.path)
                    except OSError:
                        pass
                    continue
                if time.monotonic() >= deadline:
                    raise StyxNetError(
                        "another StyxNet request is starting; try again in a "
                        "moment") from None
                time.sleep(0.05)
            except OSError as exc:
                raise StyxNetError(
                    f"cannot create the StyxNet lock file {self.path}: {exc}"
                ) from None
            else:
                os.close(descriptor)
                self.held = True
                return self

    def __exit__(self, *exc_info: object) -> None:
        if self.held:
            try:
                os.unlink(self.path)
            except OSError:
                pass
            self.held = False


def _read_state(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"requests": [], "lease": None}
    if not isinstance(data, dict):
        return {"requests": [], "lease": None}
    raw_requests = data.get("requests")
    if not isinstance(raw_requests, list):
        raw_requests = []
    requests: list[float] = []
    for value in raw_requests:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        number = float(value)
        if math.isfinite(number):
            requests.append(number)
    lease = data.get("lease")
    return {"requests": requests,
            "lease": lease if isinstance(lease, dict) else None}


def _write_state(path: Path, state: dict[str, Any]) -> None:
    temporary = path.with_suffix(".tmp")
    try:
        temporary.write_text(json.dumps(state), encoding="utf-8")
        os.replace(temporary, path)
    except OSError as exc:
        raise StyxNetError(
            f"cannot write the StyxNet state file {path}: {exc}") from None


def usage_status(now: float | None = None) -> dict[str, Any]:
    """Return the local StyxNet courtesy-quota snapshot without network I/O."""
    _, state_path, _ = _state_paths()
    state = _read_state(state_path)
    current = time.time() if now is None else float(now)
    requests = sorted(value for value in state["requests"]
                      if current - value < 86400 and value <= current + 60)
    hour_used = sum(1 for value in requests if current - value < 3600)
    day_used = len(requests)
    cooldown = 0.0
    if requests and current - max(requests) < MIN_INTERVAL:
        cooldown = max(0.0, MIN_INTERVAL - (current - max(requests)))
    lease = state.get("lease") or {}
    lease_seconds = 0.0
    if isinstance(lease, dict):
        try:
            lease_seconds = max(0.0, float(lease.get("expires") or 0) - current)
        except (TypeError, ValueError):
            lease_seconds = 0.0
    return {
        "hour_used": hour_used,
        "hour_limit": MAX_PER_HOUR,
        "hour_remaining": max(0, MAX_PER_HOUR - hour_used),
        "day_used": day_used,
        "day_limit": MAX_PER_DAY,
        "day_remaining": max(0, MAX_PER_DAY - day_used),
        "cooldown_seconds": int(round(cooldown)),
        "lease_seconds": int(round(lease_seconds)),
        "state_file": str(state_path),
    }


def _reserve_slot(timeout: float) -> str:
    """Reserve one search slot, sharing the quota across every terminal."""
    directory, state_path, lock_path = _state_paths()
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise StyxNetError(
            f"cannot create the StyxNet state directory {directory}: {exc}"
        ) from None
    with _Lock(lock_path):
        state = _read_state(state_path)
        now = time.time()
        requests = [value for value in state["requests"] if now - value < 86400]
        lease = state.get("lease") or {}
        expires = float(lease.get("expires") or 0) if isinstance(lease, dict) else 0
        if expires > now:
            raise StyxNetRateLimited(
                "another StyxNet search is already running on this machine; "
                "wait for it to finish", expires - now)
        if requests:
            wait = MIN_INTERVAL - (now - max(requests))
            if wait > 0:
                raise StyxNetRateLimited(
                    f"StyxNet cooldown: wait {int(wait) + 1}s before the next "
                    "search", wait)
        last_hour = [value for value in requests if now - value < 3600]
        if len(last_hour) >= MAX_PER_HOUR:
            raise StyxNetRateLimited(
                f"StyxNet hourly limit reached ({MAX_PER_HOUR}/hour); wait for "
                "the window to roll over",
                3600 - (now - min(last_hour)))
        if len(requests) >= MAX_PER_DAY:
            raise StyxNetRateLimited(
                f"StyxNet daily limit reached ({MAX_PER_DAY}/day); wait for the "
                "window to roll over",
                86400 - (now - min(requests)))
        lease_id = uuid.uuid4().hex
        requests.append(now)
        _write_state(state_path, {
            "requests": requests,
            "lease": {
                "id": lease_id,
                "pid": os.getpid(),
                "expires": now + max(30.0, float(timeout)) + LEASE_GRACE,
            },
        })
    return lease_id


def _release_slot(lease_id: str) -> None:
    directory, state_path, lock_path = _state_paths()
    try:
        with _Lock(lock_path, timeout=2.0):
            state = _read_state(state_path)
            lease = state.get("lease") or {}
            if isinstance(lease, dict) and lease.get("id") == lease_id:
                state["lease"] = None
                _write_state(state_path, state)
    except (OSError, StyxNetError):
        # A leftover lease expires by itself; never hide the real error.
        pass


def _safe_call(callback: Callable[[dict[str, Any]], None] | None,
               event: dict[str, Any]) -> None:
    """Invoke a UI callback without letting callback errors break a search."""
    if callback is None:
        return
    try:
        callback(event)
    except Exception:
        pass


def _parse_eta_seconds(value: Any) -> float | None:
    """Parse StyxNet ETA strings such as ``16s`` or ``1m 4s``."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return max(0.0, float(value))
    text = str(value).strip().lower()
    if not text or "estimating" in text or text in {"-", "--", "n/a"}:
        return None
    total = 0.0
    matched = False
    for amount, unit in re.findall(
            r"(\d+(?:\.\d+)?)\s*(ms|seconds?|secs?|s|minutes?|mins?|m)\b",
            text):
        matched = True
        number = float(amount)
        if unit == "ms":
            total += number / 1000.0
        elif unit.startswith("m"):
            total += number * 60.0
        else:
            total += number
    if matched:
        return round(total, 1)
    try:
        return max(0.0, float(text))
    except ValueError:
        return None


def _answer_from_payload(payload: dict[str, Any], query: str) -> StyxNetAnswer:
    engines = payload.get("engines_used") or []
    if isinstance(engines, list):
        engines_used = len(engines)
    else:
        engines_used = _number(engines)
    archive = payload.get("archive") or {}
    return StyxNetAnswer(
        query=str(payload.get("query") or query),
        results=_normalise_results(payload.get("results")),
        profiles=_normalise_profiles(payload.get("username_results"), query),
        engines_used=engines_used,
        elapsed_ms=int(payload.get("elapsed_ms") or 0),
        archive_id=str(archive.get("id") or "") if isinstance(archive, dict) else "",
    )


def _answer_from_json_response(response: httpx.Response,
                               query: str) -> StyxNetAnswer:
    if response.status_code == 429:
        retry_after = _retry_after_seconds(response)
        raise StyxNetRateLimited(
            f"StyxNet rate limit reached; wait {retry_after}s and try again",
            retry_after)
    if response.status_code in (401, 403):
        raise StyxNetError(
            "StyxNet rejected the access key. Check it has not been revoked; "
            + ACCESS_NOTE)
    if response.status_code >= 400:
        raise StyxNetError(f"StyxNet returned HTTP {response.status_code}")
    try:
        payload = response.json()
    except ValueError:
        raise StyxNetError("StyxNet returned a non-JSON response") from None
    if not isinstance(payload, dict):
        raise StyxNetError("StyxNet returned an unexpected response")
    return _answer_from_payload(payload, query)


def _merge_profiles(primary: list[dict[str, Any]],
                    extra: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged = list(primary or [])
    seen = {platforms.profile_key(profile)
            for profile in merged if isinstance(profile, dict)}
    for profile in extra or []:
        if not isinstance(profile, dict):
            continue
        key = platforms.profile_key(profile)
        if key and key not in seen:
            seen.add(key)
            merged.append(profile)
    merged.sort(key=lambda profile: (
        -_number(profile.get("confidence")),
        str(profile.get("platform") or "").casefold(),
        str(profile.get("profile_url") or "")))
    return merged


def _iter_sse(response: httpx.Response,
              cancel_check: Callable[[], bool] | None = None):
    """Yield ``(event_name, payload)`` pairs from a StyxNet SSE response."""
    event_name = ""
    data_lines: list[str] = []
    started = time.monotonic()
    for raw in response.iter_lines():
        if cancel_check is not None and cancel_check():
            raise StyxNetCancelled("search cancelled")
        if raw is None:
            continue
        line = str(raw).rstrip("\r")
        if line == "":
            if event_name or data_lines:
                raw_data = "\n".join(data_lines).strip()
                payload: Any = {}
                if raw_data:
                    try:
                        payload = json.loads(raw_data)
                    except ValueError:
                        payload = {}
                yield (event_name or "message", payload)
            event_name = ""
            data_lines = []
            continue
        if line.startswith(":"):
            yield ("heartbeat", {
                "elapsed_seconds": round(time.monotonic() - started, 2)})
        elif line.startswith("event:"):
            event_name = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    if event_name or data_lines:
        raw_data = "\n".join(data_lines).strip()
        try:
            payload = json.loads(raw_data) if raw_data else {}
        except ValueError:
            payload = {}
        yield (event_name or "message", payload)


def search(query: str, *, key: str = "", endpoint: str = DEFAULT_ENDPOINT,
           max_engines: int = 35, res_limit: int = 50,
           scopes: tuple[str, ...] | list[str] = DEFAULT_SCOPES,
           timeout: float = 120.0, use_env_proxy: bool = False,
           on_event: Callable[[dict[str, Any]], None] | None = None,
           on_result: Callable[[dict[str, Any]], None] | None = None,
           on_profile: Callable[[dict[str, Any]], None] | None = None,
           cancel_check: Callable[[], bool] | None = None,
           ) -> StyxNetAnswer:
    """Run one StyxNet search via the live SSE stream.

    ``on_event`` receives progress/phase/start/complete/self dicts;
    ``on_result`` receives preview result records as engines finish;
    ``on_profile`` receives validated candidate profiles as the username
    lane finds them. All callbacks are optional and never break the search.
    The function still returns the same :class:`StyxNetAnswer` as before.
    """
    query = str(query or "").strip()
    if not query:
        raise StyxNetError("a StyxNet search needs a query")
    if not 1 <= int(max_engines) <= MAX_ENGINES:
        raise StyxNetError(f"max_engines must be between 1 and {MAX_ENGINES}")
    if int(res_limit) < 1:
        raise StyxNetError("res_limit must be at least 1")
    chosen_scopes = [str(scope).strip() for scope in scopes if str(scope).strip()]
    if not chosen_scopes:
        raise StyxNetError("choose at least one StyxNet scope")
    unknown_scopes = [scope for scope in chosen_scopes
                      if scope not in DEFAULT_SCOPES]
    if unknown_scopes:
        raise StyxNetError(
            "unknown StyxNet scope(s): " + ", ".join(unknown_scopes)
            + f" (choose from {', '.join(DEFAULT_SCOPES)})")
    endpoint = str(endpoint or "").strip()
    if not endpoint.startswith(("http://", "https://")):
        raise StyxNetError(
            "StyxNet endpoint must start with http:// or https://")

    body = {
        "query": query,
        "scopes": chosen_scopes,
        "advanced": {},
        "max_engines": int(max_engines),
        "save": False,
        "res_limit": int(res_limit),
    }
    headers = {
        "Authorization": "Bearer " + _check_key(key),
        "Accept": "text/event-stream, application/json",
        # Keep proxies from gzip-buffering the live stream.
        "Accept-Encoding": "identity",
        "Content-Type": "application/json",
    }
    lease = _reserve_slot(timeout)
    try:
        with httpx.Client(base_url=endpoint.rstrip("/"), headers=headers,
                          timeout=timeout, follow_redirects=True,
                          verify=utils.ssl_verify(),
                          trust_env=use_env_proxy) as client:
            response = None
            last_error: Exception | None = None
            for attempt in range(2):
                try:
                    request = client.build_request(
                        "POST", "/search/stream", json=body)
                    response = client.send(request, stream=True)
                except httpx.HTTPError as exc:
                    last_error = exc
                    response = None
                else:
                    if response.status_code < 500:
                        break
                    last_error = StyxNetError(
                        f"StyxNet returned HTTP {response.status_code}")
                    response.close()
                    response = None
                if attempt == 0:
                    time.sleep(2)
            if response is None:
                raise StyxNetError(
                    f"StyxNet request failed: {last_error}") from None
            try:
                if response.status_code in (404, 405):
                    # Older StyxNet servers only expose the blocking REST path.
                    response.close()
                    response = None
                    fallback = _request(client, "POST", "/search", json=body)
                    answer = _answer_from_json_response(fallback, query)
                    _safe_call(on_event, {
                        "type": "start", "engines_total": answer.engines_used,
                        "mode": "json", "cached": False})
                    for item in answer.results:
                        _safe_call(on_result, dict(item))
                    for item in answer.profiles:
                        _safe_call(on_profile, dict(item))
                    _safe_call(on_event, {
                        "type": "complete", "results": len(answer.results),
                        "elapsed_ms": answer.elapsed_ms})
                    return answer
                if response.status_code >= 400:
                    # Raises the specific rate-limit/auth/status error.
                    return _answer_from_json_response(response, query)

                content_type = str(
                    response.headers.get("content-type", "")).lower()
                if "text/event-stream" not in content_type:
                    try:
                        payload = json.loads(response.read())
                    except ValueError:
                        raise StyxNetError(
                            "StyxNet returned a non-JSON response") from None
                    if not isinstance(payload, dict):
                        raise StyxNetError(
                            "StyxNet returned an unexpected response")
                    answer = _answer_from_payload(payload, query)
                    _safe_call(on_event, {
                        "type": "start", "engines_total": answer.engines_used,
                        "mode": "json", "cached": False})
                    for item in answer.results:
                        _safe_call(on_result, dict(item))
                    for item in answer.profiles:
                        _safe_call(on_profile, dict(item))
                    _safe_call(on_event, {
                        "type": "complete", "results": len(answer.results),
                        "elapsed_ms": answer.elapsed_ms})
                    return answer

                preview_keys: set[str] = set()
                live_profiles: list[dict[str, Any]] = []
                live_profile_keys: set[str] = set()
                final_payload: dict[str, Any] | None = None
                for event_name, data in _iter_sse(response, cancel_check):
                    if cancel_check is not None and cancel_check():
                        raise StyxNetCancelled("search cancelled")
                    if not isinstance(data, dict):
                        data = {}
                    if event_name == "heartbeat":
                        _safe_call(on_event, {"type": "heartbeat", **data})
                    elif event_name == "start":
                        _safe_call(on_event, {"type": "start", **data})
                    elif event_name == "phase":
                        _safe_call(on_event, {"type": "phase", **data})
                    elif event_name == "progress":
                        progress = {"type": "progress", **data}
                        progress["eta_seconds"] = _parse_eta_seconds(
                            data.get("eta"))
                        _safe_call(on_event, progress)
                    elif event_name == "engine_done":
                        _safe_call(on_event, {"type": "engine_done", **data})
                    elif event_name == "results_batch":
                        for item in _normalise_results(data.get("results")):
                            key_url = (utils.canonical_url(item["url"])
                                       or item["url"])
                            if key_url in preview_keys:
                                continue
                            preview_keys.add(key_url)
                            _safe_call(on_result, dict(item))
                        _safe_call(on_event, {
                            "type": "batch",
                            "engine": str(data.get("engine") or ""),
                            "count": _number(data.get("count")),
                            "total_so_far": _number(data.get("total_so_far"))})
                    elif event_name == "username_result":
                        for profile in _normalise_profiles([data], query):
                            key_profile = platforms.profile_key(profile)
                            if key_profile and key_profile not in live_profile_keys:
                                live_profile_keys.add(key_profile)
                                live_profiles.append(profile)
                                _safe_call(on_profile, dict(profile))
                    elif event_name == "self":
                        _safe_call(on_event, {"type": "self", **data})
                    elif event_name == "error":
                        raise StyxNetError(str(
                            data.get("error") or "StyxNet stream failed")[:300])
                    elif event_name == "complete":
                        final_payload = data
                        _safe_call(on_event, {
                            "type": "complete",
                            "results": len(data.get("results") or []),
                            "total": _number(data.get("total")),
                            "elapsed_ms": _number(data.get("elapsed_ms")),
                            "username_results": len(
                                data.get("username_results") or [])})
                if final_payload is None:
                    raise StyxNetError(
                        "StyxNet stream ended before completion")
                answer = _answer_from_payload(final_payload, query)
                if live_profiles:
                    answer.profiles = _merge_profiles(
                        answer.profiles, live_profiles)
                return answer
            finally:
                if response is not None:
                    response.close()
    except StyxNetCancelled:
        raise
    except StyxNetError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise StyxNetError(f"StyxNet request failed: {exc}") from None
    finally:
        _release_slot(lease)
