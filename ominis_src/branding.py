"""Shared CLI branding, original ASCII art and help banner."""

from __future__ import annotations

import os
import platform
from pathlib import Path
from typing import Mapping

AUTHOR = "AnonCatalyst"
COLLECTIVE = "WinterGate Intelligence Collective"
TAGLINE = "Identity Verification Engine"
MOTTO = "Evidence over assumptions - HTTP 200 is a claim, not evidence."
PROJECT_URL = "https://github.com/AnonCatalyst/Ominis-OSINT"
COMMANDS_URL = (
    "https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/COMMANDS.md"
)
COMMANDS_CSV_URL = (
    "https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/COMMANDS.csv"
)
SUPPORT_URL = "https://discord.gg/Rh2mzmMjMp"

#: Original hand-drawn line-art wordmark for Ominis-OSINT. Pure ASCII so it
#: survives every code page; Arch Linux users get the plain header instead.
ASCII_LOGO = r"""
    ___  __  __ ___ _  _ ___ ___
   / _ \|  \/  |_ _| \| |_ _/ __|
  | (_) | |\/| || || .` || |\__ \
   \___/|_|  |_|___|_|\_|___|___/

 +-------------------------------------------------------------+
 |  O M I N I S  /  O S I N T   I N T E L L I G E N C E      |
 |  Identity Verification Engine  -  evidence over assumptions |
 +-------------------------------------------------------------+
""".strip("\n")

PLAIN_LOGO = (
    "O M I N I S  /  O S I N T   I N T E L L I G E N C E\n"
    "Identity Verification Engine  -  evidence over assumptions"
)


def _os_release_fields(text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in str(text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        fields[key.strip().lower()] = value.strip().strip('"').strip("'")
    return fields


def _is_arch_linux() -> bool:
    """True on Arch Linux (or an Arch-derived distro) where help art is skipped."""
    if platform.system().lower() != "linux":
        return False
    if Path("/etc/arch-release").exists():
        return True
    try:
        release = Path("/etc/os-release").read_text(
            encoding="utf-8", errors="replace")
    except OSError:
        return False
    fields = _os_release_fields(release)
    ident = fields.get("id", "").lower()
    like = fields.get("id_like", "").lower().split()
    return ident == "arch" or "arch" in like


def ascii_art_enabled(env: Mapping[str, str] | None = None) -> bool:
    """Use ASCII art by default; skip it on Arch Linux or when opted out."""
    source = os.environ if env is None else env
    if source.get("OMINIS_PLAIN_HELP", "").strip().lower() in {
            "1", "true", "yes", "on"}:
        return False
    if source.get("OMINIS_ASCII_ART", "").strip().lower() in {
            "1", "true", "yes", "on"}:
        return True
    if _is_arch_linux():
        return False
    if source.get("TERM", "").strip().lower() == "dumb":
        return False
    return True


def help_banner(version: str, *, ascii_art: bool | None = None,
                env: Mapping[str, str] | None = None) -> str:
    """Return the branded header printed above ``-h``/``--help`` output."""
    use_art = ascii_art_enabled(env) if ascii_art is None else bool(ascii_art)
    logo = ASCII_LOGO if use_art else PLAIN_LOGO
    lines = [
        logo,
        "",
        f"  Author : {AUTHOR} / {COLLECTIVE}",
        f"  Version: {version}",
        f"  Motto  : {MOTTO}",
        f"  GitHub : {PROJECT_URL}",
        f"  Support: {SUPPORT_URL}",
    ]
    return "\n".join(lines)


def help_footer() -> str:
    """Short onboarding footer appended to every help screen."""
    return "\n".join([
        "Onboarding:",
        "  1. Run 'ominis doctor' to check the install, Python and StyxNet key.",
        "  2. Try 'ominis search \"example\"' or 'ominis username example'.",
        "  3. Use 'ominis help <command>' for any command, or see the full",
        "     reference: docs/COMMANDS.md (CSV: docs/COMMANDS.csv).",
        f"  Support: {SUPPORT_URL}  |  Issues: {PROJECT_URL}/issues",
    ])
