"""Rigorous tests for profile-picture (PFP) validation."""

import asyncio
import base64
import struct
from urllib.parse import urlsplit

import httpx
import pytest

from ominis_src import page_inspector, pfp, username
from ominis_engine import Source, VerificationEngine


def png(width: int, height: int) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">II", width, height) + b"\x08\x06\x00\x00\x00"
    return sig + struct.pack(">I", 13) + b"IHDR" + ihdr + b"\x00\x00\x00\x00"


def gif(width: int, height: int) -> bytes:
    return b"GIF89a" + struct.pack("<HH", width, height) + b"\x00\x00\x00"


def jpeg(width: int, height: int) -> bytes:
    sof = (b"\x08" + struct.pack(">HH", height, width) + b"\x03"
           + b"\x01\x22\x00\x02\x11\x01\x03\x11\x01")
    return b"\xff\xd8\xff\xc0" + struct.pack(">H", len(sof) + 2) + sof


def data_uri(raw: bytes, ctype: str = "image/png") -> str:
    return f"data:{ctype};base64," + base64.b64encode(raw).decode("ascii")


# ── pure image header inspection ─────────────────────────────────────────
def test_image_info_reads_png_gif_jpeg_dimensions():
    assert pfp.image_info(png(64, 48)) == (64, 48, "png")
    assert pfp.image_info(gif(80, 80)) == (80, 80, "gif")
    assert pfp.image_info(jpeg(120, 90)) == (120, 90, "jpeg")
    assert pfp.image_info(b"not an image") is None
    assert pfp.image_info(b"") is None
    assert pfp.image_info(b"\x89PNG\r\n\x1a\n" + b"\x00" * 10) is None


# ── static URL classification ────────────────────────────────────────────
@pytest.mark.parametrize("url", [
    "", "   ",
])
def test_static_missing_pfp(url):
    result = pfp.classify_avatar_static(url)
    assert result["pfp_status"] == "missing"
    assert result["has_pfp"] is False
    assert "No profile image" in result["pfp_reason"]


@pytest.mark.parametrize("url", [
    "https://cdn.example/default-avatar.png",
    "https://cdn.example/static/default_profile.jpg",
    "https://cdn.example/img/placeholder.png",
    "https://cdn.example/avatar/blank.gif",
    "https://cdn.example/no-avatar.png",
    "https://cdn.example/unknown_user.png",
    "https://cdn.example/user-icon.svg",
    "https://cdn.example/icons/user.png",
    "https://ui-avatars.com/api/?name=Acme",
    "https://api.dicebear.com/7.x/identicon/svg?seed=acme",
    "https://www.gravatar.com/avatar/abc?d=identicon",
    "https://www.gravatar.com/avatar/abc?d=mp",
    "https://cdn.example/spacer.gif",
    "https://cdn.example/1x1.png",
    "https://cdn.example/logo.png",
])
def test_static_placeholder_pfps_are_rejected(url):
    result = pfp.classify_avatar_static(url)
    assert result["pfp_status"] == "placeholder", (url, result)
    assert result["has_pfp"] is False
    assert result["pfp_reason"]


def test_static_custom_url_is_unknown_until_verified_and_defaultuser_is_real_path():
    result = pfp.classify_avatar_static("https://cdn.example/u/12345.jpg")
    assert result["pfp_status"] == "unknown"
    assert result["has_pfp"] is None
    assert "not yet verified" in result["pfp_reason"]
    # Token boundary: a handle/ID containing "default" inside a word is not a
    # placeholder, but the exact token is.
    assert pfp.classify_avatar_static(
        "https://cdn.example/u/defaultuser42.jpg")["pfp_status"] == "unknown"
    assert pfp.classify_avatar_static(
        "https://cdn.example/default/avatar.jpg")["pfp_status"] == "placeholder"


def test_og_image_placeholder_flag_prevents_remote_upgrade():
    # Even a custom-looking URL marked by the page parser as a default OG
    # placeholder must stay placeholder and never be counted as a real PFP.
    result = pfp.classify_avatar_static(
        "https://cdn.example/social-card.png", og_image_placeholder=True)
    assert result["pfp_status"] == "placeholder"
    assert result["has_pfp"] is False
    assert "Open Graph" in result["pfp_reason"]


def test_static_data_uri_classification():
    present = pfp.classify_avatar_static(data_uri(png(64, 64)))
    assert present["pfp_status"] == "present"
    assert present["has_pfp"] is True
    assert (present["pfp_width"], present["pfp_height"]) == (64, 64)
    tiny = pfp.classify_avatar_static(data_uri(png(1, 1)))
    assert tiny["pfp_status"] == "placeholder"
    assert tiny["has_pfp"] is False
    svg = pfp.classify_avatar_static(
        "data:image/svg+xml,%3Csvg%20xmlns='http://www.w3.org/2000/svg'%3E%3C/svg%3E")
    assert svg["pfp_status"] == "placeholder"
    assert svg["has_pfp"] is False


# ── remote verification ──────────────────────────────────────────────────
def _avatar_transport(routes, calls):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        calls.append(url)
        route = routes.get(url)
        if route is None:
            return httpx.Response(404, text="missing", request=request)
        status, content, ctype = route
        if isinstance(content, Exception):
            raise content
        return httpx.Response(status, content=content,
                              headers={"content-type": ctype},
                              request=request)
    return httpx.MockTransport(handler)


def test_verify_avatar_url_present_placeholder_and_errors():
    calls: list[str] = []
    routes = {
        "https://cdn.example/real.png": (200, png(96, 96), "image/png"),
        "https://cdn.example/tiny.png": (200, png(1, 1), "image/png"),
        "https://cdn.example/page.html": (200, b"<html>hi</html>", "text/html"),
        "https://cdn.example/vector.svg": (200, b"<svg></svg>", "image/svg+xml"),
        "https://cdn.example/forbidden.png": (403, b"no", "text/plain"),
    }
    async def run(url):
        transport = _avatar_transport(routes, calls)
        async with httpx.AsyncClient(transport=transport) as client:
            return await pfp.verify_avatar_url(url, client)
    real = asyncio.run(run("https://cdn.example/real.png"))
    assert real["pfp_status"] == "present" and real["has_pfp"] is True
    assert (real["pfp_width"], real["pfp_height"]) == (96, 96)
    tiny = asyncio.run(run("https://cdn.example/tiny.png"))
    assert tiny["pfp_status"] == "placeholder" and tiny["has_pfp"] is False
    html = asyncio.run(run("https://cdn.example/page.html"))
    assert html["pfp_status"] == "unknown" and html["has_pfp"] is None
    vector = asyncio.run(run("https://cdn.example/vector.svg"))
    assert vector["pfp_status"] == "placeholder"
    missing = asyncio.run(run("https://cdn.example/404.png"))
    assert missing["pfp_status"] == "missing" and missing["has_pfp"] is False
    forbidden = asyncio.run(run("https://cdn.example/forbidden.png"))
    assert forbidden["pfp_status"] == "unknown" and forbidden["has_pfp"] is None
    # Placeholder URLs are rejected statically without any HTTP request.
    before = len(calls)
    placeholder = asyncio.run(run("https://cdn.example/default-avatar.png"))
    assert placeholder["pfp_status"] == "placeholder"
    assert len(calls) == before


# ── page inspector + username search integration ─────────────────────────
def _page(avatar_markup: str) -> str:
    return ('<title>Acme (@acme) | Example</title><body><h1>Acme</h1>'
            '<p>Profile for acme. 120 followers.</p>'
            + avatar_markup + '</body></html>')


def test_extract_evidence_classifies_pfp_without_network():
    real = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme",
        _page('<img class="avatar" src="https://cdn.example/u/42.png">'))
    assert real.pfp_status == "unknown" and real.has_pfp is None
    placeholder = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme",
        _page('<img class="avatar" src="https://cdn.example/default-avatar.png">'))
    assert placeholder.pfp_status == "placeholder"
    assert placeholder.has_pfp is False
    missing = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme", _page(""))
    assert missing.pfp_status == "missing" and missing.has_pfp is False
    # SVG avatar image is a UI icon, not a real profile photo.
    svg = page_inspector.extract_evidence(
        "acme", "https://example.com/acme", 200,
        "https://example.com/acme",
        _page('<img class="avatar" src="https://cdn.example/u/42.svg">'))
    assert svg.pfp_status == "placeholder" and svg.has_pfp is False


def _search_transport(page_html: str, avatar_png: bytes,
                      page_url: str, avatar_url: str, calls: list[str]):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        calls.append(url)
        if url == page_url:
            return httpx.Response(200, text=page_html,
                                  headers={"content-type": "text/html"},
                                  request=request)
        if url == avatar_url:
            return httpx.Response(200, content=avatar_png,
                                  headers={"content-type": "image/png"},
                                  request=request)
        return httpx.Response(404, text="missing", request=request)
    return httpx.MockTransport(handler)


def test_username_search_verifies_real_placeholder_and_missing_pfp():
    calls: list[str] = []
    page_url = "https://one.example/acme"
    avatar_url = "https://cdn.example/u/42.png"
    html = _page(f'<img class="avatar" src="{avatar_url}">')
    transport = _search_transport(html, png(128, 128), page_url, avatar_url,
                                  calls)
    engine = VerificationEngine(transport=transport, concurrency=2)
    result = engine.verify_username(
        "acme", sources=[Source("One", "https://one.example/{u}")],
        web_search=False)
    assert len(result.profiles) == 1
    profile = result.profiles[0]
    assert profile.pfp_status == "present" and profile.has_pfp is True
    assert (profile.pfp_width, profile.pfp_height) == (128, 128)
    assert avatar_url in calls

    # A placeholder URL is never upgraded even if the remote bytes are valid.
    calls.clear()
    ph_url = "https://cdn.example/default-avatar.png"
    ph_html = _page(f'<img class="avatar" src="{ph_url}">')
    transport = _search_transport(ph_html, png(128, 128), page_url, ph_url,
                                  calls)
    engine = VerificationEngine(transport=transport, concurrency=2)
    result = engine.verify_username(
        "acme", sources=[Source("One", "https://one.example/{u}")],
        web_search=False)
    profile = result.profiles[0]
    assert profile.pfp_status == "placeholder" and profile.has_pfp is False
    assert ph_url not in calls

    # Missing avatar is reported as missing (not placeholder/present).
    calls.clear()
    no_img_html = _page("")
    transport = _search_transport(no_img_html, png(128, 128), page_url,
                                  avatar_url, calls)
    engine = VerificationEngine(transport=transport, concurrency=2)
    result = engine.verify_username(
        "acme", sources=[Source("One", "https://one.example/{u}")],
        web_search=False)
    profile = result.profiles[0]
    assert profile.pfp_status == "missing" and profile.has_pfp is False
    assert avatar_url not in calls


def test_duplicate_avatar_url_fetched_once_and_tiny_remote_is_placeholder():
    calls: list[str] = []
    avatar_url = "https://cdn.example/u/same.png"
    page_urls = {"https://one.example/acme", "https://two.example/acme"}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        calls.append(url)
        if url in page_urls:
            platform = "One" if urlsplit(url).hostname == "one.example" else "Two"
            html = (f'<title>Acme (@acme) | {platform}</title><body>'
                    '<h1>Acme</h1><p>Profile for acme. 120 followers.</p>'
                    f'<img class="avatar" src="{avatar_url}">'
                    '</body></html>')
            return httpx.Response(200, text=html,
                                  headers={"content-type": "text/html"},
                                  request=request)
        if url == avatar_url:
            return httpx.Response(200, content=png(2, 2),
                                  headers={"content-type": "image/png"},
                                  request=request)
        return httpx.Response(404, request=request)

    engine = VerificationEngine(transport=httpx.MockTransport(handler),
                                concurrency=2)
    result = engine.verify_username(
        "acme", sources=[Source("One", "https://one.example/{u}"),
                          Source("Two", "https://two.example/{u}")],
        web_search=False)
    assert len(result.profiles) == 2
    assert all(p.pfp_status == "placeholder" and p.has_pfp is False
               for p in result.profiles)
    assert all(p.pfp_width == 2 and p.pfp_height == 2
               for p in result.profiles)
    assert calls.count(avatar_url) == 1


def test_pfp_fields_flow_through_reports(tmp_path):
    page_url = "https://one.example/acme"
    avatar_url = "https://cdn.example/u/42.png"
    html = _page(f'<img class="avatar" src="{avatar_url}">')
    transport = _search_transport(html, png(64, 64), page_url, avatar_url, [])
    engine = VerificationEngine(transport=transport)
    result = engine.verify_username(
        "acme", sources=[Source("One", "https://one.example/{u}")],
        web_search=False)
    written = result.write(str(tmp_path), ("json", "csv", "md", "txt", "html"))
    import json
    from pathlib import Path
    payload = json.loads(Path(written["json"]).read_text(encoding="utf-8"))
    profile = payload["profiles"][0]
    assert profile["pfp_status"] == "present"
    assert profile["has_pfp"] is True
    assert profile["pfp_width"] == 64
    header = Path(written["csv"]).read_text(encoding="utf-8").splitlines()[0]
    assert "pfp_status" in header and "has_pfp" in header
    md = Path(written["md"]).read_text(encoding="utf-8")
    assert "PFP status" in md and "present" in md
    txt = Path(written["txt"]).read_text(encoding="utf-8")
    assert "PFP status: present" in txt
    html_text = Path(written["html"]).read_text(encoding="utf-8")
    assert "present" in html_text
