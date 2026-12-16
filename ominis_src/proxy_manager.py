"""Proxy pool management for the username search pipeline.

Responsibilities
----------------
* scrape candidate proxies from configured public sources
* validate every candidate with a TCP connect and a live HTTP request
* drop dead, slow or blocked proxies
* prefer SOCKS5 where available and rotate proxies per request
* retry a failed request once on a different proxy, then fall back to direct
  only when the caller explicitly allows direct access
* log the proxy class used (``http`` / ``socks5`` / ``direct``) and never the
  proxy credentials

The manager is per-run state; it does not persist a proxy archive between
runs unless the caller explicitly writes the harvested list.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import re
import time
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Iterable

import httpx

from . import utils

logger = logging.getLogger(__name__)

DEFAULT_TEST_URLS = (
    "http://httpbin.org/ip",
    "http://example.com",
    "http://icanhazip.com",
)

DEFAULT_SOURCES = (
    "https://api.proxyscrape.com/v2/?request=getproxies&protocol=http",
    "https://api.proxyscrape.com/v2/?request=getproxies&protocol=socks5",
    "https://raw.githubusercontent.com/TheSpeedX/SOCKS-List/master/http.txt",
    "https://raw.githubusercontent.com/TheSpeedX/SOCKS-List/master/socks5.txt",
    "https://proxylist.geonode.com/api/proxy-list?limit=200&page=1&sort_by=lastChecked&sort_type=desc",
)

MAX_VALIDATION_PROXIES = 200
MAX_CONCURRENCY = 40
_PLAIN_PROXY_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:\.\d{1,3}){3}):(\d{1,5})(?!\d)")
_BLOCKED_BODY_MARKERS = (
    "captcha", "access denied", "not allowed", "blocked", "forbidden",
    "proxy authentication", "payment required",
)


class ProxyError(RuntimeError):
    """A proxy operation failed."""


def configured_sources(sources: Iterable[str] | None = None) -> tuple[str, ...]:
    """Return configured public proxy sources.

    ``OMINIS_PROXY_SOURCES`` (comma-separated URLs) overrides the defaults.
    """
    if sources is not None:
        return tuple(str(item).strip() for item in sources if str(item).strip())
    env = os.environ.get("OMINIS_PROXY_SOURCES", "").strip()
    if env:
        return tuple(part.strip() for part in env.split(",") if part.strip())
    try:
        from . import proxy_handler
        defaults = tuple(proxy_handler.PROXY_SOURCES)
    except Exception:
        defaults = DEFAULT_SOURCES
    merged: list[str] = list(defaults)
    for url in DEFAULT_SOURCES:
        if url not in merged:
            merged.append(url)
    return tuple(merged)


def proxy_class(proxy: str | None) -> str:
    """Return ``socks5``, ``http`` or ``direct`` (never credentials)."""
    if not proxy:
        return "direct"
    text = str(proxy).strip()
    if not text:
        return "direct"
    if "://" not in text:
        return "http"
    scheme = urllib.parse.urlsplit(text).scheme.lower()
    if scheme.startswith("socks"):
        return "socks5"
    if scheme in ("http", "https"):
        return "http"
    return "http"


def redact_proxy(proxy: str | None) -> str:
    """Return an endpoint with credentials removed (safe for logs)."""
    if not proxy:
        return ""
    text = str(proxy).strip()
    if "://" not in text:
        return text.rsplit("@", 1)[-1]
    try:
        parsed = urllib.parse.urlsplit(text)
        endpoint = parsed.netloc.rsplit("@", 1)[-1]
        return urllib.parse.urlunsplit((parsed.scheme, endpoint, "", "", ""))
    except ValueError:
        return text.rsplit("@", 1)[-1]


def normalize_proxy(proxy: str) -> str:
    """Normalize a proxy endpoint to a URL accepted by httpx."""
    from .tools_handler import _normalize_proxy

    return _normalize_proxy(proxy)


def _proxy_host_port(proxy: str) -> tuple[str, int]:
    text = str(proxy).strip()
    if "://" not in text:
        text = "http://" + text
    parsed = urllib.parse.urlsplit(text)
    host = parsed.hostname or ""
    port = parsed.port or (1080 if proxy_class(proxy) == "socks5" else 80)
    return host, int(port)


def parse_proxy_list(text: str) -> list[str]:
    """Extract ``host:port`` candidates from plain text, HTML or JSON."""
    raw = str(text or "")
    if not raw.strip():
        return []
    candidates: list[str] = []
    stripped = raw.lstrip()
    if stripped.startswith(("{", "[")):
        try:
            payload = json.loads(stripped)
            items = payload.get("data") if isinstance(payload, dict) else payload
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict):
                        ip = item.get("ip") or item.get("host") or ""
                        port = item.get("port") or ""
                        proto = str(item.get("protocols") or item.get("protocol")
                                    or "").lower()
                        scheme = "socks5://" if "socks" in proto else ""
                        if ip and port:
                            candidates.append(f"{scheme}{ip}:{port}")
                    elif isinstance(item, str) and ":" in item:
                        candidates.append(item.strip())
            return list(dict.fromkeys(c for c in candidates if c))
        except Exception:
            pass
    scheme = "socks5://" if ("socks5" in raw.casefold()[:200]
                             or "socks5://" in raw.casefold()) else ""
    for match in _PLAIN_PROXY_RE.finditer(raw):
        host, port = match.group(1), match.group(2)
        if 0 < int(port) < 65536:
            candidates.append(f"{scheme}{host}:{port}")
    return list(dict.fromkeys(candidates))


async def fetch_source(client: httpx.AsyncClient, url: str,
                       timeout: float = 8.0,
                       retries: int = 1) -> list[str]:
    """Download one proxy source; returns an empty list on failure (logged)."""
    last = ""
    for attempt in range(max(1, retries + 1)):
        try:
            response = await client.get(
                url, timeout=timeout,
                headers={"User-Agent": "Mozilla/5.0 (compatible; Ominis/1.5)",
                         "Accept": "text/plain,text/html,application/json,*/*"})
            if 400 <= response.status_code < 500:
                last = f"HTTP {response.status_code}"
                break
            if response.status_code >= 500:
                last = f"HTTP {response.status_code}"
            else:
                return parse_proxy_list(response.text)
        except httpx.HTTPError as exc:
            last = f"{type(exc).__name__}: {exc}"
        if attempt < retries:
            await asyncio.sleep(0.5 * (2 ** attempt))
    logger.warning("proxy source failed for %s: %s", redact_proxy(url), last)
    return []


async def _tcp_connect(host: str, port: int, timeout: float) -> bool:
    if not host:
        return False
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=timeout)
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        return True
    except Exception:
        return False


async def validate_proxy(
    proxy: str | None,
    *,
    timeout: float = 6.0,
    max_latency: float = 4.0,
    test_urls: Iterable[str] | None = None,
    http_getter: Callable[[str, str], Awaitable[tuple[int, str]]] | None = None,
    tcp_check: bool = True,
) -> bool:
    """Validate a proxy by TCP connect plus a live HTTP request.

    A proxy is accepted only when the TCP connect succeeds, the HTTP request
    through the proxy returns a non-blocked 2xx/3xx response, and the total
    latency stays within ``max_latency`` seconds.  Dead, slow and blocked
    proxies are dropped.  Logging never includes credentials.
    """
    if not proxy:
        return False
    try:
        normalized = normalize_proxy(proxy)
    except ValueError:
        logger.debug("invalid proxy entry dropped")
        return False
    cls = proxy_class(normalized)
    host, port = _proxy_host_port(normalized)
    started = time.monotonic()
    if tcp_check and not await _tcp_connect(host, port, timeout=min(timeout,
                                                                    max_latency)):
        logger.debug("proxy %s failed TCP connect (%s)", cls, host)
        return False
    urls = list(test_urls) if test_urls is not None else list(DEFAULT_TEST_URLS)
    if not urls:
        urls = list(DEFAULT_TEST_URLS)
    target = random.choice(urls)
    try:
        if http_getter is not None:
            status, body = await http_getter(normalized, target)
        else:
            async with httpx.AsyncClient(
                proxy=normalized, timeout=timeout, follow_redirects=True,
                verify=utils.ssl_verify(True), trust_env=False,
            ) as client:
                response = await client.get(
                    target, headers={"User-Agent": "Mozilla/5.0"})
                status = int(response.status_code)
                body = (response.text or "")[:5000]
        latency = time.monotonic() - started
        if latency > max_latency:
            logger.debug("proxy %s dropped: slow (%.2fs)", cls, latency)
            return False
        if not (200 <= int(status) < 400):
            logger.debug("proxy %s dropped: blocked/HTTP %s", cls, status)
            return False
        lowered = body.casefold()
        if any(marker in lowered for marker in _BLOCKED_BODY_MARKERS):
            logger.debug("proxy %s dropped: blocked response body", cls)
            return False
        return True
    except Exception as exc:
        logger.debug("proxy %s validation failed: %s", cls,
                     type(exc).__name__)
        return False


async def harvest_and_validate(
    *,
    sources: Iterable[str] | None = None,
    limit: int = MAX_VALIDATION_PROXIES,
    concurrency: int = MAX_CONCURRENCY,
    timeout: float = 6.0,
    max_latency: float = 4.0,
    test_urls: Iterable[str] | None = None,
    validate: bool = True,
    source_timeout: float = 8.0,
) -> list[str]:
    """Scrape configured public sources and return a validated proxy pool.

    SOCKS5 proxies are placed before HTTP proxies.  Validation drops dead,
    slow and blocked endpoints.  Source failures are logged and skipped.
    """
    urls = configured_sources(sources)
    candidates: list[str] = []
    if urls:
        async with httpx.AsyncClient(
            timeout=source_timeout, follow_redirects=True,
            verify=utils.ssl_verify(True), trust_env=False,
            limits=httpx.Limits(max_connections=min(8, len(urls))),
        ) as client:
            batches = await asyncio.gather(
                *(fetch_source(client, url, timeout=source_timeout)
                  for url in urls))
        for batch in batches:
            candidates.extend(batch)
    unique: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        try:
            normalized = normalize_proxy(candidate)
        except ValueError:
            continue
        if normalized in seen:
            continue
        seen.add(normalized)
        unique.append(normalized)
    # Prefer SOCKS5 where available.
    unique.sort(key=lambda p: (0 if proxy_class(p) == "socks5" else 1, p))
    if limit is not None and limit > 0:
        unique = unique[:int(limit)]
    if not unique:
        logger.warning("proxy harvest found no candidates")
        return []
    if not validate:
        return unique
    semaphore = asyncio.Semaphore(max(1, int(concurrency)))

    async def check(proxy: str) -> str | None:
        async with semaphore:
            ok = await validate_proxy(proxy, timeout=timeout,
                                      max_latency=max_latency,
                                      test_urls=test_urls)
            return proxy if ok else None

    checked = await asyncio.gather(*(check(proxy) for proxy in unique))
    valid = [proxy for proxy in checked if proxy]
    valid.sort(key=lambda p: (0 if proxy_class(p) == "socks5" else 1, p))
    logger.info("proxy validation: %d/%d usable", len(valid), len(unique))
    return valid


@dataclass
class ProxyManager:
    """Per-run rotating proxy pool with class-only logging."""

    proxies: list[str] = field(default_factory=list)
    allow_direct: bool = False
    max_latency: float = 4.0
    timeout: float = 6.0
    test_urls: tuple[str, ...] = DEFAULT_TEST_URLS
    run_log: list[dict[str, Any]] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    _index: int = 0
    _exhausted: bool = False

    def __post_init__(self) -> None:
        cleaned: list[str] = []
        for proxy in self.proxies or []:
            if not proxy:
                continue
            try:
                normalized = normalize_proxy(proxy)
            except ValueError:
                continue
            if normalized not in cleaned:
                cleaned.append(normalized)
        cleaned.sort(key=lambda p: (0 if proxy_class(p) == "socks5" else 1, p))
        self.proxies = cleaned
        self._index = 0

    @classmethod
    async def harvest(
        cls,
        *,
        sources: Iterable[str] | None = None,
        limit: int = MAX_VALIDATION_PROXIES,
        concurrency: int = MAX_CONCURRENCY,
        timeout: float = 6.0,
        max_latency: float = 4.0,
        test_urls: Iterable[str] | None = None,
        allow_direct: bool = False,
    ) -> "ProxyManager":
        valid = await harvest_and_validate(
            sources=sources, limit=limit, concurrency=concurrency,
            timeout=timeout, max_latency=max_latency, test_urls=test_urls)
        return cls(proxies=valid, allow_direct=allow_direct,
                   max_latency=max_latency, timeout=timeout,
                   test_urls=tuple(test_urls) if test_urls else DEFAULT_TEST_URLS)

    def __len__(self) -> int:
        return len(self.proxies)

    def log_use(self, proxy: str | None, operation: str) -> None:
        """Record the proxy class used for one request (never credentials)."""
        self.run_log.append({
            "operation": str(operation or ""),
            "proxy_class": proxy_class(proxy),
        })

    def proxy_classes(self) -> list[str]:
        return [entry["proxy_class"] for entry in self.run_log]

    def next_proxy(self, exclude: str | None = None) -> str | None:
        """Return the next proxy in rotation, or ``None`` for direct."""
        if not self.proxies:
            return None
        if len(self.proxies) == 1:
            return self.proxies[0]
        for _ in range(len(self.proxies)):
            candidate = self.proxies[self._index % len(self.proxies)]
            self._index = (self._index + 1) % len(self.proxies)
            if candidate != exclude:
                return candidate
        return self.proxies[0]

    def mark_failed(self, proxy: str | None, reason: str = "") -> None:
        """Remove a failed proxy from rotation and log the failure class."""
        if not proxy:
            return
        if proxy in self.proxies:
            self.proxies.remove(proxy)
        self.failures.append(f"{proxy_class(proxy)} proxy failed"
                             + (f": {reason}" if reason else ""))

    async def request_with_proxy(
        self,
        operation: str,
        request_func: Callable[[str | None], Awaitable[Any]],
        *,
        allow_direct: bool | None = None,
    ) -> Any:
        """Run one request through a proxy, retrying once on another proxy.

        Falls back to a direct request only when ``allow_direct`` (or the
        manager's ``allow_direct``) is explicitly true.  Every attempt logs
        the proxy class used, never credentials.
        """
        direct_ok = self.allow_direct if allow_direct is None else bool(allow_direct)
        tried: list[str | None] = []
        attempts: list[str | None] = []
        first = self.next_proxy()
        if first is not None:
            attempts.append(first)
        # Retry once on a different proxy when one is available.
        second = self.next_proxy(exclude=first)
        if second is not None and second != first:
            attempts.append(second)
        elif first is None and direct_ok:
            attempts.append(None)
        last_error: Exception | None = None
        for proxy in attempts:
            tried.append(proxy)
            self.log_use(proxy, operation)
            try:
                return await request_func(proxy)
            except Exception as exc:
                last_error = exc
                if proxy is not None:
                    self.mark_failed(proxy, type(exc).__name__)
                logger.warning("%s failed via %s", operation,
                               proxy_class(proxy))
        if direct_ok and first is not None:
            self.log_use(None, operation + ":direct-fallback")
            try:
                return await request_func(None)
            except Exception as exc:
                last_error = exc
        if last_error is not None:
            raise ProxyError(
                f"{operation} failed via every available proxy path: "
                f"{type(last_error).__name__}: {last_error}") from None
        raise ProxyError(f"{operation} failed: no proxy path available")

    @classmethod
    async def create(
        cls,
        databases: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> "ProxyManager":
        """Compatibility helper: build a manager without network harvest."""
        return cls(**kwargs)


ProxyRotator = ProxyManager
