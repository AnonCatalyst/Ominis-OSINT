"""Guard rails for secret handling in the shipped runtime tree."""

from __future__ import annotations

import re
from pathlib import Path

from ominis_src import config


ROOT = Path(__file__).resolve().parents[1]
RUNTIME_ROOTS = ("ominis_src", "ominis_engine", "ominis_workstation")
SKIP_DIRS = {"__pycache__", ".pytest_cache", "img"}
SKIP_FILES = {"platform_catalog.json", "social_platforms.json"}

# High-confidence credential shapes. These catch real tokens, not placeholders
# or field names, in source files shipped inside the wheel.
SECRET_PATTERNS = {
    "google_api_key": re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
    "github_token": re.compile(r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"),
    "stripe_key": re.compile(r"(?:sk|pk)_(?:live|test)_[A-Za-z0-9]{20,}"),
    "aws_access_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "pypi_token": re.compile(r"pypi-[A-Za-z0-9_-]{30,}"),
    "jwt": re.compile(r"eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----"),
}


def _runtime_files():
    for folder in RUNTIME_ROOTS:
        base = ROOT / folder
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix not in {".py", ".js", ".json", ".txt"}:
                continue
            if any(part in SKIP_DIRS for part in path.parts):
                continue
            if path.name in SKIP_FILES:
                continue
            yield path


def test_no_literal_credentials_in_runtime_tree():
    findings = []
    for path in _runtime_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        for name, pattern in SECRET_PATTERNS.items():
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                findings.append(f"{path.relative_to(ROOT)}:{line}:{name}")
    assert findings == []


def test_serpbase_settings_have_no_default_key(monkeypatch):
    monkeypatch.delenv("SERPBASE_API_KEY", raising=False)
    monkeypatch.delenv("OMINIS_SERPBASE_KEY", raising=False)
    settings = config.Settings(query="acme")
    assert settings.serpbase_key == ""
    assert settings.styxnet_key == ""
    assert settings.serpbase_endpoint == config.SERPBASE_ENDPOINT
    assert config.env_secret("OMINIS_NO_SUCH_SECRET_VARIABLE") == ""
