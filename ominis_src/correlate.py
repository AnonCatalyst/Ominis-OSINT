"""Cross-profile correlation and pivot extraction for identity verification.

This module takes the confirmed profile rows from a verification run and:

* links profiles that share strong identity evidence (same email, same avatar,
  same external website, cross-linked social handle, same display name/bio)
  into identity clusters with human-readable reasons and confidence;
* extracts next-step pivots (handles, emails, domains, URLs) discovered in
  profile metadata so an investigator can continue from one verified account.

Everything is deterministic and local. No network requests are made here.
"""

from __future__ import annotations

import hashlib
import re
import urllib.parse
from typing import Any, Iterable, Mapping

#: Host fragments mapped to platform name fragments for cross-link detection.
_PLATFORM_HOST_HINTS: dict[str, tuple[str, ...]] = {
    "twitter.com": ("x (twitter)", "twitter", "x"),
    "x.com": ("x (twitter)", "twitter", "x"),
    "instagram.com": ("instagram",),
    "github.com": ("github",),
    "gitlab.com": ("gitlab",),
    "tiktok.com": ("tiktok",),
    "youtube.com": ("youtube",),
    "reddit.com": ("reddit",),
    "twitch.tv": ("twitch",),
    "mastodon.social": ("mastodon",),
    "mastodon.online": ("mastodon",),
    "mastodon.world": ("mastodon",),
    "fosstodon.org": ("mastodon",),
    "t.me": ("telegram",),
    "telegram.me": ("telegram",),
    "bsky.app": ("bluesky",),
    "threads.net": ("threads",),
    "threads.com": ("threads",),
    "facebook.com": ("facebook",),
    "pinterest.com": ("pinterest",),
    "medium.com": ("medium",),
    "keybase.io": ("keybase",),
    "steamcommunity.com": ("steam",),
    "soundcloud.com": ("soundcloud",),
    "spotify.com": ("spotify",),
    "linkedin.com": ("linkedin",),
    "figma.com": ("figma",),
    "patreon.com": ("patreon",),
    "linktr.ee": ("linktree",),
    "dev.to": ("dev.to",),
    "gitlab.io": ("gitlab",),
    "github.io": ("github pages",),
}

_GENERIC_NAMES = frozenset({
    "", "unknown", "user", "profile", "admin", "home", "login", "account",
    "instagram", "facebook", "twitter", "github", "tiktok", "youtube",
    "twitch", "reddit", "pinterest", "telegram", "linkedin", "patreon",
    "x", "x (twitter)",
})


def _norm_text(value: Any) -> str:
    text = re.sub(r"[^a-z0-9]+", " ", str(value or "").casefold())
    return " ".join(text.split())


_PLACEHOLDER_AVATAR_RE = re.compile(
    r"(?:^|[/_.\-])(?:default|placeholder|blank|anonymous|generic|silhouette|"
    r"sprite|logo|icon|no[-_ ]?(?:avatar|photo|image|pic)|"
    r"grey[-_ ]?avatar|gray[-_ ]?avatar)(?=[/_.\-]|$)",
    re.IGNORECASE)


def _norm_handle(value: Any) -> str:
    text = str(value or "").strip()
    if text.startswith(("http://", "https://")):
        try:
            parts = urllib.parse.urlsplit(text)
        except ValueError:
            return ""
        segments = [part for part in parts.path.split("/") if part]
        text = urllib.parse.unquote(segments[-1]) if segments else ""
    return text.lstrip("@~").strip().casefold()


def _avatar_key(value: Any) -> str:
    url = str(value or "").strip()
    if not url:
        return ""
    try:
        parts = urllib.parse.urlsplit(url)
        host = (parts.hostname or "").lower().lstrip("www.")
        path = parts.path.rstrip("/")
    except ValueError:
        return ""
    if not host or not path:
        return ""
    key = f"{host}{path}".casefold()
    # Default/placeholder avatars repeat across unrelated accounts and must
    # never be treated as shared identity evidence.
    if _PLACEHOLDER_AVATAR_RE.search(key):
        return ""
    # Prefer the storage path without resize/tracking query parameters; CDNs
    # often append size/signature/expiry query strings to the same image.
    return key


def _external_keys(links: Iterable[Any]) -> set[str]:
    keys: set[str] = set()
    for raw in links or []:
        url = str(raw or "").strip()
        if not url:
            continue
        try:
            parts = urllib.parse.urlsplit(url)
        except ValueError:
            continue
        host = (parts.hostname or "").lower().lstrip("www.")
        if not host:
            continue
        path = parts.path.rstrip("/").casefold()
        keys.add(f"{host}{path}")
    return keys


def _platform_matches_hint(platform: str, host_fragment: str) -> bool:
    platform_l = _norm_text(platform)
    host = str(host_fragment or "").lower().lstrip("www.")
    hints = _PLATFORM_HOST_HINTS.get(host, ())
    for hint in hints:
        hint_l = _norm_text(hint)
        if not hint_l:
            continue
        if (hint_l == platform_l or hint_l in platform_l
                or platform_l in hint_l):
            return True
    return False


def _profile_dict(profile: Mapping[str, Any]) -> dict[str, Any]:
    links = profile.get("external_links") or []
    if isinstance(links, str):
        links = [part.strip() for part in links.split(",") if part.strip()]
    social = profile.get("social_handles") or {}
    if not isinstance(social, Mapping):
        social = {}
    emails = profile.get("emails") or []
    if isinstance(emails, str):
        emails = [part.strip() for part in emails.split(",") if part.strip()]
    return {
        "platform": str(profile.get("platform") or ""),
        "profile_url": str(profile.get("profile_url") or profile.get("url") or ""),
        "handle": str(profile.get("handle") or ""),
        "display_name": str(profile.get("display_name") or ""),
        "bio": str(profile.get("bio") or profile.get("description") or ""),
        "avatar_url": str(profile.get("avatar_url") or ""),
        "external_links": list(links),
        "emails": list(emails),
        "social_handles": dict(social),
        "signal": str(profile.get("signal") or profile.get("source") or ""),
        "confidence": int(profile.get("confidence") or 0),
    }


def _pair_reasons(a: Mapping[str, Any], b: Mapping[str, Any]
                  ) -> list[tuple[str, str, int]]:
    """Return ``(kind, value, weight)`` evidence shared by two profiles."""
    reasons: list[tuple[str, str, int]] = []
    emails_a = {str(e).strip().casefold() for e in a["emails"] if str(e).strip()}
    emails_b = {str(e).strip().casefold() for e in b["emails"] if str(e).strip()}
    for email in sorted(emails_a & emails_b):
        reasons.append(("email", email, 4))

    avatar_a, avatar_b = _avatar_key(a["avatar_url"]), _avatar_key(b["avatar_url"])
    if avatar_a and avatar_a == avatar_b:
        reasons.append(("avatar", avatar_a, 4))

    links_a, links_b = _external_keys(a["external_links"]), _external_keys(b["external_links"])
    for link in sorted(links_a & links_b):
        reasons.append(("external_link", link, 3))

    handle_a, handle_b = _norm_handle(a["handle"]), _norm_handle(b["handle"])
    for src, dst in ((a, b), (b, a)):
        dst_handle = _norm_handle(dst["handle"])
        dst_platform = str(dst["platform"] or "")
        if not dst_handle or not dst_platform:
            continue
        for host, social_handle in (src["social_handles"] or {}).items():
            social = _norm_handle(social_handle)
            if not social or social != dst_handle:
                continue
            if not _platform_matches_hint(dst_platform,
                                          str(host).lower()):
                continue
            reasons.append(("social_link",
                            f"{dst_platform}:@{dst['handle']}", 3))

    name_a, name_b = _norm_text(a["display_name"]), _norm_text(b["display_name"])
    if (name_a and name_a == name_b and len(name_a) >= 3
            and name_a not in _GENERIC_NAMES and name_a != handle_a
            and name_a != handle_b):
        reasons.append(("display_name", a["display_name"].strip(), 2))

    bio_a, bio_b = _norm_text(a["bio"]), _norm_text(b["bio"])
    if bio_a and bio_a == bio_b and len(bio_a) >= 24:
        reasons.append(("bio", a["bio"].strip()[:120], 2))
    # De-duplicate identical reasons between the pair.
    seen: set[tuple[str, str]] = set()
    unique: list[tuple[str, str, int]] = []
    for kind, value, weight in reasons:
        key = (kind, value.casefold())
        if key in seen:
            continue
        seen.add(key)
        unique.append((kind, value, weight))
    return unique


def build_clusters(profiles: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Group profiles that share identity evidence into clusters.

    Returns clusters of 2+ profiles sorted by confidence and size.  Each
    cluster contains its member profiles, the shared evidence `reasons`, and a
    derived `confidence` score (0-99).
    """
    items = [_profile_dict(profile) for profile in profiles if profile]
    # Drop clearly empty rows and exact duplicate URLs.
    unique: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for item in items:
        url = item["profile_url"].rstrip("/").casefold()
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        unique.append(item)
    n = len(unique)
    if n < 2:
        return []
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[ry] = rx

    edge_reasons: dict[tuple[int, int], list[tuple[str, str, int]]] = {}
    for i in range(n):
        for j in range(i + 1, n):
            reasons = _pair_reasons(unique[i], unique[j])
            if reasons:
                edge_reasons[(i, j)] = reasons
                union(i, j)
    components: dict[int, list[int]] = {}
    for i in range(n):
        components.setdefault(find(i), []).append(i)
    clusters: list[dict[str, Any]] = []
    for members in components.values():
        if len(members) < 2:
            continue
        member_set = set(members)
        reason_rows: list[dict[str, Any]] = []
        reason_map: dict[tuple[str, str], dict[str, Any]] = {}
        weight_total = 0
        for (i, j), reasons in sorted(edge_reasons.items()):
            if i not in member_set or j not in member_set:
                continue
            for kind, value, weight in reasons:
                key = (kind, value.casefold())
                row = reason_map.get(key)
                if row is None:
                    row = {"kind": kind, "value": value,
                           "weight": weight, "profiles": []}
                    reason_map[key] = row
                    reason_rows.append(row)
                    weight_total += weight
                for idx in (i, j):
                    url = unique[idx]["profile_url"]
                    if url not in row["profiles"]:
                        row["profiles"].append(url)
        # Confidence combines the combined strength of distinct shared
        # indicators with cluster support (number of reasons/members).
        score = 50 + min(40, weight_total * 8) + min(9, len(reason_rows) * 2)
        score = max(50, min(99, score))
        clusters.append({
            "cluster_id": 0,
            "size": len(members),
            "confidence": score,
            "profiles": [
                {
                    "platform": unique[idx]["platform"],
                    "profile_url": unique[idx]["profile_url"],
                    "handle": unique[idx]["handle"],
                    "display_name": unique[idx]["display_name"],
                    "confidence": unique[idx]["confidence"],
                }
                for idx in members
            ],
            "reasons": reason_rows,
        })
    clusters.sort(key=lambda c: (-c["confidence"], -c["size"],
                                 str(c["profiles"][0]["profile_url"])))
    for index, cluster in enumerate(clusters, start=1):
        cluster["cluster_id"] = index
    return clusters


def suggest_pivots(profiles: Iterable[Mapping[str, Any]],
                   searched_username: str = "",
                   limit: int = 25) -> list[dict[str, Any]]:
    """Extract next-step verification pivots from profile metadata."""
    query_handle = _norm_handle(searched_username)
    pivots: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, value: str, platform: str, source_url: str) -> None:
        value = str(value or "").strip()
        if not value:
            return
        key = (kind, value.casefold())
        if key in seen:
            return
        if kind == "username" and _norm_handle(value) == query_handle:
            return
        seen.add(key)
        pivots.append({"kind": kind, "value": value, "platform": platform,
                       "source_profile": source_url})

    for raw in profiles or []:
        if not isinstance(raw, Mapping):
            continue
        profile = _profile_dict(raw)
        platform = profile["platform"]
        source = profile["profile_url"]
        for social_handle in (profile["social_handles"] or {}).values():
            add("username", _norm_handle(social_handle), platform, source)
        for email in profile["emails"]:
            email = str(email).strip()
            add("email", email, platform, source)
            domain = email.rsplit("@", 1)[-1].strip().lower() if "@" in email else ""
            if domain and "." in domain:
                add("domain", domain, platform, source)
        for link in profile["external_links"]:
            url = str(link or "").strip()
            if not url.startswith(("http://", "https://")):
                continue
            try:
                host = (urllib.parse.urlsplit(url).hostname or "").lower()
            except ValueError:
                host = ""
            host = host.lstrip("www.")
            if host:
                add("domain", host, platform, source)
            add("url", url, platform, source)
        if len(pivots) >= limit:
            break
    return pivots[:max(1, int(limit))]


def avatars_hash(value: str) -> str:
    """Return a short stable fingerprint for an avatar URL (helper/tests)."""
    return hashlib.sha256(str(value or "").encode("utf-8")).hexdigest()[:16]
