"""Page inspection and evidence extraction for username searches.

Search snippets are never treated as evidence.  Every row in a username
report comes from fetching the page itself and extracting a structured
``Evidence`` record:

* HTTP status code and final URL after redirects
* page metadata (title, meta description, Open Graph, canonical link)
* identity fields (handle, display name, bio, avatar, user ID, verified flag,
  follower/following counts, location, external links)
* JSON-LD structured data
* a signal label (``profile_match``, ``weak_mention``, ``not_found``,
  ``blocked`` or ``error``) and a human-readable ``detail`` explaining it

The module has no persistent state: nothing is stored between runs.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import urllib.parse
from dataclasses import asdict, dataclass, field
from typing import Any, Iterable

import httpx

from . import platforms, utils
from .url_normalizer import normalize_url

logger = logging.getLogger(__name__)

SIGNALS = ("profile_match", "weak_mention", "not_found", "blocked", "error")

SIGNAL_LABELS = {
    "profile_match": "Profile match",
    "weak_mention": "Weak mention",
    "not_found": "Not found",
    "blocked": "Blocked",
    "error": "Error",
}

DEFAULT_USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/126.0 Safari/537.36")
MAX_BODY_SCAN = 2_000_000
MAX_REDIRECTS = 5

#: Titles/body text that mean the account does not exist.
_MISSING_MARKERS = (
    "404", "not found", "page not found", "doesn't exist", "does not exist",
    "user not found", "profile not found", "account not found",
    "no such user", "unknown user", "no longer available", "no longer exists",
    "account suspended", "account deactivated", "has been deleted",
    "has been suspended", "has been removed", "has been terminated",
    "is unavailable", "couldn't find", "could not find", "no member",
    "no profile", "invalid user", "not a valid", "doesnt exist",
    "не существует", "не найден", "не найдена", "страница не найдена",
)
_EMBEDDED_MISSING = re.compile(
    r'"(?:httpStatus|status)"\s*:\s*404|"httpErrorPage"|"errorPage"\s*:\s*true',
    re.IGNORECASE)
_BLOCK_MARKERS = (
    "captcha", "recaptcha", "hcaptcha", "turnstile", "verify you are human",
    "just a moment", "checking your browser", "cf-challenge", "bot detection",
    "attention required", "access denied", "too many requests",
    "rate limit", "temporarily blocked", "cloudflare challenge",
    "enable javascript and cookies to continue", "ddos protection",
)
_HEAD_MARKERS = ("<html", "<head", "<body", "<!doctype")
_HANDLE_CHARS = "A-Za-z0-9_.-"
_HANDLE_KEYS = (
    "uniqueId", "vanityChannelUrl", "canonicalBaseUrl", "alternateName",
    "username", "login", "screen_name",
)
_HANDLE_JSON = re.compile(
    r'"(?:' + "|".join(_HANDLE_KEYS) + r')"\s*:\s*"([^"]{1,200})"',
    re.IGNORECASE)
_USER_ID_RE = re.compile(
    r'"(?:user_?id|userId|uid|id|externalId|did|steamid)"\s*:\s*["\']?'
    r'([A-Za-z0-9_.:-]{2,80})["\']?', re.IGNORECASE)
_DATA_USER_ID_RE = re.compile(r'data-user-id=["\']([^"\']{2,80})["\']',
                              re.IGNORECASE)
_EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_SOCIAL_RE = re.compile(
    r"(?:twitter\.com|x\.com|instagram\.com|tiktok\.com|youtube\.com|"
    r"github\.com|gitlab\.com|linkedin\.com/in|facebook\.com|reddit\.com/u|"
    r"discord\.gg|discord\.com/users|t\.me|bsky\.app/profile|"
    r"twitch\.tv|steamcommunity\.com|keybase\.io|linktr\.ee|medium\.com)/"
    r"([A-Za-z0-9_.\-]{2,64})", re.IGNORECASE)
_SKIP_LINK_HOSTS = (
    "cdn", "static", "assets", "img", "images", "fonts", "css", "js",
    "pixel", "analytics", "tracking", "ads", "ad", "beacon", "widget",
    "doubleclick", "googlesyndication", "googleadservices", "amazon-adsystem",
    "gstatic", "googleapis", "cloudflare", "cloudfront", "akamai",
)
_PROFILE_WORDS = (
    "profile", "bio", "about", "follower", "followers", "following",
    "joined", "member since", "posts", "channel", "user", "account",
    "ranking", "reputation", "contributions", "repositories", "projects",
    "subscribers", "friends", "karma", "steam", "gamer", "welcome",
)
_GENERIC_DISPLAY_SUFFIXES = (
    " - overview", " · github", " | twitter", " on instagram", " - youtube",
    " | linkedin", " on x", " (@", " • instagram photos and videos",
)


@dataclass
class Evidence:
    """Structured evidence for one fetched page (one report row)."""

    query: str = ""
    url: str = ""
    final_url: str = ""
    status: int = 0
    signal: str = "error"
    detail: str = ""
    engine: str = ""
    source_engines: list[str] = field(default_factory=list)
    platform: str = ""
    category: str = ""
    handle: str = ""
    title: str = ""
    meta_description: str = ""
    og_title: str = ""
    og_description: str = ""
    og_image: str = ""
    canonical: str = ""
    display_name: str = ""
    bio: str = ""
    avatar_url: str = ""
    user_id: str = ""
    verified: bool = False
    followers: int | None = None
    following: int | None = None
    location: str = ""
    external_links: list[str] = field(default_factory=list)
    jsonld: list[dict[str, Any]] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    social_handles: dict[str, str] = field(default_factory=dict)
    visible_mention: bool = False
    visible_context: str = ""  # "profile", "incidental" or ""
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _as_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    text = utils.clean_text(value).replace(",", "").strip()
    if not text:
        return None
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([kKmMbB])?", text)
    if not match:
        return None
    number = float(match.group(1))
    suffix = (match.group(2) or "").casefold()
    if suffix == "k":
        number *= 1_000
    elif suffix == "m":
        number *= 1_000_000
    elif suffix == "b":
        number *= 1_000_000_000
    return int(number)


def _clean_display(value: str) -> str:
    text = utils.clean_text(value)
    lowered = text.casefold()
    for suffix in _GENERIC_DISPLAY_SUFFIXES:
        if suffix == " (@" and " (@" in text:
            text = text[:text.index(" (@")].strip()
            lowered = text.casefold()
        elif lowered.endswith(suffix):
            text = text[: -len(suffix)].strip()
            lowered = text.casefold()
    return text[:120]


def _meta(soup, attribute: str, value: str) -> str:
    node = soup.find("meta", attrs={attribute: value})
    if not node:
        return ""
    return utils.clean_text(node.get("content", "") or "")


def _parse_jsonld(soup) -> list[dict[str, Any]]:
    import json as _json

    blocks: list[dict[str, Any]] = []
    for node in soup.find_all("script", attrs={"type": re.compile(
            r"application/ld\+json", re.IGNORECASE)}):
        raw = (node.string or node.get_text() or "").strip()
        if not raw:
            continue
        if raw.startswith("<!--"):
            raw = raw[4:]
        if raw.endswith("-->"):
            raw = raw[:-3]
        raw = raw.strip()
        try:
            parsed = _json.loads(raw, strict=False)
        except Exception:
            continue
        stack = parsed if isinstance(parsed, list) else [parsed]
        for item in stack:
            if not isinstance(item, dict):
                continue
            graph = item.get("@graph")
            if isinstance(graph, list):
                for entry in graph:
                    if isinstance(entry, dict):
                        blocks.append(entry)
            else:
                blocks.append(item)
    return blocks[:20]


def _jsonld_value(blocks: Iterable[dict[str, Any]], keys: tuple[str, ...]) -> Any:
    for block in blocks:
        for key in keys:
            value = block.get(key)
            if value not in (None, "", [], {}):
                return value
    return None


def _jsonld_str(value: Any) -> str:
    if isinstance(value, dict):
        for key in ("url", "contentUrl", "name", "@id", "value"):
            if isinstance(value.get(key), str) and value[key].strip():
                return utils.clean_text(value[key])
        return ""
    if isinstance(value, list):
        for item in value:
            text = _jsonld_str(item)
            if text:
                return text
        return ""
    if value is None:
        return ""
    return utils.clean_text(str(value))


def _handle_from_value(value: str) -> str:
    text = utils.clean_text(value).strip("\"'")
    if not text:
        return ""
    text = text.split("?", 1)[0].split("#", 1)[0]
    if "/" in text:
        text = [part for part in text.split("/") if part][-1]
    return text.lstrip("@~").strip()


def _mentions(text: str, username: str) -> bool:
    if not text or not username:
        return False
    pattern = (rf"(?<![{_HANDLE_CHARS}]){re.escape(username)}"
               rf"(?![{_HANDLE_CHARS}])")
    return re.search(pattern, text, re.IGNORECASE) is not None


def _profile_context(text: str, username: str) -> bool:
    """True when ``username`` appears in a profile-like part of visible text."""
    if not text or not username:
        return False
    lowered = text.casefold()
    needle = username.casefold()
    if lowered.count(needle) >= 3:
        return True
    start = 0
    while True:
        index = lowered.find(needle, start)
        if index < 0:
            return False
        window = lowered[max(0, index - 160): index + len(needle) + 160]
        if any(word in window for word in _PROFILE_WORDS):
            return True
        start = index + len(needle)


def _looks_blocked(status: int, body_lower: str, title_lower: str) -> bool:
    if status in (401, 403, 407, 429):
        return True
    head = body_lower[:6000]
    title = title_lower[:500]
    if any(marker in head or marker in title for marker in _BLOCK_MARKERS):
        return True
    return False


def _looks_missing(status: int, title_lower: str, body_lower: str,
                   embedded_missing: bool) -> bool:
    if status in (404, 410):
        return True
    if embedded_missing:
        return True
    head_title = title_lower[:300]
    if any(marker in head_title for marker in _MISSING_MARKERS):
        return True
    # Strong body markers only in the first part of the page; a real profile
    # can mention "not found" in a post far below the profile header.
    head = body_lower[:8000]
    return any(marker in head for marker in (
        "user not found", "profile not found", "account not found",
        "page not found", "doesn't exist", "does not exist",
        "no longer available", "no such user", "unknown user",
        "не существует", "не найден", "не найдена",
    ))


def _external_links(soup, base_url: str) -> tuple[list[str], dict[str, str]]:
    parsed_base = urllib.parse.urlsplit(base_url)
    base_host = (parsed_base.hostname or "").lower().lstrip("www.")
    links: list[str] = []
    social: dict[str, str] = {}
    seen: set[str] = set()
    for node in soup.find_all("a", href=True):
        href = str(node.get("href") or "").strip()
        if not href or href.startswith(("#", "javascript:", "mailto:",
                                        "tel:")):
            continue
        absolute = urllib.parse.urljoin(base_url, href)
        if not absolute.startswith(("http://", "https://")):
            continue
        parsed = urllib.parse.urlsplit(absolute)
        host = (parsed.hostname or "").lower().lstrip("www.")
        if not host or "." not in host:
            continue
        if host == base_host or host.endswith("." + base_host):
            continue
        if any(host == bad or host.startswith(bad + ".")
               or host.endswith("." + bad) for bad in _SKIP_LINK_HOSTS):
            continue
        normalized = normalize_url(absolute) or absolute
        if normalized in seen:
            continue
        seen.add(normalized)
        if len(links) < 25:
            links.append(normalized)
        match = _SOCIAL_RE.search(absolute)
        if match:
            handle = match.group(1).rstrip("/")
            if handle.casefold() not in (
                    "explore", "search", "home", "feed", "login", "signup",
                    "settings", "about", "help", "topics", "tags",
                    "trending", "share", "intent"):
                label = match.group(0).split("/", 1)[0]
                social.setdefault(label, handle)
    return links, social


def _counts_from_text(text: str, keys: tuple[str, ...]) -> int | None:
    for key in keys:
        match = re.search(
            rf'"?(?:{key})"?\s*[:=]\s*"?([0-9][0-9,.\s]*[kKmMbB]?)"?',
            text, re.IGNORECASE)
        if match:
            value = _as_int(match.group(1))
            if value is not None:
                return value
    lowered = text.casefold()
    for key in keys:
        match = re.search(
            rf"([0-9][0-9,.]*\s*[kKmMbB]?)\s+{re.escape(key.replace('_', ' '))}",
            lowered)
        if match:
            value = _as_int(match.group(1))
            if value is not None:
                return value
    return None


def _followers_following(text: str, blocks: list[dict[str, Any]]
                         ) -> tuple[int | None, int | None]:
    followers = None
    following = None
    for block in blocks:
        for key in ("followers", "followerCount", "followersCount",
                    "followers_count", "follower_count",
                    "subscriberCount", "subscribers"):
            if key in block:
                followers = _as_int(block.get(key))
                if followers is not None:
                    break
        for key in ("following", "followingCount", "following_count",
                    "friendsCount", "friends_count"):
            if key in block:
                following = _as_int(block.get(key))
                if following is not None:
                    break
        if followers is not None and following is not None:
            break
    if followers is None:
        followers = _counts_from_text(
            text, ("followers", "followers_count", "follower_count",
                   "subscribers", "subscriber_count", "subscriberCount"))
    if following is None:
        following = _counts_from_text(
            text, ("following", "following_count", "friends",
                   "friends_count"))
    return followers, following


def _verified(text: str, blocks: list[dict[str, Any]]) -> bool:
    for block in blocks:
        for key in ("verified", "isVerified", "is_verified"):
            value = block.get(key)
            if value is True or str(value).strip().casefold() == "true":
                return True
    return bool(re.search(
        r'"is_verified"\s*:\s*true|"verified"\s*:\s*(?:true|1)|'
        r'aria-label=["\']verified(?: account)?["\']',
        text, re.IGNORECASE))


def _location(blocks: list[dict[str, Any]], text: str,
              soup) -> str:
    for block in blocks:
        for key in ("location", "address", "homeLocation", "basedIn"):
            value = _jsonld_str(block.get(key))
            if value:
                return value[:120]
    for attr, name in (("name", "geo.placename"), ("property", "og:locality")):
        node = soup.find("meta", attrs={attr: name})
        if node and node.get("content"):
            return utils.clean_text(node.get("content"))[:120]
    match = re.search(r'"location"\s*:\s*"([^"]{2,120})"', text)
    return utils.clean_text(match.group(1)) if match else ""


def _avatar_from_jsonld(blocks: list[dict[str, Any]]) -> str:
    for block in blocks:
        for key in ("image", "avatar", "avatarUrl", "avatar_url",
                    "profilePicture", "thumbnailUrl"):
            value = block.get(key)
            if isinstance(value, dict):
                url = value.get("url") or value.get("contentUrl")
                if isinstance(url, str) and url.startswith(("http://",
                                                              "https://")):
                    return url
            elif isinstance(value, list):
                for item in value:
                    url = item.get("url") if isinstance(item, dict) else item
                    if isinstance(url, str) and url.startswith(("http://",
                                                                  "https://")):
                        return url
            elif isinstance(value, str) and value.startswith(("http://",
                                                              "https://")):
                return value
    return ""


def extract_evidence(query: str, url: str, status: int, final_url: str,
                     body: str, error: str = "",
                     content_type: str = "") -> Evidence:
    """Build an :class:`Evidence` row from a fetched page body.

    Pure function: no network access.  One of the five signal labels is
    always assigned and ``detail`` explains the decision.
    """
    from bs4 import BeautifulSoup

    target = str(query or "").strip().lstrip("@")
    raw_url = str(url or "").strip()
    fin = str(final_url or url or "").strip()
    status_int = int(status or 0)
    evidence = Evidence(
        query=target,
        url=normalize_url(raw_url) or raw_url,
        final_url=normalize_url(fin) or fin,
        status=status_int,
        platform="",
        category="",
        handle=target,
    )
    try:
        detected = platforms.detect_profiles(fin or raw_url)
        if detected:
            evidence.platform = str(detected[0].get("platform") or "")
            evidence.category = str(detected[0].get("category") or "")
    except Exception:
        pass

    if error:
        evidence.signal = "error"
        evidence.error = str(error)
        evidence.detail = f"Page could not be fetched: {error}"
        return evidence
    if status_int and (status_int >= 500 or status_int == 0):
        evidence.signal = "error"
        evidence.error = f"HTTP {status_int}"
        evidence.detail = f"The page returned HTTP {status_int}."
        return evidence

    text_body = body or ""
    body_scan = text_body[:MAX_BODY_SCAN]
    body_lower = body_scan.casefold()
    soup = BeautifulSoup(body_scan, "html.parser")
    title_node = soup.find("title")
    title = utils.clean_text(title_node.get_text(" ", strip=True)) if title_node else ""
    meta_description = _meta(soup, "name", "description")
    og_title = (_meta(soup, "property", "og:title")
                or _meta(soup, "name", "twitter:title"))
    og_description = (_meta(soup, "property", "og:description")
                      or _meta(soup, "name", "twitter:description"))
    og_image = (_meta(soup, "property", "og:image")
                or _meta(soup, "name", "twitter:image")
                or _meta(soup, "name", "twitter:image:src"))
    canonical_node = soup.find("link", rel=lambda value: value and (
        "canonical" in ([value] if isinstance(value, str) else list(value))))
    canonical = ""
    if canonical_node:
        canonical = urllib.parse.urljoin(
            fin or raw_url, utils.clean_text(canonical_node.get("href", "")))
    jsonld = _parse_jsonld(soup)

    # Identity fields.
    display = ""
    for block in jsonld:
        value = block.get("name") or block.get("headline")
        if isinstance(value, str) and value.strip():
            display = utils.clean_text(value)
            break
    h1 = soup.find("h1")
    h1_text = utils.clean_text(h1.get_text(" ", strip=True)) if h1 else ""
    if not display:
        display = og_title or h1_text or title
    display_name = _clean_display(display)
    bio = (_jsonld_str(_jsonld_value(jsonld, ("description", "bio",
                                               "summary")))
           or og_description or meta_description)
    bio = utils.clean_text(bio)[:400]
    avatar = (og_image or _avatar_from_jsonld(jsonld)
              or _meta(soup, "name", "twitter:image"))
    if not avatar:
        image_node = soup.find("img", attrs={
            "class": re.compile(r"avatar|profile|user", re.IGNORECASE)})
        if image_node and image_node.get("src"):
            avatar = urllib.parse.urljoin(fin or raw_url,
                                          str(image_node.get("src")))
    if avatar and avatar.startswith("//"):
        avatar = "https:" + avatar
    user_id = ""
    uid_match = _DATA_USER_ID_RE.search(body_scan)
    if not uid_match:
        uid_match = re.search(
            r'"(?:user_?id|userId|uid|externalId|did|steamid)"\s*:\s*'
            r'["\']?([A-Za-z0-9_.:-]{2,80})["\']?',
            body_scan[:180_000], re.IGNORECASE)
    if not uid_match:
        uid_match = re.search(
            r'"id"\s*:\s*["\']?([0-9]{3,30})["\']?',
            body_scan[:180_000], re.IGNORECASE)
    if uid_match:
        user_id = str(uid_match.group(1))[:80]
    if not user_id:
        for block in jsonld:
            for key in ("identifier", "@id", "url"):
                value = block.get(key)
                if isinstance(value, str) and re.search(r"[0-9]{3,}", value):
                    nums = re.findall(r"[0-9]{3,}", value)
                    if nums:
                        user_id = nums[-1][:80]
                        break
            if user_id:
                break
    verified = _verified(body_scan, jsonld)
    followers, following = _followers_following(body_scan, jsonld)
    location = _location(jsonld, body_scan, soup)
    for node in soup(["script", "style", "noscript", "template", "svg",
                      "iframe"]):
        node.decompose()
    # Visible text comes from the body, not the document head, so a word in
    # <title> cannot by itself create a profile-like context for an incidental
    # body mention.
    body_root = soup.body or soup
    visible = utils.clean_text(body_root.get_text(" ", strip=True))
    links, social = _external_links(soup, fin or raw_url)
    emails: list[str] = []
    for match in _EMAIL_RE.finditer(visible[:60_000]):
        value = match.group(0)
        if value.casefold().endswith((".png", ".jpg", ".jpeg", ".gif", ".svg",
                                      ".webp", ".css", ".js", ".ico")):
            continue
        if value not in emails:
            emails.append(value)
        if len(emails) >= 10:
            break
    handles_json = [_handle_from_value(m.group(1))
                    for m in _HANDLE_JSON.finditer(body_scan)]
    handles_json = [h for h in handles_json if h]
    canonical_joined = canonical

    evidence.title = title
    evidence.meta_description = meta_description
    evidence.og_title = og_title
    evidence.og_description = og_description
    evidence.og_image = og_image
    evidence.canonical = utils.clean_text(canonical_joined)
    evidence.display_name = display_name
    evidence.bio = bio
    evidence.avatar_url = avatar if isinstance(avatar, str) else ""
    evidence.user_id = user_id
    evidence.verified = bool(verified)
    evidence.followers = followers
    evidence.following = following
    evidence.location = location
    evidence.external_links = links
    evidence.jsonld = jsonld
    evidence.emails = emails
    evidence.social_handles = social
    # Prefer the structured handle that matches the queried username.
    for handle in handles_json:
        if target and handle.casefold() == target.casefold():
            evidence.handle = handle
            break

    title_lower = title.casefold()
    heading_text = " ".join(part for part in (
        title, og_title, h1_text, display_name) if part)
    metadata_text = " ".join(part for part in (
        title, meta_description, og_title, og_description) if part)
    canonical_handle = _handle_from_value(canonical_joined) if canonical_joined else ""
    final_handle = _handle_from_value(str(fin or raw_url))

    if _looks_blocked(status_int, body_lower, title_lower):
        evidence.signal = "blocked"
        if any(marker in body_lower[:6000] or marker in title_lower
               for marker in ("captcha", "recaptcha", "hcaptcha", "turnstile",
                              "verify you are human", "just a moment",
                              "checking your browser", "cf-challenge",
                              "cloudflare", "attention required")):
            evidence.detail = "Blocked by a bot challenge or CAPTCHA page."
        elif status_int == 429:
            evidence.detail = "Blocked by rate limiting (HTTP 429)."
        else:
            evidence.detail = f"Blocked by the server (HTTP {status_int or '403'})."
        return evidence

    if _looks_missing(status_int, title_lower, body_lower,
                      bool(_EMBEDDED_MISSING.search(body_scan))):
        evidence.signal = "not_found"
        if status_int in (404, 410):
            evidence.detail = f"The page returned HTTP {status_int}; profile does not exist."
        else:
            evidence.detail = "The page is a soft 404 or says the account does not exist."
        return evidence

    if not target:
        evidence.signal = "not_found"
        evidence.detail = "No username was supplied for page matching."
        return evidence

    matched_title = bool(title and _mentions(title, target))
    matched_og_title = bool(og_title and _mentions(og_title, target))
    matched_meta = bool(meta_description and _mentions(meta_description, target)
                        ) or bool(og_description and _mentions(og_description,
                                                               target))
    matched_display = bool(display_name and _mentions(display_name, target))
    matched_url = _mentions(urllib.parse.unquote(fin or raw_url), target)
    matched_canonical = bool(canonical_joined and _mentions(
        urllib.parse.unquote(canonical_joined), target))
    matched_structured = any(h.casefold() == target.casefold()
                             for h in handles_json) or bool(
        user_id and user_id.casefold() == target.casefold())
    matched_jsonld_any = False
    for block in jsonld:
        blob = json.dumps(block, ensure_ascii=False)
        if _mentions(blob, target):
            matched_jsonld_any = True
            break
    visible_match = bool(visible and _mentions(visible, target))
    profile_context = bool(visible and _profile_context(visible, target))
    evidence.visible_mention = visible_match
    evidence.visible_context = ("profile" if visible_match and profile_context
                                else "incidental" if visible_match else "")
    profile_url_shape = False
    if _mentions(urllib.parse.unquote(str(fin or raw_url)), target) and (
            final_handle.casefold() == target.casefold()
            or canonical_handle.casefold() == target.casefold()):
        # Handle appears at the end of the URL path / query (profile shape).
        profile_url_shape = True

    # Collect the signals that make this a profile.
    hits: list[str] = []
    if matched_title:
        hits.append("page title")
    if matched_og_title:
        hits.append("og:title")
    if matched_meta:
        hits.append("meta/og:description")
    if matched_display and not (matched_title or matched_og_title or matched_meta):
        hits.append("display name")
    if matched_structured:
        hits.append("structured identity data")
    if matched_jsonld_any and not matched_structured:
        hits.append("JSON-LD structured data")
    if matched_canonical and canonical_handle.casefold() == target.casefold():
        hits.append("canonical URL")
    if profile_url_shape:
        hits.append("profile URL")
    if visible_match and profile_context:
        hits.append("visible profile content")

    # A URL that merely contains the handle (e.g. a search query page) is not
    # proof.  Require either a page-content signal or a canonical/structured
    # profile handle match.
    strong = bool(matched_title or matched_og_title or matched_meta
                  or matched_structured
                  or matched_jsonld_any
                  or (matched_canonical
                      and canonical_handle.casefold() == target.casefold())
                  or (visible_match and profile_context))
    if strong:
        evidence.signal = "profile_match"
        unique_hits = list(dict.fromkeys(hits))
        evidence.detail = "Handle found in " + ", ".join(unique_hits) + "."
        return evidence

    if visible_match:
        evidence.signal = "weak_mention"
        evidence.detail = ("Username appears only in page text without "
                           "profile evidence (incidental mention).")
        return evidence

    if profile_url_shape:
        evidence.signal = "weak_mention"
        evidence.detail = ("URL matches a profile shape, but the page did not "
                           "confirm the handle.")
        return evidence

    evidence.signal = "not_found"
    evidence.detail = "Page loaded but the username was not found on it."
    return evidence


def inspect_page(url: str, status: int, final_url: str, body: str,
                 query: str, error: str = "",
                 content_type: str = "") -> Evidence:
    """Compatibility wrapper using the same argument order as pagescan."""
    return extract_evidence(query, url, status, final_url, body, error=error,
                            content_type=content_type)


def _evidence_error(query: str, url: str, error: str) -> Evidence:
    return Evidence(query=str(query or "").lstrip("@"),
                    url=normalize_url(url) or url,
                    final_url=normalize_url(url) or url,
                    status=0, signal="error", detail=f"Page could not be fetched: {error}",
                    error=str(error))


async def fetch_and_inspect(
    url: str,
    username: str,
    *,
    client: httpx.AsyncClient | None = None,
    timeout: float = 15.0,
    verify_tls: bool = True,
    proxies: tuple[str, ...] = (),
    use_env_proxy: bool = False,
    proxy_manager: Any = None,
    retries: int = 2,
) -> Evidence:
    """Fetch one page and return its evidence row.

    Network errors are retried a bounded number of times (default 2).  HTTP
    4xx responses other than 429 are not retried.  429/503 responses are
    retried with exponential backoff.  Proxy usage is recorded by class only.
    """
    target = str(username or "").strip().lstrip("@")
    owned = None
    active = client
    attempts = max(1, int(retries) + 1)
    last_error = ""
    if active is None:
        proxy = None
        if proxy_manager is not None:
            proxy = proxy_manager.next_proxy()
        elif proxies:
            from .tools_handler import _normalize_proxy_pool
            proxy = _normalize_proxy_pool(proxies)[0]
        if proxy_manager is not None:
            proxy_manager.log_use(proxy, "page_fetch")
        owned = httpx.AsyncClient(
            proxy=proxy, verify=utils.ssl_verify(verify_tls),
            trust_env=use_env_proxy and proxy is None,
            follow_redirects=True, timeout=timeout,
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=4))
        active = owned
    try:
        status = 0
        final_url = url
        body = ""
        content_type = ""
        for attempt in range(attempts):
            try:
                response = await active.get(url, timeout=timeout,
                                            follow_redirects=True)
                status = int(response.status_code)
                final_url = str(response.url)
                content_type = response.headers.get("content-type", "")
                body = response.text[:MAX_BODY_SCAN]
                if status in (429, 503) and attempt + 1 < attempts:
                    await asyncio.sleep(min(8.0, 1.5 * (2 ** attempt)))
                    continue
                if status >= 400:
                    # 4xx other than 429 are not retried; inspect the page so
                    # the row records blocked/not_found with a clear detail.
                    return extract_evidence(target, url, status, final_url,
                                            body, content_type=content_type)
                return extract_evidence(target, url, status, final_url, body,
                                        content_type=content_type)
            except httpx.HTTPError as exc:
                last_error = f"{type(exc).__name__}: {str(exc).strip() or 'no response'}"
                if attempt + 1 < attempts:
                    await asyncio.sleep(min(6.0, 0.8 * (2 ** attempt)))
                    continue
            except Exception as exc:  # pragma: no cover - defensive
                last_error = f"{type(exc).__name__}: {exc}"
                break
        logger.warning("page fetch failed for %s: %s", url, last_error)
        return _evidence_error(target, url, last_error)
    finally:
        if owned is not None:
            await owned.aclose()
