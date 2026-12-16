"""URL normalization and per-run result de-duplication.

This module implements the deduplication layer of the Ominis username search
pipeline.  It is deliberately stateless: every run builds its own
``seen_urls`` set.  Nothing here writes a URL archive to disk.

Normalization rules
-------------------
* lowercase scheme and hostname
* strip click-tracking query parameters (``utm_*``, ``fbclid``, ``gclid``,
  ``ref``, ``source`` and the other entries in ``TRACKING_PARAMS``)
* drop fragments, default ports (80/443) and trailing slashes
* sort remaining query parameters alphabetically
* collapse duplicate slashes in the path

``resolve_redirect`` is a bounded best-effort helper for turning known
redirect URLs into their canonical destination before deduplication.  It never
raises and returns the normalized input URL when the network cannot answer.
"""

from __future__ import annotations

import logging
import re
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

import httpx

logger = logging.getLogger(__name__)

#: Query parameters that track a click rather than identify a resource.
#: Kept in sync with ``utils.TRACKING_PARAMS`` plus modern ad/click ids.
TRACKING_PARAMS = frozenset({
    "fbclid", "gclid", "dclid", "msclkid", "mc_cid", "mc_eid", "igshid",
    "yclid", "twclid", "ttclid", "wickedid", "vero_id", "oly_enc_id",
    "oly_anon_id", "ref", "ref_src", "ref_url", "referrer", "source",
    "spm", "scid", "elqtrackid", "elqtrack", "assettype", "assetid",
    "si", "feature", "trk", "trk_contact", "mkt_tok", "_hsenc", "_hsmi",
    "gbraid", "wbraid", "srsltid", "vero_conv", "vero_id",
})

#: Relative confidence of a result depending on which source produced it.
SOURCE_CONFIDENCE: dict[str, int] = {
    "styxnet": 90,
    "duckduckgo": 60,
    "bing": 60,
    "serpbase": 75,
}

_TRACKING_KEYS = frozenset(key.casefold() for key in TRACKING_PARAMS)


def source_confidence(engine: str) -> int:
    """Return a simple confidence score for an engine name."""
    name = str(engine or "").strip().casefold()
    if name in SOURCE_CONFIDENCE:
        return SOURCE_CONFIDENCE[name]
    if name.startswith("styxnet"):
        return SOURCE_CONFIDENCE["styxnet"]
    if name.startswith("duckduckgo"):
        return SOURCE_CONFIDENCE["duckduckgo"]
    if name.startswith("bing"):
        return SOURCE_CONFIDENCE["bing"]
    return 40


def _is_tracking(name: str) -> bool:
    folded = str(name or "").casefold()
    return folded in _TRACKING_KEYS or folded.startswith("utm_")


def normalize_url(url: str) -> str:
    """Return a canonical, comparable form of ``url``.

    Returns an empty string for empty or non-HTTP(S) input.  Hostnames are
    lowercased and IDNA/unicode hosts are normalized by ``urlsplit``.  Default
    ports and trailing slashes are removed.  Query parameters are sorted so
    ``?b=2&a=1`` and ``?a=1&b=2`` compare equal.
    """
    if not isinstance(url, str) or not url.strip():
        return ""
    raw = url.strip()
    try:
        parsed = urllib.parse.urlsplit(raw)
    except ValueError:
        return ""
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        return ""
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        return ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    try:
        port = parsed.port
    except ValueError:
        return ""
    if port and not ((scheme == "http" and port == 80)
                     or (scheme == "https" and port == 443)):
        netloc = f"{host}:{port}"
    else:
        netloc = host
    if parsed.username or parsed.password:
        userinfo = parsed.username or ""
        if parsed.password:
            userinfo += ":" + parsed.password
        netloc = f"{userinfo}@{netloc}"
    path = parsed.path or ""
    path = re.sub(r"/{2,}", "/", path)
    if path and path != "/":
        path = path.rstrip("/")
    elif path == "/":
        # Remove trailing slashes, including from the site root.
        path = ""
    pairs: list[tuple[str, str]] = []
    for key, value in urllib.parse.parse_qsl(parsed.query,
                                             keep_blank_values=True):
        if _is_tracking(key):
            continue
        pairs.append((key, value))
    pairs.sort(key=lambda item: (item[0], item[1]))
    query = urllib.parse.urlencode(pairs)
    return urllib.parse.urlunsplit((scheme, netloc, path, query, ""))


def canonical_key(url: str) -> str:
    """Alias used by callers that only need the deduplication key."""
    return normalize_url(url)


async def resolve_redirect(url: str, *, timeout: float = 6.0,
                           client: httpx.AsyncClient | None = None,
                           verify_tls: bool = True,
                           proxies: tuple[str, ...] = (),
                           use_env_proxy: bool = False) -> str:
    """Best-effort resolution of redirects to the final canonical URL.

    Tries HEAD first and falls back to GET only when the server rejects HEAD.
    Network errors return the normalized original URL; this helper never
    raises and never blocks a run for more than ``timeout`` seconds.
    """
    normalized = normalize_url(url)
    if not normalized:
        return ""
    owned = None
    active = client
    try:
        if active is None:
            from .tools_handler import _normalize_proxy_pool
            from . import utils

            proxy = (_normalize_proxy_pool(proxies)[0]
                     if proxies else None)
            owned = httpx.AsyncClient(
                proxy=proxy, verify=utils.ssl_verify(verify_tls),
                trust_env=use_env_proxy and proxy is None,
                follow_redirects=True, timeout=timeout)
            active = owned
        response = None
        try:
            response = await active.head(normalized, timeout=timeout,
                                         follow_redirects=True)
            if response.status_code >= 400:
                response = await active.get(normalized, timeout=timeout,
                                            follow_redirects=True)
        except httpx.HTTPError:
            try:
                response = await active.get(normalized, timeout=timeout,
                                            follow_redirects=True)
            except httpx.HTTPError as exc:
                logger.debug("redirect resolution failed for %s: %s",
                             normalized, type(exc).__name__)
                return normalized
        if response is None:
            return normalized
        final = normalize_url(str(response.url))
        return final or normalized
    except Exception as exc:  # pragma: no cover - defensive
        logger.debug("redirect resolution error for %s: %s",
                     normalized, type(exc).__name__)
        return normalized
    finally:
        if owned is not None:
            await owned.aclose()


@dataclass
class URLDeduplicator:
    """Per-run URL de-duplicator.

    ``seen_urls`` only lives for one run.  Duplicate records are merged:
    ``source_engines`` keeps every engine that returned the URL, while the
    retained title/snippet come from the most complete record (then the
    highest-confidence source).
    """

    seen_urls: dict[str, dict[str, Any]] = field(default_factory=dict)

    def add(self, record: Mapping[str, Any]) -> dict[str, Any]:
        item = dict(record)
        url = str(item.get("url") or "")
        key = normalize_url(url) or url.strip().casefold()
        if not key:
            return item
        item["url"] = normalize_url(url) or url.strip()
        engine = str(item.get("engine") or "").strip()
        engines = [engine] if engine else []
        incoming = item.get("source_engines")
        if isinstance(incoming, (list, tuple)):
            for name in incoming:
                name = str(name or "").strip()
                if name and name not in engines:
                    engines.append(name)
        item["source_engines"] = engines
        existing = self.seen_urls.get(key)
        if existing is None:
            self.seen_urls[key] = item
            return item

        merged_engines = list(existing.get("source_engines") or [])
        for name in engines:
            if name and name not in merged_engines:
                merged_engines.append(name)
        merged_engines.sort(
            key=lambda name: (-source_confidence(name), name.casefold()))
        existing["source_engines"] = merged_engines

        def score(candidate: Mapping[str, Any]) -> tuple[int, int, int, int]:
            snippet = str(candidate.get("snippet") or "").strip()
            title = str(candidate.get("title") or "").strip()
            engine_name = str(candidate.get("engine") or "")
            return (len(snippet), source_confidence(engine_name),
                    len(title), int(candidate.get("confidence") or 0))

        if score(item) > score(existing):
            for key_name in ("title", "snippet", "engine"):
                value = item.get(key_name)
                if value not in (None, ""):
                    existing[key_name] = value
            existing.pop("confidence", None)
            if "confidence" in item:
                existing["confidence"] = item["confidence"]
        else:
            # Fill missing fields from the duplicate even when it is not the
            # preferred record, while never discarding better text.
            for key_name, value in item.items():
                if key_name in ("url", "source_engines", "title", "snippet",
                                "engine", "confidence"):
                    continue
                if existing.get(key_name) in (None, "") and value not in (
                        None, ""):
                    existing[key_name] = value
        if not existing.get("title") and item.get("title"):
            existing["title"] = item["title"]
        if not existing.get("snippet") and item.get("snippet"):
            existing["snippet"] = item["snippet"]
        existing["confidence"] = max(source_confidence(str(existing.get("engine") or "")),
                                     source_confidence(str(item.get("engine") or "")),
                                     int(existing.get("confidence") or 0),
                                     int(item.get("confidence") or 0))
        return existing

    def extend(self, records: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
        for record in records:
            self.add(record)
        return list(self.seen_urls.values())


def deduplicate_records(records: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Normalize and collapse duplicate records for one run."""
    deduper = URLDeduplicator()
    return deduper.extend(records)


# Short aliases for callers that prefer the compact names.
normalize = normalize_url
deduplicate = deduplicate_records
Deduplicator = URLDeduplicator
