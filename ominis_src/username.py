"""Username search across a list of platform URL templates.

The old implementation opened one ``requests_html`` browser per URL, which
needs a Chromium download on first use and leaked sessions on error. This one
uses one shared HTTPX client, a bounded number of concurrent checks, and a
per-request timeout.
"""

from __future__ import annotations

import asyncio
import csv
import hashlib
import inspect
import json
import random
import re
import urllib.parse
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Callable, Iterable

import httpx

from . import config, platforms, report, utils

DEFAULT_PLATFORMS = Path(__file__).with_name("urls.txt")
DEFAULT_CATALOG = Path(__file__).with_name("platform_catalog.json")
DEFAULT_CONCURRENCY = 32
DEFAULT_USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/126.0 Safari/537.36")
USER_AGENTS = (
    DEFAULT_USER_AGENT,
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64; rv:127.0) Gecko/20100101 Firefox/127.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) "
    "Gecko/20100101 Firefox/128.0",
)
BROWSER_HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
              "image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
}
_SAFE_NAME = re.compile(r"[A-Za-z0-9._-]{1,64}")
#: YouTube and Pinterest put hundreds of kilobytes of script before the
#: <title> tag. A 200 KB cap silently missed every YouTube profile.
MAX_BODY_SCAN = 2_000_000
#: Titles that say the account is gone, even when they return HTTP 200.
_MISSING_MARKERS = (
    "404", "not found", "page not found", "doesn't exist", "does not exist",
    "user not found", "profile not found", "no longer available",
    # The platform list covers regional sites; a Russian-language "profile
    # does not exist" title was being reported as a live profile.
    "не существует", "не найден", "не найдена", "страница не найдена",
)
#: Visible body text that means the same thing. A bare "404" is not included
#: because it also appears in scripts and footers on real profile pages.
_BODY_MISSING_MARKERS = (
    "user not found", "profile not found", "page not found",
    "account not found", "doesn't exist", "does not exist",
    "no longer available", "не существует", "не найден", "не найдена",
)
_HANDLE_CHARS = "A-Za-z0-9_.-"


@dataclass
class Hit:
    username: str
    url: str
    status: int = 0
    title: str = ""
    description: str = ""
    matched: bool = False
    match: str = ""
    error: str = ""
    platform: str = ""
    category: str = ""
    confidence: int = 0
    #: The account identifier the check read from the URL or page.
    handle: str = ""
    source: str = "local"
    #: Structured pipeline fields (page evidence and identity metadata).
    final_url: str = ""
    canonical_url: str = ""
    signal: str = ""
    detail: str = ""
    display_name: str = ""
    bio: str = ""
    avatar_url: str = ""
    has_pfp: bool | None = None
    pfp_status: str = ""
    pfp_reason: str = ""
    pfp_width: int | None = None
    pfp_height: int | None = None
    user_id: str = ""
    verified: bool = False
    followers: int | None = None
    following: int | None = None
    join_date: str = ""
    location: str = ""
    external_links: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    social_handles: dict[str, str] = field(default_factory=dict)
    jsonld: list[dict] = field(default_factory=list)
    engine: str = ""
    source_engines: list[str] = field(default_factory=list)
    query: str = ""
    fetched_at: str = ""
    content_sha256: str = ""

    @property
    def found(self) -> bool:
        return bool(self.matched and not self.error)


@dataclass
class PageInfo:
    """What the page head says about the profile.

    Only metadata is read here; a body-wide search happens separately and only
    when the head does not already answer. This keeps a footer mention or a
    canonical link from turning a soft 404 into a "found".
    """

    title: str = ""
    description: str = ""
    og_title: str = ""
    og_description: str = ""
    canonical: str = ""
    og_url: str = ""
    handles: tuple[str, ...] = ()
    strong_handles: tuple[str, ...] = ()
    visible: str = ""
    embedded_missing: bool = False


_EMBEDDED_MISSING = re.compile(
    r'"(?:httpStatus|status)"\s*:\s*404|"httpErrorPage"|'
    r'"errorPage"\s*:\s*true|"notFound"\s*:\s*true|'
    r'"error"\s*:\s*\{[^{}]{0,120}"(?:code|status)"\s*:\s*"?(?:404|not[_-]?found)',
    re.IGNORECASE)
_HANDLE_KEYS = (
    "uniqueId", "vanityChannelUrl", "canonicalBaseUrl", "alternateName",
    "username", "login", "screen_name",
)
_HANDLE_JSON = re.compile(
    r'"(?:' + "|".join(_HANDLE_KEYS) + r')"\s*:\s*"([^"]{1,200})"',
    re.IGNORECASE)
#: Handle keys that are explicit profile identity fields.  Generic
#: ``"username"`` is often just a route/query echo in SPA page data and is
#: treated as weaker evidence unless the page also renders profile content.
_HANDLE_JSON_STRONG = re.compile(
    r'"(?:' + "|".join(k for k in _HANDLE_KEYS if k != "username")
    + r')"\s*:\s*"([^"]{1,200})"', re.IGNORECASE)


def _strong_handles_from_body(body: str) -> tuple[str, ...]:
    values = (_handle_from_value(match.group(1))
              for match in _HANDLE_JSON_STRONG.finditer(body[:MAX_BODY_SCAN]))
    return tuple(dict.fromkeys(value for value in values if value))


STATE_LABELS = report.SIGNAL_LABELS


def _tally(values: Iterable[object]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        key = str(value or "").strip()
        if key:
            counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


@dataclass
class UsernameReport:
    username: str
    started: str = field(default_factory=lambda: datetime.now(timezone.utc)
                         .isoformat(timespec="seconds"))
    hits: list[Hit] = field(default_factory=list)
    finished: str = ""
    engines_queried: list[str] = field(default_factory=list)
    raw_results: int = 0
    dedup_results: list[dict] = field(default_factory=list)
    pages_fetched: int = 0
    failures: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    proxy_log: list[dict] = field(default_factory=list)
    clusters: list[dict] = field(default_factory=list)
    pivots: list[dict] = field(default_factory=list)

    @property
    def found(self) -> list[Hit]:
        return [hit for hit in self.hits if hit.found]

    @property
    def errors(self) -> list[Hit]:
        return [hit for hit in self.hits if hit.error]

    def signal_counts(self) -> dict[str, int]:
        counts = {"profile_match": 0, "weak_mention": 0, "not_found": 0,
                  "blocked": 0, "error": 0}
        for hit in self.hits:
            signal = hit.signal or (
                "profile_match" if hit.found else
                ("error" if hit.error else "not_found"))
            counts[signal] = counts.get(signal, 0) + 1
        return counts

    def detections(self) -> dict[str, object]:
        """Roll up what confirmed the profiles this check found."""
        found = self.found
        return {
            "signals": _tally(hit.match for hit in self.hits if hit.match),
            "matched_signals": _tally(hit.match for hit in found),
            "sources": _tally(hit.source for hit in self.hits),
            "categories": _tally(hit.category for hit in found),
            "platforms": _tally(hit.platform for hit in found),
            "handles": sorted({hit.handle for hit in found if hit.handle}),
            "leads": len(found),
            "verified": sum(1 for hit in found if hit.matched),
            "strengths": _tally(
                report.SIGNAL_STRENGTH.get(
                    hit.match, "strong" if hit.matched else "none")
                for hit in found),
            "signal_counts": self.signal_counts(),
        }

    def summary(self) -> dict[str, object]:
        counts = self.signal_counts()
        engines = list(self.engines_queried)
        return {
            "username": self.username,
            "query": self.username,
            "started": self.started,
            "finished": self.finished,
            "found": len(self.found),
            "checked": len(self.hits),
            "errors": len(self.errors),
            "detections": self.detections(),
            "total_engines_queried": len(engines),
            "engines_queried": engines,
            "total_raw_results": int(self.raw_results),
            "total_deduplicated_results": max(len(self.dedup_results),
                                              len(self.hits) if not self.dedup_results else 0),
            "total_pages_fetched": int(self.pages_fetched or len(self.hits)),
            "signal_counts": counts,
            "count_by_signal": counts,
            "failures": len(self.failures),
            "notes": list(self.notes),
            "clusters": len(self.clusters),
            "pivots": len(self.pivots),
        }


def profile_url(base: str, username: str) -> str:
    base = base.strip()
    if not base:
        raise ValueError("empty platform URL")
    if "{username}" in base:
        return base.replace("{username}", username)
    if "{u}" in base:
        return base.replace("{u}", username)
    parsed = urllib.parse.urlsplit(base)
    segments = [part for part in parsed.path.split("/") if part]
    if segments and segments[-1].lstrip("@~") == username:
        return base
    # Query templates such as ``?gamertag=`` and ``&u=`` take the handle
    # directly; adding a slash would produce ``?gamertag=/acme``.
    if base.endswith(("/", "@", "=", "?", "&", ":")):
        return base + username
    return f"{base}/{username}"


def load_platforms(path: str | Path | None = None) -> list[str]:
    """Load URL templates.

    With an explicit path, a plain one-URL-per-line file (``--urls FILE``) is
    read exactly as before.  With no path, the shipped StyxNet-derived
    platform catalog (5000+ sources) is returned, merged with any legacy
    ``urls.txt`` templates not already present.
    """
    if path is None:
        templates: list[str] = []
        seen: set[str] = set()
        try:
            for entry in load_catalog():
                template = str(entry.get("url") or "").strip()
                if not template or template in seen:
                    continue
                seen.add(template)
                templates.append(template)
        except OSError:
            templates = []
        try:
            legacy = _read_template_file(DEFAULT_PLATFORMS)
        except OSError:
            legacy = []
        for template in legacy:
            if template not in seen:
                seen.add(template)
                templates.append(template)
        if templates:
            return templates
        path = DEFAULT_PLATFORMS
    return _read_template_file(Path(path))


def _read_template_file(path: str | Path) -> list[str]:
    # utf-8-sig drops the BOM Notepad and PowerShell add to a saved list.
    # Without it the first URL keeps an invisible character and fails with
    # "Request URL is missing an 'http://' or 'https://' protocol".
    lines = Path(path).read_text(encoding="utf-8-sig", errors="replace").splitlines()
    templates: list[str] = []
    seen: set[str] = set()
    for line in lines:
        template = line.strip()
        if not template or template.startswith("#"):
            continue
        if template in seen:
            continue
        seen.add(template)
        templates.append(template)
    return templates


def load_catalog(path: str | Path = DEFAULT_CATALOG) -> list[dict]:
    """Load the shipped 5000+ platform source catalog (StyxNet platform_db)."""
    import json as _json

    raw = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    payload = _json.loads(raw)
    items = payload.get("platforms") if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        return []
    out: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        out.append({
            "name": str(item.get("name") or "").strip(),
            "url": url,
            "category": str(item.get("category") or "").strip().lower(),
            "search_url": item.get("search_url") or None,
            "group": str(item.get("group") or "surface").strip().lower(),
            "reliable": bool(item.get("reliable")),
        })
    return out


@lru_cache(maxsize=1)
def catalog_metadata() -> dict[str, dict]:
    """Map URL templates in the catalog to their platform metadata."""
    mapping: dict[str, dict] = {}
    for entry in load_catalog():
        key = entry["url"]
        current = mapping.get(key)
        if current is None or (entry.get("reliable") and
                               not current.get("reliable")):
            mapping[key] = entry
    return mapping


def catalog_count() -> int:
    """Number of platform sources in the shipped catalog."""
    try:
        return len(load_catalog())
    except (OSError, ValueError):
        return 0


def catalog_groups() -> dict[str, int]:
    groups: dict[str, int] = {}
    for entry in load_catalog():
        key = str(entry.get("group") or "surface")
        groups[key] = groups.get(key, 0) + 1
    return groups


def catalog_categories() -> dict[str, int]:
    """Return ``{category: count}`` for the shipped platform catalog."""
    counts: dict[str, int] = {}
    for entry in load_catalog():
        key = str(entry.get("category") or "other")
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _platform_token_matches(token: str, name: str, host: str,
                            url: str) -> bool:
    """Match a --platform token against platform name or host, not any URL byte.

    A plain substring match made ``--platform x`` select 1,100+ unrelated
    templates because almost every URL contains the letter "x".  Tokens now
    match platform-name words, exact/subdomain hosts or host labels; tokens
    containing URL syntax (``/``, ``?``, ``=``, ``#``) still match the template.
    """
    token = str(token or "").strip().casefold()
    if not token:
        return False
    if any(ch in token for ch in "/?&=#"):
        return token in url
    if re.search(rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])", name):
        return True
    if not host:
        return False
    if host == token or host.endswith("." + token):
        return True
    if "." in token:
        return False
    labels = host.split(".")
    if token in labels:
        return True
    # Multi-label host tokens such as "github.io" can appear inside a
    # subdomain (e.g. "user.github.io") - handled by endswith above.
    return False


def filter_catalog_templates(
    *,
    categories: Iterable[str] | None = None,
    platform_filter: Iterable[str] | None = None,
    reliable_only: bool = False,
) -> list[str]:
    """Return catalog URL templates matching the quality-of-life filters.

    ``categories`` matches category names case-insensitively; ``platform_filter``
    matches platform-name words, host/subdomain names or URL fragments;
    ``reliable_only`` keeps the curated reliable sources.
    """
    wanted_categories = {
        str(part).strip().casefold()
        for value in (categories or []) for part in str(value).split(",")
        if str(part).strip()
    }
    wanted_platforms = [
        str(part).strip().casefold()
        for value in (platform_filter or []) for part in str(value).split(",")
        if str(part).strip()
    ]
    templates: list[str] = []
    seen: set[str] = set()
    for entry in load_catalog():
        url = entry["url"]
        if url in seen:
            continue
        category = str(entry.get("category") or "other").casefold()
        name = str(entry.get("name") or "").casefold()
        if wanted_categories and category not in wanted_categories:
            continue
        if reliable_only and not entry.get("reliable"):
            continue
        if wanted_platforms:
            try:
                # Replace placeholders with a neutral token so a one-letter
                # --platform token (e.g. "x") cannot match every wildcard host.
                host = (urllib.parse.urlsplit(
                    url.replace("{u}", "__handle__")
                    .replace("{username}", "__handle__")).hostname
                    or "").casefold()
            except ValueError:
                host = ""
            if not any(_platform_token_matches(token, name, host,
                                               url.casefold())
                       for token in wanted_platforms):
                continue
        seen.add(url)
        templates.append(url)
    return templates


def _text(node) -> str:
    return utils.clean_text(node.get_text(" ", strip=True)) if node else ""


def _meta(soup, attribute: str, value: str) -> str:
    node = soup.find("meta", attrs={attribute: value})
    return utils.clean_text(node.get("content", "")) if node else ""


def _handle_from_value(value: str) -> str:
    """Reduce ``/@name``, ``https://host/@name`` and ``@name`` to ``name``."""
    text = utils.clean_text(value).strip("\"'")
    if not text:
        return ""
    text = text.split("?", 1)[0].split("#", 1)[0]
    if "/" in text:
        text = [part for part in text.split("/") if part][-1]
    return text.lstrip("@~").strip()


def parse_page_info(body: str) -> PageInfo:
    """Read the page head once and keep the signals a profile check needs."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(body[:MAX_BODY_SCAN], "html.parser")
    title = _text(soup.title)
    description = _meta(soup, "name", "description")
    og_title = _meta(soup, "property", "og:title") or _meta(
        soup, "name", "twitter:title")
    og_description = (_meta(soup, "property", "og:description")
                      or _meta(soup, "name", "twitter:description"))
    canonical_node = soup.find("link", rel="canonical")
    canonical = ""
    if canonical_node:
        canonical = utils.clean_text(canonical_node.get("href", ""))
    og_url = _meta(soup, "property", "og:url")
    handles = tuple(
        handle for handle in (_handle_from_value(match.group(1))
                              for match in _HANDLE_JSON.finditer(
                                  body[:MAX_BODY_SCAN]))
        if handle)
    strong_handles = _strong_handles_from_body(body)
    embedded_missing = bool(_EMBEDDED_MISSING.search(body[:MAX_BODY_SCAN]))
    for node in soup(["script", "style", "noscript", "template", "svg",
                      "iframe", "title"]):
        node.decompose()
    # Hidden elements (e.g. GitHub's hidden include-fragment error templates)
    # are not visible page text and must not trip the error/soft-404 guards.
    from . import validation as _validation
    _validation.strip_hidden_nodes(soup)
    # Visible text comes from the body, not the document head: a word in
    # <title> must not create a profile-like context for an incidental body
    # mention.
    body_root = soup.body or soup
    visible = utils.clean_text(body_root.get_text(" ", strip=True))
    return PageInfo(title=title, description=description, og_title=og_title,
                    og_description=og_description, canonical=canonical,
                    og_url=og_url, handles=handles,
                    strong_handles=strong_handles, visible=visible,
                    embedded_missing=embedded_missing)


def parse_page(body: str, username: str) -> tuple[str, str]:
    info = parse_page_info(body)
    return info.title or info.og_title, info.description or info.og_description


def _visible_text(body: str) -> str:
    """Text a person can see, without scripts or link attributes.

    Scanning raw HTML would match a canonical ``href="/acme"`` on a 404 page,
    which is exactly the false positive this check exists to avoid.
    """
    return parse_page_info(body).visible


def _mentions(text: str, username: str) -> bool:
    """True when ``username`` appears as a handle, not inside another word."""
    if not text:
        return False
    pattern = (rf"(?<![{_HANDLE_CHARS}]){re.escape(username)}"
               rf"(?![{_HANDLE_CHARS}])")
    return re.search(pattern, text, re.IGNORECASE) is not None


#: Sites whose canonical/og:url is a trustworthy statement that the profile
#: exists. Their initial HTML is otherwise a generic shell. A 404 on these
#: sites omits the canonical link, which is covered by tests.
_CANONICAL_PROFILE_HOSTS = frozenset({"twitch.tv"})


def _canonical_handle(info: PageInfo) -> str:
    for value in (info.canonical, info.og_url):
        handle = _handle_from_value(value)
        if handle:
            return handle
    return ""


def _error_text(exc: Exception) -> str:
    """A useful message even when the exception has no text of its own."""
    detail = str(exc).strip()
    if not detail:
        if isinstance(exc, httpx.TimeoutException):
            detail = "timed out"
        elif isinstance(exc, httpx.ConnectError):
            detail = "could not connect"
        else:
            detail = "no response"
    return f"{type(exc).__name__}: {detail}"


def _enrich_hit(hit: Hit, body: str, username: str) -> None:
    """Fill identity fields and detail text from the fetched page body."""
    try:
        from . import page_inspector
        evidence = page_inspector.extract_evidence(
            username, hit.url, hit.status, hit.final_url or hit.url, body)
    except Exception:
        return
    hit.display_name = evidence.display_name or hit.display_name
    hit.bio = evidence.bio or hit.bio
    hit.avatar_url = evidence.avatar_url or hit.avatar_url
    if getattr(evidence, "pfp_status", ""):
        hit.has_pfp = getattr(evidence, "has_pfp", None)
        hit.pfp_status = evidence.pfp_status
        hit.pfp_reason = getattr(evidence, "pfp_reason", "")
        hit.pfp_width = getattr(evidence, "pfp_width", None)
        hit.pfp_height = getattr(evidence, "pfp_height", None)
    hit.user_id = evidence.user_id or hit.user_id
    hit.verified = bool(evidence.verified or hit.verified)
    hit.followers = evidence.followers if evidence.followers is not None else hit.followers
    hit.following = evidence.following if evidence.following is not None else hit.following
    hit.join_date = evidence.join_date or hit.join_date
    hit.location = evidence.location or hit.location
    if evidence.bio and not hit.bio:
        hit.bio = evidence.bio
    if evidence.display_name and not hit.display_name:
        hit.display_name = evidence.display_name
    if evidence.avatar_url and not hit.avatar_url:
        hit.avatar_url = evidence.avatar_url
    if evidence.user_id and not hit.user_id:
        hit.user_id = evidence.user_id
    hit.verified = bool(evidence.verified or hit.verified)
    if evidence.external_links:
        hit.external_links = evidence.external_links
    if evidence.emails:
        hit.emails = evidence.emails
    if evidence.social_handles:
        hit.social_handles = evidence.social_handles
    if evidence.jsonld:
        hit.jsonld = evidence.jsonld
    if getattr(evidence, "fetched_at", ""):
        hit.fetched_at = evidence.fetched_at
    if getattr(evidence, "content_sha256", ""):
        hit.content_sha256 = evidence.content_sha256
    if not hit.platform and evidence.platform:
        hit.platform = evidence.platform
    if not hit.category and evidence.category:
        hit.category = evidence.category
    if not hit.detail and evidence.detail:
        hit.detail = evidence.detail
    if not hit.title and evidence.title:
        hit.title = evidence.title
    if not hit.description and evidence.bio:
        hit.description = evidence.bio


def _browser_headers() -> dict[str, str]:
    headers = dict(BROWSER_HEADERS)
    headers["User-Agent"] = random.choice(USER_AGENTS)
    headers["Sec-CH-UA"] = ('"Not_A Brand";v="8", "Chromium";v="126", '
                            '"Google Chrome";v="126"')
    headers["Sec-CH-UA-Mobile"] = "?0"
    headers["Sec-CH-UA-Platform"] = '"Windows"'
    return headers


def _client_accepts_headers(client: httpx.AsyncClient) -> bool:
    try:
        params = inspect.signature(client.get).parameters.values()
    except (TypeError, ValueError):
        return False
    return any(param.kind is inspect.Parameter.VAR_KEYWORD
               or param.name == "headers" for param in params)


async def _request_page(client: httpx.AsyncClient, url: str, *,
                        timeout: float, accept_headers: bool):
    if accept_headers:
        return await client.get(url, timeout=timeout, follow_redirects=True,
                                headers=_browser_headers())
    return await client.get(url, timeout=timeout, follow_redirects=True)


async def check_one(client: httpx.AsyncClient, username: str, base: str,
                    *, timeout: float = 15.0, scan_body: bool = True,
                    meta: dict | None = None,
                    retries: int = 1) -> Hit:
    from . import validation

    url = profile_url(base, username)
    detected = platforms.detect_profiles(url)
    details: dict[str, object] = detected[0] if detected else {}
    platform = str(details.get("platform") or "")
    category = str(details.get("category") or "")
    confidence = int(details.get("confidence") or 0)
    handle = str(details.get("handle") or username)
    if meta:
        if not platform:
            platform = str(meta.get("name") or "")
            if not category:
                category = str(meta.get("category") or "")
            confidence = 70 if meta.get("reliable") else 60
        elif meta.get("reliable") and not confidence:
            confidence = 70
    if not platform:
        platform = platforms.host_label(url)
    final_url = url
    accept_headers = _client_accepts_headers(client)
    try:
        response = await _request_page(client, url, timeout=timeout,
                                       accept_headers=accept_headers)
        attempt = 0
        while (response.status_code in (403, 407, 429, 503)
               and attempt < max(0, retries)):
            attempt += 1
            await asyncio.sleep(0.4 * attempt)
            response = await _request_page(client, url, timeout=timeout,
                                           accept_headers=accept_headers)
    except httpx.HTTPError as exc:
        return Hit(username=username, url=url, platform=platform,
                   category=category, confidence=confidence, handle=handle,
                   error=_error_text(exc), signal="error",
                   detail=f"Request failed: {_error_text(exc)}",
                   final_url=final_url, engine="platform",
                   source_engines=["platform"])
    final_url = str(response.url)
    canonical = utils.canonical_url(final_url) or final_url
    hit = Hit(username=username, url=final_url,
              status=response.status_code, platform=platform,
              category=category, confidence=confidence, handle=handle,
              final_url=final_url, canonical_url=canonical,
              engine="platform", source_engines=["platform"],
              fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
              content_sha256=hashlib.sha256(
                  (response.text or "").encode("utf-8", "replace")).hexdigest())
    status = int(response.status_code)
    body_text = response.text or ""
    body_scan = body_text[:MAX_BODY_SCAN]
    body_lower = body_scan.casefold()
    if status in (401, 403, 407, 429, 999):
        hit.signal = "blocked"
        hit.detail = "Blocked by " + validation.blocked_kind(
            status, body_lower[:8000], "") + "."
        return hit
    if status == 503:
        hit.signal = "error"
        hit.detail = "The page returned HTTP 503 (service unavailable)."
        hit.error = "HTTP 503"
        return hit
    if status != 200:
        hit.signal = "not_found"
        hit.detail = f"The page returned HTTP {status}."
        return hit
    info = parse_page_info(body_scan)
    hit.title = info.title or info.og_title
    hit.description = info.description or info.og_description
    visible = info.visible or ""
    title_lower = (info.title or "").casefold()
    # 1. Bot challenge / CAPTCHA pages that return HTTP 200.
    if validation.is_blocked(status, body_lower[:8000], title_lower,
                             visible=visible, username=username):
        hit.signal = "blocked"
        hit.detail = "Blocked by " + validation.blocked_kind(
            status, body_lower[:8000], title_lower) + "."
        return hit
    # 2. Soft 404 / internal 404 pages that return HTTP 200.  Checked before
    # any metadata or body signal so an echoed handle cannot make it a hit.
    missing_reason = validation.soft_404_reason(
        0, info.title, visible, info.embedded_missing,
        raw_head=body_scan[:6000], username=username)
    # Stray generic error wording in the page head/footer (e.g. a client-side
    # error notice) is not a soft 404 when the page has strong handle-bound
    # profile proof.  Real 404 wording ("user not found", "no such user", ...)
    # is still handled by the softer checks above and stays rejected.
    if (missing_reason and "error page wording in the page head" in missing_reason
            and validation.has_structural_override(body_lower, title_lower,
                                                    username, visible)):
        missing_reason = ""
    if missing_reason:
        hit.signal = "not_found"
        hit.detail = missing_reason
        return hit
    platform_reason = validation.platform_reject_reason(
        final_url, body_scan, info.title or "", visible, username)
    if platform_reason:
        hit.signal = "not_found"
        hit.detail = platform_reason
        return hit
    # 3. Generic login walls, search pages, landing pages and error pages.
    fp_reasons = validation.false_positive_reasons(
        body_lower, title_lower, final_url, username, visible=visible)
    severe = [reason for reason in fp_reasons if reason in (
        "rate limited", "maintenance page", "javascript challenge",
        "error page", "login form", "search results page")]
    # A stray visible "try again"/"something went wrong" notice (help widget,
    # footer, toast template) must not reject a page that otherwise carries
    # strong handle-bound profile proof (title names the handle + structural
    # profile signals).  Login/search/rate-limit/maintenance/challenge guards
    # stay strict.
    if "error page" in severe and validation.has_structural_override(
            body_lower, title_lower, username, visible):
        severe = [reason for reason in severe if reason != "error page"]
    if severe:
        hit.signal = ("blocked" if any(reason in severe for reason in (
            "rate limited", "javascript challenge")) else "not_found")
        hit.detail = "Rejected non-profile page (" + ", ".join(severe) + ")."
        return hit
    soft = [reason for reason in fp_reasons if reason not in severe]
    structure = validation.profile_structure_score(body_lower, visible)
    if soft and not validation.has_structural_override(
            body_lower, title_lower, username, visible):
        hit.signal = "not_found"
        hit.detail = "Rejected non-profile page (" + ", ".join(soft) + ")."
        return hit
    if validation.known_fp_domain(final_url) and structure < 1:
        hit.signal = "not_found"
        hit.detail = ("Generic hosted template without avatar, follower or "
                      "bio evidence; not counted as a profile.")
        return hit
    # 4. Redirects to login/search/utility pages are never profiles.
    if validation.final_url_looks_like_utility(url, final_url, username):
        hit.signal = "not_found"
        hit.detail = "Redirected to a login/search/utility page, not a profile."
        return hit
    requested = urllib.parse.urlsplit(url)
    final = urllib.parse.urlsplit(final_url)
    path_changed = final.path.rstrip("/") != requested.path.rstrip("/")
    redirected = path_changed and _mentions(final.path, username)
    meta_title_text = " ".join(part for part in (
        info.title, info.og_title) if part)
    meta_desc_text = " ".join(part for part in (
        info.description, info.og_description) if part)
    metadata_title_hit = _mentions(meta_title_text, username)
    metadata_desc_hit = _mentions(meta_desc_text, username)
    structured_hit = any(
        handle.casefold() == username.casefold() for handle in info.handles)
    strong_structured_hit = any(
        handle.casefold() == username.casefold()
        for handle in getattr(info, "strong_handles", ()))
    visible_mention = bool(visible and _mentions(visible, username))
    # A canonical link naming the handle is supporting evidence only: some
    # single-page apps (e.g. Twitch) emit a handle-shaped canonical for
    # unregistered handles too, so canonical alone never confirms a profile.
    body_hit = bool(scan_body and visible
                    and validation.body_match_strong(visible, username))
    visible_profile = bool(scan_body and visible
                           and validation.profile_context(visible, username))
    # Next.js/SPA pages often echo the route/query handle in embedded JSON even
    # on an empty/not-found page.  Explicit profile identity keys (login,
    # screen_name, uniqueId, ...) are strong evidence; a generic "username"
    # key alone needs rendered profile content before it can confirm a match.
    structured_evidence = bool(
        strong_structured_hit
        or (structured_hit and (structure >= 1 or visible_profile)))
    # A redirect only becomes a hit when the destination page itself carries
    # content evidence; an app shell that merely echoes the handle in its URL
    # or title (e.g. Garmin Connect) is not a profile.
    if (redirected and not validation.final_url_looks_like_utility(
            url, final_url, username)
            and (structured_evidence or body_hit or visible_profile
                 or ((metadata_title_hit or metadata_desc_hit)
                     and structure >= 1))):
        hit.matched, hit.match = True, "redirect"
        hit.signal = "profile_match"
        hit.detail = "Redirect target is a profile URL with page evidence for the handle."
        _enrich_hit(hit, body_text, username)
        return hit
    # Metadata alone is never enough: an echoed title/description with no
    # rendered profile content or structured identity is an unconfirmed mention.
    if ((metadata_title_hit or metadata_desc_hit)
            and not (structured_evidence or body_hit or visible_profile
                     or structure >= 1)):
        hit.signal = "weak_mention"
        hit.detail = ("Handle only appears in page metadata with no rendered "
                      "profile content (possible echo/template page).")
        return hit
    if metadata_title_hit:
        hit.matched, hit.match = True, "metadata"
        hit.signal = "profile_match"
        hit.detail = "Handle found in page title or og:title."
        _enrich_hit(hit, body_text, username)
        return hit
    if structured_evidence:
        hit.matched, hit.match = True, "structured"
        hit.signal = "profile_match"
        hit.detail = "Handle found in structured page data."
        _enrich_hit(hit, body_text, username)
        return hit
    if metadata_desc_hit:
        hit.matched, hit.match = True, "metadata"
        hit.signal = "profile_match"
        hit.detail = "Handle found in page metadata description."
        _enrich_hit(hit, body_text, username)
        return hit
    if body_hit:
        hit.matched, hit.match = True, "body"
        hit.signal = "profile_match"
        hit.detail = "Handle found in visible profile content."
        _enrich_hit(hit, body_text, username)
        return hit
    # An incidental visible mention (footer/nav) is explicitly not a match.
    if scan_body and visible and _mentions(visible, username):
        hit.signal = "weak_mention"
        hit.detail = ("Username appears only in visible page text without "
                      "profile evidence (incidental mention).")
        return hit
    hit.signal = "not_found"
    hit.detail = "Page loaded but no profile evidence for the handle was found."
    return hit


def _is_transport_reset(context: dict[str, object]) -> bool:
    """True for the harmless Windows proactor socket-reset callback.

    The loop reports a connection reset while closing a pooled socket as an
    unhandled callback error. The site itself is already reported through the
    normal error list; only that specific callback is silenced.
    """
    return (isinstance(context.get("exception"),
                       (ConnectionResetError, ConnectionAbortedError))
            and "connection_lost" in str(context.get("message") or ""))


def _valid_username(username: str) -> str:
    raw = str(username or "").strip()
    if not raw:
        raise ValueError("a username search needs a username")
    # People copy handles as @name from social sites; the at-sign is notation,
    # not part of the account name on any of the checked templates.
    if raw.startswith("@"):
        raw = raw[1:].strip()
        if not raw:
            raise ValueError("a username search needs a username")
    if not _SAFE_NAME.fullmatch(raw):
        raise ValueError("usernames may only contain letters, digits, '.', '_' and '-'")
    return raw


async def _sweep_templates(
    username: str,
    templates: list[str],
    *,
    concurrency: int,
    timeout: float,
    proxies: tuple[str, ...] = (),
    verify_tls: bool = True,
    use_env_proxy: bool = False,
    progress: Callable[[Hit], None] | None = None,
    meta_map: dict[str, dict] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[Hit]:
    proxy = None
    if proxies:
        from .tools_handler import _normalize_proxy_pool

        proxy = _normalize_proxy_pool(proxies)[0]
    limits = httpx.Limits(max_connections=max(2, concurrency),
                          max_keepalive_connections=max(2, concurrency))
    headers = dict(BROWSER_HEADERS)
    headers["User-Agent"] = DEFAULT_USER_AGENT
    semaphore = asyncio.Semaphore(max(1, concurrency))
    # Windows' proactor loop logs a full traceback when a site resets a
    # pooled socket while the client closes it (WinError 10054). The
    # library already reports that site as an error; the closing socket is
    # not news. Ignore just that callback failure and keep every other
    # loop error visible for the surrounding application.
    loop = asyncio.get_running_loop()
    previous_handler = loop.get_exception_handler()

    def _ignore_reset(loop: asyncio.AbstractEventLoop,
                      context: dict[str, object]) -> None:
        if _is_transport_reset(context):
            return
        if previous_handler is not None:
            previous_handler(loop, context)
        else:
            loop.default_exception_handler(context)

    loop.set_exception_handler(_ignore_reset)
    try:
        async with httpx.AsyncClient(transport=transport, proxy=proxy,
                                     verify=utils.ssl_verify(verify_tls),
                                     trust_env=use_env_proxy and proxy is None,
                                     headers=headers, limits=limits,
                                     timeout=timeout) as client:
            async def worker(base: str) -> Hit:
                async with semaphore:
                    meta = (meta_map or {}).get(base)
                    hit = await check_one(client, username, base,
                                          timeout=timeout, meta=meta)
                    if progress:
                        progress(hit)
                    return hit

            hits = await asyncio.gather(*(worker(base) for base in templates))
    finally:
        loop.set_exception_handler(previous_handler)
    return hits


def _hit_from_evidence(evidence) -> Hit:
    """Convert one orchestrator Evidence row into a report Hit."""
    match = ""
    detail = evidence.detail or ""
    if evidence.signal == "profile_match":
        lowered = detail.casefold()
        if "redirect" in lowered or "profile url" in lowered:
            match = "redirect"
        elif "canonical" in lowered:
            match = "canonical"
        elif "structured" in lowered or "json-ld" in lowered:
            match = "structured"
        elif "body" in lowered or "visible" in lowered:
            match = "body"
        else:
            match = "metadata"
    confidence = 0
    if evidence.signal == "profile_match":
        confidence = 92 if match in ("redirect", "canonical", "structured",
                                      "metadata") else 82
    elif evidence.signal == "weak_mention":
        confidence = 45
    return Hit(
        username=str(evidence.query or ""),
        url=str(evidence.url or evidence.final_url or ""),
        status=int(evidence.status or 0),
        title=str(evidence.title or evidence.og_title or ""),
        description=str(evidence.bio or evidence.meta_description
                        or evidence.og_description or ""),
        matched=bool(evidence.signal == "profile_match"),
        match=match,
        error=str(evidence.error or ""),
        platform=str(evidence.platform or ""),
        category=str(evidence.category or ""),
        confidence=confidence,
        handle=str(evidence.handle or evidence.query or ""),
        source=str(evidence.engine or "web"),
        final_url=str(evidence.final_url or ""),
        query=str(getattr(evidence, "query", "") or ""),
        canonical_url=utils.canonical_url(
            str(evidence.final_url or evidence.url or "")) or "",
        signal=str(evidence.signal or ""),
        detail=str(evidence.detail or ""),
        display_name=str(evidence.display_name or ""),
        bio=str(evidence.bio or ""),
        avatar_url=str(evidence.avatar_url or ""),
        has_pfp=getattr(evidence, "has_pfp", None),
        pfp_status=str(getattr(evidence, "pfp_status", "") or ""),
        pfp_reason=str(getattr(evidence, "pfp_reason", "") or ""),
        pfp_width=getattr(evidence, "pfp_width", None),
        pfp_height=getattr(evidence, "pfp_height", None),
        user_id=str(evidence.user_id or ""),
        verified=bool(evidence.verified),
        followers=evidence.followers,
        following=evidence.following,
        join_date=str(getattr(evidence, "join_date", "") or ""),
        location=str(evidence.location or ""),
        external_links=list(evidence.external_links or []),
        emails=list(evidence.emails or []),
        social_handles=dict(evidence.social_handles or {}),
        jsonld=list(evidence.jsonld or []),
        engine=str(evidence.engine or ""),
        source_engines=list(evidence.source_engines or []),
        fetched_at=str(getattr(evidence, "fetched_at", "") or ""),
        content_sha256=str(getattr(evidence, "content_sha256", "") or ""),
    )


async def run(username: str, platforms: Iterable[str] | None = None, *,
              concurrency: int = DEFAULT_CONCURRENCY, timeout: float = 15.0,
              proxies: tuple[str, ...] = (), verify_tls: bool = True,
              use_env_proxy: bool = False,
              progress: Callable[[Hit], None] | None = None,
              web_search: bool | None = None,
              include_catalog: bool | None = None,
              max_pages: int = 10,
              max_results: int = 50,
              use_styxnet: bool = False,
              styxnet_key: str = "",
              styxnet_endpoint: str = "",
              styxnet_engines: int = 35,
              styxnet_scopes: tuple[str, ...] | list[str] | None = None,
              auto_proxies: bool = False,
              categories: Iterable[str] | None = None,
              platform_filter: Iterable[str] | None = None,
              reliable_only: bool = False,
              platform_meta: dict[str, dict] | None = None,
              transport: httpx.AsyncBaseTransport | None = None) -> UsernameReport:
    username = _valid_username(username)
    outcome = UsernameReport(username=username,
                             started=datetime.now(timezone.utc)
                             .isoformat(timespec="seconds"))
    custom_list = platforms is not None
    if custom_list:
        templates = list(platforms or [])
        if not templates:
            raise ValueError("no platform URLs to check")
    else:
        if include_catalog is False:
            templates = []
        elif categories or platform_filter or reliable_only:
            templates = filter_catalog_templates(
                categories=categories, platform_filter=platform_filter,
                reliable_only=reliable_only)
            if not templates:
                raise ValueError(
                    "no platform sources match the selected --platform/"
                    "--category/--reliable-only filters")
        else:
            templates = load_platforms()
    # The shipped list has historical duplicates, and a custom list may too.
    # Checking the same URL twice inflated "checked" and doubled its errors.
    # Canonical profile URLs are used as the dedupe key.
    deduped: list[str] = []
    seen_templates: set[str] = set()
    for base in templates:
        try:
            key = utils.canonical_url(profile_url(base, username)) or base
        except ValueError:
            continue
        if key in seen_templates:
            continue
        seen_templates.add(key)
        deduped.append(base)
    templates = deduped
    meta_map = catalog_metadata() if templates else {}
    if platform_meta:
        meta_map = {**meta_map, **platform_meta}
    hits: list[Hit] = []
    if templates:
        hits = await _sweep_templates(
            username, templates, concurrency=concurrency, timeout=timeout,
            proxies=proxies, verify_tls=verify_tls,
            use_env_proxy=use_env_proxy,
            progress=progress, meta_map=meta_map, transport=transport)

    structured = None
    run_web = (not custom_list) if web_search is None else bool(web_search)
    if run_web:
        from . import orchestrator, styxnet as styxnet_mod

        try:
            structured = await orchestrator.run_username_search(
                username, engines=("duckduckgo", "bing"),
                max_results=max_results, max_pages=max_pages,
                timeout=timeout, proxies=tuple(proxies or ()),
                auto_proxies=auto_proxies, allow_direct=True,
                use_styxnet=use_styxnet,
                styxnet_key=(styxnet_key or (config_styxnet_key()
                                              if use_styxnet else "")),
                styxnet_endpoint=styxnet_endpoint or _styxnet_endpoint(),
                styxnet_engines=int(styxnet_engines),
                styxnet_scopes=tuple(styxnet_scopes
                                     or styxnet_mod.DEFAULT_SCOPES),
                verify_tls=verify_tls, use_env_proxy=use_env_proxy)
        except Exception as exc:
            outcome.failures.append(f"username pipeline: {type(exc).__name__}: {exc}")
            structured = None
        if structured is not None:
            outcome.engines_queried = list(structured.engines_queried)
            outcome.raw_results = int(structured.raw_results)
            outcome.dedup_results = list(structured.dedup_results)
            outcome.pages_fetched = int(structured.pages_fetched)
            outcome.failures.extend(structured.failures)
            outcome.notes.extend(structured.notes)
            outcome.proxy_log.extend(structured.proxy_log)
            evidence_hits = [_hit_from_evidence(row)
                             for row in structured.records]
            for hit in evidence_hits:
                if progress is not None and hit.found:
                    progress(hit)
            hits.extend(evidence_hits)
            # Merge engine evidence with platform checks by canonical URL,
            # preferring a confirmed evidence row over a template check.
            merged: dict[str, Hit] = {}
            for hit in hits:
                key = hit.canonical_url or utils.canonical_url(hit.url) or hit.url
                current = merged.get(key)
                if current is None:
                    merged[key] = hit
                    continue
                current_score = (int(current.found), current.confidence,
                                 len(current.description or ""))
                new_score = (int(hit.found), hit.confidence,
                             len(hit.description or ""))
                if new_score > current_score:
                    merged[key] = hit
            hits = list(merged.values())

    # Best leads first, then a stable order for the rest. Duplicate final
    # addresses (two templates redirecting to one profile) are collapsed.
    ordered = sorted(hits, key=lambda hit: (
        not hit.found, -hit.confidence, hit.platform.casefold(), hit.url))
    seen: set[str] = set()
    for hit in ordered:
        key = utils.canonical_url(hit.url) or hit.url
        if key in seen:
            continue
        seen.add(key)
        outcome.hits.append(hit)
    # Verify pending PFP image URLs for matched profiles (placeholders and
    # missing images are never upgraded; duplicates are fetched once).
    try:
        from . import pfp
        await pfp.verify_hits_pfp(
            outcome.found, timeout=min(float(timeout), 10.0),
            proxies=tuple(proxies or ()), verify_tls=verify_tls,
            use_env_proxy=use_env_proxy, transport=transport)
    except Exception:
        pass
    # Cross-profile correlation and next-step pivots are derived only from
    # matched profiles; no additional network requests are made.
    try:
        from . import correlate
        profile_rows = [{
            "platform": hit.platform,
            "profile_url": hit.url,
            "url": hit.url,
            "handle": hit.handle,
            "display_name": hit.display_name,
            "bio": hit.bio,
            "avatar_url": hit.avatar_url,
            "external_links": list(hit.external_links),
            "emails": list(hit.emails),
            "social_handles": dict(hit.social_handles),
            "signal": hit.signal or hit.match,
            "confidence": hit.confidence,
        } for hit in outcome.found]
        outcome.clusters = correlate.build_clusters(profile_rows)
        outcome.pivots = correlate.suggest_pivots(profile_rows,
                                                  searched_username=username)
    except Exception:
        outcome.clusters = []
        outcome.pivots = []
    outcome.finished = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if structured is None and not custom_list:
        outcome.pages_fetched = len(outcome.hits)
        outcome.raw_results = len(outcome.hits)
    elif structured is not None:
        # Total pages fetched covers both engine result pages and platform
        # template checks performed during this run.
        outcome.pages_fetched = int(structured.pages_fetched) + len(
            [h for h in outcome.hits if h.source == "local"])
        outcome.raw_results = int(structured.raw_results) + len(templates)
    else:
        outcome.pages_fetched = len(outcome.hits)
        outcome.raw_results = len(outcome.hits)
    return outcome


def config_styxnet_key() -> str:
    """Load the saved StyxNet key when the pipeline asks for StyxNet."""
    from . import styxnet
    return styxnet.load_key("")


def _styxnet_endpoint() -> str:
    import os
    from . import styxnet
    return os.environ.get("OMINIS_STYXNET_ENDPOINT", styxnet.DEFAULT_ENDPOINT)


def run_sync(username: str, **kwargs: object) -> UsernameReport:
    return asyncio.run(run(username, **kwargs))  # type: ignore[arg-type]


def _hit_columns() -> list[str]:
    return ["username", "url", "status", "title", "description", "matched",
            "match", "error", "platform", "category", "confidence", "handle",
            "source", "final_url", "canonical_url", "signal", "detail",
            "display_name", "bio", "avatar_url", "user_id", "verified",
            "followers", "following", "join_date", "location",
            "external_links", "emails", "social_handles", "engine",
            "source_engines", "fetched_at", "content_sha256",
            "has_pfp", "pfp_status", "pfp_reason", "pfp_width", "pfp_height"]


def _hit_payload(hit: Hit) -> dict[str, object]:
    row = asdict(hit)
    row["query"] = row.get("query") or hit.query or hit.username
    row["signal"] = hit.signal or ("profile_match" if hit.found else
                                   ("error" if hit.error else "not_found"))
    if not row.get("engine"):
        row["engine"] = hit.engine or hit.source or "platform"
    if not row.get("source_engines"):
        row["source_engines"] = [row["engine"]]
    if not row.get("final_url"):
        row["final_url"] = hit.final_url or hit.url
    return row


def _hit_row(hit: Hit) -> dict[str, object]:
    row = _hit_payload(hit)
    for key in ("external_links", "emails", "social_handles", "jsonld",
                "source_engines"):
        value = row.get(key)
        if isinstance(value, (list, dict)):
            row[key] = json.dumps(value, ensure_ascii=False)
    return row


def _write_html(outcome: UsernameReport) -> str:
    import html as _html

    esc = lambda value: _html.escape(str(value if value is not None else ""))

    def safe_href(value: object) -> str:
        url = str(value or "").strip()
        return url if url.lower().startswith(("http://", "https://")) else ""

    counts = outcome.signal_counts()
    cards = "".join(
        f"<div class='card'><div class='num'>{esc(value)}</div>"
        f"<div class='lbl'>{esc(key)}</div></div>"
        for key, value in counts.items())
    rows = []
    for hit in outcome.found:
        details = []
        for label, value in (
                ("Followers", hit.followers), ("Following", hit.following),
                ("Joined", hit.join_date), ("Location", hit.location),
                ("User ID", hit.user_id), ("Verified", "yes" if hit.verified else ""),
                ("Links", ", ".join(hit.external_links)),
                ("Emails", ", ".join(hit.emails)),
                ("PFP", f"{hit.pfp_status} - {hit.pfp_reason}" if hit.pfp_status else ""),
                ("Fetched at", hit.fetched_at),
                ("Content SHA-256", hit.content_sha256)):
            if value not in (None, "", False, []):
                details.append(f"{label}: {value}")
        href = safe_href(hit.url)
        link_html = (f"<a href='{esc(href)}' rel='noopener noreferrer'>{esc(hit.url)}</a>"
                     if href else esc(hit.url))
        rows.append(
            "<tr>"
            f"<td>{link_html}</td>"
            f"<td>{esc(hit.platform)}</td><td>{esc(hit.category)}</td>"
            f"<td>{esc(hit.handle)}</td><td>{esc(hit.display_name)}</td>"
            f"<td>{esc(hit.bio)}</td><td>{esc(hit.title)}</td>"
            f"<td>{esc('; '.join(details))}</td>"
            f"<td>{esc(STATE_LABELS.get(hit.match, hit.match))}</td>"
            f"<td>{esc(hit.confidence)}</td></tr>")
    cluster_html = ""
    if outcome.clusters:
        cluster_rows = []
        for cluster in outcome.clusters:
            members = ", ".join(
                (f"<a href='{esc(safe_href(item.get('profile_url')))}' "
                 f"rel='noopener noreferrer'>{esc(item.get('platform') or item.get('profile_url'))}</a>"
                 if safe_href(item.get("profile_url"))
                 else esc(item.get("platform") or item.get("profile_url") or ""))
                for item in cluster.get("profiles", []))
            reasons = ", ".join(
                f"{esc(reason.get('kind'))}: {esc(reason.get('value'))}"
                for reason in cluster.get("reasons", []))
            cluster_rows.append(
                "<tr>"
                f"<td>{esc(cluster.get('cluster_id'))}</td>"
                f"<td>{esc(cluster.get('size'))}</td>"
                f"<td>{esc(cluster.get('confidence'))}</td>"
                f"<td>{members}</td><td>{reasons}</td></tr>")
        cluster_html = (
            "<h2>Identity clusters</h2>"
            "<table><thead><tr><th>#</th><th>Profiles</th><th>Confidence</th>"
            "<th>Members</th><th>Shared evidence</th></tr></thead><tbody>"
            + "".join(cluster_rows) + "</tbody></table>")
    pivot_html = ""
    if outcome.pivots:
        pivot_rows = "".join(
            "<tr>"
            f"<td>{esc(pivot.get('kind'))}</td>"
            f"<td>{esc(pivot.get('value'))}</td>"
            f"<td>{esc(pivot.get('platform'))}</td>"
            f"<td>{esc(pivot.get('source_profile'))}</td></tr>"
            for pivot in outcome.pivots)
        pivot_html = (
            "<h2>Suggested pivots</h2>"
            "<table><thead><tr><th>Kind</th><th>Value</th><th>Platform</th>"
            "<th>Source profile</th></tr></thead><tbody>"
            + pivot_rows + "</tbody></table>")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Ominis Identity Verification Engine - {esc(outcome.username)}</title>
<style>
body{{font-family:system-ui,Segoe UI,Arial,sans-serif;background:#0d1117;color:#e6edf3;margin:0;padding:26px}}
h1{{margin:0 0 4px}} h2{{margin:22px 0 6px}} .muted{{color:#8b949e}}
.cards{{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0}}
.card{{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:10px 14px;min-width:110px}}
.num{{font-size:21px;font-weight:700}} .lbl{{font-size:11px;color:#8b949e;text-transform:uppercase}}
table{{width:100%;border-collapse:collapse;margin-top:10px;font-size:13px}}
th,td{{border:1px solid #30363d;padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:#161b22}} a{{color:#58a6ff}}
</style></head><body>
<h1>Ominis Identity Verification Engine: {esc(outcome.username)}</h1>
<p class="muted">Generated {esc(outcome.started)} - checked {len(outcome.hits)} - found {len(outcome.found)}</p>
<div class="cards">{cards}</div>
<table><thead><tr><th>URL</th><th>Platform</th><th>Category</th><th>Handle</th>
<th>Display name</th><th>Bio</th><th>Title</th><th>Profile metadata</th><th>Matched on</th><th>Confidence</th></tr></thead>
<tbody>{''.join(rows) or '<tr><td colspan="10">No matches</td></tr>'}</tbody></table>
{cluster_html}
{pivot_html}
<p class="muted">Generated by Ominis Identity Verification Engine. Snippets are not evidence; every row was fetched and inspected.</p>
</body></html>
"""


def write(outcome: UsernameReport, out_dir: str | Path = "Results",
          formats: tuple[str, ...] | list[str] = ("txt", "json"),
          include_all: bool = False) -> dict[str, str]:
    if not formats:
        return {}
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    stem = report.results_path(directory, f"username-{outcome.username}", "")
    written: dict[str, str] = {}
    detections = outcome.detections()
    summary = outcome.summary()
    for name in formats:
        # ``with_suffix`` would replace the dot in a username such as
        # ``john.doe`` instead of adding the extension.
        path = stem.with_name(f"{stem.name}.{name}")
        if name == "json":
            payload: dict[str, object] = {
                "tool": "ominis",
                "schema": "ominis.username_search/2",
                "username": outcome.username,
                "query": outcome.username,
                "started": outcome.started,
                "finished": outcome.finished,
                "found": len(outcome.found),
                "checked": len(outcome.hits),
                "summary": summary,
                "detections": detections,
                "profiles": [_hit_payload(hit) for hit in outcome.found],
                "records": [_hit_payload(hit) for hit in outcome.found],
                "results": [_hit_payload(hit) for hit in outcome.found],
                "errors": [_hit_payload(hit) for hit in outcome.errors],
                "clusters": list(outcome.clusters),
                "pivots": list(outcome.pivots),
                "failures": list(outcome.failures),
                "notes": list(outcome.notes),
                "engines_queried": list(outcome.engines_queried),
                "proxy_log": list(outcome.proxy_log),
            }
            if include_all:
                payload["hits"] = [_hit_payload(hit) for hit in outcome.hits]
                payload["rows"] = [_hit_payload(hit) for hit in outcome.hits]
            path.write_text(json.dumps(payload, indent=2, ensure_ascii=False),
                            encoding="utf-8")
        elif name == "jsonl":
            lines = [json.dumps({"type": "summary", **summary},
                                ensure_ascii=False)]
            for hit in outcome.hits:
                if include_all or hit.found:
                    lines.append(json.dumps({"type": "record",
                                             **_hit_payload(hit)},
                                            ensure_ascii=False))
            if outcome.clusters:
                lines.append(json.dumps({"type": "clusters",
                                         "clusters": list(outcome.clusters)},
                                        ensure_ascii=False))
            if outcome.pivots:
                lines.append(json.dumps({"type": "pivots",
                                         "pivots": list(outcome.pivots)},
                                        ensure_ascii=False))
            for failure in outcome.failures:
                lines.append(json.dumps({"type": "failure",
                                         "detail": failure},
                                        ensure_ascii=False))
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        elif name == "csv":
            columns = _hit_columns()
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=columns,
                                        extrasaction="ignore")
                writer.writeheader()
                for hit in outcome.hits:
                    writer.writerow(_hit_row(hit))
        elif name == "md":
            lines = [f"# Username search: `{outcome.username}`", "",
                     f"_{outcome.started}_", "",
                     f"Checked **{len(outcome.hits)}** platforms, "
                     f"found **{len(outcome.found)}** profiles. "
                     f"Query `{outcome.username}`; engines queried: "
                     f"**{summary['total_engines_queried']}**; raw results: "
                     f"**{summary['total_raw_results']}**; deduplicated: "
                     f"**{summary['total_deduplicated_results']}**; "
                     f"pages fetched: **{summary['total_pages_fetched']}**.", ""]
            if detections["leads"]:
                lines += ["## Detections", ""]
                for signal, count in detections["matched_signals"].items():
                    lines.append(
                        f"- {STATE_LABELS.get(signal, signal)}: **{count}**")
                for category, count in detections["categories"].items():
                    lines.append(f"- Category `{category}`: **{count}**")
                if detections["handles"]:
                    lines.append("- Handles: " + ", ".join(
                        f"`{handle}`" for handle in detections["handles"]))
                lines.append(f"- Matched leads: **{detections['verified']}** "
                             f"of {detections['leads']}")
                lines.append("")
            if outcome.clusters:
                lines += ["## Identity clusters", ""]
                for cluster in outcome.clusters:
                    members = ", ".join(
                        f"[{item.get('platform') or item.get('profile_url')}]"
                        f"({item.get('profile_url')})"
                        for item in cluster.get("profiles", []))
                    reasons = ", ".join(
                        f"{reason.get('kind')}: `{reason.get('value')}`"
                        for reason in cluster.get("reasons", []))
                    lines.append(
                        f"- Cluster {cluster.get('cluster_id')} "
                        f"(confidence {cluster.get('confidence')}, "
                        f"{cluster.get('size')} profiles): {members} - "
                        f"shared {reasons}")
                lines.append("")
            if outcome.pivots:
                lines += ["## Suggested pivots", ""]
                for pivot in outcome.pivots:
                    lines.append(
                        f"- {pivot.get('kind')}: `{pivot.get('value')}` "
                        f"(from {pivot.get('platform')}: "
                        f"{pivot.get('source_profile')})")
                lines.append("")
            for hit in outcome.found:
                label = hit.platform or hit.url
                if hit.category:
                    label += f" ({hit.category})"
                detail = []
                if hit.handle:
                    detail.append(f"`{hit.handle}`")
                if hit.confidence:
                    detail.append(f"confidence {hit.confidence}")
                if hit.match:
                    detail.append(STATE_LABELS.get(hit.match, hit.match))
                suffix = f" - {', '.join(detail)}" if detail else ""
                lines.append(f"- [{hit.title or label}]({hit.url}) - "
                             f"{hit.status}{suffix}")
                if hit.signal:
                    lines.append(f"  - signal: `{hit.signal}`"
                                 + (f" - {hit.detail}" if hit.detail else ""))
                for name_label, value in (
                        ("Display name", hit.display_name), ("Bio", hit.bio),
                        ("Avatar", hit.avatar_url), ("User ID", hit.user_id),
                        ("Followers", hit.followers),
                        ("Following", hit.following),
                        ("Joined", hit.join_date),
                        ("Location", hit.location),
                        ("External links", ", ".join(hit.external_links) if hit.external_links else ""),
                        ("Emails", ", ".join(hit.emails) if hit.emails else ""),
                        ("PFP status", hit.pfp_status),
                        ("PFP reason", hit.pfp_reason),
                        ("PFP dimensions", f"{hit.pfp_width}x{hit.pfp_height}" if hit.pfp_width and hit.pfp_height else ""),
                        ("Fetched at", hit.fetched_at),
                        ("Content SHA-256", hit.content_sha256)):
                    if value not in (None, "", False, []):
                        lines.append(f"  - {name_label}: {value}")
            if include_all:
                lines += ["", "## All checked", "",
                          "| Platform | Status | URL | Result |", "--- | --- | --- | ---"]
                for hit in outcome.hits:
                    result = "found" if hit.found else (
                        hit.error.split(":", 1)[0] if hit.error else "no match")
                    lines.append(f"| {hit.platform or '-'} | {hit.status or '-'} "
                                 f"| <{hit.url}> | {result} |")
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        elif name == "html":
            path.write_text(_write_html(outcome), encoding="utf-8")
        else:
            lines = [f"Username: {outcome.username}",
                     f"Query: {outcome.username}",
                     f"Started: {outcome.started}",
                     f"Finished: {outcome.finished}",
                     f"Engines queried: {summary['total_engines_queried']}"
                     + (f" ({', '.join(outcome.engines_queried)})" if outcome.engines_queried else ""),
                     f"Raw results: {summary['total_raw_results']}",
                     f"Deduplicated results: {summary['total_deduplicated_results']}",
                     f"Pages fetched: {summary['total_pages_fetched']}",
                     "Signals: " + ", ".join(
                         f"{key}={value}" for key, value in outcome.signal_counts().items()),
                     "=" * 78]
            if outcome.notes:
                lines.append("Notes: " + " | ".join(outcome.notes))
            if outcome.failures:
                lines.append(f"Failures: {len(outcome.failures)}")
                for failure in outcome.failures:
                    lines.append(f"  - {failure}")
            if outcome.clusters:
                lines += ["", "Identity clusters", "=" * 78]
                for cluster in outcome.clusters:
                    lines.append(
                        f"Cluster {cluster.get('cluster_id')}: "
                        f"{cluster.get('size')} profiles, "
                        f"confidence {cluster.get('confidence')}")
                    for reason in cluster.get("reasons", []):
                        lines.append(
                            f"  shared {reason.get('kind')}: {reason.get('value')}")
                    for item in cluster.get("profiles", []):
                        lines.append(
                            f"  - {item.get('platform')}: {item.get('profile_url')}")
            if outcome.pivots:
                lines += ["", "Suggested pivots", "=" * 78]
                for pivot in outcome.pivots:
                    lines.append(
                        f"{pivot.get('kind')}: {pivot.get('value')} "
                        f"({pivot.get('platform')})")
            for hit in outcome.found:
                lines += [f"URL: {hit.url}", f"Status: {hit.status}"]
                if hit.platform:
                    lines.append(f"Platform: {hit.platform}"
                                 + (f" ({hit.category})" if hit.category else ""))
                if hit.handle:
                    lines.append(f"Handle: {hit.handle}")
                if hit.confidence:
                    lines.append(f"Confidence: {hit.confidence}")
                if hit.title:
                    lines.append(f"Title: {hit.title}")
                if hit.description:
                    lines.append(f"Description: {hit.description}")
                if hit.display_name:
                    lines.append(f"Display name: {hit.display_name}")
                if hit.bio:
                    lines.append(f"Bio: {hit.bio}")
                if hit.avatar_url:
                    lines.append(f"Avatar: {hit.avatar_url}")
                if hit.user_id:
                    lines.append(f"User ID: {hit.user_id}")
                if hit.followers is not None:
                    lines.append(f"Followers: {hit.followers}")
                if hit.following is not None:
                    lines.append(f"Following: {hit.following}")
                if hit.join_date:
                    lines.append(f"Joined: {hit.join_date}")
                if hit.location:
                    lines.append(f"Location: {hit.location}")
                if hit.external_links:
                    lines.append("External links: " + ", ".join(hit.external_links))
                if hit.signal:
                    lines.append(f"Signal: {hit.signal}")
                if hit.detail:
                    lines.append(f"Detail: {hit.detail}")
                if hit.pfp_status:
                    lines.append(f"PFP status: {hit.pfp_status}")
                if hit.pfp_reason:
                    lines.append(f"PFP reason: {hit.pfp_reason}")
                if hit.pfp_width and hit.pfp_height:
                    lines.append(f"PFP dimensions: {hit.pfp_width}x{hit.pfp_height}")
                if hit.fetched_at:
                    lines.append(f"Fetched at: {hit.fetched_at}")
                if hit.content_sha256:
                    lines.append(f"Content SHA-256: {hit.content_sha256}")
                if hit.match:
                    lines.append("Matched on: "
                                 f"{STATE_LABELS.get(hit.match, hit.match)}")
                lines.append("-" * 78)
            if detections["leads"]:
                lines += ["", "Detections", "=" * 78]
                for signal, count in detections["matched_signals"].items():
                    lines.append(
                        f"{STATE_LABELS.get(signal, signal)} x{count}")
                for category, count in detections["categories"].items():
                    lines.append(f"Category {category}: {count}")
                if detections["handles"]:
                    lines.append("Handles: "
                                 + ", ".join(detections["handles"]))
                lines.append(f"Matched leads: {detections['verified']} of "
                             f"{detections['leads']}")
            lines += ["", f"Found {len(outcome.found)} of {len(outcome.hits)} platforms."]
            if include_all:
                lines += ["", "All checked", "=" * 78]
                for hit in outcome.hits:
                    result = "found" if hit.found else (
                        f"error: {hit.error}" if hit.error else "no match")
                    lines.append(f"{hit.url} - HTTP {hit.status or 'no response'} - "
                                 f"{result}")
            if outcome.errors:
                lines.append(f"Errors: {len(outcome.errors)}")
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written[name] = str(path)
    return written


def settings_proxies(settings: config.Settings) -> tuple[str, ...]:
    return settings.proxies
