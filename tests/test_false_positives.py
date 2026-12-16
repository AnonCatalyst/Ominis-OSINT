"""Deep false-positive and metadata tests for username/profile validation.

Covers soft 404s that return HTTP 200, internal/embedded 404 pages, login
walls, site search pages, generic landing/error/CAPTCHA pages, known
false-positive hosted domains, redirects to utility pages, incidental text
mentions, and full profile metadata extraction.
"""

import httpx
import pytest

from ominis_src import page_inspector, username, validation


def _client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _resp(text, url="https://example.com/acme", status=200):
    return httpx.Response(status, text=text,
                          request=httpx.Request("GET", url))


# ── shared validation helpers ────────────────────────────────────────────
@pytest.mark.parametrize("title,visible", [
    ("Acme (@acme) | Example", "Sorry, this page isn't available."),
    ("Acme on Example", "User not found"),
    ("Acme profile", "This account has been suspended"),
    ("Acme • Example", "No such user"),
    ("Acme", "404"),
    ("Acme | Site", "This page is not available"),
    ("Acme — Профиль", "Пользователь не найден"),
    ("Acme", "We couldn't find that profile"),
])
def test_soft_404_wording_detected(title, visible):
    assert validation.soft_404_reason(200, title, visible)


def test_http_404_and_embedded_404_detected():
    assert validation.soft_404_reason(404, "Fine", "fine")
    assert "embedded" in validation.soft_404_reason(200, "Acme", "", True)
    assert validation.EMBEDDED_MISSING_RE.search('{"httpStatus":404}')
    assert validation.EMBEDDED_MISSING_RE.search('{"error":{"code":"not_found"}}')


@pytest.mark.parametrize("body", [
    "<html><title>Attention Required! | Cloudflare</title><body>blocked</body>",
    "<html><title>Just a moment...</title><body>checking your browser</body>",
    "<html><title>DDoS-Guard</title><body>ddos protection</body>",
    "<html><title>Vercel Security Checkpoint</title></html>",
    "<html><body>Verify you are human captcha</body>",
    "<html><body>Please stand by, while we are checking your browser</body>",
    "<html><body>Incapsula incident ID 123</body>",
])
def test_bot_challenge_markers_blocked(body):
    assert validation.is_blocked(200, body.casefold(),
                                 "<title>Just a moment</title>"
                                 if "Just a moment" in body else "")


def test_known_fp_domains():
    assert validation.known_fp_domain("https://acme.ucoz.ru/")
    assert validation.known_fp_domain("https://someone.github.io/")
    assert not validation.known_fp_domain("https://github.com/acme")


@pytest.mark.parametrize("title,visible", [
    ("Benutzerprofil", "Benutzer nicht gefunden"),
    ("Profil", "Utilisateur introuvable"),
    ("Perfil", "Usuario no encontrado"),
    ("Perfil", "Usuário não encontrado"),
    ("Profilo", "Utente non trovato"),
    ("Profil", "Kullanıcı bulunamadı"),
    ("Profil", "Nie znaleziono użytkownika"),
    ("プロフィール", "ユーザーが見つかりません"),
    ("个人资料", "用户不存在"),
    ("프로필", "사용자를 찾을 수 없습니다"),
])
def test_multilingual_soft_404_wording(title, visible):
    assert validation.soft_404_reason(200, title, visible)


def test_platform_placeholder_reasons():
    assert validation.platform_reject_reason(
        "https://acme.ucoz.ru/", "<p>Domain is for sale! Buy this domain</p>",
        "acme", "Domain is for sale! Buy this domain", "acme")
    assert "template" in validation.platform_reject_reason(
        "https://example.com/acme",
        '<meta name="keywords" content="{{brandName}} profile">'
        "<body>Enable JavaScript</body>", "acme", "Enable JavaScript", "acme").casefold()
    assert "app shell" in validation.platform_reject_reason(
        "https://example.com/acme",
        "<body>Internet Explorer is not supported. Our site works best with Chrome.</body>",
        "Example", "Internet Explorer is not supported. Our site works best with Chrome.",
        "acme").casefold()
    assert "placeholder" in validation.platform_reject_reason(
        "https://example.com/user/acme",
        "<h1>User \\\\ acme</h1><p>Search</p>", "Example | User - acme",
        "User \\ acme Search", "acme").casefold()


@pytest.mark.asyncio
async def test_check_one_rejects_metadata_only_echo_page_when_catalog_meta():
    html = ('<title>Acme on Example - Profile and Posts</title>'
            '<meta name="description" content="Visit Acme\'s profile on Example.">'
            "<body><p>Some generic text on the page.</p></body>")
    def handler(request):
        return _resp(html)
    meta = {"name": "Example", "url": "https://example.com/{u}",
            "category": "social", "reliable": True}
    async with _client(handler) as client:
        hit = await username.check_one(client, "acme", "https://example.com/",
                                       meta=meta)
    assert hit.found is False
    assert hit.signal == "weak_mention"


def test_page_inspector_rejects_placeholder_shells_and_parked_pages():
    cases = [
        ("https://gettr.com/user/acme",
         '<title>acme on GETTR - Profile and Posts</title>'
         '<meta name="keywords" content="{{brandName}} profile">'
         "<body>Internet Explorer is not supported.</body>"),
        ("https://www.twitch.tv/acme",
         "<title>Twitch</title><link rel='canonical' "
         "href='https://www.twitch.tv/acme'><body></body>"),
        ("https://www.livetrack24.com/user/acme",
         "<title>LiveTrack24 | User - acme</title><body>"
         "<h1 class='pageheader'>User \\\\ acme<small>Search</small></h1>"
         "</body>"),
        ("https://acme.example.com/acme",
         "<title>acme.example.com</title><body>This domain is for sale. "
         "Buy this domain today.</body>"),
    ]
    for url, html in cases:
        ev = page_inspector.extract_evidence("acme", url, 200, url, html)
        assert ev.signal != "profile_match", (url, ev.signal, ev.detail)
        assert ev.signal in ("not_found", "weak_mention", "blocked")


# ── direct template checker: no 200-only false positives ─────────────────
@pytest.mark.asyncio
@pytest.mark.parametrize("name,html,expected_signals", [
    ("soft404_with_handle_title",
     '<title>Acme (@acme) | Example</title><body><h1>Acme</h1>'
     "<p>Sorry, this page isn't available.</p></body>",
     ("not_found",)),
    ("soft404_user_not_found",
     '<title>Acme on Example</title><body><h1>Acme</h1>'
     "<p>User not found. Try searching again.</p></body>",
     ("not_found",)),
    ("embedded_404_with_handle_title",
     '<title>Acme (@acme) | Example</title><script>'
     '{"uniqueId":"acme","httpStatus":404}</script>',
     ("not_found",)),
    ("login_wall_with_handle",
     '<title>Acme on Example</title><body><form action="/login">'
     '<input type="password" name="password"><p>Sign in as acme to view '
     "profile, followers and bio</p></form></body>",
     ("not_found",)),
    ("search_results_page",
     '<title>Search results for acme</title><body><form action="/search">'
     '<input name="q" value="acme"></form><p>acme acme acme profiles bio '
     "followers</p></body>",
     ("not_found",)),
    ("generic_landing_page",
     '<title>Welcome to Example</title><body><p>Create an account free today! '
     "acme acme acme</p></body>",
     ("not_found",)),
    ("error_page_200",
     '<title>Example</title><body><p>Something went wrong, please try again '
     "acme</p></body>",
     ("not_found",)),
    ("captcha_200",
     '<title>Just a moment...</title><body>Verify you are human captcha '
     "acme</body>",
     ("blocked",)),
    ("incidental_footer_mention",
     '<title>Example About</title><body><p>Acme</p><footer>Thanks to acme for '
     "hosting</footer></body>",
     ("weak_mention", "not_found")),
])
async def test_check_one_rejects_false_positive_200_pages(
        name, html, expected_signals):
    def handler(request):
        return _resp(html)
    async with _client(handler) as client:
        hit = await username.check_one(client, "acme", "https://example.com/")
    assert hit.found is False, f"{name} wrongly matched: {hit.match} {hit.detail}"
    assert hit.signal in expected_signals, (name, hit.signal, hit.detail)


@pytest.mark.asyncio
async def test_check_one_known_fp_domain_requires_structure():
    generic = ("<title>acme - hosted</title><body><p>Welcome to acme's "
               "page</p><p>acme acme acme</p></body>")
    def handler_generic(request):
        return _resp(generic, "https://acme.ucoz.ru/acme")
    async with _client(handler_generic) as client:
        hit = await username.check_one(client, "acme", "https://ucoz.ru/")
    assert hit.found is False

    real = ('<title>acme - hosted</title><body><img class="avatar" '
            'src="/a.png"><p>acme profile bio</p><p>120 followers</p>'
            "<p>acme acme</p></body>")
    def handler_real(request):
        return _resp(real, "https://acme.ucoz.ru/acme")
    async with _client(handler_real) as client:
        hit2 = await username.check_one(client, "acme", "https://ucoz.ru/")
    assert hit2.found is True


@pytest.mark.asyncio
async def test_check_one_rejects_redirect_to_login_or_search():
    for final in ("https://example.com/login?next=/acme",
                  "https://example.com/search?q=acme",
                  "https://example.com/signup"):
        def handler(request, final=final):
            if str(request.url).rstrip("/") == "https://example.com/acme":
                return httpx.Response(302, headers={"location": final},
                                      request=request)
            return httpx.Response(
                200, text='<title>Acme</title><body>Acme</body>',
                request=request)
        async with _client(handler) as client:
            hit = await username.check_one(client, "acme", "https://example.com/")
        assert hit.found is False, (final, hit.url, hit.match, hit.detail)
        assert hit.signal in ("not_found", "blocked")


@pytest.mark.asyncio
async def test_check_one_embedded_404_after_metadata_still_rejected():
    # Title/OG metadata names the handle and the body has a profile-like
    # phrase, but the embedded state marks the profile missing.
    html = ('<title>Acme (@acme) | Example</title>'
            '<meta property="og:title" content="Acme on Example">'
            '<body><h1>Acme</h1><p>acme profile bio followers</p>'
            '<script>window.__STATE__={"user":{"username":"acme"},'
            '"httpErrorPage":true}</script></body>')
    def handler(request):
        return _resp(html)
    async with _client(handler) as client:
        hit = await username.check_one(client, "acme", "https://example.com/")
    assert hit.found is False
    assert hit.signal == "not_found"


@pytest.mark.asyncio
async def test_check_one_rejects_platform_placeholder_shells():
    # Twitch SPA shell with canonical-only handle.
    twitch = ('<title>Twitch</title><link rel="canonical" '
              'href="https://www.twitch.tv/acme"><body><script>var app=1;'
              "</script></body>")
    # GETTR template page without JSON-LD interactionStatistic/identifier.
    gettr = ('<title>acme on GETTR - Profile and Posts</title>'
             '<meta name="description" content="Visit acme\'s profile on GETTR.">'
             '<script type="application/ld+json">{"@type":"Person",'
             '"name":"acme on GETTR - Profile and Posts",'
             '"url":"https://gettr.com/user/acme"}</script>'
             "<body>Internet Explorer is not supported.</body>")
    # LiveTrack24 empty user search shell.
    lt = ('<title>LiveTrack24 | User - acme</title><body>'
          "<h1 class='pageheader'>User \\\\ acme<small>Search</small></h1>"
          "<p>Search Groups When Where</p></body>")
    # Third-party Instagram viewer stuck on bot verification.
    smi = ('<title>acme Watch instagram stories and profile anonymous</title>'
           '<body><p>@acme Sorry, we need to verify you\'re not a bot. '
           "Loading verification…</p></body>")
    cases = [("https://www.twitch.tv/", twitch, "https://www.twitch.tv/acme"),
             ("https://gettr.com/user/", gettr, "https://gettr.com/user/acme"),
             ("https://www.livetrack24.com/user/", lt,
              "https://www.livetrack24.com/user/acme"),
             ("https://dumpor.io/v/", smi, "https://dumpor.io/v/acme")]
    for base, html, final in cases:
        def handler(request, html=html, final=final):
            return httpx.Response(200, text=html,
                                  request=httpx.Request("GET", final))
        async with _client(handler) as client:
            hit = await username.check_one(client, "acme", base)
        assert hit.found is False, (base, hit.match, hit.detail)
        assert hit.signal in ("not_found", "blocked")


@pytest.mark.asyncio
async def test_check_one_rejects_spa_shell_redirect_without_content():
    # Garmin Connect redirects to an app-shell path that echoes the handle,
    # but the page has no profile content.
    def handler(request):
        if "/modern/profile/acme" in str(request.url):
            return httpx.Response(
                302, headers={"location": "https://connect.garmin.com/app/profile/acme"},
                request=request)
        return httpx.Response(
            200, text="<title>Garmin Connect</title><body>5.31.3.1a</body>",
            request=request)
    async with _client(handler) as client:
        hit = await username.check_one(
            client, "acme", "https://connect.garmin.com/modern/profile/")
    assert hit.found is False
    assert hit.signal in ("weak_mention", "not_found")


@pytest.mark.asyncio
async def test_check_one_rejects_nextjs_empty_state_and_query_handle_echo():
    html = ('<title>Arduino Project Hub</title><body>'
            "<p>Oh no! Nothing to discover here. go home</p>"
            '<script id="__NEXT_DATA__" type="application/json">'
            '{"props":{"pageProps":{}},"query":{"username":"acme"}}</script>'
            "</body>")
    def handler(request):
        return httpx.Response(200, text=html,
                              request=httpx.Request(
                                  "GET", "https://projecthub.arduino.cc/acme"))
    meta = {"name": "Arduino Project Hub", "url": "",
            "category": "dev", "reliable": False}
    async with _client(handler) as client:
        hit = await username.check_one(
            client, "acme", "https://create.arduino.cc/projecthub/", meta=meta)
    assert hit.found is False
    assert hit.signal == "not_found"


@pytest.mark.asyncio
async def test_check_one_rejects_structured_echo_without_rendered_content():
    html = ('<title>App Shell</title><body><div id="root"></div>'
            '<script>window.__STATE__={"username":"acme","id":"12345"}</script>'
            "</body>")
    def handler(request):
        return httpx.Response(200, text=html,
                              request=httpx.Request(
                                  "GET", "https://example.com/acme"))
    async with _client(handler) as client:
        hit = await username.check_one(client, "acme", "https://example.com/")
    assert hit.found is False


def test_page_inspector_rejects_structured_echo_without_content():
    html = ('<title>App Shell</title><body><div id="root"></div>'
            '<script>window.__STATE__={"username":"acme","id":"12345"}</script>'
            "</body>")
    ev = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme", html)
    assert ev.signal != "profile_match"


@pytest.mark.asyncio
async def test_check_one_telegram_placeholder_vs_real_profile():
    fake_html = ('<html><title>Telegram: Contact @acme</title>'
                 '<meta property="og:title" content="Telegram: Contact @acme">'
                 "<body><div>If you have Telegram, you can contact @acme right "
                 "away.</div></body></html>")

    def fake_handler(request):
        return _resp(fake_html, "https://t.me/acme")
    async with _client(fake_handler) as client:
        hit = await username.check_one(client, "acme", "https://t.me/")
    assert hit.found is False
    assert hit.signal == "not_found"

    real_html = ('<html><title>Telegram: Contact @acme</title>'
                 '<meta property="og:title" content="Acme Person">'
                 '<body><div class="tgme_page_title"><span>Acme Person</span>'
                 '</div><div class="tgme_page_extra">@acme</div>'
                 "<p>Acme Person profile</p></body></html>")

    def real_handler(request):
        return _resp(real_html, "https://t.me/acme")
    async with _client(real_handler) as client:
        hit2 = await username.check_one(client, "acme", "https://t.me/")
    assert hit2.found is True and hit2.match == "metadata"


# ── page inspector: same false positives + rich metadata ────────────────
def test_page_inspector_rejects_soft404_and_non_profile_pages():
    soft = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme",
        '<title>Acme (@acme) | Example</title>'
        '<meta property="og:title" content="Acme on Example">'
        "<body><h1>Acme</h1><p>Sorry, this page isn't available.</p></body>")
    assert soft.signal == "not_found"
    login = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme",
        '<title>Acme on Example</title><body><form action="/login">'
        '<input type="password"><p>Acme profile followers bio</p></form></body>')
    assert login.signal == "not_found"
    search = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme",
        '<title>Search results for acme</title><body><form action="/search">'
        '<input name="q"></form><p>acme acme acme profiles bio</p></body>')
    assert search.signal == "not_found"
    landing = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme",
        '<title>Welcome</title><body><p>Sign up free today! acme acme acme'
        "</p></body>")
    assert landing.signal == "not_found"
    generic_fp = page_inspector.extract_evidence(
        "acme", "https://acme.ucoz.ru/acme", 200,
        "https://acme.ucoz.ru/acme",
        "<title>acme</title><body><p>Welcome acme</p></body>")
    assert generic_fp.signal != "profile_match"


def test_page_inspector_full_profile_metadata_including_socid_and_joined():
    html = """<html><head>
<title>Acme (@acme) | Example</title>
<meta name="description" content="Meta bio">
<meta property="og:title" content="Acme on Example">
<meta property="og:description" content="OG bio">
<meta property="og:image" content="https://cdn.example/og.png">
<link rel="canonical" href="https://example.com/acme">
<script type="application/ld+json">{"@context":"https://schema.org",
"@type":"Person","name":"Acme Person","description":"JSON-LD bio",
"image":"https://cdn.example/ld.png","identifier":"998877",
"address":"Berlin"}</script>
</head><body>
<h1>Acme</h1>
<p>Profile for acme. 1.2K followers. 34 following. Joined March 2020.</p>
<a href="https://twitter.com/acme" rel="me">Twitter</a>
<a href="https://acme.example.org/site">Website</a>
<a href="mailto:acme@example.org">Email</a>
<img class="avatar" src="/avatar.png">
<span aria-label="Verified account"></span>
</body></html>"""
    ev = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme", html)
    assert ev.signal == "profile_match"
    assert ev.display_name == "Acme Person"
    assert ev.bio in ("JSON-LD bio", "OG bio", "Meta bio")
    assert ev.avatar_url in ("https://cdn.example/og.png",
                             "https://cdn.example/ld.png")
    assert ev.user_id == "998877"
    assert ev.verified is True
    assert ev.followers == 1200
    assert ev.following == 34
    assert "2020" in ev.join_date
    assert ev.location == "Berlin"
    assert "https://acme.example.org/site" in ev.external_links
    assert any("twitter.com/acme" in link for link in ev.external_links)
    assert ev.social_handles
    assert "acme@example.org" in ev.emails
    assert ev.jsonld and ev.jsonld[0]["@type"] == "Person"
    assert ev.canonical == "https://example.com/acme"
    assert ev.visible_mention is True and ev.visible_context == "profile"


def test_live_sweep_validation_regressions():
    # RuneScape Hiscores: nonexistent player wording in visible content.
    runescape = ('<title>RuneScape 2007 Server</title><body><p>No player '
                 '"acme" found</p><p>Search by name</p></body>')
    assert validation.soft_404_reason(
        200, "RuneScape 2007 Server",
        'No player "acme" found Search by name', username="acme")

    # BuiltWith: "Search results for <handle>" title without a search <form>.
    builtwith = ('<title>Search results for acme</title><body>'
                 "<p>Search results for acme</p><p>acme profile data acme</p>"
                 "</body>")
    reasons = validation.false_positive_reasons(
        builtwith.casefold(), "search results for acme",
        "https://builtwith.com/acme", "acme",
        visible="Search results for acme acme profile data acme")
    assert "search results page" in reasons

    # Coders Rank: unregistered member page.
    assert validation.soft_404_reason(
        200, "acme's CodersRank profile",
        "acme is not a registered member Sign up now", username="acme")

    # MediaWiki (Wikizilla): nonexistent user page.
    assert validation.soft_404_reason(
        200, "User:Acme | Wikizilla",
        'User account "Acme" is not registered on this wiki. There is '
        "currently no text in this page. You can search for this page title.",
        username="acme")

    # Archive.org Wayback availability API: raw JSON echoing the profile URL.
    archive_body = ('{"url": "https://parler.com/profile/acme", '
                    '"archived_snapshots": {}}')
    assert "JSON/API" in validation.platform_reject_reason(
        "https://archive.org/wayback/available?url=https://parler.com/profile/acme",
        archive_body, "", archive_body, "acme")

    # A JSON profile API with explicit identity fields is not auto-rejected.
    profile_json = '{"username": "acme", "display_name": "Acme", "bio": "hi"}'
    assert "JSON/API" not in validation.platform_reject_reason(
        "https://api.example/user/acme", profile_json, "", profile_json, "acme")


def test_ssr_login_wall_profile_echo_is_rejected():
    # Xbox Cloud Gaming returns HTTP 200 with a handle-specific title and a
    # "sign in to view this profile" wall, but no profile content.
    html = ('<title>View acme\'s profile | Xbox Cloud Gaming on Xbox.com</title>'
            '<meta property="og:title" content="View acme\'s profile | Xbox Cloud Gaming on Xbox.com">'
            "<body><p>You can&#8217;t view this profile until you sign in</p>"
            "<p>Stay connected with acme by signing in to your account</p>"
            "<footer>Account &amp; profile</footer></body>")
    reasons = validation.false_positive_reasons(
        html.casefold(), "view acme's profile | xbox cloud gaming on xbox.com",
        "https://www.xbox.com/en-US/play/user/acme", "acme",
        visible="You can't view this profile until you sign in Stay connected "
                "with acme by signing in to your account Account & profile")
    assert "login wall" in reasons
    ev = page_inspector.extract_evidence(
        "acme", "https://www.xbox.com/en-US/play/user/acme", 200,
        "https://www.xbox.com/en-US/play/user/acme", html)
    assert ev.signal != "profile_match"


@pytest.mark.asyncio
async def test_live_sweep_hits_are_rejected_by_check_one_and_inspector():
    pages = [
        ("https://secure.runescape.com/m=hiscore_oldschool/hiscorepersonal?user1=acme",
         '<title>RuneScape 2007 Server</title><body><p>No player "acme" '
         "found</p></body>"),
        ("https://builtwith.com/acme",
         '<title>Search results for acme</title><body><p>Search results for '
         "acme</p><p>acme profile data</p></body>"),
        ("https://profile.codersrank.io/user/acme/",
         "<title>acme's CodersRank profile</title><body><p>acme is not a "
         "registered member</p><p>Sign up now</p></body>"),
        ("https://archive.org/wayback/available?url=https://parler.com/profile/acme",
         '{"url": "https://parler.com/profile/acme", "archived_snapshots": {}}'),
        ("https://wikizilla.org/wiki/User:Acme",
         '<title>User:Acme | Wikizilla</title><body><p>User account "acme" '
         "is not registered on this wiki. There is currently no text in this "
         "page.</p></body>"),
    ]
    for url, html in pages:
        ev = page_inspector.extract_evidence("acme", url, 200, url, html)
        assert ev.signal != "profile_match", (url, ev.detail)

        def handler(request, html=html, url=url):
            return httpx.Response(200, text=html,
                                  request=httpx.Request("GET", url))
        async with _client(handler) as client:
            hit = await username.check_one(client, "acme", url)
        assert hit.found is False, (url, hit.match, hit.detail)


def test_validation_ignores_script_error_text_and_handle_self_markers():
    # Inline JS error strings must not reject a real rendered profile.
    profile = ('<title>Acme (@acme) | Site</title><body>'
               "<img class='avatar' src='/a.png'>"
               "<p>Acme profile, 12 followers</p>"
               '<script>var msg={error:"Something went wrong, please try again"};</script>'
               "</body>")
    ev = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme", profile)
    assert ev.signal == "profile_match"

    # A username named "404" should not make its own title a soft 404.
    assert validation.soft_404_reason(
        200, "404 (@404) | Example", "404 profile", username="404") == ""
    assert validation.soft_404_reason(200, "Acme", "404") != ""


def test_username_named_search_is_not_rejected_as_search_results():
    reasons = validation.false_positive_reasons(
        "<title>search | Example</title><body>search profile 12 followers</body>",
        "search | example", "https://example.com/search", "search",
        visible="search profile 12 followers")
    assert "search results page" not in reasons
    assert "generic title" not in reasons
    # A real search-results title for another handle is still rejected.
    reasons2 = validation.false_positive_reasons(
        "<title>Search results for acme</title><body></body>",
        "search results for acme", "https://example.com/acme", "acme",
        visible="")
    assert "search results page" in reasons2


def test_login_wall_patterns_and_real_avatar_with_icon_class():
    reasons = validation.false_positive_reasons(
        "<title>Example</title><body></body>", "example",
        "https://example.com/acme", "acme",
        visible="You need to be logged in to continue")
    assert "login wall" in reasons
    assert validation.profile_structure_score(
        '<img class="avatar icon" src="/u/123.jpg"><p>12 followers</p>',
        "12 followers") == 2
    assert validation.profile_structure_score(
        '<img class="avatar" src="/static/default-avatar.png">'
        "<p>12 followers</p>", "12 followers") == 1


def test_profile_context_uses_handle_boundaries_not_substrings():
    text = "Announcements announcements announcements. Meet ann in the footer."
    assert validation.mentions(text, "ann")
    # "ann" inside "announcements" must not count as repeated handle mentions
    # or create profile context.
    assert validation.profile_context(text, "ann") is False
    assert validation.profile_context(
        "ann profile with 12 followers", "ann") is True


def test_navigation_only_followers_and_placeholder_avatar_are_not_structure():
    html = ('<title>Acme | Example</title><body>'
            '<img class="avatar" src="/static/default-avatar.png">'
            "<nav>Followers Following</nav><p>Welcome</p></body>")
    assert validation.profile_structure_score(html.casefold(),
                                              "Followers Following Welcome") == 0
    ev = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme", html)
    assert ev.signal != "profile_match"


@pytest.mark.asyncio
async def test_generic_username_json_echo_needs_rendered_content():
    html = ('<title>Acme | App</title><body><div id="root"></div>'
            '<script>window.__DATA__={"username":"acme","bio":"",'
            '"followers_count":0}</script></body>')
    def handler(request):
        return httpx.Response(200, text=html,
                              request=httpx.Request("GET", "https://app.example/acme"))
    async with _client(handler) as client:
        hit = await username.check_one(client, "acme", "https://app.example/")
    assert hit.found is False
    assert hit.signal == "weak_mention"

    # strong explicit identity key still confirms when the page renders data.
    real = ('<title>Acme (@acme) | App</title><body>'
            '<img class="avatar" src="/u/42.png"><p>Acme profile</p>'
            '<script>window.__DATA__={"screen_name":"acme"}</script></body>')
    def real_handler(request):
        return httpx.Response(200, text=real,
                              request=httpx.Request("GET", "https://app.example/acme"))
    async with _client(real_handler) as client:
        hit2 = await username.check_one(client, "acme", "https://app.example/")
    assert hit2.found is True


@pytest.mark.asyncio
async def test_check_one_rejects_metadata_only_echo_without_catalog_meta():
    html = ('<title>Acme on Example - Profile and Posts</title>'
            '<meta name="description" content="Visit Acme\'s profile on Example.">'
            "<body><p>Generic page.</p></body>")
    def handler(request):
        return httpx.Response(200, text=html,
                              request=httpx.Request("GET", "https://example.com/acme"))
    async with _client(handler) as client:
        hit = await username.check_one(client, "acme", "https://example.com/")
    assert hit.found is False
    assert hit.signal == "weak_mention"


@pytest.mark.asyncio
async def test_check_one_rejects_next_data_not_found_true():
    html = ('<title>Acme | Site</title><body><img class="avatar" src="/a.png">'
            "<p>Acme profile 12 followers</p>"
            '<script id="__NEXT_DATA__">{"props":{"pageProps":'
            '{"username":"acme","notFound":true}}}</script></body>')
    def handler(request):
        return httpx.Response(200, text=html,
                              request=httpx.Request("GET", "https://example.com/acme"))
    async with _client(handler) as client:
        hit = await username.check_one(client, "acme", "https://example.com/")
    assert hit.found is False
    assert hit.signal == "not_found"


def test_page_inspector_socid_extractors_fill_platform_fields():
    twitter = """<html><head><title>Acme (@acme) / X</title></head><body>
<script>window.__INITIAL_STATE__={"screen_name":"acme","description":"Bio from X",
"id":"123456789","profile_image_url_https":"https://pbs.twimg.com/a.jpg",
"followers_count":4321,"friends_count":55,"created_at":"Tue Mar 03 12:00:00 +0000 2020",
"location":"Toronto"}</script><p>acme profile followers</p></body></html>"""
    ev = page_inspector.extract_evidence(
        "acme", "https://x.com/acme", 200, "https://x.com/acme", twitter)
    assert ev.signal == "profile_match"
    assert ev.platform == "X (Twitter)"
    assert ev.display_name in ("acme", "Acme", "Acme (@acme) / X")
    assert ev.bio == "Bio from X"
    assert ev.user_id == "123456789"
    assert ev.avatar_url == "https://pbs.twimg.com/a.jpg"
    assert ev.followers == 4321 and ev.following == 55
    assert "2020" in ev.join_date
    assert ev.location == "Toronto"

    github = """<html><head><title>acme (Acme) · GitHub</title></head><body>
<script>window.__DATA__={"login":"acme","bio":"Builder","id":777,
"avatar_url":"https://avatars.githubusercontent.com/u/1","followers":12,
"following":3,"created_at":"2019-01-01T00:00:00Z","location":"London",
"name":"Acme Person"}</script><p>acme profile repositories</p></body></html>"""
    ev2 = page_inspector.extract_evidence(
        "acme", "https://github.com/acme", 200,
        "https://github.com/acme", github)
    assert ev2.signal == "profile_match"
    assert ev2.platform == "GitHub"
    assert ev2.bio == "Builder"
    assert ev2.user_id == "777"
    assert ev2.followers == 12 and ev2.following == 3
    assert ev2.location == "London"
    assert ev2.user_id and ev2.avatar_url


@pytest.mark.asyncio
async def test_check_one_enriches_hit_with_full_profile_metadata():
    html = """<html><head><title>Acme (@acme) | Example</title>
<meta property="og:description" content="Open source builder">
<link rel="canonical" href="https://example.com/acme">
</head><body>
<h1>Acme</h1><p>Profile for acme. 1.2K followers. Joined 2020.</p>
<a href="https://twitter.com/acme">X</a><img class="avatar" src="/a.png">
</body></html>"""
    def handler(request):
        return _resp(html)
    async with _client(handler) as client:
        hit = await username.check_one(client, "acme", "https://example.com/")
    assert hit.found is True
    assert hit.match == "metadata"
    assert hit.signal == "profile_match"
    assert hit.display_name
    assert hit.bio == "Open source builder"
    assert hit.avatar_url.startswith("https://example.com/")
    assert hit.followers == 1200
    assert "2020" in hit.join_date
    assert hit.external_links
    assert hit.social_handles
    assert hit.final_url.startswith("https://example.com/acme")
