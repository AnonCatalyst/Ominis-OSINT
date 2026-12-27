"""Shared page-validation rules for username/profile evidence.

These heuristics are the "brain" used by both the direct template checker and
the live-search page inspector.  They are deliberately conservative: a page
that merely returns HTTP 200 is not evidence.  A page must not look like a
soft 404, login wall, CAPTCHA, search results or generic landing page, and a
visible-text-only match must appear in a profile-like context.

The marker vocabulary combines the StyxNet 4-signal verification brain with
Maigret's generic error-page markers (Cloudflare / DDoS-Guard / Vercel /
Incapsula challenges, login walls, captchas, and soft-404 wording).
"""

from __future__ import annotations

import re
import urllib.parse

#: Titles that explicitly say the account/page is gone.
MISSING_TITLE_MARKERS = (
    "404", "not found", "page not found", "user not found",
    "profile not found", "account not found", "doesn't exist",
    "does not exist", "doesn\u2019t exist", "no such user", "unknown user",
    "no longer available", "no longer exists", "account suspended",
    "account deactivated", "account deleted", "has been deleted",
    "has been suspended", "has been removed", "has been terminated",
    "is unavailable", "couldn't find", "could not find", "no member",
    "no profile", "invalid user", "not a valid", "doesnt exist",
    "this page isn't available", "this page is not available",
    "sorry, this page", "content unavailable",
    "не существует", "не найден", "не найдена", "страница не найдена",
    "benutzer nicht gefunden", "seite nicht gefunden",
    "utilisateur introuvable", "page introuvable",
    "usuario no encontrado", "página no encontrada",
    "usuário não encontrado", "usuário não existe",
    "utente non trovato", "pagina non trovata",
    "kullanıcı bulunamadı", "nie znaleziono użytkownika",
    "ユーザーが見つかりません", "ページが見つかりません",
    "用户不存在", "找不到用户", "页面不存在",
    "사용자를 찾을 수 없습니다", "페이지를 찾을 수 없습니다",
    "gebruiker niet gevonden", "brugernavn ikke fundet",
    "användaren hittades inte", "bruker ikke funnet",
)

#: Broad soft-404 wording.  Applied to the title and the top of the visible
#: page/head text, never to a snippet and never to the whole body.
MISSING_RE = re.compile(
    r"(?:"
    r"not\s*found|page\s*not\s*found|user\s*not\s*found|"
    r"profile\s*not\s*found|account\s*not\s*found|"
    r"does\s*not\s*exist|doesn['\u2019]?t\s*exist|doesnt\s*exist|"
    r"no\s*longer\s*(?:available|exists|active)|"
    r"no\s*such\s*(?:user|account|profile|member)|"
    r"unknown\s*(?:user|account)|invalid\s*(?:user|account|profile)|"
    r"not\s*a\s*valid|isn['\u2019]?t\s*a\s*valid|"
    r"not\s*a\s*registered\s*(?:member|user|account)|"
    r"(?:user\s+account|account|user|member)[^.]{0,80}?"
    r"is\s*not\s*registered\b|"
    r"not\s+registered\s+(?:on|with)\b|"
    r"no\s+(?:player|character|gamer)\b[^.]{0,120}?\bfound\b|"
    r"there\s+is\s+currently\s+no\s+text\s+in\s+this\s+page|"
    r"does\s+not\s+have\s+a\s+page\s+(?:with|of)\s+this|"
    r"no\s+article\s+(?:with|of)\s+(?:this|that)\s+(?:exact\s+)?name|"
    r"has\s+been\s*(?:deleted|suspended|removed|terminated|deactivated)|"
    r"account\s*(?:suspended|deactivated|deleted|removed|terminated|disabled)|"
    r"(?:user|profile|account|this\s+page|page)\s*(?:is\s*)?unavailable|"
    r"couldn['\u2019]?t\s*find|could\s*not\s*find|"
    r"this\s*page\s*could\s*not\s*be\s*found|"
    r"nothing\s*(?:to\s*discover|was\s*found|here|found)|"
    r"no\s*results?(?:\s*found)?|no\s*member|no\s*profile|"
    r"this\s*page\s*(?:isn['\u2019]?t|is\s*not)\s*available|"
    r"sorry,?\s*this\s*page|"
    r"404\s*error|error\s*404|"
    r"не\s*существует|не\s*найден[а]?|страница\s*не\s*найдена|"
    r"пользователь\s*не\s*найден|такой\s*страницы|"
    r"benutzer\s+nicht\s+gefunden|seite\s+nicht\s+gefunden|"
    r"utilisateur\s+introuvable|page\s+introuvable|"
    r"usuario\s+no\s+encontrado|p[áa]gina\s+no\s+encontrada|"
    r"usu[áa]rio\s+n[ãa]o\s+(?:encontrado|existe)|"
    r"utente\s+non\s+trovato|pagina\s+non\s+trovata|"
    r"kullan[ıi]c[ıi]\s+bulunamad[ıi]|"
    r"nie\s+znaleziono\s+u[żz]ytkownika|"
    r"ユーザーが見つかりません|ページが見つかりません|"
    r"用户不存在|找不到用户|页面不存在|"
    r"사용자를\s*찾을\s*수\s*없습니다|페이지를\s*찾을\s*수\s*없습니다|"
    r"gebruiker\s+niet\s+gevonden|brugernavn\s+ikke\s+fundet|"
    r"anv[äa]ndaren\s+hittades\s+inte|bruker\s+ikke\s+funnet"
    r")",
    re.IGNORECASE,
)

PARKED_DOMAIN_RE = re.compile(
    r"domain (?:is |may be )?for sale|buy this domain|this domain is parked|"
    r"domain parking|parked (?:domain|free)|hugedomains|afternic|"
    r"sedo\.com|inquire about this domain|make an offer on this domain",
    re.IGNORECASE,
)

#: Embedded JSON 404 markers used by SPA platforms (Pinterest, TikTok...).
EMBEDDED_MISSING_RE = re.compile(
    r'"(?:httpStatus|status)"\s*:\s*404|"httpErrorPage"|'
    r'"errorPage"\s*:\s*true|"notFound"\s*:\s*true|'
    r'"error"\s*:\s*\{[^{}]{0,120}"(?:code|status)"\s*:\s*"?(?:404|not[_-]?found)',
    re.IGNORECASE,
)

#: Generic bot-protection / block pages (Maigret COMMON_ERRORS + StyxNet).
BLOCKED_MARKERS = (
    "captcha", "recaptcha", "hcaptcha", "turnstile", "verify you are human",
    "just a moment", "checking your browser", "cf-challenge",
    "cdn-cgi/challenge-platform", "cf-mitigated", "bot detection",
    "attention required", "access denied", "request blocked", "request denied",
    "too many requests", "rate limit", "temporarily blocked", "try again later",
    "cloudflare challenge", "enable javascript and cookies to continue",
    "ddos protection", "ddos-guard", "client challenge", "incapsula incident",
    "slardarwaf", "vercel security checkpoint", "please stand by, while we are checking your browser",
    "checking your browser before accessing", "unusual traffic from your computer network",
    "security service to protect itself from online attacks",
    "generated by cloudfront (cloudfront)", "gs_captcha_f",
    "validate_form_submit", "доступ ограничен", "доступ к информационному ресурсу ограничен",
    "сайт заблокирован хостинг-провайдером",
    "verify you're not a bot", "verify you are not a bot",
    "need to verify you", "loading verification", "are you a robot",
    "human verification", "checking if the site connection is secure",
    "review the security of your connection", "stories and profile anonymous",
)

#: Login form / auth-wall markers in raw HTML.
LOGIN_FORM_RE = re.compile(
    r"<form[^>]*(?:login|signin|log-in|sign-in|auth)[^>]*>|"
    r"<input[^>]*type=[\"']password[\"']|"
    r"<input[^>]*name=[\"']password[\"']|"
    r"id=[\"'](?:login|signin|auth-form)[\"']|"
    r"class=[\"'][^\"']*(?:login-form|signin-form|auth-form)[^\"']*[\"']",
    re.IGNORECASE,
)

#: Search form markers in raw HTML.
SEARCH_FORM_RE = re.compile(
    r"<form[^>]*(?:action=[\"'][^\"']*search|role=[\"']search|id=[\"']search)[^>]*>|"
    r"<input[^>]*name=[\"'](?:q|query|search|search_query|keyword)[\"'][^>]*>",
    re.IGNORECASE,
)

GENERIC_LANDING_RE = re.compile(
    r"(?:sign up|create (?:an |your )?account|join now|register|get started)"
    r".{0,90}(?:free|today|now|account)",
    re.IGNORECASE | re.DOTALL,
)

ERROR_PAGE_RE = re.compile(
    r"(?:error|sorry|oops)[^<]{0,80}"
    r"(?:page|not found|something went wrong|try again|unavailable|"
    r"no longer|doesn['\u2019]?t exist)|"
    r"something went wrong|please try again|an error occurred|"
    r"temporarily unavailable|service unavailable",
    re.IGNORECASE,
)

SEARCH_RESULTS_TITLE_RE = re.compile(
    r"\bsearch(?:\s+results?)?\b", re.IGNORECASE)

RATE_LIMIT_RE = re.compile(
    r"too many requests|rate limit|slow down|temporarily blocked|"
    r"http 429|status 429|error 429",
    re.IGNORECASE,
)

MAINTENANCE_RE = re.compile(
    r"(?:under\s+)?maintenance|temporarily\s+(?:down|unavailable|closed|offline)|"
    r"we'?ll be back|service unavailable",
    re.IGNORECASE,
)

JS_CHALLENGE_RE = re.compile(
    r"just a moment|checking your browser|enable javascript|browser check|"
    r"verifying you are human|challenge-platform",
    re.IGNORECASE,
)

LOGIN_WALL_RE = re.compile(
    r"(?:sign|log)\s*in\s+to\s+(?:view|see|continue|access|unlock|read|connect)"
    r"|you\s+can['\u2019]?t\s+view\s+this\s+profile\s+until\s+you\s+(?:sign|log)\s*in"
    r"|you\s+need\s+to\s+(?:be\s+)?(?:logged|signed)\s+in\b"
    r"|(?:sign|log)[\s-]*in\s+required|login\s+required"
    r"|(?:private|protected)\s+(?:profile|account)\b"
    r"|create\s+an\s+account\s+to\s+(?:view|see|continue)",
    re.IGNORECASE,
)

GENERIC_TITLES = (
    "sign up", "sign in", "log in", "login", "register", "home", "welcome",
    "getting started", "create account", "create an account", "search",
    "search results", "page not found", "error", "not found", "404",
)

#: Hosts/platforms that return HTTP 200 for almost any handle.  A hit on one
#: of these hosts needs structural profile evidence (avatar/followers/bio).
KNOWN_FP_DOMAINS = frozenset({
    "ucoz.ru", "ucoz.com", "ucoz.ua", "ucoz.net", "ucoz.org", "ucoz.de",
    "ucoz.lv", "ucoz.kz", "ucoz.club", "ucozon.ru", "3dn.ru", "do.am",
    "my1.ru", "moy.su", "clan.su", "narod.ru", "1gb.ru", "pp.net.ua",
    "firebaseapp.com", "herokuapp.com", "netlify.app", "vercel.app",
    "surge.sh", "onrender.com", "fly.dev", "pages.dev", "workers.dev",
    "github.io", "gitlab.io", "bitbucket.io", "readthedocs.io",
    "blogspot.com", "wordpress.com", "wixsite.com", "weebly.com",
    "squarespace.com", "ghost.io", "substack.com", "tumblr.com",
})

#: Path segments of login/search/error/utility pages, never a profile page.
RESERVED_FINAL_SEGMENTS = frozenset({
    "login", "log-in", "signin", "sign-in", "signup", "sign-up", "register",
    "registration", "auth", "search", "results", "search_results", "explore",
    "discover", "find", "tag", "tags", "category", "categories", "hashtag",
    "topics", "directory", "help", "support", "terms", "privacy", "policies",
    "settings", "password", "reset", "forgot", "verify", "captcha",
    "error", "errors", "404", "not-found", "notfound", "unavailable",
})

#: Words that make a visible-text occurrence profile-like.  Generic words
#: such as "user" or "account" are intentionally excluded from the tight
#: context check because they appear in nav/footer boilerplate.
PROFILE_WORDS = (
    "profile", "bio", "about me", "follower", "followers",
    "following", "joined", "member since", "posts", "reputation",
    "contributions", "repositories", "subscribers", "friends", "karma",
    "channel", "rank", "level", "points", "activity", "stats", "statistics",
    "overview", "joined on", "registered", "last seen", "contact",
)

HANDLE_CHARS = "A-Za-z0-9_.-"


def _host(url: str) -> str:
    try:
        host = (urllib.parse.urlsplit(str(url or "")).hostname or "").lower()
    except ValueError:
        return ""
    return host.rstrip(".")

_SCRIPT_STYLE_RE = re.compile(
    r"<(script|style|noscript|template|svg)\b[^>]*>.*?</\1\s*>",
    re.IGNORECASE | re.DOTALL)
_PLACEHOLDER_AVATAR_RE = re.compile(
    r"(?:^|[/_.\-])(?:default|placeholder|blank|anonymous|generic|silhouette|"
    r"sprite|logo|icons?|no[-_ ]?(?:avatar|photo|image|pic)|"
    r"grey[-_ ]?avatar|gray[-_ ]?avatar)(?=[/_.\-]|$)",
    re.IGNORECASE)
_IMG_SRC_RE = re.compile(r"""src\s*=\s*["']([^"']+)["']""", re.IGNORECASE)


_HIDDEN_STYLE_RE = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\s*(?:;|$)",
    re.IGNORECASE,
)


def is_hidden_element(tag) -> bool:
    """True when a parsed HTML element is not rendered as visible page text.

    Covers the ``hidden`` attribute (including ``hidden="until-found"``) and
    inline ``display:none`` / ``visibility:hidden`` styles.  Frameworks such
    as GitHub ship hidden error templates ("Something went wrong...") that
    must not be mistaken for real page text by the error/soft-404 guards.
    """
    try:
        if tag is None or getattr(tag, "decomposed", False):
            return False
        if tag.has_attr("hidden"):
            return True
        style = str(tag.get("style") or "")
        if style and _HIDDEN_STYLE_RE.search(style):
            return True
    except Exception:
        return False
    return False


def strip_hidden_nodes(soup) -> None:
    """Remove hidden (non-visible) elements from a BeautifulSoup tree."""
    try:
        for node in list(soup.find_all(True)):
            if is_hidden_element(node):
                node.decompose()
    except Exception:
        return


def _clean_html_text(html: str) -> str:
    """Strip scripts/styles/hidden elements/tags so wording checks only see page text."""
    raw = str(html or "")
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(raw, "html.parser")
        for node in soup(["script", "style", "noscript", "template", "svg", "iframe"]):
            node.decompose()
        strip_hidden_nodes(soup)
        text = soup.get_text(" ", strip=True)
    except Exception:
        text = _SCRIPT_STYLE_RE.sub(" ", raw)
        text = re.sub(r"<meta\b[^>]*>", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"<[^>]+>", " ", text)
    return " ".join(text.split())


def _without_username(text: str, username: str) -> str:
    """Remove the searched handle so marker words like '404' do not self-hit."""
    if not text or not username:
        return text or ""
    pattern = (rf"(?<![{HANDLE_CHARS}]){re.escape(username)}"
               rf"(?![{HANDLE_CHARS}])")
    return re.sub(pattern, " ", text, flags=re.IGNORECASE)


def known_fp_domain(url: str) -> bool:
    host = _host(url)
    if not host:
        return False
    return any(host == domain or host.endswith("." + domain)
               for domain in KNOWN_FP_DOMAINS)


def mentions(text: str, username: str) -> bool:
    """True when ``username`` appears as a handle, not inside another word."""
    if not text or not username:
        return False
    pattern = (rf"(?<![{HANDLE_CHARS}]){re.escape(username)}"
               rf"(?![{HANDLE_CHARS}])")
    return re.search(pattern, text, re.IGNORECASE) is not None


def profile_context(text: str, username: str) -> bool:
    """True when ``username`` appears in a profile-like context."""
    if not text or not username:
        return False
    pattern = (rf"(?<![{HANDLE_CHARS}]){re.escape(username)}"
               rf"(?![{HANDLE_CHARS}])")
    matches = list(re.finditer(pattern, text, re.IGNORECASE))
    if not matches:
        return False
    if len(matches) >= 3:
        return True
    lowered = text.casefold()
    for match in matches:
        window = lowered[max(0, match.start() - 140):
                         match.end() + 140]
        if any(word in window for word in PROFILE_WORDS):
            return True
    return False


def body_match_strong(text: str, username: str) -> bool:
    """Visible-text match with profile-like context or repeated handle."""
    if not text or not username or not mentions(text, username):
        return False
    return profile_context(text, username)


_HARD_BLOCK_MARKERS = tuple(
    marker for marker in BLOCKED_MARKERS if marker != "try again later"
)


def is_blocked(status: int, body_lower: str, title_lower: str = "",
               visible: str = "", username: str = "") -> bool:
    """True for HTTP auth/rate blocks or bot-challenge/CAPTCHA pages.

    On an HTTP 200 page, the generic footer phrase "try again later" alone
    (or hidden error-template text) must not mark a page blocked when the page
    carries strong handle-bound profile proof (title names the handle plus
    structural profile signals).  Real challenge/rate-limit/access-denied
    markers stay strict.
    """
    code = int(status or 0)
    if code in (401, 403, 407, 429, 999):
        return True
    head = (body_lower or "")[:8000]
    title = (title_lower or "")[:500]
    matched_soft_only = False
    for marker in BLOCKED_MARKERS:
        if marker in head or marker in title:
            if marker == "try again later":
                matched_soft_only = True
                continue
            return True
    if matched_soft_only:
        if (code in (0, 200) and visible and username
                and has_structural_override(body_lower, title, username, visible)):
            return False
        return True
    return False


def blocked_kind(status: int, body_lower: str, title_lower: str = "") -> str:
    """Short human-readable reason for a blocked page."""
    code = int(status or 0)
    text = (title_lower or "")[:500] + " " + (body_lower or "")[:8000]
    for marker in ("captcha", "recaptcha", "hcaptcha", "turnstile",
                   "verify you are human", "gs_captcha_f"):
        if marker in text:
            return "CAPTCHA challenge"
    for marker in ("just a moment", "checking your browser", "cf-challenge",
                   "challenge-platform", "cloudflare", "ddos-guard",
                   "client challenge", "incapsula", "slardarwaf",
                   "vercel security checkpoint", "attention required"):
        if marker in text:
            return "bot-protection challenge"
    if code == 429 or RATE_LIMIT_RE.search(text):
        return "rate limiting (HTTP 429)"
    if code in (401, 407):
        return f"authentication/login required (HTTP {code})"
    if code == 403:
        return "access denied (HTTP 403)"
    return f"blocked by the server (HTTP {code or 403})"


def soft_404_reason(status: int, title: str, visible: str,
                    embedded_missing: bool = False,
                    raw_head: str = "", username: str = "") -> str:
    """Return an explanation when a page is a 404/soft-404, else ``''``."""
    code = int(status or 0)
    if code in (404, 410):
        return f"HTTP {code}: page does not exist"
    if embedded_missing:
        return "soft 404: embedded page data marks the profile missing"
    title_clean = _without_username(title or "", username)
    title_l = title_clean.casefold()
    if title_l:
        for marker in MISSING_TITLE_MARKERS:
            if marker in title_l:
                return f"soft 404: page title says the account does not exist ({marker!r})"
        if MISSING_RE.search(title_clean):
            return "soft 404: page title indicates the account does not exist"
    body_clean = _without_username(visible or "", username)
    body_head = body_clean[:12000]
    if body_head:
        match = MISSING_RE.search(body_head)
        if match:
            return f"soft 404: page text says the account does not exist ({match.group(0)!r})"
        if re.search(r"\b404\b", body_head) and (
                len(body_clean) <= 400 or re.search(
                    r"error|not\s*found|sorry|doesn['\u2019]?t\s*exist|"
                    r"does\s*not\s*exist|unavailable",
                    body_head, re.IGNORECASE)):
            return "soft 404: page text indicates a 404 error"
    raw = _clean_html_text((raw_head or "")[:6000])
    if raw and ERROR_PAGE_RE.search(raw):
        return "soft 404/error page wording in the page head"
    return ""


def is_generic_title(title: str, username: str) -> bool:
    title_l = (title or "").strip().casefold()
    if not title_l:
        return False
    if username and mentions(title_l, username):
        return False
    return any(title_l == word or title_l.startswith(word + " ")
               or title_l.startswith(word + " |")
               or title_l.startswith(word + " -")
               or title_l.endswith(" " + word)
               for word in GENERIC_TITLES)


def profile_structure_score(body_lower: str, visible: str = "") -> int:
    """0-3 score of structural profile signals (avatar/followers/bio).

    Matches actual non-placeholder avatar markup, counts/joined dates in
    rendered text, and explicit bio markup.  Scripts, styles and metadata-only
    echo strings are ignored, so SPA shells and templated echo pages cannot
    score as profiles, and navigation labels such as "Followers Following"
    without numbers do not count.
    """
    body = (body_lower or "")[:200000]
    text = (visible or "").casefold()
    if not text:
        text = _clean_html_text(body).casefold()
    score = 0
    for img in re.finditer(r"<img\b[^>]*>", body):
        tag = img.group(0)
        if not re.search(r"avatar|profile|user|photo|pic", tag):
            continue
        src_match = _IMG_SRC_RE.search(tag)
        src = src_match.group(1) if src_match else ""
        # Only the source URL is checked for placeholder words; CSS classes or
        # alt text such as "avatar icon" must not discard a real profile photo.
        # Vector UI icons are not profile photos.
        if src_match and (_PLACEHOLDER_AVATAR_RE.search(src)
                          or src.split("?", 1)[0].lower().endswith(".svg")):
            continue
        score += 1
        break
    if re.search(
            r"(?:\b\d[\d,.]*\s*[kKmMbB]?\s*(?:followers?|following|"
            r"subscribers?|friends|posts|contributions|reputation|karma|"
            r"points|repositories?|tracks?|connections?)\b|"
            r"\b(?:followers?|following|subscribers?|reputation|karma|"
            r"contributions|posts|repositories?|tracks?|connections?)\b"
            r"[^0-9\n]{0,14}\d)", text):
        score += 1
    elif re.search(
            r"\b(?:member\s+since|joined(?:\s+on)?|registered(?:\s+on)?)\b"
            r".{0,30}\b(?:19|20)\d{2}\b", text):
        score += 1
    if re.search(
            r"class=[\"'][^\"']*(?:bio|about|profile-info|user-profile|"
            r"p-note|vcard)[^\"']*[\"']|"
            r"data-bio-text|itemprop=[\"'](?:description|bio|homeLocation)[\"']|"
            r"<div[^>]*id=[\"'][^\"']*(?:bio|about)[^\"']*[\"']|"
            r"\b(?:bio|about\s+me)\b\s*[:—\-]", text):
        score += 1
    return score


#: Text that means the visible content is an app shell / browser warning,
#: not a rendered profile page.
APP_SHELL_MARKERS = (
    "internet explorer is not supported",
    "enable javascript",
    "javascript is required",
    "you need to enable javascript",
    "please enable javascript",
    "requires javascript",
    "loading...",
    "please wait...",
    "redirecting...",
    "unsupported browser",
    "browser is not supported",
)

_TEMPLATE_PLACEHOLDER_RE = re.compile(
    r"\{\{\s*(?:brandName|username|handle|user|siteName)\s*\}\}",
    re.IGNORECASE)


def platform_reject_reason(url: str, body: str, title: str,
                           visible: str, username: str = "") -> str:
    """Platform and generic placeholder checks for HTTP 200 false positives.

    Covers app shells, unrendered template pages, Telegram's shared
    "Contact @handle" placeholder, GETTR template pages and LiveTrack24's
    empty user search shell.
    """
    host = _host(url)
    host = host[4:] if host.startswith("www.") else host
    raw = body or ""
    vis = visible or ""
    vis_lower = vis.casefold()
    structure = profile_structure_score(raw.casefold()[:200000], vis)
    if _TEMPLATE_PLACEHOLDER_RE.search(raw) or re.search(
            r"\{\s*username\s*\}|%username%|\{\s*u\s*\}", title or "",
            re.IGNORECASE):
        return "Unrendered template placeholder page (no profile data)"
    if PARKED_DOMAIN_RE.search(title or "") or PARKED_DOMAIN_RE.search(vis[:6000]):
        return "Parked/domain-for-sale page rather than a profile"
    if (len(vis) < 700 and structure < 2
            and any(marker in vis_lower for marker in APP_SHELL_MARKERS)):
        return ("JavaScript/unsupported-browser app shell without rendered "
                "profile content (handle not confirmed)")
    # Raw JSON/API responses (availability checks, search APIs, status
    # endpoints) often echo the requested profile URL and handle but are not
    # rendered profile pages.  Only reject when they carry no explicit profile
    # identity fields.
    stripped = raw.lstrip()
    if stripped[:1] in ("{", "[") and not re.search(
            r"<(?:!doctype|html|head|body|div|span|table|form|main)\b",
            raw[:4000], re.IGNORECASE):
        if not re.search(
                r'"(?:display_?name|displayName|full_?name|fullName|nickname|'
                r'bio|description|avatar(?:_?url)?|profile_?image|followers?|'
                r'followers_?count|following|screen_?name|user_?id)"\s*:',
                stripped[:30000], re.IGNORECASE):
            return "Raw JSON/API response without rendered profile evidence"
    if username and re.search(
            r"(?:^|\|\s*)User\s*[-–—]\s*" + re.escape(username) + r"\s*$",
            title or "", re.IGNORECASE):
        if not re.search(r"followers?|following|joined|member\s+since|bio",
                         vis, re.IGNORECASE):
            return "Generic 'User - handle' placeholder page without profile data"
    if host in ("t.me", "telegram.me"):
        if "tgme_page_title" not in raw:
            return ("Telegram placeholder page without a profile title "
                    "(handle is not registered)")
    if host == "gettr.com":
        lowered = raw.casefold()
        identified = bool(username) and bool(re.search(
            r'"identifier"\s*:\s*"' + re.escape(username) + r'"',
            raw, re.IGNORECASE))
        if not identified and "interactionstatistic" not in lowered:
            return ("GETTR template page without profile data (handle is not "
                    "registered)")
    if host == "livetrack24.com" or host.endswith(".livetrack24.com"):
        if re.search(r"<h1[^>]*>\s*User\s*\\", raw, re.IGNORECASE):
            if not re.search(r"id=['\"]trackRow_\d+", raw, re.IGNORECASE):
                return ("LiveTrack24 empty user search shell without tracks or "
                        "profile data")
    return ""


def false_positive_reasons(body_lower: str, title_lower: str,
                           url: str, username: str = "",
                           visible: str = "") -> list[str]:
    """Return reasons a 200 page looks like a non-profile page."""
    body = (body_lower or "")[:60000]
    title = (title_lower or "")[:500]
    text = (visible or "").casefold() if visible else _clean_html_text(body).casefold()
    reasons: list[str] = []
    if LOGIN_FORM_RE.search(body[:30000]):
        reasons.append("login form")
    if LOGIN_WALL_RE.search(text[:8000]):
        reasons.append("login wall")
    # Strip the searched handle first so a user literally named "search" does
    # not make their own profile title look like a site search results page.
    title_for_search = _without_username(title, username)
    title_search = bool(SEARCH_RESULTS_TITLE_RE.search(title_for_search)) and not (
        "profile" in title or "channel" in title)
    input_value = False
    if SEARCH_FORM_RE.search(body[:30000]):
        input_value = bool(username) and bool(re.search(
            r"<input[^>]*name=[\"'](?:q|query|search|search_query|keyword|u|user|username)[\"'][^>]*"
            r"value=[\"']" + re.escape(username) + r"[\"']",
            body[:30000], re.IGNORECASE))
    if input_value or title_search:
        reasons.append("search results page")
    if RATE_LIMIT_RE.search(text[:8000]) or RATE_LIMIT_RE.search(title):
        reasons.append("rate limited")
    if MAINTENANCE_RE.search(text[:8000]) or MAINTENANCE_RE.search(title):
        reasons.append("maintenance page")
    if JS_CHALLENGE_RE.search(body[:4000]) or JS_CHALLENGE_RE.search(title):
        reasons.append("javascript challenge")
    if ERROR_PAGE_RE.search(title) or ERROR_PAGE_RE.search(text[:8000]):
        reasons.append("error page")
    if GENERIC_LANDING_RE.search(text[:10000]):
        reasons.append("generic landing page")
    if is_generic_title(title, username):
        reasons.append("generic title")
    return reasons


def has_structural_override(body_lower: str, title_lower: str,
                            username: str, visible: str = "") -> bool:
    """Strong profile proof can override soft non-profile warnings.

    A login wall/search page/landing page is rejected unless the page also
    has at least two structural profile signals and a title that names the
    handle, or three structural signals in a profile-shaped body.
    """
    score = profile_structure_score(body_lower, visible)
    if score >= 3:
        return True
    if score >= 2 and username and mentions(title_lower or "", username):
        return True
    return False


def final_url_looks_like_utility(requested_url: str, final_url: str,
                                 username: str) -> bool:
    """True when a redirect landed on a login/search/utility page."""
    req = urllib.parse.urlsplit(str(requested_url or ""))
    fin = urllib.parse.urlsplit(str(final_url or ""))
    if not fin.hostname:
        return False
    req_host = (req.hostname or "").lower().lstrip("www.")
    fin_host = (fin.hostname or "").lower().lstrip("www.")
    if req_host and fin_host and req_host != fin_host and not (
            fin_host.endswith("." + req_host) or req_host.endswith("." + fin_host)):
        # Different site (shortener/SSO) - still check utility words.
        pass
    req_path = req.path.rstrip("/")
    fin_path = fin.path.rstrip("/")
    if fin_path.casefold() == req_path.casefold():
        return False
    segments = {part.casefold() for part in fin_path.split("/") if part}
    segments -= {username.casefold(), ("@" + username).casefold(),
                 ("u:" + username).casefold(), ("~" + username).casefold()}
    return bool(segments & RESERVED_FINAL_SEGMENTS)
