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
import hashlib
import json
import logging
import re
import urllib.parse
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable

import httpx

from . import platforms, utils, validation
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
#: Explicit profile identity handle keys (generic ``username`` is often a
#: route/query echo in SPA data and is weaker evidence).
_HANDLE_JSON_STRONG = re.compile(
    r'"(?:' + "|".join(k for k in _HANDLE_KEYS if k != "username")
    + r')"\s*:\s*"([^"]{1,200})"', re.IGNORECASE)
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
    "avatar", "avatars", "scontent", "pbs", "twimg", "pinimg", "fbcdn",
    "cdninstagram", "ytimg", "ggpht", "tiktokcdn", "licdn", "scdn",
    "media-amazon", "media", "video", "videos",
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
    " - twitch", " on twitch", " / x", " - kick", " | patreon",
    " on facebook", " | facebook", " - github",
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
    jsonld: list[dict[str, Any]] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    social_handles: dict[str, str] = field(default_factory=dict)
    visible_mention: bool = False
    visible_context: str = ""  # "profile", "incidental" or ""
    fetched_at: str = ""
    content_sha256: str = ""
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


#: Platform-specific structured metadata extractors (Maigret/SOCID style,
#: adapted from StyxNet).  They fill fields the generic parsers may miss.
_SOCID_EXTRACTORS: dict[str, list[tuple[re.Pattern, dict[str, str]]]] = {
    "X (Twitter)": [
        (re.compile(r'"screen_name"\s*:\s*"(?P<v>[^"]+)"'), {"v": "display_name"}),
        (re.compile(r'"description"\s*:\s*"(?P<v>[^"]*)"'), {"v": "bio"}),
        (re.compile(r'"(?:rest_id|id_str)"\s*:\s*"(?P<v>\d{3,25})"'), {"v": "user_id"}),
        (re.compile(r'"id"\s*:\s*(?P<v>\d{3,20})'), {"v": "user_id"}),
        (re.compile(r'"profile_image_url(?:_https)?"\s*:\s*"(?P<v>[^"]+)"'), {"v": "avatar_url"}),
        (re.compile(r'"followers_count"\s*:\s*(?P<v>\d+)'), {"v": "followers"}),
        (re.compile(r'"friends_count"\s*:\s*(?P<v>\d+)'), {"v": "following"}),
        (re.compile(r'"created_at"\s*:\s*"(?P<v>[^"]+)"'), {"v": "join_date"}),
        (re.compile(r'"location"\s*:\s*"(?P<v>[^"]*)"'), {"v": "location"}),
    ],
    "Twitter/X": [],
    "GitHub": [
        (re.compile(r'"login"\s*:\s*"(?P<v>[^"]+)"'), {"v": "display_name"}),
        (re.compile(r'"bio"\s*:\s*"(?P<v>[^"]*)"'), {"v": "bio"}),
        (re.compile(r'"id"\s*:\s*(?P<v>\d{3,20})'), {"v": "user_id"}),
        (re.compile(r'"avatar_url"\s*:\s*"(?P<v>[^"]+)"'), {"v": "avatar_url"}),
        (re.compile(r'"followers"\s*:\s*(?P<v>\d+)'), {"v": "followers"}),
        (re.compile(r'"following"\s*:\s*(?P<v>\d+)'), {"v": "following"}),
        (re.compile(r'"company"\s*:\s*"(?P<v>[^"]+)"'), {"v": "location"}),
        (re.compile(r'"created_at"\s*:\s*"(?P<v>[^"]+)"'), {"v": "join_date"}),
        (re.compile(r'"location"\s*:\s*"(?P<v>[^"]+)"'), {"v": "location"}),
    ],
    "Reddit": [
        (re.compile(r'"name"\s*:\s*"(?P<v>[^"]+)"'), {"v": "display_name"}),
        (re.compile(r'"id"\s*:\s*"(?P<v>[^"]+)"'), {"v": "user_id"}),
        (re.compile(r'"icon_img"\s*:\s*"(?P<v>[^"]+)"'), {"v": "avatar_url"}),
        (re.compile(r'"total_karma"\s*:\s*(?P<v>\d+)'), {"v": "followers"}),
        (re.compile(r'"created_utc"\s*:\s*(?P<v>\d+)'), {"v": "join_date"}),
    ],
    "Instagram": [
        (re.compile(r'"full_name"\s*:\s*"(?P<v>[^"]+)"'), {"v": "display_name"}),
        (re.compile(r'"biography"\s*:\s*"(?P<v>[^"]*)"'), {"v": "bio"}),
        (re.compile(r'"id"\s*:\s*"(?P<v>\d+)"'), {"v": "user_id"}),
        (re.compile(r'"profile_pic_url(?:_hd)?"\s*:\s*"(?P<v>[^"]+)"'), {"v": "avatar_url"}),
        (re.compile(r'"edge_followed_by"\s*:\s*\{\s*"count"\s*:\s*(?P<v>\d+)'), {"v": "followers"}),
        (re.compile(r'"edge_follow"\s*:\s*\{\s*"count"\s*:\s*(?P<v>\d+)'), {"v": "following"}),
    ],
    "Bluesky": [
        (re.compile(r'"displayName"\s*:\s*"(?P<v>[^"]*)"'), {"v": "display_name"}),
        (re.compile(r'"description"\s*:\s*"(?P<v>[^"]*)"'), {"v": "bio"}),
        (re.compile(r'"did"\s*:\s*"(?P<v>[^"]+)"'), {"v": "user_id"}),
        (re.compile(r'"avatar"\s*:\s*"(?P<v>[^"]+)"'), {"v": "avatar_url"}),
        (re.compile(r'"followersCount"\s*:\s*(?P<v>\d+)'), {"v": "followers"}),
        (re.compile(r'"followsCount"\s*:\s*(?P<v>\d+)'), {"v": "following"}),
    ],
    "Twitch": [
        (re.compile(r'"displayName"\s*:\s*"(?P<v>[^"]+)"'), {"v": "display_name"}),
        (re.compile(r'"description"\s*:\s*"(?P<v>[^"]*)"'), {"v": "bio"}),
        (re.compile(r'"id"\s*:\s*"(?P<v>\d+)"'), {"v": "user_id"}),
        (re.compile(r'"profileImageURL"\s*:\s*"(?P<v>[^"]+)"'), {"v": "avatar_url"}),
        (re.compile(r'"followers"\s*:\s*\{\s*"totalCount"\s*:\s*(?P<v>\d+)'), {"v": "followers"}),
        (re.compile(r'"createdAt"\s*:\s*"(?P<v>[^"]+)"'), {"v": "join_date"}),
    ],
    "TikTok": [
        (re.compile(r'"nickname"\s*:\s*"(?P<v>[^"]+)"'), {"v": "display_name"}),
        (re.compile(r'"signature"\s*:\s*"(?P<v>[^"]*)"'), {"v": "bio"}),
        (re.compile(r'"id"\s*:\s*"(?P<v>\d+)"'), {"v": "user_id"}),
        (re.compile(r'"avatarLarger"\s*:\s*"(?P<v>[^"]+)"'), {"v": "avatar_url"}),
        (re.compile(r'"followerCount"\s*:\s*(?P<v>\d+)'), {"v": "followers"}),
        (re.compile(r'"followingCount"\s*:\s*(?P<v>\d+)'), {"v": "following"}),
    ],
    "YouTube": [
        (re.compile(r'"name"\s*:\s*"(?P<v>[^"]+)"'), {"v": "display_name"}),
        (re.compile(r'"description"\s*:\s*"(?P<v>[^"]*)"'), {"v": "bio"}),
        (re.compile(r'"externalId"\s*:\s*"(?P<v>[^"]+)"'), {"v": "user_id"}),
        (re.compile(r'"avatar"\s*:\s*\{[^}]*"url"\s*:\s*"(?P<v>[^"]+)"'), {"v": "avatar_url"}),
        (re.compile(r'"subscriberCountText"\s*:\s*\{[^}]*"simpleText"\s*:\s*"(?P<v>[^"]+)"'), {"v": "followers"}),
        (re.compile(r'"joinedDateText"\s*:\s*\{[^}]*"simpleText"\s*:\s*"?(?P<v>[^"}]+)'), {"v": "join_date"}),
        (re.compile(r'"country"\s*:\s*"(?P<v>[^"]+)"'), {"v": "location"}),
    ],
    "LinkedIn": [
        (re.compile(r'"name"\s*:\s*"(?P<v>[^"]+)"'), {"v": "display_name"}),
        (re.compile(r'"headline"\s*:\s*"(?P<v>[^"]*)"'), {"v": "bio"}),
        (re.compile(r'"locationName"\s*:\s*"(?P<v>[^"]+)"'), {"v": "location"}),
    ],
    "Pinterest": [
        (re.compile(r'"id"\s*:\s*"(?P<v>[^"]+)"'), {"v": "user_id"}),
        (re.compile(r'"full_name"\s*:\s*"(?P<v>[^"]+)"'), {"v": "display_name"}),
        (re.compile(r'"image_xlarge_url"\s*:\s*"(?P<v>[^"]+)"'), {"v": "avatar_url"}),
        (re.compile(r'"image_square_url"\s*:\s*"(?P<v>[^"]+)"'), {"v": "avatar_url"}),
        (re.compile(r'"avatar_url"\s*:\s*"(?P<v>[^"]+)"'), {"v": "avatar_url"}),
        (re.compile(r'"follower_count"\s*:\s*(?P<v>\d+)'), {"v": "followers"}),
        (re.compile(r'"following_count"\s*:\s*(?P<v>\d+)'), {"v": "following"}),
    ],
    "SoundCloud": [
        (re.compile(r'"username"\s*:\s*"(?P<v>[^"]+)"'), {"v": "display_name"}),
        (re.compile(r'"description"\s*:\s*"(?P<v>[^"]*)"'), {"v": "bio"}),
        (re.compile(r'"id"\s*:\s*(?P<v>\d+)'), {"v": "user_id"}),
        (re.compile(r'"followers_count"\s*:\s*(?P<v>\d+)'), {"v": "followers"}),
    ],
    "Steam": [
        (re.compile(r'"steamid"\s*:\s*"(?P<v>\d+)"'), {"v": "user_id"}),
        (re.compile(r'"personaname"\s*:\s*"(?P<v>[^"]+)"'), {"v": "display_name"}),
        (re.compile(r'"avatarfull"\s*:\s*"(?P<v>[^"]+)"'), {"v": "avatar_url"}),
        (re.compile(r'"loccountrycode"\s*:\s*"(?P<v>[^"]+)"'), {"v": "location"}),
    ],
    "Medium": [
        (re.compile(r'"name"\s*:\s*"(?P<v>[^"]+)"'), {"v": "display_name"}),
        (re.compile(r'"bio"\s*:\s*"(?P<v>[^"]*)"'), {"v": "bio"}),
    ],
    "Discourse forum": [
        (re.compile(r'"id"\s*:\s*(?P<v>\d+)'), {"v": "user_id"}),
        (re.compile(r'"name"\s*:\s*"(?P<v>[^"]+)"'), {"v": "display_name"}),
        (re.compile(r'"bio_raw"\s*:\s*"(?P<v>[^"]*)"'), {"v": "bio"}),
    ],
    "Keybase": [
        (re.compile(r'"name"\s*:\s*"(?P<v>[^"]+)"'), {"v": "display_name"}),
        (re.compile(r'"bio"\s*:\s*"(?P<v>[^"]+)"'), {"v": "bio"}),
    ],
}


def _apply_socid(platform: str, body: str, current: dict[str, Any]) -> None:
    """Fill missing identity fields from platform-specific JSON patterns."""
    extractors = _SOCID_EXTRACTORS.get(platform)
    if not extractors:
        # Case-insensitive fallback (e.g. YouTube channel names).
        lowered = platform.casefold()
        for name, items in _SOCID_EXTRACTORS.items():
            if name.casefold() == lowered:
                extractors = items
                break
    if not extractors:
        return
    window = body[:200000]
    for regex, mapping in extractors:
        match = regex.search(window)
        if not match:
            continue
        value = match.group("v")
        if not value or value.casefold() in ("null", "undefined"):
            continue
        target_key = mapping["v"]
        if current.get(target_key) in (None, "", False, []):
            if target_key in ("followers", "following"):
                parsed = _as_int(value)
                if parsed is not None:
                    current[target_key] = parsed
            else:
                current[target_key] = utils.clean_text(value)[:400]


def _join_date(body: str, blocks: list[dict[str, Any]],
               visible: str = "") -> str:
    for block in blocks:
        for key in ("dateCreated", "foundingDate", "startDate", "dateJoined",
                    "created_at", "joined", "memberSince", "registration_date"):
            value = block.get(key)
            if isinstance(value, str) and 4 <= len(value) <= 40:
                return utils.clean_text(value)[:40]
    for text in (body[:180000], visible[:20000]):
        if not text:
            continue
        for pattern in (
            r'"(?:created_at|dateJoined|joined|memberSince|registration_date|'
            r'join_date|createdAt)"\s*:\s*"(?P<v>[^"]{4,40})"',
            r'(?:Joined|Member since|Member Since|On .{0,20}since)\s*(?:on\s+)?'
            r'[:\-]?\s*(?P<v>(?:[A-Z][a-z]+\s+)?\d{4}|'
            r'[A-Z][a-z]+\s+\d{1,2},\s*\d{4}|\d{4}[-/]\d{1,2}[-/]\d{1,2})',
            r'(?:created|joined)[^0-9]{0,20}(?P<v>\d{4}-\d{2}-\d{2}T[0-9:+Z.\-]{4,25})',
        ):
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return utils.clean_text(match.group("v"))[:40]
    return ""


_BOILERPLATE_HOSTS = (
    "github.blog", "githubstatus.com", "githubuniverse.com", "docs.github.com",
    "about.meta.com", "developers.facebook.com", "help.instagram.com",
    "about.instagram.com", "about.threads.com", "help.threads.com",
    "meta.ai", "muse.ai", "ai.meta.com", "about.fb.com",
    "business.facebook.com", "developers.google.com", "support.google.com",
    "policies.google.com", "play.google.com", "apps.apple.com",
    "help.twitter.com", "help.x.com", "about.x.com", "business.x.com",
    "developer.x.com", "support.discord.com", "discord.com", "status.",
    "support.", "help.", "docs.", "developers.", "developer.", "about.",
    "legal.", "privacy.", "policies.", "terms.", "blog.", "careers.",
)
_BOILERPLATE_PATH_WORDS = (
    "privacy", "terms", "legal", "policy", "policies", "help", "support",
    "docs", "documentation", "developer", "developers", "api", "about",
    "careers", "press", "security", "status", "changelog", "release-notes",
    "login", "signin", "signup", "register", "cookies", "accessibility",
    "community-guidelines", "safety", "transparency",
)
_RESERVED_SOCIAL_HANDLES = frozenset({
    "explore", "search", "home", "feed", "login", "signin", "signup",
    "settings", "about", "help", "topics", "tags", "trending", "share",
    "intent", "docs", "documentation", "developer", "developers", "api",
    "blog", "status", "privacy", "terms", "legal", "policies", "support",
    "business", "marketplace", "creators", "creator", "features", "pricing",
    "careers", "press", "security", "download", "downloads", "explore",
    "hashtag", "watch", "reels", "stories", "shop", "groups", "pages",
    "events", "gaming", "videos", "photos", "music", "podcasts", "live",
})


def _external_links(soup, base_url: str) -> tuple[list[str], dict[str, str]]:
    parsed_base = urllib.parse.urlsplit(base_url)
    base_host = (parsed_base.hostname or "").lower().lstrip("www.")
    brand = base_host.split(".")[-2] if "." in base_host else base_host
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
        if any(host == bad or host.startswith(bad)
               for bad in _BOILERPLATE_HOSTS):
            continue
        if brand and brand in host and host.split(".")[0] in (
                "github", "blog", "status", "docs", "help", "support",
                "about", "developer", "developers", "api", "legal",
                "privacy", "policies"):
            continue
        path_words = set(re.split(r"[^a-z0-9]+", parsed.path.casefold()))
        if path_words & set(_BOILERPLATE_PATH_WORDS):
            continue
        if host in ("threads.com", "threads.net") and not parsed.path.strip("/"):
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
            if handle.casefold() not in _RESERVED_SOCIAL_HANDLES:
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


def _followers_following(text: str, blocks: list[dict[str, Any]],
                         visible: str = "") -> tuple[int | None, int | None]:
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
    if followers is None and visible:
        followers = _counts_from_text(
            visible, ("followers", "subscribers"))
    if followers is None:
        followers = _counts_from_text(
            text, ("followers", "followers_count", "follower_count",
                   "subscribers", "subscriber_count", "subscriberCount"))
    if following is None and visible:
        following = _counts_from_text(visible, ("following",))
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
              soup, visible: str = "") -> str:
    for block in blocks:
        for key in ("location", "address", "homeLocation", "basedIn"):
            value = _jsonld_str(block.get(key))
            if value:
                return value[:120]
    for attr, name in (("name", "geo.placename"), ("property", "og:locality")):
        node = soup.find("meta", attrs={attr: name})
        if node and node.get("content"):
            return utils.clean_text(node.get("content"))[:120]
    match = re.search(r'aria-label="Home location:\s*([^"]{2,120})"',
                      text, re.IGNORECASE)
    if match:
        return utils.clean_text(match.group(1))[:120]
    match = re.search(r'"location"\s*:\s*"([^"]{2,120})"', text)
    if match:
        return utils.clean_text(match.group(1))[:120]
    for source in (visible, ):
        if not source:
            continue
        match = re.search(
            r'\bLocation\s*[:\-]\s*([^\n|·•]{2,60})',
            source, re.IGNORECASE)
        if match:
            return utils.clean_text(match.group(1))[:120]
    return ""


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
    always assigned and ``detail`` explains the decision.  A 200 response is
    not accepted on its own: soft 404s, login walls, search pages, CAPTCHAs
    and generic landing pages are rejected before any identity signal is
    trusted.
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

    text_body = body or ""
    # Forensic provenance is recorded whenever a response body was received,
    # even when the page is later rejected or is an HTTP error: investigators
    # can prove exactly what was inspected and when.
    if not error:
        evidence.fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        evidence.content_sha256 = hashlib.sha256(
            text_body.encode("utf-8", "replace")).hexdigest()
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

    # Visible text comes from the body, not the document head, so a word in
    # <title> cannot by itself create a profile-like context for an incidental
    # body mention.
    for node in soup(["script", "style", "noscript", "template", "svg",
                      "iframe", "title"]):
        node.decompose()
    # Hidden elements (e.g. GitHub's hidden include-fragment error templates)
    # are not visible page text and must not trip the error/soft-404 guards.
    validation.strip_hidden_nodes(soup)
    body_root = soup.body or soup
    visible = utils.clean_text(body_root.get_text(" ", strip=True))
    title_lower = title.casefold()

    # 1. Blocking/bot-challenge pages (even when served as HTTP 200).
    if validation.is_blocked(status_int, body_lower[:8000], title_lower,
                             visible=visible, username=target):
        evidence.signal = "blocked"
        evidence.detail = "Blocked by " + validation.blocked_kind(
            status_int, body_lower[:8000], title_lower) + "."
        return evidence
    if not target:
        evidence.signal = "not_found"
        evidence.detail = "No username was supplied for page matching."
        return evidence
    # 2. Soft 404 / internal 404 pages returned with HTTP 200.
    embedded_missing = bool(validation.EMBEDDED_MISSING_RE.search(body_scan))
    missing_reason = validation.soft_404_reason(
        status_int, title, visible, embedded_missing,
        raw_head=body_scan[:6000], username=target)
    # Stray generic error wording in the page head/footer is not a soft 404
    # when the page has strong handle-bound profile proof.
    if (missing_reason and "error page wording in the page head" in missing_reason
            and validation.has_structural_override(body_lower, title_lower,
                                                    target, visible)):
        missing_reason = ""
    if missing_reason:
        evidence.signal = "not_found"
        evidence.detail = missing_reason
        return evidence
    platform_reason = validation.platform_reject_reason(
        fin or raw_url, body_scan, title, visible, target)
    if platform_reason:
        evidence.signal = "not_found"
        evidence.detail = platform_reason
        return evidence
    # 3. Login walls, site search pages, generic landing/error pages.
    fp_reasons = validation.false_positive_reasons(
        body_lower, title_lower, fin or raw_url, target, visible=visible)
    severe = [reason for reason in fp_reasons if reason in (
        "rate limited", "maintenance page", "javascript challenge",
        "error page", "login form", "search results page")]
    # A stray visible "try again"/"something went wrong" notice (help widget,
    # footer, toast template) must not reject a page that otherwise carries
    # strong handle-bound profile proof (title names the handle + structural
    # profile signals).  Login/search/rate-limit/maintenance/challenge guards
    # stay strict.
    if "error page" in severe and validation.has_structural_override(
            body_lower, title_lower, target, visible):
        severe = [reason for reason in severe if reason != "error page"]
    if severe:
        evidence.signal = ("blocked" if any(reason in severe for reason in (
            "rate limited", "javascript challenge")) else "not_found")
        evidence.detail = "Rejected non-profile page (" + ", ".join(severe) + ")."
        return evidence
    soft = [reason for reason in fp_reasons if reason not in severe]
    structure_score = validation.profile_structure_score(body_lower, visible)
    if soft and not validation.has_structural_override(
            body_lower, title_lower, target, visible):
        evidence.signal = "not_found"
        evidence.detail = "Rejected non-profile page (" + ", ".join(soft) + ")."
        return evidence
    if validation.known_fp_domain(fin or raw_url) and structure_score < 1:
        evidence.signal = "not_found"
        evidence.detail = ("Generic hosted template without avatar, follower or "
                           "bio evidence; not counted as a profile.")
        return evidence
    if validation.final_url_looks_like_utility(raw_url, fin or raw_url, target):
        evidence.signal = "not_found"
        evidence.detail = "Redirected to a login/search/utility page, not a profile."
        return evidence

    # Identity fields.  Prefer explicit profile-name/bio markup over the
    # document title (which often carries generic site suffixes).
    display = ""
    for block in jsonld:
        value = block.get("name") or block.get("headline")
        if isinstance(value, str) and value.strip():
            display = utils.clean_text(value)
            break
    profile_name_node = soup.select_one(
        ".p-name, .vcard-fullname, .profile-name, .user-profile-name, "
        ".tgme_page_title, [itemprop='name'], [data-display-name]")
    profile_name_text = ""
    if profile_name_node:
        profile_name_text = utils.clean_text(
            profile_name_node.get_text(" ", strip=True)
            or profile_name_node.get("content", "")
            or profile_name_node.get("data-display-name", ""))
    h1 = soup.find("h1")
    h1_text = utils.clean_text(h1.get_text(" ", strip=True)) if h1 else ""
    if not profile_name_text and h1_text:
        profile_name_text = h1_text
    if profile_name_text and not display:
        display = profile_name_text
    if not display:
        display = og_title or h1_text or title
    display_name = _clean_display(display)
    profile_bio_node = soup.select_one(
        ".p-note, .user-profile-bio, .profile-bio, .biography, "
        "[itemprop='description'], [data-bio-text]")
    profile_bio = ""
    if profile_bio_node:
        profile_bio = utils.clean_text(
            profile_bio_node.get("data-bio-text", "")
            or profile_bio_node.get_text(" ", strip=True))
    bio = (profile_bio
           or _jsonld_str(_jsonld_value(jsonld, ("description", "bio",
                                                  "summary")))
           or og_description or meta_description)
    bio = utils.clean_text(bio)[:400]
    og_image_is_placeholder = bool(og_image and any(
        word in og_image.casefold() for word in (
            "default_open_graph", "default_profile", "default-avatar",
            "default_avatar", "default-og", "placeholder", "/og-default",
            "og_default", "open_graph_1200")))
    avatar = ((og_image if not og_image_is_placeholder else "")
              or _avatar_from_jsonld(jsonld)
              or _meta(soup, "name", "twitter:image")
              or og_image)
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
    if not user_id and avatar:
        avatar_id = re.search(r"/u/(\d{2,25})(?:[/?]|$)", str(avatar))
        if avatar_id:
            user_id = avatar_id.group(1)
    verified = _verified(body_scan, jsonld)
    followers, following = _followers_following(body_scan, jsonld,
                                                visible=visible)
    location = _location(jsonld, body_scan, soup, visible=visible)
    join_date = _join_date(body_scan, jsonld, visible=visible)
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
    if len(emails) < 10:
        for anchor in soup.find_all("a", href=True):
            href = str(anchor.get("href") or "").strip()
            if href.casefold().startswith("mailto:"):
                value = urllib.parse.unquote(href[7:].split("?", 1)[0]).strip()
                if value and _EMAIL_RE.fullmatch(value) and value not in emails:
                    emails.append(value)
                    if len(emails) >= 10:
                        break
    handles_json = [_handle_from_value(m.group(1))
                    for m in _HANDLE_JSON.finditer(body_scan)]
    handles_json = [h for h in handles_json if h]
    strong_handles_json = [_handle_from_value(m.group(1))
                           for m in _HANDLE_JSON_STRONG.finditer(body_scan)]
    strong_handles_json = [h for h in strong_handles_json if h]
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
    evidence.join_date = join_date
    evidence.location = location
    evidence.external_links = links
    evidence.jsonld = jsonld
    evidence.emails = emails
    evidence.social_handles = social
    # Platform-specific structured metadata (Maigret/SOCID style).  Fills
    # only fields still missing after generic metadata/JSON-LD parsing.
    current = {
        "display_name": evidence.display_name, "bio": evidence.bio,
        "avatar_url": evidence.avatar_url, "user_id": evidence.user_id,
        "followers": evidence.followers, "following": evidence.following,
        "join_date": evidence.join_date, "location": evidence.location,
    }
    _apply_socid(evidence.platform, body_scan, current)
    evidence.display_name = str(current.get("display_name") or "")
    evidence.bio = str(current.get("bio") or "")
    evidence.avatar_url = str(current.get("avatar_url") or "")
    evidence.user_id = str(current.get("user_id") or "")
    evidence.followers = current.get("followers")
    evidence.following = current.get("following")
    evidence.join_date = str(current.get("join_date") or "")
    evidence.location = str(current.get("location") or "")

    # Static PFP classification (no network): placeholder/missing are final;
    # non-placeholder remote URLs stay "unknown" until verified by username.run.
    try:
        from . import pfp
        info = pfp.classify_avatar_static(
            evidence.avatar_url,
            og_image_placeholder=bool(
                og_image_is_placeholder and evidence.avatar_url == og_image))
        evidence.has_pfp = info["has_pfp"]
        evidence.pfp_status = info["pfp_status"]
        evidence.pfp_reason = info["pfp_reason"]
        evidence.pfp_width = info["pfp_width"]
        evidence.pfp_height = info["pfp_height"]
    except Exception:
        pass

    # Prefer the structured handle that matches the queried username.
    for handle in handles_json:
        if target and handle.casefold() == target.casefold():
            evidence.handle = handle
            break

    heading_text = " ".join(part for part in (
        title, og_title, h1_text, display_name) if part)
    canonical_handle = _handle_from_value(canonical_joined) if canonical_joined else ""
    final_handle = _handle_from_value(str(fin or raw_url))

    matched_title = bool(title and validation.mentions(title, target))
    matched_og_title = bool(og_title and validation.mentions(og_title, target))
    matched_meta = bool(meta_description and validation.mentions(
        meta_description, target)) or bool(
        og_description and validation.mentions(og_description, target))
    matched_display = bool(display_name and validation.mentions(
        display_name, target))
    matched_canonical = bool(canonical_joined and validation.mentions(
        urllib.parse.unquote(canonical_joined), target))
    matched_structured = any(h.casefold() == target.casefold()
                             for h in handles_json) or bool(
        user_id and user_id.casefold() == target.casefold())
    strong_structured_match = any(
        h.casefold() == target.casefold() for h in strong_handles_json)
    matched_jsonld = False
    for block in jsonld:
        block_type = str(block.get("@type") or "")
        if not any(kind in block_type for kind in (
                "Person", "ProfilePage")):
            continue
        for key in ("name", "alternateName", "identifier", "url", "sameAs",
                    "@id", "mainEntityOfPage"):
            value = block.get(key)
            text_value = _jsonld_str(value) if not isinstance(value, str) else value
            if text_value and validation.mentions(text_value, target):
                matched_jsonld = True
                break
        if matched_jsonld:
            break
    visible_match = bool(visible and validation.mentions(visible, target))
    profile_context = bool(visible and validation.profile_context(
        visible, target))
    evidence.visible_mention = visible_match
    evidence.visible_context = ("profile" if visible_match and profile_context
                                else "incidental" if visible_match else "")
    # Embedded route/query JSON can echo the handle on an empty SPA page;
    # explicit identity keys are strong, while a generic "username" key needs
    # rendered profile content alongside it.
    structured_evidence = bool(
        strong_structured_match
        or (matched_structured
            and (structure_score >= 1 or profile_context)))
    profile_url_shape = False
    if validation.mentions(urllib.parse.unquote(str(fin or raw_url)), target) and (
            final_handle.casefold() == target.casefold()
            or canonical_handle.casefold() == target.casefold()):
        profile_url_shape = True

    hits: list[str] = []
    if matched_title:
        hits.append("page title")
    if matched_og_title:
        hits.append("og:title")
    if matched_meta:
        hits.append("meta/og:description")
    if matched_display and not (matched_title or matched_og_title or matched_meta):
        hits.append("display name")
    if structured_evidence:
        hits.append("structured identity data")
    if matched_jsonld and not structured_evidence:
        hits.append("JSON-LD structured data")
    if matched_canonical and canonical_handle.casefold() == target.casefold():
        hits.append("canonical URL")
    if profile_url_shape:
        hits.append("profile URL")
    if visible_match and profile_context:
        hits.append("visible profile content")

    # Canonical alone is supporting evidence only (some SPAs emit a
    # handle-shaped canonical for unknown handles); require a page-content or
    # structured identity signal for profile_match.
    strong = bool(matched_title or matched_og_title or matched_meta
                  or structured_evidence
                  or matched_jsonld
                  or (matched_display and structure_score >= 2)
                  or (visible_match and profile_context))
    profile_evidence = bool(
        structured_evidence or matched_jsonld
        or (visible_match and profile_context) or structure_score >= 1)
    if strong and not profile_evidence:
        evidence.signal = "weak_mention"
        evidence.detail = ("Handle only appears in page metadata with no "
                           "rendered profile content (possible echo/template "
                           "page).")
        return evidence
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
    evidence.detail = "Page loaded but no profile evidence for the handle was found."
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
