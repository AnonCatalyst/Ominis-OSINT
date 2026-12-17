"""Embed the verification engine with custom sources, events and a plugin.

Run from the repository root:

    python examples/engine_custom_sources.py acme
"""

from __future__ import annotations

import sys

from ominis_engine import Source, VerificationEngine


def main() -> int:
    username = sys.argv[1] if len(sys.argv) > 1 else "acme"

    def on_event(event: dict) -> None:
        if event.get("event") in ("verify.start", "verify.complete"):
            print(event)

    def plugin(result) -> dict:
        return {
            "integration": "custom-sources-example",
            "profile_count": len(result.profiles),
        }

    engine = VerificationEngine(timeout=10, concurrency=16,
                                on_event=on_event, plugins=[plugin])
    result = engine.verify_username(
        username,
        sources=[
            Source("Example", "https://example.org/@{u}", category="social"),
            Source("GitHub", "https://github.com/{u}", category="dev"),
        ],
    )
    payload = result.to_dict()
    print(payload["schema"], payload["summary"])
    for profile in payload["profiles"]:
        print(profile["platform"], profile["url"], profile["signal"])
    print("plugin findings:", payload["plugin_findings"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
