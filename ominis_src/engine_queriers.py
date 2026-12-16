"""Per-engine query implementations for the username search pipeline.

Each engine is queried through its own parser and returns the same
normalized record shape::

    {"title": str, "url": str, "snippet": str, "engine": str}

Engine failures are raised as :class:`EngineError` and logged by the caller;
one broken engine never aborts the remaining engines.  Requests use realistic
browser headers with a rotated User-Agent, bounded retries for transient
errors (default 2) and exponential backoff for HTTP 429/503.  Other 4xx
responses are not retried.
"""

from __future__ import annotations

import asyncio
import logging
import random
import re
import time
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Iterable

import httpx

from . import styxnet, utils

logger = logging.getLogger(__name__)

ENGINE_NAMES = ("duckduckgo", "bing", "styxnet")
DEFAULT_ENGINES = ("duckduckgo", "bing")
MAX_ENGINE_RETRIES = 2
MAX_REDIRECTS = 5

USER_AGENTS = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64; rv:127.0) Gecko/20100101 Firefox/127.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) "
    "Gecko/20100101 Firefox/128.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.5 Safari/605.1.15",
)

EVASION_HEADERS = (
    {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,"
                  "image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
    },
    {
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.8",
        "Cache-Control": "no-cache",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
    },
)


class EngineError(RuntimeError):
    """An engine failed, timed out, was blocked or changed its layout."""


@dataclass
class EngineBatch:
    """Aggregated output from querying one or more engines."""

    records: list[dict[str, str]] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    engines_queried: list[str] = field(default_factory=list)
    raw_counts: dict[str, int] = field(default_factory=dict)
    engine_errors: dict[str, str] = field(default_factory=dict)

    @property
    def raw_results(self) -> int:
        return sum(self.raw_counts.values())

    @property
    def failed_engines(self) -> list[str]:
        return [name for name, _ in self.engine_errors.items()]


def _browser_headers() -> dict[str, str]:
    headers = dict(random.choice(EVASION_HEADERS))
    headers["User-Agent"] = random.choice(USER_AGENTS)
    headers["Sec-CH-UA"] = ('"Not_A Brand";v="8", "Chromium";v="126", '
                            '"Google Chrome";v="126"')
    headers["Sec-CH-UA-Mobile"] = "?0"
    headers["Sec-CH-UA-Platform"] = '"Windows"'
    return headers


def _clean_record(item: Any, *, engine: str) -> dict[str, str] | None:
    if not isinstance(item, dict):
        return None
    url = item.get("url") or item.get("link") or item.get("profile_url") or ""
    if not isinstance(url, str):
        return None
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        return None
    title = utils.clean_text(item.get("title") or item.get("name") or url)
    snippet = utils.clean_text(
        item.get("snippet") or item.get("description")
        or item.get("meta_description") or "")
    return {"title": title[:400], "url": url[:2000],
            "snippet": snippet[:1200], "engine": engine}


# ── DuckDuckGo ───────────────────────────────────────────────────────────
_DDG_NO_RESULTS = ("no results found", "no results.", "no results for",
                   "no results match", "did not match any documents")
_BING_NO_RESULTS = ("there are no results", "no results found",
                    "no results for", "we didn't find any results",
                    "b_no")


def parse_duckduckgo(html: str) -> list[dict[str, str]]:
    """Parse a DuckDuckGo HTML result page into normalized records.

    Handles ``/l/?uddg=`` redirect wrappers and raises :class:`EngineError`
    when the layout changes and no result blocks can be found.
    """
    from bs4 import BeautifulSoup

    text = str(html or "")
    if not text.strip():
        raise EngineError("DuckDuckGo returned an empty response")
    soup = BeautifulSoup(text, "html.parser")
    results: list[dict[str, str]] = []
    blocks = soup.select(".result")
    for block in blocks:
        link = block.find("a", class_="result__a") or block.find(
            "a", href=True)
        if not link:
            continue
        href = utils.unwrap_duckduckgo_url(str(link.get("href") or ""))
        if not href.startswith("http") or utils.host_matches(
                href, "duckduckgo.com"):
            continue
        title = utils.clean_text(link.get_text(" ", strip=True)) or href
        snippet_node = block.select_one(".result__snippet")
        snippet = (utils.clean_text(snippet_node.get_text(" ", strip=True))
                   if snippet_node else "")
        record = _clean_record({"title": title, "url": href,
                                "snippet": snippet}, engine="duckduckgo")
        if record:
            results.append(record)
    if results:
        return results
    lowered = text.casefold()
    if any(marker in lowered for marker in _DDG_NO_RESULTS):
        return []
    raise EngineError(
        "DuckDuckGo layout changed: no result blocks could be parsed "
        f"(HTTP page length {len(text)})")


# ── Bing ─────────────────────────────────────────────────────────────────
def parse_bing(html: str) -> list[dict[str, str]]:
    """Parse a Bing result list into normalized records.

    Handles ``bing.com/ck/a`` redirect wrappers.  Raises :class:`EngineError`
    when the page does not contain recognisable result markup.
    """
    from bs4 import BeautifulSoup

    text = str(html or "")
    if not text.strip():
        raise EngineError("Bing returned an empty response")
    soup = BeautifulSoup(text, "html.parser")
    results: list[dict[str, str]] = []
    for block in soup.select(".b_algo"):
        heading = block.find("h2")
        link = block.find("a", href=True)
        if not heading or not link:
            continue
        href = utils.unwrap_bing_url(str(link.get("href") or ""))
        if not href.startswith("http") or utils.host_matches(href, "bing.com"):
            continue
        title = utils.clean_text(heading.get_text(" ", strip=True)) or href
        snippet_node = block.select_one(".b_caption p") or block.find("p")
        snippet = (utils.clean_text(snippet_node.get_text(" ", strip=True))
                   if snippet_node else "")
        record = _clean_record({"title": title, "url": href,
                                "snippet": snippet}, engine="bing")
        if record:
            results.append(record)
    if results:
        return results
    lowered = text.casefold()
    if any(marker in lowered for marker in _BING_NO_RESULTS):
        return []
    if "b_results" in lowered or "b_algo" in lowered:
        raise EngineError("Bing layout changed: result container found but "
                          "no result blocks parsed")
    raise EngineError("Bing layout changed: no result list markup found "
                      f"(HTTP page length {len(text)})")


def bing_next_page(html: str, base_url: str = "https://www.bing.com/") -> str:
    """Return the next-page URL advertised by Bing's pagination markup."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(str(html or ""), "html.parser")
    node = (soup.select_one("a.sb_pagN") or soup.select_one(
        "a[title='Next page']") or soup.select_one("a[aria-label='Next page']"))
    if node and node.get("href"):
        href = str(node["href"]).strip()
        if href:
            return urllib.parse.urljoin(base_url, href)
    match = re.search(
        r'<a[^>]+class="[^"]*sb_pagN[^"]*"[^>]+href="([^"]+)"', str(html or ""))
    if match:
        return urllib.parse.urljoin(base_url, match.group(1))
    return ""


def duckduckgo_next_page(html: str,
                         base_url: str = "https://html.duckduckgo.com/html/") -> str:
    """Return the next-page URL from DuckDuckGo's pagination form."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(str(html or ""), "html.parser")
    form = soup.select_one("form.nav-link") or soup.select_one(
        "input[name='s']")
    if form is not None:
        if getattr(form, "name", "") == "input":
            value = form.get("value") or ""
            if value:
                return urllib.parse.urljoin(base_url, "/html/?q=&s=" + str(value))
        else:
            inputs = {i.get("name"): i.get("value") for i in
                      form.find_all("input") if i.get("name")}
            if inputs.get("s") not in (None, ""):
                return base_url.rstrip("/") + "/?" + urllib.parse.urlencode(inputs)
    match = re.search(r'name="s"[^>]*value="([0-9]+)"', str(html or ""))
    if match and match.group(1) not in ("0", ""):
        return base_url + "?q=&s=" + match.group(1)
    return ""


# ── StyxNet ──────────────────────────────────────────────────────────────
def parse_styxnet(payload: Any) -> list[dict[str, str]]:
    """Consume the StyxNet JSON response schema directly."""
    if isinstance(payload, dict):
        has_schema = ("results" in payload or "username_results" in payload)
        if not has_schema:
            raise EngineError("StyxNet response missing results schema")
        items: list[Any] = []
        for key in ("results", "username_results"):
            value = payload.get(key)
            if isinstance(value, list):
                items.extend(value)
            elif value is not None and not isinstance(value, list):
                raise EngineError(f"StyxNet response field {key!r} is malformed")
    elif isinstance(payload, list):
        items = payload
    else:
        raise EngineError("StyxNet returned an unexpected response type")
    results: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in items:
        record = _clean_record(item, engine="styxnet")
        if not record:
            continue
        key = record["url"]
        if key in seen:
            continue
        seen.add(key)
        results.append(record)
    return results


# ── Request helpers / rate limiting ──────────────────────────────────────
class EngineRateLimiter:
    """Per-engine request pacing with exponential backoff on 429/503."""

    def __init__(self, min_interval: float = 0.75,
                 max_interval: float = 30.0) -> None:
        self.min_interval = max(0.0, float(min_interval))
        self.max_interval = max(0.0, float(max_interval))
        self._next_allowed: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def _lock(self, engine: str) -> asyncio.Lock:
        if engine not in self._locks:
            self._locks[engine] = asyncio.Lock()
        return self._locks[engine]

    async def acquire(self, engine: str) -> None:
        async with self._lock(engine):
            now = time.monotonic()
            delay = self._next_allowed.get(engine, now) - now
            if delay > 0:
                await asyncio.sleep(delay)
            self._next_allowed[engine] = time.monotonic() + self.min_interval

    def backoff(self, engine: str, attempt: int = 0,
                retry_after: float | None = None) -> float:
        """Record a 429/503 penalty and return the delay in seconds."""
        base = 1.5 * (2 ** max(0, int(attempt)))
        delay = float(retry_after) if retry_after is not None else base
        delay = max(0.25, min(self.max_interval, delay))
        now = time.monotonic()
        self._next_allowed[engine] = max(
            self._next_allowed.get(engine, now), now + delay)
        return delay


_DEFAULT_LIMITER = EngineRateLimiter()


def _retry_after(response: httpx.Response, attempt: int) -> float:
    raw = response.headers.get("retry-after", "")
    try:
        return max(0.25, min(30.0, float(raw)))
    except (TypeError, ValueError):
        return min(30.0, 1.5 * (2 ** attempt))


async def _fetch_text(
    url: str,
    *,
    engine: str,
    timeout: float = 15.0,
    proxies: tuple[str, ...] = (),
    verify_tls: bool = True,
    use_env_proxy: bool = False,
    proxy_manager: Any = None,
    limiter: EngineRateLimiter | None = None,
    fetch: Callable[..., Awaitable[str]] | None = None,
    retries: int = MAX_ENGINE_RETRIES,
) -> str:
    """Fetch a search-engine page with pacing, retries and proxy rotation."""
    limiter = limiter or _DEFAULT_LIMITER
    if fetch is not None:
        await limiter.acquire(engine)
        return await fetch(url)

    attempts = max(1, int(retries) + 1)
    last_error = ""
    previous_proxy: str | None = None
    direct_fallback_used = False
    for attempt in range(attempts):
        await limiter.acquire(engine)
        proxy = None
        if proxy_manager is not None:
            if direct_fallback_used or (attempt >= 2
                                        and proxy_manager.allow_direct):
                # Retried once on a different proxy above; direct fallback is
                # only used when the operation explicitly allows it.
                proxy = None
                direct_fallback_used = True
            else:
                proxy = proxy_manager.next_proxy(exclude=previous_proxy)
                if proxy is None and proxy_manager.allow_direct and attempt > 0:
                    direct_fallback_used = True
            if proxy is not None:
                previous_proxy = proxy
            proxy_manager.log_use(
                proxy, f"engine:{engine}" + (":direct-fallback"
                                             if proxy is None and attempt > 0
                                             and direct_fallback_used else ""))
        elif proxies:
            from .tools_handler import _normalize_proxy_pool
            proxy = _normalize_proxy_pool(proxies)[0]
        headers = _browser_headers()
        client_kwargs: dict[str, Any] = {
            "headers": headers,
            "timeout": timeout,
            "follow_redirects": True,
            "verify": utils.ssl_verify(verify_tls),
            "trust_env": use_env_proxy and proxy is None,
            "limits": httpx.Limits(max_connections=6,
                                   max_keepalive_connections=4),
        }
        if proxy:
            client_kwargs["proxy"] = proxy
        try:
            async with httpx.AsyncClient(**client_kwargs) as client:
                response = await client.get(url, headers=headers)
            status = int(response.status_code)
            if status in (429, 503):
                delay = limiter.backoff(engine, attempt,
                                        _retry_after(response, attempt))
                last_error = f"HTTP {status}"
                logger.warning("engine %s rate limited (HTTP %s) - backing "
                               "off %.1fs", engine, status, delay)
                if proxy is not None and proxy_manager is not None:
                    proxy_manager.mark_failed(proxy, f"HTTP {status}")
                if attempt + 1 < attempts:
                    await asyncio.sleep(delay)
                    continue
                raise EngineError(f"{engine} rate limited (HTTP {status})")
            if 400 <= status < 500:
                # Other 4xx responses are never retried.
                raise EngineError(f"{engine} returned HTTP {status}")
            if status >= 500:
                last_error = f"HTTP {status}"
                if proxy is not None and proxy_manager is not None:
                    proxy_manager.mark_failed(proxy, f"HTTP {status}")
                if attempt + 1 < attempts:
                    await asyncio.sleep(min(8.0, 1.2 * (2 ** attempt)))
                    continue
                raise EngineError(f"{engine} returned HTTP {status}")
            return response.text
        except EngineError:
            raise
        except httpx.HTTPError as exc:
            last_error = f"{type(exc).__name__}: {str(exc).strip() or 'no response'}"
            if proxy is not None and proxy_manager is not None:
                proxy_manager.mark_failed(proxy, type(exc).__name__)
            if attempt + 1 < attempts:
                await asyncio.sleep(min(6.0, 0.8 * (2 ** attempt)))
                continue
            raise EngineError(f"{engine} request failed: {last_error}") from None
        except Exception as exc:  # pragma: no cover - defensive
            last_error = f"{type(exc).__name__}: {exc}"
            break
    raise EngineError(f"{engine} request failed: {last_error or 'unknown error'}")


async def query_duckduckgo(
    query: str,
    *,
    page: int = 1,
    timeout: float = 15.0,
    proxies: tuple[str, ...] = (),
    verify_tls: bool = True,
    use_env_proxy: bool = False,
    proxy_manager: Any = None,
    limiter: EngineRateLimiter | None = None,
    fetch: Callable[..., Awaitable[str]] | None = None,
    retries: int = MAX_ENGINE_RETRIES,
) -> list[dict[str, str]]:
    """Query DuckDuckGo's HTML endpoint and return normalized records."""
    from . import engines as legacy_engines

    offset = max(0, (max(1, int(page)) - 1) * 10)
    url = legacy_engines.duckduckgo_url(query, offset)
    html = await _fetch_text(
        url, engine="duckduckgo", timeout=timeout, proxies=proxies,
        verify_tls=verify_tls, use_env_proxy=use_env_proxy,
        proxy_manager=proxy_manager, limiter=limiter, fetch=fetch,
        retries=retries)
    return parse_duckduckgo(html)


async def query_bing(
    query: str,
    *,
    page: int = 1,
    timeout: float = 15.0,
    proxies: tuple[str, ...] = (),
    verify_tls: bool = True,
    use_env_proxy: bool = False,
    proxy_manager: Any = None,
    limiter: EngineRateLimiter | None = None,
    fetch: Callable[..., Awaitable[str]] | None = None,
    retries: int = MAX_ENGINE_RETRIES,
) -> list[dict[str, str]]:
    """Query Bing and return normalized records."""
    from . import engines as legacy_engines

    offset = max(0, (max(1, int(page)) - 1) * 10) + 1
    url = legacy_engines.bing_url(query, offset)
    html = await _fetch_text(
        url, engine="bing", timeout=timeout, proxies=proxies,
        verify_tls=verify_tls, use_env_proxy=use_env_proxy,
        proxy_manager=proxy_manager, limiter=limiter, fetch=fetch,
        retries=retries)
    return parse_bing(html)


async def query_styxnet(
    query: str,
    *,
    key: str = "",
    endpoint: str = styxnet.DEFAULT_ENDPOINT,
    max_engines: int = 35,
    res_limit: int = 50,
    scopes: tuple[str, ...] | list[str] = styxnet.DEFAULT_SCOPES,
    timeout: float = 120.0,
    use_env_proxy: bool = False,
    search_func: Callable[..., Any] | None = None,
) -> list[dict[str, str]]:
    """Query StyxNet and normalize its JSON schema directly."""
    runner = search_func or styxnet.search
    try:
        answer = await asyncio.to_thread(
            runner, query, key=key, endpoint=endpoint,
            max_engines=max_engines, res_limit=res_limit, scopes=scopes,
            timeout=timeout, use_env_proxy=use_env_proxy)
    except styxnet.StyxNetError as exc:
        raise EngineError(f"styxnet: {exc}") from None
    except Exception as exc:
        raise EngineError(f"styxnet: {type(exc).__name__}: {exc}") from None
    if isinstance(answer, dict):
        return parse_styxnet(answer)
    # StyxNetAnswer from styxnet.search
    results = list(getattr(answer, "results", []) or [])
    profiles = list(getattr(answer, "profiles", []) or [])
    payload = {"results": results + profiles}
    return parse_styxnet(payload)


async def query_engines(
    query: str,
    engines: Iterable[str] = DEFAULT_ENGINES,
    *,
    page: int = 1,
    timeout: float = 15.0,
    proxies: tuple[str, ...] = (),
    verify_tls: bool = True,
    use_env_proxy: bool = False,
    proxy_manager: Any = None,
    limiter: EngineRateLimiter | None = None,
    fetchers: dict[str, Callable[..., Awaitable[list[dict[str, str]]]]] | None = None,
) -> EngineBatch:
    """Query multiple engines concurrently, logging per-engine failures."""
    chosen = [str(name).strip().lower() for name in engines
              if str(name).strip()]
    batch = EngineBatch()
    fetchers = fetchers or {}

    async def run_one(name: str) -> None:
        if name not in ("duckduckgo", "bing"):
            batch.engines_queried.append(name)
            batch.engine_errors[name] = f"unsupported engine: {name}"
            batch.failures.append(f"{name}: unsupported engine")
            logger.warning("engine %s is not supported", name)
            return
        try:
            if name in fetchers:
                records = await fetchers[name](query)
            elif name == "duckduckgo":
                records = await query_duckduckgo(
                    query, page=page, timeout=timeout, proxies=proxies,
                    verify_tls=verify_tls, use_env_proxy=use_env_proxy,
                    proxy_manager=proxy_manager, limiter=limiter)
            else:
                records = await query_bing(
                    query, page=page, timeout=timeout, proxies=proxies,
                    verify_tls=verify_tls, use_env_proxy=use_env_proxy,
                    proxy_manager=proxy_manager, limiter=limiter)
        except EngineError as exc:
            message = str(exc)
            batch.engines_queried.append(name)
            batch.engine_errors[name] = message
            batch.failures.append(f"{name}: {message}")
            logger.warning("engine %s failed: %s", name, message)
            return
        except Exception as exc:
            message = f"{type(exc).__name__}: {exc}"
            batch.engines_queried.append(name)
            batch.engine_errors[name] = message
            batch.failures.append(f"{name}: {message}")
            logger.warning("engine %s crashed: %s", name, message)
            return
        batch.engines_queried.append(name)
        batch.raw_counts[name] = len(records)
        batch.records.extend(records)

    await asyncio.gather(*(run_one(name) for name in chosen))
    return batch


async def query_engine(engine: str, query: str, **kwargs: Any) -> list[dict[str, str]]:
    """Query a single named engine and return normalized records."""
    name = str(engine or "").strip().lower()
    if name == "duckduckgo":
        return await query_duckduckgo(query, **kwargs)
    if name == "bing":
        return await query_bing(query, **kwargs)
    if name == "styxnet":
        allowed = {key: value for key, value in kwargs.items()
                   if key in {"key", "endpoint", "max_engines", "res_limit",
                              "scopes", "timeout", "use_env_proxy",
                              "search_func"}}
        return await query_styxnet(query, **allowed)
    raise EngineError(f"unsupported engine: {name}")


class EngineQuerier:
    """Class facade over the per-engine query functions."""

    duckduckgo = staticmethod(query_duckduckgo)
    bing = staticmethod(query_bing)
    styxnet = staticmethod(query_styxnet)
    query = staticmethod(query_engine)
    query_all = staticmethod(query_engines)


query_all = query_engines
