"""Regression tests for 1.6.8 false-negative fixes.

Hidden HTML templates (GitHub's hidden include-fragment error notices) and
stray visible error notices on otherwise strong profiles must not reject real
profiles.  Genuine error pages and weak echo pages must still be rejected.
"""

from __future__ import annotations

import httpx
import pytest

from ominis_src import page_inspector, username, validation


def _client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


GITHUB_STYLE_PROFILE = """<!doctype html>
<html><head>
<title>octocat (The Octocat) · GitHub</title>
<meta property="og:title" content="octocat (The Octocat) · GitHub">
<meta property="og:description" content="octocat has 8 repositories available. Follow their code on GitHub.">
</head><body>
<main>
  <h1>octocat</h1>
  <p class="p-note">The Octocat · GitHub</p>
  <p>8 repositories · 12 followers · 3 following</p>
  <img class="avatar" src="https://avatars.githubusercontent.com/u/583231">
</main>
<div hidden><include-fragment>Something went wrong, please refresh the page to try again.</include-fragment></div>
<div style="display: none">An error occurred. Please try again.</div>
<div style="visibility: hidden">Service unavailable</div>
<div hidden="until-found">Sorry, this page isn't available.</div>
<script>var msg = {error: "Something went wrong, please try again"};</script>
<template><p>Something went wrong. Please try again.</p></template>
</body></html>
"""


def test_hidden_error_templates_are_not_visible_text():
    info = username.parse_page_info(GITHUB_STYLE_PROFILE)
    assert "octocat" in info.title
    assert "something went wrong" not in info.visible.casefold()
    assert "an error occurred" not in info.visible.casefold()
    assert "service unavailable" not in info.visible.casefold()
    assert "isn't available" not in info.visible.casefold()
    # The real rendered profile content is preserved.
    assert "octocat" in info.visible.casefold()
    assert "12 followers" in info.visible.casefold()

    cleaned = validation._clean_html_text(GITHUB_STYLE_PROFILE)
    assert "something went wrong" not in cleaned.casefold()
    assert "octocat" in cleaned.casefold()

    reasons = validation.false_positive_reasons(
        GITHUB_STYLE_PROFILE.casefold(),
        "octocat (the octocat) · github",
        "https://github.com/octocat",
        "octocat",
    )
    assert "error page" not in reasons


@pytest.mark.asyncio
async def test_github_style_hidden_template_profile_is_a_profile_match():
    url = "https://github.com/octocat"

    def handler(request):
        return httpx.Response(200, text=GITHUB_STYLE_PROFILE,
                              request=httpx.Request("GET", url))

    async with _client(handler) as client:
        hit = await username.check_one(client, "octocat", url)
    assert hit.signal == "profile_match"
    assert hit.matched is True
    assert hit.detail == "Handle found in page title or og:title."

    ev = page_inspector.extract_evidence("octocat", url, 200, url,
                                         GITHUB_STYLE_PROFILE)
    assert ev.signal == "profile_match"


@pytest.mark.asyncio
async def test_visible_error_notice_on_strong_profile_does_not_reject():
    url = "https://example.com/acme"
    html = """<html><head><title>Acme (@acme) | Example</title></head><body>
    <main><h1>Acme</h1><p>Acme profile · 12 followers · 2 following</p>
    <img class="avatar" src="/u/acme.jpg"></main>
    <footer>Something went wrong? Please try again later.</footer>
    </body></html>"""
    reasons = validation.false_positive_reasons(
        html.casefold(), "acme (@acme) | example", url, "acme",
        visible="Acme Acme profile · 12 followers · 2 following Something went "
                "wrong? Please try again later.")
    assert "error page" in reasons  # the guard still reports it ...
    # ... but strong handle-bound profile proof overrides only the error-page
    # severe gate (the real profile checks still have to pass).
    ev = page_inspector.extract_evidence("acme", url, 200, url, html)
    assert ev.signal == "profile_match"

    def handler(request):
        return httpx.Response(200, text=html, request=httpx.Request("GET", url))

    async with _client(handler) as client:
        hit = await username.check_one(client, "acme", url)
    assert hit.signal == "profile_match"


@pytest.mark.asyncio
async def test_genuine_error_page_is_still_rejected():
    url = "https://example.com/acme"
    html = ("<html><head><title>Error | Example</title></head><body>"
            "<h1>Something went wrong</h1>"
            "<p>An error occurred while loading this page.</p>"
            "<p>acme</p></body></html>")
    ev = page_inspector.extract_evidence("acme", url, 200, url, html)
    assert ev.signal != "profile_match"

    def handler(request):
        return httpx.Response(200, text=html, request=httpx.Request("GET", url))

    async with _client(handler) as client:
        hit = await username.check_one(client, "acme", url)
    assert hit.found is False
    assert hit.signal == "not_found"


@pytest.mark.asyncio
async def test_error_notice_without_structural_profile_proof_is_rejected():
    url = "https://example.com/acme"
    html = ("<html><head><title>acme | Example</title></head><body>"
            "<p>Something went wrong loading acme profile. Please try again.</p>"
            "<p>acme</p></body></html>")
    ev = page_inspector.extract_evidence("acme", url, 200, url, html)
    assert ev.signal != "profile_match"

    def handler(request):
        return httpx.Response(200, text=html, request=httpx.Request("GET", url))

    async with _client(handler) as client:
        hit = await username.check_one(client, "acme", url)
    assert hit.found is False


@pytest.mark.asyncio
async def test_hidden_soft404_marker_in_head_does_not_reject_profile():
    url = "https://example.com/acme"
    html = """<html><head><title>Acme (@acme) | Example</title></head><body>
    <div hidden>User not found</div>
    <main><h1>Acme</h1><p>Acme profile · 12 followers</p>
    <img class="avatar" src="/u/acme.jpg"></main></body></html>"""
    assert validation.soft_404_reason(
        200, "Acme (@acme) | Example", "Acme Acme profile · 12 followers",
        raw_head=html, username="acme") == ""

    def handler(request):
        return httpx.Response(200, text=html, request=httpx.Request("GET", url))

    async with _client(handler) as client:
        hit = await username.check_one(client, "acme", url)
    assert hit.signal == "profile_match"
