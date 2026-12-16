"""Orchestrator for the username live-search pipeline.

Pipeline
--------
1. resolve proxy strategy (proxies stay off by default; harvest/validate only
   when ``auto_proxies`` is enabled, explicit ``proxies`` are validated only
   when ``proxy_validate`` is enabled)
2. aggregate results from DuckDuckGo and Bing concurrently; when a StyxNet
   endpoint is requested, route through StyxNet first and fall back to local
   engine scraping on failure
3. normalize URLs and de-duplicate results for this run only
4. fetch and inspect the top ``max_pages`` deduplicated pages
5. return a structured report with evidence rows, failures and summary counts

Each stage is implemented in its own module and can be replaced in tests via
explicit hooks (``engine_runner``, ``engine_fetchers``, ``inspect_func``,
``client``).
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Iterable

import httpx

from . import engine_queriers, page_inspector, proxy_manager as proxy_mod, styxnet
from .engine_queriers import EngineBatch, EngineRateLimiter
from .page_inspector import Evidence, SIGNALS
from .proxy_manager import ProxyManager
from .url_normalizer import deduplicate_records

logger = logging.getLogger(__name__)

_SAFE_NAME = re.compile(r"[A-Za-z0-9._-]{1,64}")
DEFAULT_MAX_PAGES = 10
DEFAULT_ENGINES = ("duckduckgo", "bing")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class StructuredReport:
    """Structured per-run username report; not a persistent URL index."""

    username: str
    query: str = ""
    started: str = field(default_factory=_now)
    finished: str = ""
    engines_queried: list[str] = field(default_factory=list)
    raw_results: int = 0
    raw_counts: dict[str, int] = field(default_factory=dict)
    dedup_results: list[dict[str, Any]] = field(default_factory=list)
    pages_fetched: int = 0
    records: list[Evidence] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    proxy_log: list[dict[str, Any]] = field(default_factory=list)
    clusters: list[dict[str, Any]] = field(default_factory=list)
    pivots: list[dict[str, Any]] = field(default_factory=list)

    def signal_counts(self) -> dict[str, int]:
        counts = {signal: 0 for signal in SIGNALS}
        for row in self.records:
            key = row.signal if row.signal in counts else "error"
            counts[key] += 1
        return counts

    def signal_count(self, signal: str) -> int:
        return self.signal_counts().get(signal, 0)

    def rows(self) -> list[dict[str, Any]]:
        return [row.to_dict() for row in self.records]

    def profiles(self) -> list[dict[str, Any]]:
        """Only rows confirmed as real profile matches."""
        return [row.to_dict() for row in self.records
                if row.signal == "profile_match"]

    def _correlation_rows(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for row in self.records:
            if row.signal != "profile_match":
                continue
            rows.append({
                "platform": row.platform,
                "profile_url": row.final_url or row.url,
                "url": row.url,
                "handle": row.handle,
                "display_name": row.display_name,
                "bio": row.bio,
                "avatar_url": row.avatar_url,
                "external_links": list(row.external_links or []),
                "emails": list(row.emails or []),
                "social_handles": dict(row.social_handles or {}),
                "signal": row.signal or "profile_match",
                "confidence": 90 if row.signal == "profile_match" else 0,
            })
        return rows

    def ensure_correlation(self) -> None:
        """Populate clusters/pivots from confirmed profiles (no network)."""
        if self.clusters or self.pivots:
            return
        rows = self._correlation_rows()
        if len(rows) < 1:
            return
        from . import correlate
        self.clusters = correlate.build_clusters(rows)
        self.pivots = correlate.suggest_pivots(
            rows, searched_username=self.username)

    def summary(self) -> dict[str, Any]:
        counts = self.signal_counts()
        return {
            "query": self.query or self.username,
            "username": self.username,
            "started": self.started,
            "finished": self.finished,
            "total_engines_queried": len(self.engines_queried),
            "engines_queried": list(self.engines_queried),
            "total_raw_results": self.raw_results,
            "total_deduplicated_results": len(self.dedup_results),
            "total_pages_fetched": self.pages_fetched,
            "signal_counts": counts,
            "count_by_signal": counts,
            "profiles": counts.get("profile_match", 0),
            "failures": len(self.failures),
            "notes": list(self.notes),
            "clusters": len(self.clusters),
            "pivots": len(self.pivots),
        }

    def to_dict(self) -> dict[str, Any]:
        self.ensure_correlation()
        return {
            "tool": "ominis",
            "schema": "ominis.username_search/2",
            "query": self.query or self.username,
            "username": self.username,
            "started": self.started,
            "finished": self.finished,
            "summary": self.summary(),
            "engines_queried": list(self.engines_queried),
            "failures": list(self.failures),
            "notes": list(self.notes),
            "proxy_log": list(self.proxy_log),
            "rows": self.rows(),
            "records": self.rows(),
            "profiles": self.profiles(),
            "clusters": list(self.clusters),
            "pivots": list(self.pivots),
        }


async def _prepare_proxy_manager(
    username: str,
    report: StructuredReport,
    *,
    proxies: tuple[str, ...],
    auto_proxies: bool,
    allow_direct: bool,
    proxy_manager: ProxyManager | None,
    proxy_sources: Iterable[str] | None,
    proxy_validate: bool,
    timeout: float,
) -> tuple[ProxyManager | None, bool]:
    """Return ``(manager, can_proceed)`` for this run."""
    if proxy_manager is not None:
        proxy_manager.allow_direct = allow_direct
        return proxy_manager, bool(len(proxy_manager) or allow_direct)
    if auto_proxies:
        manager = await ProxyManager.harvest(
            sources=proxy_sources, allow_direct=allow_direct,
            timeout=min(8.0, float(timeout)))
        if not len(manager) and not allow_direct:
            message = ("proxy: no usable proxies validated and direct access "
                       "is not allowed")
            report.failures.append(message)
            logger.warning(message)
            return manager, False
        return manager, True
    if proxies:
        entries: list[str] = []
        for raw in proxies:
            if not raw:
                continue
            try:
                entries.append(proxy_mod.normalize_proxy(raw))
            except ValueError:
                report.failures.append("proxy: invalid proxy endpoint skipped")
                logger.warning("proxy: invalid proxy endpoint skipped")
        manager = ProxyManager(proxies=entries, allow_direct=allow_direct,
                               timeout=min(8.0, float(timeout)))
        if proxy_validate and manager.proxies:
            semaphore = asyncio.Semaphore(min(20, len(manager.proxies)))

            async def check(proxy: str) -> str | None:
                async with semaphore:
                    ok = await proxy_mod.validate_proxy(
                        proxy, timeout=min(6.0, float(timeout)),
                        max_latency=manager.max_latency)
                    return proxy if ok else None

            results = await asyncio.gather(
                *(check(proxy) for proxy in list(manager.proxies)))
            manager.proxies = [proxy for proxy in results if proxy]
        if not len(manager) and not allow_direct:
            message = ("proxy: no supplied proxy passed validation and direct "
                       "access is not allowed")
            report.failures.append(message)
            logger.warning(message)
            return manager, False
        # A supplied proxy list is never silently bypassed unless the caller
        # explicitly allowed direct access.
        if proxies and not allow_direct:
            manager.allow_direct = False
        return manager, True
    # Direct operation.
    if not allow_direct:
        message = "proxy: no proxies configured and direct access is not allowed"
        report.failures.append(message)
        logger.warning(message)
        return None, False
    return None, True


async def run_username_search(
    username: str,
    *,
    query: str | None = None,
    engines: Iterable[str] = DEFAULT_ENGINES,
    max_results: int = 50,
    max_pages: int = DEFAULT_MAX_PAGES,
    timeout: float = 15.0,
    proxies: tuple[str, ...] = (),
    auto_proxies: bool = False,
    allow_direct: bool = True,
    proxy_validate: bool = False,
    proxy_sources: Iterable[str] | None = None,
    proxy_manager: ProxyManager | None = None,
    use_styxnet: bool = False,
    styxnet_key: str = "",
    styxnet_endpoint: str = styxnet.DEFAULT_ENDPOINT,
    styxnet_engines: int = 35,
    styxnet_scopes: tuple[str, ...] | list[str] = styxnet.DEFAULT_SCOPES,
    verify_tls: bool = True,
    use_env_proxy: bool = False,
    limiter: EngineRateLimiter | None = None,
    engine_fetchers: dict[str, Callable[..., Awaitable[list[dict[str, str]]]]] | None = None,
    engine_runner: Callable[..., Awaitable[EngineBatch]] | None = None,
    inspect_func: Callable[..., Awaitable[Evidence]] | None = None,
    client: httpx.AsyncClient | None = None,
    progress: Callable[[Evidence], None] | None = None,
    page_retries: int = 2,
    proxy_log: list[dict[str, Any]] | None = None,
) -> StructuredReport:
    """Run the full live username pipeline and return structured evidence."""
    raw_name = str(username or "").strip()
    if raw_name.startswith("@"):
        raw_name = raw_name[1:].strip()
    if not raw_name:
        raise ValueError("a username search needs a username")
    if not _SAFE_NAME.fullmatch(raw_name):
        raise ValueError("usernames may only contain letters, digits, '.', '_' and '-'")
    target = raw_name
    query_text = str(query or target).strip() or target
    report = StructuredReport(username=target, query=query_text)
    logger.info("username pipeline start: %s", target)

    manager, can_proceed = await _prepare_proxy_manager(
        target, report, proxies=tuple(proxies or ()),
        auto_proxies=auto_proxies, allow_direct=allow_direct,
        proxy_manager=proxy_manager, proxy_sources=proxy_sources,
        proxy_validate=proxy_validate, timeout=timeout)
    if not can_proceed:
        report.finished = _now()
        report.proxy_log = list(manager.run_log) if manager else []
        if proxy_log is not None and manager:
            proxy_log.extend(manager.run_log)
        return report
    # ── Engine aggregation ────────────────────────────────────────────
    local_engines = [str(name).strip().lower() for name in (engines or ())
                     if str(name).strip().lower() not in ("styxnet",)]
    if not local_engines and not use_styxnet:
        local_engines = list(DEFAULT_ENGINES)
    raw_records: list[dict[str, Any]] = []
    styxnet_ok = False
    if use_styxnet:
        report.engines_queried.append("styxnet")
        try:
            styx_records = await engine_queriers.query_styxnet(
                query_text, key=styxnet_key, endpoint=styxnet_endpoint,
                max_engines=styxnet_engines, res_limit=max(10, int(max_results)),
                scopes=styxnet_scopes, timeout=max(120.0, float(timeout)),
                use_env_proxy=use_env_proxy)
            raw_records.extend(styx_records)
            report.raw_counts["styxnet"] = len(styx_records)
            styxnet_ok = True
        except Exception as exc:
            message = (str(exc) if isinstance(exc, engine_queriers.EngineError)
                       else f"styxnet: {type(exc).__name__}: {exc}")
            if not message.startswith("styxnet"):
                message = "styxnet: " + message
            report.failures.append(message)
            logger.warning("styxnet username query failed, falling back to "
                           "local engines: %s", message)

    if not styxnet_ok and local_engines:
        if engine_runner is not None:
            batch = await engine_runner(query_text, local_engines)
        else:
            batch = await engine_queriers.query_engines(
                query_text, local_engines, timeout=timeout,
                proxies=tuple(proxies or ()), verify_tls=verify_tls,
                use_env_proxy=use_env_proxy, proxy_manager=manager,
                limiter=limiter, fetchers=engine_fetchers)
        report.engines_queried.extend(batch.engines_queried)
        raw_records.extend(batch.records)
        report.raw_counts.update(batch.raw_counts)
        report.failures.extend(batch.failures)
        failed = len(batch.engine_errors)
        queried_local = len(batch.engines_queried) or (
            failed + len([k for k in batch.raw_counts if k not in
                          batch.engine_errors]))
        if queried_local and failed > queried_local / 2:
            # Majority failure: keep the partial report and state it clearly.
            note = (f"majority of engines failed ({failed} of {queried_local}); "
                    "results are partial")
            report.notes.append(note)
            logger.warning(note)

    report.raw_results = len(raw_records)
    if not raw_records:
        if not report.failures:
            report.failures.append("engines returned no results")
            logger.warning("username pipeline: engines returned no results")
        report.finished = _now()
        if manager is not None:
            report.proxy_log = list(manager.run_log)
            if proxy_log is not None:
                proxy_log.extend(manager.run_log)
        return report

    # ── Deduplication ─────────────────────────────────────────────────
    dedup = deduplicate_records(raw_records)
    if max_results and len(dedup) > int(max_results):
        dedup = dedup[: int(max_results)]
    report.dedup_results = dedup

    # ── Page inspection (top N only) ──────────────────────────────────
    limit = max(0, int(max_pages))
    targets = dedup[:limit]
    inspected: list[Evidence] = []
    report.pages_fetched = len(targets)

    async def inspect_one(candidate: dict[str, Any]) -> Evidence:
        url = str(candidate.get("url") or "")
        if inspect_func is not None:
            evidence = await inspect_func(url, target)
            if not isinstance(evidence, Evidence):
                if isinstance(evidence, dict):
                    evidence = Evidence(**{
                        key: value for key, value in evidence.items()
                        if key in Evidence.__dataclass_fields__})
                else:
                    evidence = Evidence(
                        query=target, url=url, final_url=url, status=0,
                        signal="error",
                        detail=f"Invalid inspector result: {type(evidence).__name__}",
                        error="invalid inspector result")
        else:
            evidence = await page_inspector.fetch_and_inspect(
                url, target, client=client, timeout=timeout,
                verify_tls=verify_tls, use_env_proxy=use_env_proxy,
                proxy_manager=manager if client is None else None,
                retries=page_retries)
        if not evidence.query:
            evidence.query = target
        if not evidence.url:
            evidence.url = str(candidate.get("url") or "")
        if not evidence.final_url:
            evidence.final_url = evidence.url
        evidence.engine = str(candidate.get("engine") or evidence.engine or "")
        sources = candidate.get("source_engines")
        if isinstance(sources, list) and sources:
            evidence.source_engines = [str(s) for s in sources]
        elif evidence.engine:
            evidence.source_engines = [evidence.engine]
        if evidence.signal not in SIGNALS:
            evidence.signal = "error"
            if not evidence.detail:
                evidence.detail = f"Unknown signal: {evidence.signal}"
        if evidence.signal == "error":
            message = f"page {evidence.url}: {evidence.detail}"
            logger.warning("username pipeline: %s", message)
        return evidence

    results = await asyncio.gather(*(inspect_one(candidate)
                                     for candidate in targets),
                                   return_exceptions=True)
    for candidate, result in zip(targets, results):
        if isinstance(result, BaseException):
            url = str(candidate.get("url") or "")
            message = f"page {url}: inspector crashed: {type(result).__name__}: {result}"
            logger.warning("username pipeline: %s", message)
            report.failures.append(message)
            evidence = Evidence(
                query=target, url=url, final_url=url, status=0,
                signal="error", detail=message,
                engine=str(candidate.get("engine") or ""),
                source_engines=list(candidate.get("source_engines") or []),
                error=f"{type(result).__name__}: {result}")
        else:
            evidence = result
        inspected.append(evidence)
        if evidence.signal == "error":
            report.failures.append(f"page {evidence.url}: {evidence.detail}")
        if progress is not None:
            try:
                progress(evidence)
            except Exception:
                pass
    report.records = inspected
    report.ensure_correlation()
    report.finished = _now()
    if manager is not None:
        report.proxy_log = list(manager.run_log)
        if proxy_log is not None:
            proxy_log.extend(manager.run_log)
    logger.info("username pipeline done: %s rows=%d signals=%s",
                target, len(report.records), report.signal_counts())
    return report


def run_username_search_sync(username: str, **kwargs: Any) -> StructuredReport:
    return asyncio.run(run_username_search(username, **kwargs))


# Short aliases for automation and tests.
run = run_username_search
run_sync = run_username_search_sync
