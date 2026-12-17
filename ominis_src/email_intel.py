"""Email validation, classification and public metadata/registration discovery.

This module validates practical internet email addresses, classifies them
(disposable, role, free provider, corporate, invalid), detects common typos,
resolves MX records and mail-provider metadata over DNS-over-HTTPS, checks
public Gravatar profiles/links for the account hash, supports optional Have I
Been Pwned breach lookup with a user-supplied API key, and allows custom
integration probes.  Network checks are optional and proxies stay off by
default.
"""

from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import re
import urllib.parse
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

import httpx

from .email_probes import (BUILTIN_EMAIL_PROBES, EmailProbe,
                           run_registration_probes)

# ── classification vocabularies ──────────────────────────────────────────
FREE_EMAIL_DOMAINS = frozenset({
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.uk", "yahoo.co.in",
    "yahoo.fr", "yahoo.de", "yahoo.es", "yahoo.it", "yahoo.ca", "yahoo.com.au",
    "ymail.com", "rocketmail.com", "hotmail.com", "hotmail.co.uk", "hotmail.fr",
    "hotmail.de", "hotmail.es", "hotmail.it", "outlook.com", "outlook.co.uk",
    "live.com", "live.co.uk", "msn.com", "icloud.com", "me.com", "mac.com",
    "protonmail.com", "protonmail.ch", "proton.me", "pm.me", "aol.com",
    "gmx.com", "gmx.net", "gmx.de", "mail.com", "email.com", "usa.com",
    "zoho.com", "zohomail.com", "yandex.com", "yandex.ru", "ya.ru",
    "mail.ru", "inbox.ru", "bk.ru", "list.ru", "tutanota.com", "tuta.io",
    "fastmail.com", "fastmail.fm", "hushmail.com", "inbox.com", "laposte.net",
    "orange.fr", "free.fr", "sfr.fr", "wanadoo.fr", "web.de", "t-online.de",
    "seznam.cz", "centrum.cz", "wp.pl", "o2.pl", "interia.pl", "libero.it",
    "virgilio.it", "alice.it", "comcast.net", "verizon.net", "att.net",
    "sbcglobal.net", "cox.net", "charter.net", "shaw.ca", "bigpond.com",
})

DISPOSABLE_DOMAINS = frozenset({
    "10minutemail.com", "10minutemail.net", "20minutemail.com",
    "33mail.com", "mailinator.com", "mailinator.net", "mailinator2.com",
    "guerrillamail.com", "guerrillamail.net", "guerrillamail.org",
    "guerrillamail.biz", "guerrillamailblock.com", "sharklasers.com",
    "grr.la", "spam4.me", "tempmail.com", "temp-mail.org", "temp-mail.io",
    "tempmail.net", "tempmailo.com", "tempail.com", "throwawaymail.com",
    "throwaway.email", "trashmail.com", "trashmail.net", "trash-mail.com",
    "yopmail.com", "yopmail.net", "yopmail.fr", "yopmail.org", "maildrop.cc",
    "getnada.com", "nada.email", "dispostable.com", "mailnesia.com",
    "mailcatch.com", "mailnull.com", "mailmoat.com", "mail-temp.com",
    "mytrashmail.com", "mytemp.email", "mohmal.com", "mintemail.com",
    "mailforspam.com", "spamgourmet.com", "spamfree24.org", "spamfree24.com",
    "trashmail.de", "trashmail.com.de", "wegwerfemail.de", "wegwerfmail.de",
    "trash-mail.de", "müllmail.de", "mullmail.de", "einrot.com",
    "emailondeck.com", "burnermail.io", "mail.tm", "mailto.plus",
    "fexpost.com", "fexbox.org", "fexbox.com", "fextemp.com",
    "tempr.email", "discard.email", "discardmail.com", "discardmail.de",
    "tempinbox.com", "tempinbox.co.uk", "temporaryemail.net",
    "temporaryemail.us", "temporarymail.org", "temporarymail.com",
    "byom.de", "anonbox.net", "anonymbox.com", "deadaddress.com",
    "emailfake.com", "fakeinbox.com", "fakeemail.com", "fakemail.net",
    "getairmail.com", "guerrillamail.info", "haltospam.com",
    "mailmetrash.com", "mailnew.com", "mailsac.com", "mailscrap.com",
    "meltmail.com", "minemail.com", "mt2009.com", "no-spam.ws",
    "nomail.xl.cx", "nospamfor.us", "nowmymail.com", "objectmail.com",
    "proxymail.eu", "rcpt.at", "recode.me", "recursor.net", "safe-mail.net",
    "sandelf.de", "saynotospams.com", "selfdestructingmail.com",
    "sendspamhere.com", "shiftmail.com", "skeefmail.com", "slopsbox.com",
    "smashmail.de", "smellfear.com", "snakemail.com", "sneakemail.com",
    "sofort-mail.de", "sogetthis.com", "spam.la", "spamavert.com",
    "spambob.com", "spambob.net", "spambob.org", "spamcero.com",
    "spamdecoy.net", "spamex.com", "spamhereplease.com", "spamify.com",
    "spamobox.com", "spamslicer.com", "spamspot.com", "spamthis.co.uk",
    "spamthisplease.com", "speed.1s.fr", "supergreatmail.com",
    "teewars.org", "teleworm.us", "tempemail.net", "tempemail.co",
    "tempemails.com", "tempomail.fr", "temporarily.de", "temporarioemail.com.br",
    "thankyou2010.com", "thisisnotmyrealemail.com", "throwam.com",
    "tradermail.info", "trash2009.com", "trashdevil.com", "trashemail.de",
    "trashymail.com", "trashymail.net", "trillianpro.com", "tyldd.com",
    "uggsrock.com", "venompen.com", "veryrealemail.com", "wh4f.org",
    "whyspam.me", "willselfdestruct.com", "winemaven.info", "wronghead.com",
    "wuzup.net", "xagloo.com", "xemaps.com", "xents.com", "xoxy.net",
    "yep.it", "yogamaven.com", "yopmail.gq", "yuurok.com", "zehnminuten.de",
    "zomg.info", "tempmail.plus", "tmpmail.org", "tmpmail.net",
})

ROLE_LOCALS = frozenset({
    "abuse", "admin", "administrator", "billing", "contact", "compliance",
    "customerservice", "devnull", "dns", "enquiries", "enquiry", "feedback",
    "ftp", "help", "helpdesk", "hostmaster", "hr", "info", "inquiries",
    "inquiry", "investorrelations", "ispfeedback", "ispsupport", "jobs",
    "legal", "list", "list-request", "marketing", "media", "news", "no-reply",
    "noreply", "nobody", "office", "operations", "postmaster", "press",
    "privacy", "recruitment", "root", "sales", "security", "service",
    "services", "spam", "support", "sysadmin", "team", "tech", "unsubscribe",
    "usenet", "uucp", "webmaster", "www", "hello", "mail", "email",
    "general", "partners", "partnerships", "accounts", "accounts-payable",
    "dispatch", "orders", "reception", "reservations", "training",
    "careers", "publicrelations", "pr", "brand", "community", "social",
})

COMMON_DOMAINS_FOR_TYPO = (
    "gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "icloud.com",
    "protonmail.com", "proton.me", "live.com", "msn.com", "aol.com",
    "gmx.com", "mail.com", "zoho.com", "yandex.com", "fastmail.com",
)

TYPO_DOMAINS = {
    "gmial.com": "gmail.com", "gmali.com": "gmail.com", "gamil.com": "gmail.com",
    "gmail.co": "gmail.com", "gmail.con": "gmail.com", "gmil.com": "gmail.com",
    "gmaill.com": "gmail.com", "gmal.com": "gmail.com", "gmail.cm": "gmail.com",
    "yaho.com": "yahoo.com", "yahooo.com": "yahoo.com", "yaho.co": "yahoo.com",
    "yahoo.co": "yahoo.com", "yhaoo.com": "yahoo.com", "yahho.com": "yahoo.com",
    "hotmial.com": "hotmail.com", "hotmal.com": "hotmail.com",
    "hotmaill.com": "hotmail.com", "hotmail.co": "hotmail.com",
    "hotmail.con": "hotmail.com", "hotmali.com": "hotmail.com",
    "outlok.com": "outlook.com", "outloo.com": "outlook.com",
    "outllook.com": "outlook.com", "outlook.co": "outlook.com",
    "outlook.con": "outlook.com", "outllok.com": "outlook.com",
    "icloud.co": "icloud.com", "icloud.con": "icloud.com",
    "iclod.com": "icloud.com", "icluod.com": "icloud.com",
    "protonmail.co": "protonmail.com", "protonmail.con": "protonmail.com",
    "protonmal.com": "protonmail.com", "proton.me.com": "proton.me",
    "live.co": "live.com", "live.con": "live.com",
    "aol.co": "aol.com", "aol.con": "aol.com",
    "gmx.co": "gmx.com", "gmx.con": "gmx.com",
    "mail.co": "mail.com", "mail.con": "mail.com",
    "zoho.co": "zoho.com", "zoho.con": "zoho.com",
    "yandex.co": "yandex.com", "yandex.con": "yandex.com",
    "fastmail.co": "fastmail.com", "fastmail.con": "fastmail.com",
}

MAIL_PROVIDERS: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("google.com", "googlemail.com", "aspmx.l.google.com"), "Google Workspace / Gmail", "https://mail.google.com"),
    (("outlook.com", "office365.com", "protection.outlook.com", "hotmail.com"), "Microsoft 365 / Outlook", "https://outlook.office.com/mail/"),
    (("protonmail.ch", "protonmail.com", "proton.me"), "Proton Mail", "https://mail.proton.me"),
    (("zoho.com", "zoho.eu", "zohomail.com"), "Zoho Mail", "https://mail.zoho.com"),
    (("yandex.net", "yandex.ru", "yandex.com"), "Yandex Mail", "https://mail.yandex.com"),
    (("icloud.com", "mail.icloud.com", "me.com"), "iCloud Mail", "https://www.icloud.com/mail"),
    (("messagingengine.com", "fastmail.com"), "Fastmail", "https://app.fastmail.com"),
    (("mimecast.com",), "Mimecast", ""),
    (("proofpoint.com", "pphosted.com"), "Proofpoint", ""),
    (("barracudanetworks.com", "barracuda.com"), "Barracuda", ""),
    (("mail.ru",), "Mail.ru", "https://e.mail.ru"),
    (("tutanota.com", "tuta.io"), "Tuta", "https://app.tuta.com"),
)

_LOCAL_RE = re.compile(r"^[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*$")
_LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")
_EMAIL_FIND_RE = re.compile(
    r"(?<![\w.+-])([A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})(?![\w.-])")


@dataclass
class EmailReport:
    input: str
    address: str = ""
    normalized: str = ""
    canonical: str = ""
    display_name: str = ""
    local_part: str = ""
    domain: str = ""
    domain_ascii: str = ""
    valid: bool = False
    syntax_ok: bool = False
    kind: str = "invalid"
    flags: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    typo_suggestion: str = ""
    plus_tag: str = ""
    dns_checked: bool = False
    mx_records: list[str] = field(default_factory=list)
    mail_provider: str = ""
    mail_provider_url: str = ""
    dns_error: str = ""
    deliverable: bool | None = None
    gravatar_checked: bool = False
    gravatar_found: bool = False
    gravatar: dict[str, Any] = field(default_factory=dict)
    hibp_checked: bool = False
    breaches: list[dict[str, Any]] = field(default_factory=list)
    probes_checked: int = 0
    registration_checks: list[dict[str, Any]] = field(default_factory=list)
    platform_links: list[dict[str, Any]] = field(default_factory=list)
    checked_at: str = field(default_factory=lambda: datetime.now(
        timezone.utc).isoformat(timespec="seconds"))

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["valid"] = bool(self.valid)
        data["syntax_ok"] = bool(self.syntax_ok)
        return data

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)


# ── parsing / validation ─────────────────────────────────────────────────
def split_email_inputs(values: Iterable[str]) -> list[str]:
    """Flatten repeated/comma/semicolon/newline email CLI values."""
    out: list[str] = []
    for value in values or []:
        text = str(value or "")
        parts: list[str] = []
        buf: list[str] = []
        angle = 0
        for ch in text:
            if ch == "<":
                angle += 1
            elif ch == ">" and angle:
                angle -= 1
            if ch in ",;\n\r" and angle == 0:
                parts.append("".join(buf))
                buf = []
            else:
                buf.append(ch)
        if buf:
            parts.append("".join(buf))
        for part in parts:
            cleaned = part.strip()
            if cleaned and cleaned not in out:
                out.append(cleaned)
    return out


def _parse_address(raw: str) -> tuple[str, str]:
    text = str(raw or "").strip()
    if text.lower().startswith("mailto:"):
        text = text[7:].strip()
    display = ""
    if "<" in text and text.rstrip().endswith(">"):
        match = re.match(r"^(.*?)<([^<>]+)>\s*$", text)
        if match:
            display = match.group(1).strip().strip('"').strip()
            text = match.group(2).strip()
    return display, text


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if abs(len(a) - len(b)) > 2:
        return 3
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _typo_suggestion(domain: str) -> str:
    lowered = domain.casefold()
    if lowered in TYPO_DOMAINS:
        return TYPO_DOMAINS[lowered]
    if lowered in FREE_EMAIL_DOMAINS or lowered in DISPOSABLE_DOMAINS:
        return ""
    if len(lowered) < 5 or "." not in lowered:
        return ""
    best = ""
    best_dist = 2
    for candidate in COMMON_DOMAINS_FOR_TYPO:
        dist = _levenshtein(lowered, candidate)
        if dist < best_dist:
            best, best_dist = candidate, dist
    return best if best_dist == 1 else ""


def validate_email_syntax(raw: str) -> EmailReport:
    """Validate email syntax and classify the address without network I/O."""
    input_value = str(raw or "").strip()
    report = EmailReport(input=input_value)
    display, text = _parse_address(input_value)
    report.display_name = display
    if not text:
        report.reasons.append("Email address is empty.")
        return report
    if any(ch.isspace() for ch in text):
        report.reasons.append("Email address contains whitespace.")
        return report
    if text.count("@") != 1:
        report.reasons.append("Email address must contain exactly one '@'.")
        return report
    local, domain = text.rsplit("@", 1)
    report.local_part = local
    report.domain = domain.lower()
    if not local:
        report.reasons.append("Local part is empty.")
    if not domain:
        report.reasons.append("Domain is empty.")
    if len(text) > 254:
        report.reasons.append("Email address is longer than 254 characters.")
    if len(local) > 64:
        report.reasons.append("Local part is longer than 64 characters.")
    if not _LOCAL_RE.fullmatch(local):
        if local.startswith('"') and local.endswith('"') and len(local) >= 2:
            report.reasons.append("Quoted local parts are not accepted by this validator.")
        elif ".." in local or local.startswith(".") or local.endswith("."):
            report.reasons.append("Local part has invalid dot placement.")
        else:
            report.reasons.append("Local part contains unsupported characters.")
    domain_ascii = report.domain
    if domain and not domain.isascii():
        try:
            domain_ascii = domain.encode("idna").decode("ascii")
            report.flags.append("idn_domain")
        except Exception:
            report.reasons.append("Internationalized domain name is invalid.")
            domain_ascii = domain
    report.domain_ascii = domain_ascii.lower()
    if domain:
        if len(domain_ascii) > 253:
            report.reasons.append("Domain is longer than 253 characters.")
        if ".." in domain_ascii or domain_ascii.startswith(".") or domain_ascii.endswith("."):
            report.reasons.append("Domain has invalid dot placement.")
        labels = domain_ascii.split(".")
        if len(labels) < 2:
            report.reasons.append("Domain must include a top-level suffix.")
        for label in labels:
            if not label:
                report.reasons.append("Domain contains an empty label.")
                break
            if not _LABEL_RE.fullmatch(label):
                if label.startswith("-") or label.endswith("-"):
                    report.reasons.append("Domain label starts or ends with a hyphen.")
                elif len(label) > 63:
                    report.reasons.append("Domain label is longer than 63 characters.")
                else:
                    report.reasons.append(f"Domain label {label!r} contains invalid characters.")
                break
        if len(labels) >= 2:
            tld = labels[-1]
            if len(tld) < 2 or tld.isdigit():
                report.reasons.append("Domain top-level suffix is invalid.")
            elif not (tld.isalpha() or tld.startswith("xn--")):
                report.reasons.append("Domain top-level suffix is invalid.")

    report.syntax_ok = not report.reasons
    report.valid = report.syntax_ok
    if not report.syntax_ok:
        report.kind = "invalid"
        return report
    report.address = f"{local}@{report.domain_ascii.lower()}"

    domain_lower = domain.lower()
    base_local = local.casefold()
    if "+" in base_local:
        base_local, plus = base_local.split("+", 1)
        report.plus_tag = plus
        report.flags.append("plus_addressed")
    canonical_local = base_local
    canonical_domain = domain_lower
    if domain_lower in ("gmail.com", "googlemail.com"):
        canonical_local = canonical_local.replace(".", "")
        canonical_domain = "gmail.com"
    report.normalized = f"{local.casefold()}@{domain_ascii.lower()}"
    report.canonical = f"{canonical_local}@{canonical_domain}"
    disposable = (domain_lower in DISPOSABLE_DOMAINS or
                  any(domain_lower.endswith("." + item) for item in DISPOSABLE_DOMAINS))
    free = domain_lower in FREE_EMAIL_DOMAINS
    role = base_local in ROLE_LOCALS or local.casefold() in ROLE_LOCALS
    if disposable:
        report.flags.append("disposable")
    if free:
        report.flags.append("free_provider")
    if role:
        report.flags.append("role_account")
    if domain_lower.endswith((".edu", ".ac.uk", ".edu.au", ".ac.in")):
        report.flags.append("educational_domain")
    if domain_lower.endswith((".gov", ".gov.uk", ".mil")):
        report.flags.append("government_domain")
    if disposable:
        report.kind = "disposable"
    elif role:
        report.kind = "role"
    elif free:
        report.kind = "free"
    else:
        report.kind = "corporate"
        report.flags.append("corporate_domain")
    suggestion_domain = _typo_suggestion(domain_lower)
    if suggestion_domain:
        report.typo_suggestion = f"{local}@{suggestion_domain}"
        report.flags.append("typo_suspected")
    return report


# ── network metadata helpers ─────────────────────────────────────────────
def _parse_mx_answer(payload: Any) -> list[str]:
    if not isinstance(payload, dict):
        return []
    answers = payload.get("Answer")
    if not isinstance(answers, list):
        return []
    rows: list[tuple[int, str]] = []
    for answer in answers:
        if not isinstance(answer, dict) or int(answer.get("type") or 0) != 15:
            continue
        data = str(answer.get("data") or "").strip().rstrip(".")
        if not data:
            continue
        parts = data.split()
        if len(parts) >= 2 and parts[0].isdigit():
            priority, host = int(parts[0]), parts[1].rstrip(".")
        else:
            priority, host = 0, data
        if host:
            rows.append((priority, host.lower()))
    rows.sort()
    seen: set[str] = set()
    records: list[str] = []
    for _, host in rows:
        if host not in seen:
            seen.add(host)
            records.append(host)
    return records


async def resolve_mx(domain: str, *, client: httpx.AsyncClient) -> tuple[list[str], str]:
    """Resolve MX records over DNS-over-HTTPS (Google, then Cloudflare)."""
    endpoints = (
        ("https://dns.google/resolve", "https://dns.google/resolve"),
        ("https://cloudflare-dns.com/dns-query", "https://cloudflare-dns.com/dns-query"),
    )
    last_error = ""
    for url, _ in endpoints:
        try:
            response = await client.get(
                url, params={"name": domain, "type": "MX"},
                headers={"Accept": "application/dns-json,dns-json"})
            if response.status_code != 200:
                last_error = f"HTTP {response.status_code}"
                continue
            records = _parse_mx_answer(response.json())
            if records:
                return records, ""
            # Valid empty NOERROR response means no MX records for the domain.
            if response.json().get("Status") == 0:
                return [], ""
            last_error = f"DNS status {response.json().get('Status')}"
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {str(exc).strip()[:100]}"
            continue
    return [], last_error or "MX lookup failed"


def detect_mail_provider(mx_records: Iterable[str]) -> tuple[str, str]:
    joined = " ".join(str(record).lower() for record in (mx_records or []))
    if not joined:
        return "", ""
    for patterns, name, url in MAIL_PROVIDERS:
        if any(pattern in joined for pattern in patterns):
            return name, url
    return "Custom / self-hosted mail", ""


def gravatar_hash(email: str) -> str:
    return hashlib.sha256(str(email or "").strip().casefold().encode("utf-8")).hexdigest()


def _simplify_gravatar(payload: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    entry: dict[str, Any] = {}
    if isinstance(payload, dict):
        entries = payload.get("entry")
        if isinstance(entries, list) and entries and isinstance(entries[0], dict):
            entry = entries[0]
    if not entry:
        return {}, []
    accounts = entry.get("accounts") if isinstance(entry.get("accounts"), list) else []
    links: list[dict[str, Any]] = []
    profile_url = str(entry.get("profileUrl") or "").strip()
    username = str(entry.get("preferredUsername") or "").strip()
    if not profile_url and username:
        profile_url = f"https://gravatar.com/{username}"
    if profile_url:
        links.append({"platform": "Gravatar", "url": profile_url,
                      "kind": "profile", "handle": username,
                      "detail": "Public Gravatar profile"})
    simplified_accounts = []
    for account in accounts:
        if not isinstance(account, dict):
            continue
        url = str(account.get("url") or "").strip()
        if not url:
            continue
        platform = str(account.get("shortname") or account.get("name")
                       or account.get("domain") or "linked account").strip()
        handle = str(account.get("username") or account.get("display") or "").strip()
        item = {
            "platform": platform, "url": url, "handle": handle,
            "verified": bool(account.get("verified")),
        }
        simplified_accounts.append(item)
        links.append({"platform": platform, "url": url, "kind": "account",
                      "handle": handle,
                      "detail": "Linked public Gravatar account"})
    simplified = {
        "display_name": str(entry.get("displayName") or "").strip(),
        "profile_url": profile_url,
        "username": username,
        "about_me": str(entry.get("aboutMe") or "").strip(),
        "location": str(entry.get("currentLocation") or "").strip(),
        "thumbnail_url": str(entry.get("thumbnailUrl") or "").strip(),
        "accounts": simplified_accounts,
    }
    return simplified, links


async def lookup_gravatar(address: str, client: httpx.AsyncClient) -> dict[str, Any]:
    """Resolve a public Gravatar profile for an email hash (no auth)."""
    digest = gravatar_hash(address)
    url = f"https://gravatar.com/{digest}.json"
    try:
        response = await client.get(url, headers={"Accept": "application/json"})
        if response.status_code == 404:
            return {"checked": True, "found": False, "profile": {},
                    "links": [], "error": ""}
        if response.status_code != 200:
            return {"checked": True, "found": False, "profile": {},
                    "links": [], "error": f"HTTP {response.status_code}"}
        try:
            payload = response.json()
        except Exception:
            return {"checked": True, "found": False, "profile": {},
                    "links": [], "error": "invalid JSON response"}
        profile, links = _simplify_gravatar(payload)
        return {"checked": True, "found": bool(profile), "profile": profile,
                "links": links, "error": ""}
    except Exception as exc:
        return {"checked": True, "found": False, "profile": {}, "links": [],
                "error": f"{type(exc).__name__}: {str(exc).strip()[:100]}"}


async def lookup_hibp(address: str, client: httpx.AsyncClient,
                      api_key: str) -> dict[str, Any]:
    """Optional Have I Been Pwned breach lookup (requires API key)."""
    if not api_key:
        return {"checked": False, "breaches": [], "links": [], "error": ""}
    url = ("https://haveibeenpwned.com/api/v3/breachedaccount/"
           + urllib.parse.quote(address, safe="@.+_-") +
           "?truncateResponse=false")
    try:
        response = await client.get(url, headers={
            "hibp-api-key": api_key,
            "User-Agent": "Ominis-Email-Verification",
            "Accept": "application/json"})
        if response.status_code == 404:
            return {"checked": True, "breaches": [], "links": [], "error": ""}
        if response.status_code != 200:
            return {"checked": True, "breaches": [], "links": [],
                    "error": f"HTTP {response.status_code}"}
        rows = response.json()
        breaches: list[dict[str, Any]] = []
        links: list[dict[str, Any]] = []
        for item in rows if isinstance(rows, list) else []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("Name") or item.get("Title") or "").strip()
            domain = str(item.get("Domain") or "").strip().lower()
            if not name:
                continue
            breaches.append({
                "name": name,
                "title": str(item.get("Title") or name),
                "domain": domain,
                "breach_date": str(item.get("BreachDate") or ""),
                "pwn_count": item.get("PwnCount"),
                "data_classes": list(item.get("DataClasses") or []),
            })
            if domain:
                links.append({
                    "platform": name,
                    "url": f"https://{domain}",
                    "kind": "breach",
                    "handle": "",
                    "detail": f"Account appeared in {name} breach "
                              f"({item.get('BreachDate') or 'date unknown'})",
                })
        return {"checked": True, "breaches": breaches, "links": links,
                "error": ""}
    except Exception as exc:
        return {"checked": True, "breaches": [], "links": [],
                "error": f"{type(exc).__name__}: {str(exc).strip()[:100]}"}


def _dedupe_links(links: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for link in links:
        if not isinstance(link, dict):
            continue
        url = str(link.get("url") or "").strip()
        platform = str(link.get("platform") or "").strip()
        if not url or not platform:
            continue
        key = (platform.casefold(), url.casefold())
        if key in seen:
            continue
        seen.add(key)
        item = dict(link)
        item["platform"] = platform
        item["url"] = url
        out.append(item)
    return out


async def _run_probes(probes: Iterable[Callable[..., Any]] | None,
                      report: EmailReport,
                      client: httpx.AsyncClient) -> list[dict[str, Any]]:
    links: list[dict[str, Any]] = []
    for probe in probes or []:
        try:
            produced = probe(report, client)
            if inspect.isawaitable(produced):
                produced = await produced
        except Exception:
            continue
        items = produced if isinstance(produced, list) else [produced]
        for item in items:
            if isinstance(item, dict):
                links.append(item)
    return links


async def _verify_email_with_client(
    address: str,
    client: httpx.AsyncClient,
    *,
    check_dns: bool = True,
    check_gravatar: bool = True,
    check_hibp: bool = False,
    hibp_api_key: str = "",
    check_probes: bool = True,
    registration_probes: Iterable[EmailProbe] | None = None,
    probes: Iterable[Callable[..., Any]] | None = None,
) -> EmailReport:
    report = validate_email_syntax(address)
    if not report.valid:
        return report
    links: list[dict[str, Any]] = []
    if check_dns:
        report.dns_checked = True
        mx_records, error = await resolve_mx(report.domain_ascii, client=client)
        report.mx_records = mx_records
        if error and not mx_records:
            report.dns_error = error
            report.deliverable = None
            report.flags.append("dns_error")
        elif mx_records:
            report.deliverable = True
            report.flags.append("has_mx")
            provider, url = detect_mail_provider(mx_records)
            report.mail_provider = provider
            report.mail_provider_url = url
            if provider:
                if url:
                    links.append({
                        "platform": provider,
                        "url": url,
                        "kind": "webmail",
                        "handle": report.address or report.normalized,
                        "detail": "Mail provider resolved from MX records: "
                                  + ", ".join(mx_records[:4]),
                    })
                else:
                    links.append({
                        "platform": provider,
                        "url": f"https://{report.domain_ascii}",
                        "kind": "mail_provider",
                        "handle": report.domain_ascii,
                        "detail": "Mail provider resolved from MX records: "
                                  + ", ".join(mx_records[:4]),
                    })
        else:
            report.deliverable = False
            report.flags.append("no_mx")
    if check_gravatar:
        grav = await lookup_gravatar(report.address or report.normalized, client)
        report.gravatar_checked = bool(grav.get("checked"))
        report.gravatar_found = bool(grav.get("found"))
        report.gravatar = dict(grav.get("profile") or {})
        if report.gravatar_found:
            report.flags.append("gravatar_found")
            links.extend(grav.get("links") or [])
        if grav.get("error"):
            report.reasons.append(f"Gravatar check: {grav['error']}")
        grav_error = str(grav.get("error") or "")
        report.registration_checks.append({
            "name": "gravatar", "platform": "Gravatar",
            "domain": "gravatar.com", "method": "direct_api",
            "frequent_rate_limit": False, "rate_limit": False,
            "exists": (True if report.gravatar_found else
                       (False if grav.get("checked") and not grav_error else None)),
            "status": ("registered" if report.gravatar_found else
                       ("not_registered" if grav.get("checked") and not grav_error
                        else "unknown")),
            "details": ("Public Gravatar profile found." if report.gravatar_found
                        else (f"Gravatar lookup issue: {grav_error}" if grav_error
                              else "No public Gravatar profile for this hash.")),
            "others": {}, "links": [],
        })
    if check_hibp and hibp_api_key:
        hibp = await lookup_hibp(report.address or report.normalized, client,
                                 hibp_api_key)
        report.hibp_checked = bool(hibp.get("checked"))
        report.breaches = list(hibp.get("breaches") or [])
        if report.breaches:
            report.flags.append("breaches_found")
            links.extend(hibp.get("links") or [])
        if hibp.get("error"):
            report.reasons.append(f"HIBP check: {hibp['error']}")
    probe_list: list[EmailProbe] = []
    if check_probes:
        probe_list.extend(BUILTIN_EMAIL_PROBES)
    if registration_probes:
        probe_list.extend(registration_probes)
    if probe_list:
        checks, probe_links = await run_registration_probes(
            report.address or report.normalized, client, probe_list)
        report.registration_checks.extend(checks)
        links.extend(probe_links)
        if any(check.get("exists") is True for check in checks):
            report.flags.append("registration_found")
        if any(check.get("rate_limit") for check in checks):
            report.flags.append("probe_rate_limited")
    report.probes_checked = len(report.registration_checks)
    if probes:
        links.extend(await _run_probes(probes, report, client))
    report.platform_links = _dedupe_links(links)
    return report


async def verify_email_async(
    address: str,
    *,
    check_dns: bool = True,
    check_gravatar: bool = True,
    check_hibp: bool = False,
    hibp_api_key: str = "",
    check_probes: bool = True,
    registration_probes: Iterable[EmailProbe] | None = None,
    timeout: float = 8.0,
    transport: httpx.AsyncBaseTransport | None = None,
    use_env_proxy: bool = False,
    proxies: Iterable[str] = (),
    probes: Iterable[Callable[..., Any]] | None = None,
) -> EmailReport:
    """Validate and optionally resolve public metadata for one email address."""
    precheck = validate_email_syntax(address)
    if not precheck.valid or not (check_dns or check_gravatar or
                                 (check_hibp and hibp_api_key) or
                                 check_probes or registration_probes or probes):
        return precheck
    proxy = None
    proxy_items = [str(p) for p in (proxies or ()) if str(p).strip()]
    if proxy_items:
        try:
            from .tools_handler import _normalize_proxy_pool
            proxy = _normalize_proxy_pool(tuple(proxy_items))[0]
        except Exception:
            proxy = None
    try:
        from . import utils
        ssl_verify = utils.ssl_verify(True)
    except Exception:
        ssl_verify = True
    async with httpx.AsyncClient(
            transport=transport, proxy=proxy, verify=ssl_verify,
            trust_env=use_env_proxy and proxy is None,
            follow_redirects=True, timeout=timeout) as client:
        report = await _verify_email_with_client(
            address, client, check_dns=check_dns,
            check_gravatar=check_gravatar, check_hibp=check_hibp,
            hibp_api_key=hibp_api_key, check_probes=check_probes,
            registration_probes=registration_probes, probes=probes)
    report.checked_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return report


def verify_email(address: str, **kwargs: Any) -> EmailReport:
    """Synchronous email validation/metadata lookup."""
    return asyncio.run(verify_email_async(address, **kwargs))


async def verify_emails_async(
    addresses: Iterable[str], *, batch_concurrency: int = 4,
    **kwargs: Any) -> list[EmailReport]:
    items = split_email_inputs(addresses) if not isinstance(addresses, str) else [addresses]
    if not items:
        return []
    semaphore = asyncio.Semaphore(max(1, int(batch_concurrency)))

    async def one(address: str) -> EmailReport:
        async with semaphore:
            return await verify_email_async(address, **kwargs)

    return list(await asyncio.gather(*(one(address) for address in items)))


def verify_emails(addresses: Iterable[str], *,
                  batch_concurrency: int = 4,
                  **kwargs: Any) -> list[EmailReport]:
    return asyncio.run(verify_emails_async(
        addresses, batch_concurrency=batch_concurrency, **kwargs))


# ── report writing ───────────────────────────────────────────────────────
def _email_text(report: EmailReport) -> str:
    lines = [
        f"Email: {report.address or report.input}",
        f"Input: {report.input}",
        f"Valid syntax: {'yes' if report.valid else 'no'}",
        f"Kind: {report.kind}",
        f"Normalized: {report.normalized or '-'}",
        f"Canonical: {report.canonical or '-'}",
    ]
    if report.display_name:
        lines.append(f"Display name: {report.display_name}")
    if report.plus_tag:
        lines.append(f"Plus tag: {report.plus_tag}")
    if report.flags:
        lines.append("Flags: " + ", ".join(report.flags))
    if report.reasons:
        lines.append("Reasons: " + " | ".join(report.reasons))
    if report.typo_suggestion:
        lines.append(f"Typo suggestion: {report.typo_suggestion}")
    if report.dns_checked:
        lines.append("DNS checked: yes")
        lines.append("MX records: " + (", ".join(report.mx_records) or "none"))
        if report.mail_provider:
            lines.append("Mail provider: " + report.mail_provider)
        if report.dns_error:
            lines.append("DNS error: " + report.dns_error)
        if report.deliverable is not None:
            lines.append(f"Deliverable (MX): {'yes' if report.deliverable else 'no'}")
    if report.gravatar_checked:
        lines.append("Gravatar checked: yes")
        lines.append(f"Gravatar found: {'yes' if report.gravatar_found else 'no'}")
        if report.gravatar.get("display_name"):
            lines.append("Gravatar display name: " + str(report.gravatar["display_name"]))
        if report.gravatar.get("profile_url"):
            lines.append("Gravatar profile: " + str(report.gravatar["profile_url"]))
    if report.hibp_checked:
        lines.append(f"Breaches found: {len(report.breaches)}")
    if report.registration_checks:
        lines.append(f"Registration/account probes checked: {report.probes_checked}")
        for check in report.registration_checks:
            lines.append(
                f"  - {check.get('platform') or check.get('name')} "
                f"[{check.get('method', '')}]: {check.get('status')} "
                f"(exists={check.get('exists')})"
                + (f" - {check.get('details')}" if check.get("details") else ""))
            for link in check.get("links") or []:
                if isinstance(link, dict):
                    lines.append(f"      {link.get('platform')}: {link.get('url')} "
                                 f"- {link.get('detail', '')}")
    if report.platform_links:
        lines.append("Platform links:")
        for link in report.platform_links:
            lines.append(f"  - {link.get('platform')} [{link.get('kind', '')}]: "
                         f"{link.get('url')}"
                         + (f" - {link.get('detail')}" if link.get("detail") else ""))
    lines.append(f"Checked at: {report.checked_at}")
    return "\n".join(lines) + "\n"


def _email_markdown(report: EmailReport) -> str:
    lines = [f"# Email verification: {report.address or report.input}", "",
             f"- **Valid syntax:** {'yes' if report.valid else 'no'}",
             f"- **Kind:** {report.kind}",
             f"- **Normalized:** `{report.normalized or '-'}`"]
    if report.flags:
        lines.append("- **Flags:** " + ", ".join(report.flags))
    if report.reasons:
        lines.append("- **Reasons:** " + " | ".join(report.reasons))
    if report.typo_suggestion:
        lines.append(f"- **Typo suggestion:** `{report.typo_suggestion}`")
    if report.dns_checked:
        lines.append(f"- **MX records:** {', '.join(report.mx_records) or 'none'}")
        if report.mail_provider:
            lines.append(f"- **Mail provider:** {report.mail_provider}")
        if report.deliverable is not None:
            lines.append(f"- **Deliverable (MX):** {'yes' if report.deliverable else 'no'}")
    if report.gravatar_checked:
        lines.append(f"- **Gravatar found:** {'yes' if report.gravatar_found else 'no'}")
    if report.breaches:
        lines.append(f"- **Breaches found:** {len(report.breaches)}")
    if report.registration_checks:
        lines += ["", "## Registration/account probes", "",
                  "| Platform | Method | Status | Exists | Detail |",
                  "| --- | --- | --- | --- | --- |"]
        for check in report.registration_checks:
            lines.append(
                f"| {check.get('platform') or check.get('name')} "
                f"| {check.get('method', '')} | {check.get('status', '')} "
                f"| {check.get('exists')} | {check.get('details', '')} |")
    if report.platform_links:
        lines += ["", "## Platform links", ""]
        for link in report.platform_links:
            lines.append(f"- **{link.get('platform')}** ({link.get('kind', '')}): "
                         f"<{link.get('url')}>"
                         + (f" - {link.get('detail')}" if link.get("detail") else ""))
    lines.append(f"\n_Checked {report.checked_at}_")
    return "\n".join(lines) + "\n"


def write_reports(reports: Iterable[EmailReport], out_dir: str | Path = "Results",
                  formats: tuple[str, ...] | list[str] = ("txt", "json")) -> dict[str, str]:
    """Write email verification reports; returns the last mapping per format."""
    wanted = tuple(str(name).strip().lower() for name in formats
                   if str(name).strip())
    if not wanted:
        return {}
    from . import report as report_mod
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    written: dict[str, str] = {}
    for report in reports:
        stem = report_mod.results_path(
            directory, f"email-{report.address or report.input or 'invalid'}", "")
        for name in wanted:
            path = stem.with_name(f"{stem.name}.{name}")
            if name == "json":
                path.write_text(report.to_json() + "\n", encoding="utf-8")
            elif name == "md":
                path.write_text(_email_markdown(report), encoding="utf-8")
            elif name in ("txt", "text"):
                path.write_text(_email_text(report), encoding="utf-8")
            elif name == "html":
                import html as _html
                esc = lambda value: _html.escape(str(value if value is not None else ""))
                body = "".join(f"<p><b>{esc(k)}:</b> {esc(v)}</p>" for k, v in report.to_dict().items())
                path.write_text(
                    "<!doctype html><html><head><meta charset='utf-8'>"
                    f"<title>Email verification - {esc(report.address or report.input)}</title>"
                    "<style>body{font-family:system-ui,Arial,sans-serif;background:#0d1117;"
                    "color:#e6edf3;padding:24px}code{color:#7ee787}</style></head><body>"
                    f"<h1>Email verification: {esc(report.address or report.input)}</h1>"
                    f"{body}</body></html>", encoding="utf-8")
            elif name == "jsonl":
                path.write_text(json.dumps(report.to_dict(), ensure_ascii=False) + "\n",
                                encoding="utf-8")
            else:
                raise ValueError(f"unknown email report format: {name}")
            written[name] = str(path)
    return written
