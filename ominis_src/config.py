"""Runtime settings for Ominis.

Everything here is explicit and local. Two rules shape the defaults:

* Proxies are opt-in. A first run must be able to search without harvesting,
  validating, or trusting a third-party proxy list.
* A setting comes from an argument first, then the environment, then the
  defaults below. Nothing is read from a file the tool writes itself.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import styxnet as styxnet_api

DEFAULT_ENGINES = ("duckduckgo", "bing")
SERP_ENGINES = ("duckduckgo", "bing", "serpbase")

#: Where the SerpBase-compatible Google results API lives. The endpoint and
#: key are configuration, never credentials baked into the package; override
#: either through the environment (OMINIS_SERPBASE_ENDPOINT / SERPBASE_API_KEY).
SERPBASE_ENDPOINT = "https://api.serpbase.dev/google/search"

OUTPUT_FORMATS = ("txt", "json", "csv", "md", "html", "jsonl")

def expand_formats(formats: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    """Expand format aliases. 'all' => every concrete format."""
    items = tuple(formats)
    if "all" in items:
        out = []
        for name in (*items, *OUTPUT_FORMATS):
            if name == "all":
                continue
            if name not in out:
                out.append(name)
        return tuple(out)
    return items


def _split(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(part.strip() for part in value.split(",") if part.strip())


def _env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def env_secret(*names: str) -> str:
    """Return the first non-empty environment value for a secret.

    API keys and tokens are supplied at runtime only. There is deliberately no
    fallback literal here: a missing key stays empty and the caller reports a
    clear configuration error instead of using a bundled value.
    """
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def serpbase_endpoint_from_env() -> str:
    """Resolve the SerpBase endpoint from the environment, then the default."""
    return (env_secret("OMINIS_SERPBASE_ENDPOINT", "SERPBASE_ENDPOINT")
            or SERPBASE_ENDPOINT)


def _env_int(name: str, fallback: int) -> int:
    value = os.environ.get(name, "").strip()
    if not value:
        return fallback
    try:
        return int(value)
    except ValueError:
        raise ValueError(f"{name} must be a whole number, not {value!r}") from None


def _env_float(name: str, fallback: float) -> float:
    value = os.environ.get(name, "").strip()
    if not value:
        return fallback
    try:
        return float(value)
    except ValueError:
        raise ValueError(f"{name} must be a number, not {value!r}") from None


def parse_date(value: str | None) -> str:
    """Return ``YYYY-MM-DD`` or raise ``ValueError``.

    The scrapers accept a date range as ``df=YYYY-MM-DD..YYYY-MM-DD``; keeping
    one canonical form means the CLI, the environment and the API agree.
    """
    if not value:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    from datetime import date

    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise ValueError(f"not a date in YYYY-MM-DD form: {value!r}") from None


def parse_engines(value: str | tuple[str, ...] | list[str] | None) -> tuple[str, ...]:
    if isinstance(value, str):
        chosen = _split(value)
    elif value:
        chosen = tuple(str(item).strip() for item in value if str(item).strip())
    else:
        chosen = DEFAULT_ENGINES
    unknown = [item for item in chosen if item not in SERP_ENGINES]
    if unknown:
        raise ValueError(
            f"unknown engine(s): {', '.join(unknown)} "
            f"(choose from {', '.join(SERP_ENGINES)})")
    return chosen or DEFAULT_ENGINES


@dataclass(frozen=True)
class Settings:
    """One search run, fully described."""

    query: str
    engines: tuple[str, ...] = DEFAULT_ENGINES
    language: str = ""
    country: str = ""
    since: str = ""
    until: str = ""
    max_results: int = 50
    proxies: tuple[str, ...] = ()
    #: Honour HTTP_PROXY/HTTPS_PROXY/ALL_PROXY from the environment. This is
    #: off by default: a stale proxy variable must not silently empty a run.
    use_env_proxy: bool = False
    serpbase_key: str = ""
    serpbase_endpoint: str = SERPBASE_ENDPOINT
    out_dir: Path = field(default_factory=lambda: Path("Results"))
    formats: tuple[str, ...] = ("txt", "json")
    #: Fetch result pages and record what the page itself proves. Snippets
    #: alone cannot confirm a profile; this is the equivalent of the username
    #: checker for arbitrary search results.
    scan_pages: bool = True
    scan_limit: int = 10
    timeout: float = 15.0
    verify_tls: bool = True
    user_agent: str = ""
    #: Search through WinterGate's StyxNet service instead of scraping.
    styxnet: bool = False
    styxnet_key: str = ""
    styxnet_endpoint: str = styxnet_api.DEFAULT_ENDPOINT
    styxnet_engines: int = 35
    styxnet_scopes: tuple[str, ...] = styxnet_api.DEFAULT_SCOPES

    def __post_init__(self) -> None:
        if not str(self.query or "").strip():
            raise ValueError("a search needs a query")
        if not 1 <= int(self.max_results) <= 1000:
            raise ValueError("max_results must be between 1 and 1000")
        if float(self.timeout) <= 0:
            raise ValueError("timeout must be positive")
        if self.since and self.until and str(self.since) > str(self.until):
            raise ValueError("since must not be later than until")
        if int(self.scan_limit) < 1:
            raise ValueError("scan_limit must be at least 1")
        if int(self.scan_limit) > 1000:
            raise ValueError("scan_limit must be at most 1000")
        if not str(self.serpbase_endpoint or "").strip():
            raise ValueError("serpbase_endpoint must not be empty")
        unknown = [name for name in self.formats if name not in OUTPUT_FORMATS]
        if unknown:
            raise ValueError(f"unknown output format(s): {', '.join(unknown)}")
        if self.styxnet:
            if not 1 <= int(self.styxnet_engines) <= styxnet_api.MAX_ENGINES:
                raise ValueError(
                    "styxnet_engines must be between 1 and "
                    f"{styxnet_api.MAX_ENGINES}")
            if not self.styxnet_scopes:
                raise ValueError("choose at least one StyxNet scope")
            unknown_scopes = [scope for scope in self.styxnet_scopes
                              if scope not in styxnet_api.DEFAULT_SCOPES]
            if unknown_scopes:
                raise ValueError(
                    "unknown StyxNet scope(s): " + ", ".join(unknown_scopes)
                    + f" (choose from {', '.join(styxnet_api.DEFAULT_SCOPES)})")
            if not str(self.styxnet_endpoint or "").strip().startswith(
                    ("http://", "https://")):
                raise ValueError(
                    "styxnet_endpoint must start with http:// or https://")
            if not str(self.styxnet_key or "").strip():
                raise ValueError(styxnet_api.ACCESS_NOTE)
            if not styxnet_api.is_valid_key_format(self.styxnet_key):
                raise ValueError(
                    "that does not look like a StyxNet access key (expected "
                    "sgn_...) or a WIC Account API key (64 hex characters); "
                    + styxnet_api.ACCESS_NOTE)

    @property
    def proxy_enabled(self) -> bool:
        return bool(self.proxies) or self.use_env_proxy

    @property
    def page_size(self) -> int:
        """Results to ask each engine for, before de-duplication."""
        return max(10, min(200, self.max_results))

    def extended(self, **changes: object) -> "Settings":
        return replace(self, **changes)

    @classmethod
    def from_env(cls, query: str, **overrides: object) -> "Settings":
        """Build settings from ``OMINIS_*`` variables, then apply overrides."""
        base: dict[str, object] = {
            "query": query,
            "engines": parse_engines(os.environ.get("OMINIS_ENGINES")),
            "language": os.environ.get("OMINIS_LANGUAGE", ""),
            "country": os.environ.get("OMINIS_COUNTRY", ""),
            "since": parse_date(os.environ.get("OMINIS_SINCE")),
            "until": parse_date(os.environ.get("OMINIS_UNTIL")),
            "max_results": _env_int("OMINIS_MAX_RESULTS", 50),
            "proxies": _split(os.environ.get("OMINIS_PROXY_POOL")),
            "use_env_proxy": _env_flag("OMINIS_USE_ENV_PROXY"),
            "serpbase_key": env_secret("SERPBASE_API_KEY", "OMINIS_SERPBASE_KEY"),
            "serpbase_endpoint": serpbase_endpoint_from_env(),
            "out_dir": Path(os.environ.get("OMINIS_OUTPUT_DIR", "Results")),
            "formats": expand_formats(
                _split(os.environ.get("OMINIS_FORMATS")) or ("txt", "json")),
            "scan_pages": (os.environ.get("OMINIS_SCAN_PAGES", "").strip()
                           .lower() not in {"0", "false", "no", "off"}),
            "scan_limit": _env_int("OMINIS_SCAN_LIMIT", 10),
            "timeout": _env_float("OMINIS_TIMEOUT", 15.0),
            "user_agent": os.environ.get("OMINIS_USER_AGENT", ""),
            "styxnet": _env_flag("OMINIS_STYXNET"),
            "styxnet_key": styxnet_api.load_key(),
            "styxnet_endpoint": os.environ.get(
                "OMINIS_STYXNET_ENDPOINT", styxnet_api.DEFAULT_ENDPOINT),
            "styxnet_engines": _env_int("OMINIS_STYXNET_ENGINES", 35),
            "styxnet_scopes": _split(os.environ.get("OMINIS_STYXNET_SCOPES"))
            or styxnet_api.DEFAULT_SCOPES,
        }
        base.update({key: value for key, value in overrides.items()
                     if value is not None})
        return cls(**base)  # type: ignore[arg-type]


def load_proxy_file(path: str | Path) -> tuple[str, ...]:
    """Read one endpoint per line; blank lines and ``#`` comments are ignored."""
    file = Path(path).expanduser()
    if not file.is_file():
        raise ValueError(f"no proxy file at {file}")
    entries: list[str] = []
    # utf-8-sig drops the BOM a Windows editor may add; otherwise the first
    # endpoint carries an invisible character and is rejected as invalid.
    for line in file.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            entries.append(line)
    if not entries:
        # An explicitly supplied proxy file with no endpoints is a mistake,
        # not permission to search directly and silently.
        raise ValueError(f"no proxy endpoints in {file}")
    return tuple(entries)
