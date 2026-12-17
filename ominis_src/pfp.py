"""Profile-picture (PFP) validation for username verification.

The engine must never label a placeholder, default or generic avatar as a
verified profile photo, and must never claim an account has no picture when
the image simply could not be checked.  This module provides:

* static classification of avatar URLs (missing / placeholder / unknown);
* pure-Python image header inspection (PNG, GIF, JPEG, WebP, BMP) to reject
  tracking pixels and tiny placeholder icons without Pillow;
* optional remote verification of the image URL (status, content type,
  dimensions) that upgrades a candidate URL to ``present`` only when the
  fetched bytes are a valid non-placeholder raster image.

Status values
-------------
``present``
    A non-placeholder image URL was found and the image bytes were verified
    (or a verified embedded data image).
``placeholder``
    The URL/bytes are a known placeholder, default or generated avatar.
``missing``
    No profile image URL was found (or the avatar URL returned 404/410).
``unknown``
    An image URL exists but could not be verified (network error, non-image
    response, SVG/vector icon, etc.).  ``has_pfp`` is ``None``.
"""

from __future__ import annotations

import asyncio
import base64
import re
import struct
import urllib.parse
from dataclasses import dataclass
from typing import Any, Iterable

import httpx

PFP_STATUSES = ("present", "placeholder", "missing", "unknown")

_PLACEHOLDER_TOKEN_RE = re.compile(
    r"(?:^|[/_.\-])(?:default|defaults|placeholder|blank|anonymous|generic|"
    r"silhouette|sprite|logo|icons?|identicon|no[-_ ]?(?:avatar|photo|image|pic)|"
    r"grey[-_ ]?avatar|gray[-_ ]?avatar|mystery|unknown|guest|spacer|pixel|"
    r"transparent|empty|1x1)(?=[/_.\-]|$)",
    re.IGNORECASE)
_PLACEHOLDER_PHRASES = (
    "default_profile", "default_avatar", "default-avatar", "default-og",
    "default_open_graph", "default-open-graph", "og-default", "og_default",
    "open_graph_1200", "avatar-default", "avatar_default", "profile-default",
    "profile_default", "user-default", "user_default", "no-avatar",
    "no_avatar", "no-photo", "no_photo", "no-image", "no_image",
    "avatar-placeholder", "profile-placeholder", "placeholder-avatar",
    "default-user", "default_user",
)
_PLACEHOLDER_HOSTS = (
    "ui-avatars.com", "dicebear.com", "robohash.org", "placeholder.com",
    "placehold.co", "placehold.it", "fakeimg.pl", "lorempixel.com",
)
_GENERATED_GRAVATAR_D = frozenset({
    "identicon", "mp", "mm", "mystery", "retro", "robohash", "blank",
    "monsterid", "wavatar", "404", "mp", "retro",
})


def _is_placeholder_url(url: str) -> tuple[bool, str]:
    text = str(url or "").strip()
    if not text:
        return False, ""
    try:
        parts = urllib.parse.urlsplit(text)
    except ValueError:
        return False, ""
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path_query = urllib.parse.unquote(f"{parts.path}?{parts.query}").casefold()
    if host and any(host == bad or host.endswith("." + bad)
                    for bad in _PLACEHOLDER_HOSTS):
        return True, f"Generated/placeholder avatar service ({host})."
    if host == "gravatar.com" or host.endswith(".gravatar.com"):
        try:
            q = urllib.parse.parse_qs(parts.query)
        except ValueError:
            q = {}
        d = str((q.get("d") or q.get("default") or [""])[0]).strip().casefold()
        if d in _GENERATED_GRAVATAR_D:
            return True, f"Gravatar default placeholder avatar (d={d})."
    if any(phrase in path_query for phrase in _PLACEHOLDER_PHRASES):
        return True, "Avatar URL uses a known placeholder/default filename."
    if _PLACEHOLDER_TOKEN_RE.search(path_query):
        return True, "Avatar URL path contains a placeholder/icon token."
    path_lower = parts.path.lower().split("?", 1)[0]
    if path_lower.endswith((".svg", ".svgz")):
        return True, "SVG vector icon is treated as a placeholder, not a profile photo."
    return False, ""


# ── pure-Python image dimensions ─────────────────────────────────────────
def image_info(data: bytes, content_type: str = "") -> tuple[int, int, str] | None:
    """Return ``(width, height, format)`` from image header bytes, or None."""
    if not data:
        return None
    # PNG
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        if data[12:16] == b"IHDR":
            width, height = struct.unpack(">II", data[16:24])
            return int(width), int(height), "png"
        return None
    # GIF
    if data[:6] in (b"GIF87a", b"GIF89a") and len(data) >= 10:
        width, height = struct.unpack("<HH", data[6:10])
        return int(width), int(height), "gif"
    # BMP
    if data.startswith(b"BM") and len(data) >= 26:
        width, height = struct.unpack("<ii", data[18:26])
        return abs(int(width)), abs(int(height)), "bmp"
    # JPEG
    if data.startswith(b"\xff\xd8"):
        i = 2
        length = len(data)
        while i + 9 < length:
            if data[i] != 0xFF:
                i += 1
                continue
            while i < length and data[i] == 0xFF:
                i += 1
            if i >= length:
                break
            marker = data[i]
            i += 1
            if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
                continue
            if marker == 0x01:
                continue
            if i + 2 > length:
                break
            seg_len = int.from_bytes(data[i:i + 2], "big")
            if seg_len < 2:
                break
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                          0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                if i + 6 < length:
                    height = int.from_bytes(data[i + 3:i + 5], "big")
                    width = int.from_bytes(data[i + 5:i + 7], "big")
                    return int(width), int(height), "jpeg"
                break
            i += seg_len
        return None
    # WebP
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
        chunk = data[12:16]
        if chunk == b"VP8X":
            width = 1 + int.from_bytes(data[24:27], "little")
            height = 1 + int.from_bytes(data[27:30], "little")
            return int(width), int(height), "webp"
        if chunk == b"VP8 " and data[23:26] == b"\x9d\x01\x2a":
            width, height = struct.unpack("<HH", data[26:30])
            return int(width & 0x3FFF), int(height & 0x3FFF), "webp"
        if chunk == b"VP8L" and data[20] == 0x2F and len(data) >= 25:
            bits = int.from_bytes(data[21:25], "little")
            width = (bits & 0x3FFF) + 1
            height = ((bits >> 14) & 0x3FFF) + 1
            return int(width), int(height), "webp"
    return None


def _result(status: str, reason: str, *, width: int | None = None,
            height: int | None = None, has_pfp: bool | None = None) -> dict[str, Any]:
    if has_pfp is None:
        has_pfp = True if status == "present" else (
            False if status in ("placeholder", "missing") else None)
    return {
        "has_pfp": has_pfp,
        "pfp_status": status,
        "pfp_reason": reason,
        "pfp_width": width,
        "pfp_height": height,
    }


def _looks_svg(data: bytes, content_type: str = "") -> bool:
    if "svg" in (content_type or "").lower():
        return True
    head = data[:512].lstrip().lower()
    return head.startswith(b"<svg") or b"<svg" in head


def classify_image_bytes(data: bytes, content_type: str = "") -> dict[str, Any]:
    """Validate fetched image bytes as a real (non-placeholder) profile photo."""
    if not data:
        return _result("unknown", "Avatar URL returned an empty response.")
    if _looks_svg(data, content_type):
        return _result("placeholder",
                       "SVG/vector image is treated as a placeholder/icon, not a verified profile photo.")
    info = image_info(data, content_type)
    if info is None:
        ctype = (content_type or "").split(";", 1)[0].strip().lower()
        if ctype and not ctype.startswith("image/"):
            return _result("unknown",
                           f"Avatar URL returned non-image content ({ctype or 'unknown'}).")
        return _result("unknown",
                       "Avatar response was not a recognised raster image.")
    width, height, fmt = info
    if width <= 0 or height <= 0:
        return _result("unknown", "Avatar image has invalid dimensions.")
    if width <= 8 or height <= 8 or (width * height) < 64:
        return _result("placeholder",
                       f"Tiny placeholder/tracking image ({width}x{height}).",
                       width=width, height=height)
    return _result("present",
                   f"Verified {fmt.upper()} profile image ({width}x{height}).",
                   width=width, height=height)


def _decode_data_uri(url: str) -> bytes | None:
    text = str(url or "").strip()
    if not text.lower().startswith("data:"):
        return None
    try:
        header, payload = text.split(",", 1)
    except ValueError:
        return None
    if ";base64" in header.lower():
        try:
            return base64.b64decode(payload, validate=False)
        except Exception:
            return None
    try:
        return urllib.parse.unquote_to_bytes(payload)
    except Exception:
        return None


def classify_avatar_static(avatar_url: str,
                           *, og_image_placeholder: bool = False) -> dict[str, Any]:
    """Classify an avatar URL without network access.

    Returns a dict with ``has_pfp``, ``pfp_status``, ``pfp_reason``,
    ``pfp_width`` and ``pfp_height``.  Non-placeholder remote URLs remain
    ``unknown`` until :func:`verify_avatar_url` checks the actual image.
    """
    url = str(avatar_url or "").strip()
    if not url:
        if og_image_placeholder:
            return _result("placeholder",
                           "Default Open Graph image is a placeholder avatar.")
        return _result("missing", "No profile image found on the page.")
    if og_image_placeholder and url.lower().startswith(("http://", "https://", "//")):
        # The page parser already identified this exact image as a default
        # Open Graph placeholder; never upgrade it via remote verification even
        # if the URL does not match a generic filename token.
        return _result("placeholder",
                       "Default Open Graph image is a placeholder avatar.")
    if url.lower().startswith("data:"):
        data = _decode_data_uri(url)
        if data is None:
            return _result("unknown", "Embedded data image could not be decoded.")
        return classify_image_bytes(data, "image/svg+xml"
                                    if b"<svg" in data[:512].lower() else "")
    if url.startswith("//"):
        url = "https:" + url
    if not url.lower().startswith(("http://", "https://")):
        return _result("unknown",
                       "Avatar URL is not an absolute http(s) address.")
    placeholder, reason = _is_placeholder_url(url)
    if placeholder:
        return _result("placeholder", reason)
    return _result("unknown",
                   "Avatar URL found; image content not yet verified.")


async def verify_avatar_url(avatar_url: str, client: httpx.AsyncClient, *,
                            timeout: float = 10.0,
                            max_bytes: int = 262_144) -> dict[str, Any]:
    """Fetch an avatar URL through ``client`` and validate the image bytes."""
    static = classify_avatar_static(avatar_url)
    if static["pfp_status"] != "unknown":
        return static
    url = str(avatar_url or "").strip()
    if url.startswith("//"):
        url = "https:" + url
    try:
        async with client.stream("GET", url, timeout=timeout,
                                 follow_redirects=True) as response:
            status = int(response.status_code)
            if status in (404, 410):
                return _result("missing",
                               f"Avatar URL returned HTTP {status} (no image available).")
            if status >= 400:
                return _result("unknown",
                               f"Avatar fetch returned HTTP {status}; picture not confirmed.")
            ctype = response.headers.get("content-type", "")
            ctype_main = ctype.split(";", 1)[0].strip().lower()
            if ctype_main and not ctype_main.startswith(("image/", "application/octet-stream")):
                return _result("unknown",
                               f"Avatar URL returned non-image content ({ctype_main}).")
            chunks: list[bytes] = []
            read = 0
            async for chunk in response.aiter_bytes():
                if not chunk:
                    continue
                take = chunk[:max(0, max_bytes - read)]
                chunks.append(take)
                read += len(take)
                if read >= max_bytes:
                    break
            data = b"".join(chunks)
            return classify_image_bytes(data, ctype)
    except Exception as exc:
        detail = str(exc).strip().splitlines()[0][:120] if str(exc).strip() else type(exc).__name__
        return _result("unknown", f"Avatar fetch failed ({type(exc).__name__}: {detail}).")


def _apply(hit: Any, result: dict[str, Any]) -> None:
    hit.has_pfp = result.get("has_pfp")
    hit.pfp_status = str(result.get("pfp_status") or "")
    hit.pfp_reason = str(result.get("pfp_reason") or "")
    hit.pfp_width = result.get("pfp_width")
    hit.pfp_height = result.get("pfp_height")


async def verify_hits_pfp(
    hits: Iterable[Any],
    *,
    timeout: float = 10.0,
    proxies: tuple[str, ...] = (),
    verify_tls: bool = True,
    use_env_proxy: bool = False,
    transport: httpx.AsyncBaseTransport | None = None,
    concurrency: int = 8,
) -> None:
    """Verify pending ``unknown`` PFP rows in-place for confirmed hits.

    Only rows with ``pfp_status == "unknown"`` and an absolute http(s)
    ``avatar_url`` are fetched; placeholders and missing rows are never
    upgraded, and duplicate avatar URLs are fetched once.
    """
    pending: dict[str, list[Any]] = {}
    for hit in hits:
        if getattr(hit, "pfp_status", "") != "unknown":
            continue
        url = str(getattr(hit, "avatar_url", "") or "").strip()
        if not url.lower().startswith(("http://", "https://")):
            continue
        pending.setdefault(url, []).append(hit)
    if not pending:
        return
    proxy = None
    if proxies:
        try:
            from .tools_handler import _normalize_proxy_pool
            proxy = _normalize_proxy_pool(proxies)[0]
        except Exception:
            proxy = None
    headers = {
        "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                       "AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/126.0 Safari/537.36"),
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
    }
    limits = httpx.Limits(max_connections=max(2, concurrency),
                          max_keepalive_connections=max(2, concurrency))
    semaphore = asyncio.Semaphore(max(1, concurrency))
    try:
        from . import utils
        ssl_verify = utils.ssl_verify(verify_tls)
    except Exception:
        ssl_verify = verify_tls
    async with httpx.AsyncClient(
            transport=transport, proxy=proxy, verify=ssl_verify,
            trust_env=use_env_proxy and proxy is None, headers=headers,
            limits=limits, timeout=timeout) as client:
        async def one(url: str) -> tuple[str, dict[str, Any]]:
            async with semaphore:
                result = await verify_avatar_url(url, client, timeout=timeout)
                return url, result

        results = await asyncio.gather(*(one(url) for url in pending),
                                       return_exceptions=True)
    for url, result in zip(pending, results):
        if isinstance(result, BaseException):
            info = _result("unknown",
                           f"Avatar verification failed ({type(result).__name__}).")
        else:
            _, info = result
        for hit in pending[url]:
            _apply(hit, info)
