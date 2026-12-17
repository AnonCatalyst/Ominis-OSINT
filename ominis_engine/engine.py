"""Embeddable Ominis Verification Engine.

The full Ominis-OSINT CLI is not required to use this module.  Import
``ominis_engine`` in any Python tool, service, worker or agent to verify a
username against the catalog or your own custom sources, inspect HTML
evidence locally, correlate profiles and ingest results through a stable
integration schema.

Proxies remain off by default.  Only public pages are requested.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Callable, Iterable, Mapping, Sequence

import httpx

from .models import ProfileFinding, Source, VerificationResult

EventCallback = Callable[[dict[str, Any]], None]
ProgressCallback = Callable[[Any], None]
PluginCallback = Callable[[VerificationResult], Any]


class EngineError(RuntimeError):
    """Base error raised by the embeddable engine."""


class InvalidUsernameError(ValueError):
    """Raised when a username is empty or contains unsafe characters."""


class ConfigError(ValueError):
    """Raised when engine configuration is invalid."""


class VerificationEngine:
    """Configurable, reusable verification engine for embedding in any tool.

    Parameters
    ----------
    concurrency:
        Maximum parallel platform requests (default 32).
    timeout:
        Per-request timeout in seconds (default 15).
    proxies:
        Optional proxy endpoints; empty by default (direct connections).
    verify_tls:
        Verify TLS certificates (default True).
    use_env_proxy:
        Honour environment proxy variables; False by default.
    transport:
        Optional ``httpx.AsyncBaseTransport`` (for example a mock transport
        in tests or a custom instrumented transport).  It applies to platform
        source requests.
    on_event:
        Optional callback receiving structured lifecycle events:
        ``verify.start``, ``hit``, ``verify.complete`` and ``verify.error``.
    plugins:
        Optional post-processing callbacks receiving the final
        :class:`VerificationResult`.  A plugin may return a dict or list of
        dicts, which are attached to ``result.plugin_findings``.
    """

    def __init__(self, *,
                 concurrency: int = 32,
                 timeout: float = 15.0,
                 proxies: Iterable[str] = (),
                 verify_tls: bool = True,
                 use_env_proxy: bool = False,
                 max_pages: int = 10,
                 max_results: int = 50,
                 use_styxnet: bool = False,
                 styxnet_key: str = "",
                 styxnet_endpoint: str = "",
                 auto_proxies: bool = False,
                 transport: httpx.AsyncBaseTransport | None = None,
                 on_event: EventCallback | None = None,
                 plugins: Sequence[PluginCallback] | None = None) -> None:
        if int(concurrency) < 1:
            raise ConfigError("concurrency must be at least 1")
        if float(timeout) <= 0:
            raise ConfigError("timeout must be positive")
        self.concurrency = int(concurrency)
        self.timeout = float(timeout)
        self.proxies = tuple(str(p) for p in (proxies or ()) if str(p).strip())
        self.verify_tls = bool(verify_tls)
        self.use_env_proxy = bool(use_env_proxy)
        self.max_pages = int(max_pages)
        self.max_results = int(max_results)
        self.use_styxnet = bool(use_styxnet)
        self.styxnet_key = str(styxnet_key or "")
        self.styxnet_endpoint = str(styxnet_endpoint or "")
        self.auto_proxies = bool(auto_proxies)
        self.transport = transport
        self.on_event = on_event
        self.plugins = list(plugins or [])

    # ------------------------------------------------------------------ hooks
    def _emit(self, event: dict[str, Any]) -> None:
        callback = self.on_event
        if callback is None:
            return
        try:
            callback(event)
        except Exception:
            # An integration callback must not abort a verification run.
            pass

    def _run_plugins(self, result: VerificationResult) -> VerificationResult:
        for plugin in self.plugins:
            try:
                produced = plugin(result)
            except Exception:
                continue
            if produced is None:
                continue
            if isinstance(produced, list):
                result.plugin_findings.extend(
                    item if isinstance(item, dict) else {"value": item}
                    for item in produced)
            elif isinstance(produced, dict):
                result.plugin_findings.append(produced)
            else:
                result.plugin_findings.append({"value": produced})
        return result

    # --------------------------------------------------------------- username
    async def verify_username_async(
        self,
        username: str,
        *,
        sources: Sequence[Source | str] | None = None,
        platforms: Iterable[str] | None = None,
        categories: Iterable[str] | None = None,
        platform_filter: Iterable[str] | None = None,
        reliable_only: bool = False,
        web_search: bool | None = None,
        include_catalog: bool | None = None,
        max_pages: int | None = None,
        max_results: int | None = None,
        progress: ProgressCallback | None = None,
        emit_hits: bool = False,
    ) -> VerificationResult:
        """Verify one username asynchronously.

        Pass ``sources`` to check only your own templates (``Source`` or URL
        template strings), or omit them to use the shipped 5,110-source catalog
        (and, when ``web_search`` is true, the live search pipeline).
        """
        from ominis_src import username as username_mod

        custom_templates: list[str] | None = None
        platform_meta: dict[str, dict] = {}
        if sources is not None:
            custom: list[str] = []
            for source in sources:
                if isinstance(source, Source):
                    template = source.url.strip()
                    if not template:
                        continue
                    custom.append(template)
                    platform_meta[template] = source.meta()
                else:
                    template = str(source or "").strip()
                    if template:
                        custom.append(template)
            custom_templates = custom
            if not custom_templates:
                raise ConfigError("sources must contain at least one template")
        elif platforms is not None:
            custom_templates = list(platforms)
            if not custom_templates:
                raise ConfigError("platforms must contain at least one template")

        def _progress(hit: Any) -> None:
            if progress is not None:
                try:
                    progress(hit)
                except Exception:
                    pass
            if emit_hits:
                self._emit({
                    "event": "hit",
                    "username": username,
                    "platform": str(getattr(hit, "platform", "") or ""),
                    "url": str(getattr(hit, "url", "") or ""),
                    "signal": str(getattr(hit, "signal", "") or ""),
                    "match": str(getattr(hit, "match", "") or ""),
                    "found": bool(getattr(hit, "found", False)),
                    "confidence": int(getattr(hit, "confidence", 0) or 0),
                })

        try:
            valid_name = username_mod._valid_username(username)
        except ValueError as exc:
            self._emit({"event": "verify.error", "username": str(username),
                        "error": str(exc)})
            raise InvalidUsernameError(str(exc)) from exc
        self._emit({"event": "verify.start", "username": valid_name,
                    "custom_sources": custom_templates is not None,
                    "source_count": len(custom_templates or [])})
        try:
            report = await username_mod.run(
                valid_name,
                custom_templates,
                concurrency=self.concurrency,
                timeout=self.timeout,
                proxies=self.proxies,
                verify_tls=self.verify_tls,
                use_env_proxy=self.use_env_proxy,
                progress=_progress,
                web_search=web_search,
                include_catalog=include_catalog,
                max_pages=self.max_pages if max_pages is None else int(max_pages),
                max_results=(self.max_results if max_results is None
                             else int(max_results)),
                use_styxnet=self.use_styxnet,
                styxnet_key=self.styxnet_key,
                styxnet_endpoint=self.styxnet_endpoint,
                auto_proxies=self.auto_proxies,
                categories=categories,
                platform_filter=platform_filter,
                reliable_only=reliable_only,
                platform_meta=platform_meta or None,
                transport=self.transport,
            )
        except Exception as exc:
            self._emit({"event": "verify.error", "username": valid_name,
                        "error": f"{type(exc).__name__}: {exc}"})
            raise
        result = VerificationResult.from_report(report)
        self._run_plugins(result)
        self._emit({
            "event": "verify.complete",
            "username": result.username,
            "found": len(result.profiles),
            "clusters": len(result.clusters),
            "pivots": len(result.pivots),
            "summary": dict(result.summary),
        })
        return result

    def verify_username(self, username: str, **kwargs: Any) -> VerificationResult:
        """Synchronous wrapper around :meth:`verify_username_async`."""
        return asyncio.run(self.verify_username_async(username, **kwargs))

    async def verify_usernames_async(
        self,
        usernames: Iterable[str],
        *,
        batch_concurrency: int = 4,
        **kwargs: Any,
    ) -> list[VerificationResult]:
        """Verify multiple usernames with bounded outer concurrency."""
        names = [str(name).strip() for name in usernames if str(name).strip()]
        if not names:
            return []
        limit = max(1, int(batch_concurrency))
        semaphore = asyncio.Semaphore(limit)

        async def one(name: str) -> VerificationResult:
            async with semaphore:
                return await self.verify_username_async(name, **kwargs)

        return list(await asyncio.gather(*(one(name) for name in names)))

    def verify_usernames(self, usernames: Iterable[str], *,
                         batch_concurrency: int = 4,
                         **kwargs: Any) -> list[VerificationResult]:
        """Synchronous wrapper around :meth:`verify_usernames_async`."""
        return asyncio.run(self.verify_usernames_async(
            usernames, batch_concurrency=batch_concurrency, **kwargs))

    # ------------------------------------------------------------------ email
    def _email_options(self, kwargs: dict[str, Any]) -> dict[str, Any]:
        options = dict(kwargs)
        options.setdefault("timeout", self.timeout)
        options.setdefault("transport", self.transport)
        options.setdefault("use_env_proxy", self.use_env_proxy)
        if self.proxies:
            options.setdefault("proxies", self.proxies)
        return options

    def verify_email(self, address: str, **kwargs: Any) -> Any:
        """Validate and resolve one email address."""
        from ominis_src import email_intel
        return email_intel.verify_email(address, **self._email_options(kwargs))

    async def verify_email_async(self, address: str, **kwargs: Any) -> Any:
        from ominis_src import email_intel
        return await email_intel.verify_email_async(
            address, **self._email_options(kwargs))

    def verify_emails(self, addresses: Iterable[str], *,
                      batch_concurrency: int = 4, **kwargs: Any) -> list[Any]:
        """Validate/resolve several email addresses with bounded concurrency."""
        from ominis_src import email_intel
        return email_intel.verify_emails(
            addresses, batch_concurrency=batch_concurrency,
            **self._email_options(kwargs))

    async def verify_emails_async(self, addresses: Iterable[str], *,
                                  batch_concurrency: int = 4,
                                  **kwargs: Any) -> list[Any]:
        from ominis_src import email_intel
        return await email_intel.verify_emails_async(
            addresses, batch_concurrency=batch_concurrency,
            **self._email_options(kwargs))


# ---------------------------------------------------------------- module API
def _engine_options(options: dict[str, Any]) -> dict[str, Any]:
    return {
        "concurrency": int(options.pop("concurrency", 32)),
        "timeout": float(options.pop("timeout", 15.0)),
        "proxies": options.pop("proxies", ()),
        "verify_tls": bool(options.pop("verify_tls", True)),
        "use_env_proxy": bool(options.pop("use_env_proxy", False)),
        "max_pages": int(options.pop("max_pages", 10)),
        "max_results": int(options.pop("max_results", 50)),
        "use_styxnet": bool(options.pop("use_styxnet", False)),
        "styxnet_key": str(options.pop("styxnet_key", "") or ""),
        "styxnet_endpoint": str(options.pop("styxnet_endpoint", "") or ""),
        "auto_proxies": bool(options.pop("auto_proxies", False)),
        "transport": options.pop("transport", None),
        "on_event": options.pop("on_event", None),
        "plugins": options.pop("plugins", None),
    }


async def verify_username_async(username: str, *,
                                sources: Sequence[Source | str] | None = None,
                                **options: Any) -> VerificationResult:
    """One-call async username verification without constructing an engine."""
    config = _engine_options(options)
    engine = VerificationEngine(**config)
    return await engine.verify_username_async(username, sources=sources,
                                              **options)


def verify_username(username: str, *,
                    sources: Sequence[Source | str] | None = None,
                    **options: Any) -> VerificationResult:
    """One-call synchronous username verification."""
    return asyncio.run(verify_username_async(username, sources=sources, **options))


def verify_usernames(usernames: Iterable[str], *,
                     batch_concurrency: int = 4,
                     sources: Sequence[Source | str] | None = None,
                     **options: Any) -> list[VerificationResult]:
    """Verify several usernames and return results in input order."""
    engine = VerificationEngine(**_engine_options(options))
    return engine.verify_usernames(
        usernames, batch_concurrency=batch_concurrency, sources=sources,
        **options)


async def verify_email_async(address: str, **options: Any) -> Any:
    """One-call async email validation/metadata lookup."""
    from ominis_src import email_intel
    config = _engine_options(options)
    engine = VerificationEngine(**config)
    return await engine.verify_email_async(address, **options)


def verify_email(address: str, **options: Any) -> Any:
    """One-call synchronous email validation/metadata lookup."""
    return asyncio.run(verify_email_async(address, **options))


def verify_emails(addresses: Iterable[str], *,
                  batch_concurrency: int = 4,
                  **options: Any) -> list[Any]:
    """Validate/resolve multiple email addresses (input order preserved)."""
    config = _engine_options(options)
    engine = VerificationEngine(**config)
    return engine.verify_emails(
        addresses, batch_concurrency=batch_concurrency, **options)


async def verify_emails_async(addresses: Iterable[str], *,
                              batch_concurrency: int = 4,
                              **options: Any) -> list[Any]:
    """Async multi-email validation/resolution helper."""
    config = _engine_options(options)
    engine = VerificationEngine(**config)
    return await engine.verify_emails_async(
        addresses, batch_concurrency=batch_concurrency, **options)


def inspect_html(html: str, username: str, *, url: str = "",
                 status: int = 200, final_url: str | None = None,
                 content_type: str = "") -> dict[str, Any]:
    """Run the shared page-evidence validation on HTML without any network I/O.

    Useful for tools that already fetched a page and want Ominis's signal
    classification, metadata extraction and rejection detail.
    """
    from ominis_src import page_inspector
    resolved_url = str(url or final_url or "")
    evidence = page_inspector.extract_evidence(
        username, resolved_url, int(status), str(final_url or url or ""),
        html, content_type=content_type)
    return evidence.to_dict()


def validate_html(html: str, username: str, **kwargs: Any) -> dict[str, Any]:
    """Alias for :func:`inspect_html`."""
    return inspect_html(html, username, **kwargs)


def available_platforms(*, categories: Iterable[str] | None = None,
                        platform_filter: Iterable[str] | None = None,
                        reliable_only: bool = False) -> list[dict[str, Any]]:
    """Return shipped catalog source metadata, optionally filtered."""
    from ominis_src import username as username_mod
    if not (categories or platform_filter or reliable_only):
        return [dict(entry) for entry in username_mod.load_catalog()]
    templates = set(username_mod.filter_catalog_templates(
        categories=categories, platform_filter=platform_filter,
        reliable_only=reliable_only))
    seen: set[str] = set()
    rows: list[dict[str, Any]] = []
    for entry in username_mod.load_catalog():
        url = entry["url"]
        if url in templates and url not in seen:
            seen.add(url)
            rows.append(dict(entry))
    return rows


def build_clusters(profiles: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Cluster profiles sharing strong identity evidence (no network I/O)."""
    from ominis_src import correlate
    return correlate.build_clusters(profiles)


def suggest_pivots(profiles: Iterable[Mapping[str, Any]],
                   searched_username: str = "",
                   limit: int = 25) -> list[dict[str, Any]]:
    """Suggest next-step pivots from verified profile metadata."""
    from ominis_src import correlate
    return correlate.suggest_pivots(profiles, searched_username=searched_username,
                                    limit=limit)


def parse_json_report(text: str) -> dict[str, Any]:
    """Parse a JSON report string and return it as a plain dict."""
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("report JSON must be an object")
    return data
