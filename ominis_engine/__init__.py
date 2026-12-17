"""Ominis Verification Engine — embeddable identity verification SDK.

This package is the modular, integration-first face of the verification
engine.  It can be embedded in any Python tool, service, worker or agent
without invoking the Ominis-OSINT CLI.

Quick start::

    from ominis_engine import Source, VerificationEngine, verify_username

    result = verify_username("acme", timeout=10)
    print(result.to_dict()["profiles"])

    custom = VerificationEngine(
        sources=[Source("Example", "https://example.org/@{u}", "social")],
    )
    result = custom.verify_username("acme")
"""

from __future__ import annotations

from ominis_src import __version__

from .engine import (ConfigError, EngineError, InvalidUsernameError,
                     VerificationEngine, available_platforms, build_clusters,
                     inspect_html, parse_json_report, suggest_pivots,
                     validate_html, verify_email, verify_email_async,
                     verify_emails, verify_emails_async, verify_username,
                     verify_username_async, verify_usernames)
from .models import ProfileFinding, SCHEMA, Source, VerificationResult

__all__ = [
    "__version__",
    "SCHEMA",
    "ConfigError",
    "EngineError",
    "InvalidUsernameError",
    "ProfileFinding",
    "Source",
    "VerificationEngine",
    "VerificationResult",
    "available_platforms",
    "build_clusters",
    "inspect_html",
    "parse_json_report",
    "suggest_pivots",
    "validate_html",
    "verify_email",
    "verify_email_async",
    "verify_emails",
    "verify_emails_async",
    "verify_username",
    "verify_username_async",
    "verify_usernames",
]
