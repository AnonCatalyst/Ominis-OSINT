"""Public email registration/account-link probes.

Inspired by the modular site-probe approach popularised by tools such as
Holehe, but implemented independently with Ominis's evidence-first rules:

* only public, read-only API/JSON endpoints are queried - no password-reset
  emails are triggered and no credentials are submitted;
* each probe returns an explicit status (``registered``, ``not_registered``,
  ``rate_limited``, ``unknown``) rather than forcing a binary answer;
* positive results require explicit structured evidence (for example a public
  GitHub author login or a published Proton public key) and preserve the URL
  that supports the claim;
* every probe is isolated: a failing site never breaks the validation report.

Custom probes can be supplied as :class:`EmailProbe` objects (and through the
``ominis_engine`` SDK).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Iterable

import httpx

USER_AGENT = "Ominis-Email-Verification"


@dataclass
class EmailProbe:
    """A pluggable email registration/account probe.

    ``check`` is an async callable ``(email, client) -> dict`` returning a dict
    with any of: ``exists`` (True/False/None), ``status``, ``rate_limit``,
    ``details``, ``others``, ``links``.  :func:`run_registration_probes`
    normalises the result into a full probe row.
    """

    name: str
    platform: str
    domain: str
    method: str = "direct_api"
    frequent_rate_limit: bool = False
    check: Callable[[str, httpx.AsyncClient], Awaitable[dict[str, Any]]] | None = None

    def meta(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "platform": self.platform,
            "domain": self.domain,
            "method": self.method,
            "frequent_rate_limit": bool(self.frequent_rate_limit),
        }


def _probe_row(probe: EmailProbe, *, exists: bool | None,
               status: str, details: str, rate_limit: bool = False,
               others: dict[str, Any] | None = None,
               links: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    row = dict(probe.meta())
    row.update({
        "rate_limit": bool(rate_limit),
        "exists": exists if exists in (True, False) else None,
        "status": status,
        "details": details,
        "others": others or {},
        "links": list(links or []),
    })
    return row


async def probe_github_commits(email: str, client: httpx.AsyncClient) -> dict[str, Any]:
    """Find public GitHub author accounts via commit-email search API."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    try:
        response = await client.get(
            "https://api.github.com/search/commits",
            params={"q": f"author-email:{email}", "per_page": 20},
            headers=headers)
    except Exception as exc:
        return {"exists": None, "status": "error", "rate_limit": False,
                "details": f"GitHub commit search failed: {type(exc).__name__}"}
    remaining = response.headers.get("x-ratelimit-remaining")
    if response.status_code == 429 or (
            response.status_code == 403 and str(remaining).strip() == "0"):
        return {"exists": None, "status": "rate_limited", "rate_limit": True,
                "details": "GitHub API rate limit reached; result unknown."}
    if response.status_code == 403:
        try:
            message = str((response.json() or {}).get("message") or "")
        except Exception:
            message = ""
        if "rate limit" in message.lower():
            return {"exists": None, "status": "rate_limited",
                    "rate_limit": True,
                    "details": "GitHub API rate limit reached; result unknown."}
        return {"exists": None, "status": "error", "rate_limit": False,
                "details": f"GitHub commit search returned HTTP 403 ({message[:120]})."}
    if response.status_code != 200:
        return {"exists": None, "status": "unknown", "rate_limit": False,
                "details": f"GitHub commit search returned HTTP {response.status_code}; result unknown."}
    try:
        payload = response.json()
    except Exception:
        return {"exists": None, "status": "unknown", "rate_limit": False,
                "details": "GitHub commit search returned non-JSON content."}
    items = payload.get("items") if isinstance(payload, dict) else None
    total = int(payload.get("total_count") or 0) if isinstance(payload, dict) else 0
    if not isinstance(items, list):
        return {"exists": None, "status": "unknown", "rate_limit": False,
                "details": "GitHub commit search response was not structured as expected."}
    links: list[dict[str, Any]] = []
    seen: set[str] = set()
    commit_urls: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        author = item.get("author") if isinstance(item.get("author"), dict) else {}
        login = str(author.get("login") or "").strip()
        html_url = str(author.get("html_url") or "").strip()
        if not html_url and login:
            html_url = f"https://github.com/{login}"
        commit_url = str(item.get("html_url") or "").strip()
        repo = item.get("repository") if isinstance(item.get("repository"), dict) else {}
        repo_name = str(repo.get("full_name") or "").strip()
        if commit_url:
            commit_urls.append(commit_url)
        if login and html_url and login.lower() not in seen:
            seen.add(login.lower())
            links.append({
                "platform": "GitHub",
                "url": html_url,
                "kind": "account",
                "handle": login,
                "detail": ("Public GitHub commit metadata author (email is "
                           "self-reported in git commits)"
                           + (f" ({repo_name})" if repo_name else "")),
            })
    if links:
        return {"exists": True, "status": "registered", "rate_limit": False,
                "details": (f"Public commits attributed to this email were found "
                            f"for {len(links)} GitHub account(s)."),
                "links": links,
                "others": {"total_commits": total,
                           "commit_urls": commit_urls[:5]}}
    if total > 0 or commit_urls:
        return {"exists": None, "status": "unknown", "rate_limit": False,
                "details": ("Public commits reference this email but GitHub did "
                            "not expose an author account."),
                "others": {"total_commits": total,
                           "commit_urls": commit_urls[:5]}}
    return {"exists": False, "status": "not_registered", "rate_limit": False,
            "details": "No public GitHub commits attributed to this email."}


async def probe_proton_keyserver(email: str,
                                 client: httpx.AsyncClient) -> dict[str, Any]:
    """Check Proton Mail's public key server for Proton-domain addresses."""
    domain = email.rsplit("@", 1)[-1].strip().lower() if "@" in email else ""
    if domain not in ("protonmail.com", "protonmail.ch", "proton.me", "pm.me"):
        return {"exists": None, "status": "skipped", "rate_limit": False,
                "details": "Not a Proton Mail address; keyserver probe skipped."}
    try:
        response = await client.get(
            "https://api.protonmail.ch/pks/lookup",
            params={"op": "get", "search": email},
            headers={"Accept": "application/pgp-keys, text/plain",
                     "User-Agent": USER_AGENT})
    except Exception as exc:
        return {"exists": None, "status": "error", "rate_limit": False,
                "details": f"Proton keyserver request failed: {type(exc).__name__}"}
    if response.status_code == 429:
        return {"exists": None, "status": "rate_limited", "rate_limit": True,
                "details": "Proton keyserver rate limit reached; result unknown."}
    if response.status_code == 404:
        return {"exists": False, "status": "not_registered",
                "rate_limit": False,
                "details": "No public Proton Mail key published for this address."}
    if response.status_code != 200:
        return {"exists": None, "status": "unknown", "rate_limit": False,
                "details": f"Proton keyserver returned HTTP {response.status_code}; result unknown."}
    body = response.text or ""
    if "BEGIN PGP PUBLIC KEY BLOCK" not in body:
        return {"exists": None, "status": "unknown", "rate_limit": False,
                "details": "Proton keyserver response did not contain a public key block."}
    return {
        "exists": True, "status": "registered", "rate_limit": False,
        "details": "Public Proton Mail PGP key published for this address.",
        "links": [{
            "platform": "Proton Mail",
            "url": "https://mail.proton.me",
            "kind": "public_key",
            "handle": email,
            "detail": "Public PGP key found on Proton's keyserver",
        }],
    }


BUILTIN_EMAIL_PROBES: tuple[EmailProbe, ...] = (
    EmailProbe("github_commits", "GitHub", "github.com", "commit_search",
               frequent_rate_limit=True, check=probe_github_commits),
    EmailProbe("proton_keyserver", "Proton Mail", "protonmail.ch",
               "public_key_lookup", frequent_rate_limit=False,
               check=probe_proton_keyserver),
)


async def run_registration_probes(
    email: str, client: httpx.AsyncClient,
    probes: Iterable[EmailProbe] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Run probes and return ``(registration_checks, links)``."""
    checks: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []
    for probe in probes or ():
        if not isinstance(probe, EmailProbe) or probe.check is None:
            continue
        try:
            raw = await probe.check(email, client)
            if not isinstance(raw, dict):
                raw = {}
        except Exception as exc:
            raw = {"exists": None, "status": "error", "rate_limit": False,
                   "details": f"{type(exc).__name__}: {str(exc)[:120]}"}
        exists = raw.get("exists")
        if exists not in (True, False, None):
            exists = None
        status = str(raw.get("status") or (
            "registered" if exists is True else
            "not_registered" if exists is False else "unknown"))
        rate_limit = bool(raw.get("rate_limit")) or status == "rate_limited"
        details = str(raw.get("details") or "")
        probe_links = [link for link in (raw.get("links") or [])
                       if isinstance(link, dict)]
        checks.append(_probe_row(
            probe, exists=exists, status=status, details=details,
            rate_limit=rate_limit,
            others=raw.get("others") if isinstance(raw.get("others"), dict) else {},
            links=probe_links))
        links.extend(probe_links)
    return checks, links
