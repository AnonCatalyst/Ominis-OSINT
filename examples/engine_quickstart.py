"""Minimal embeddable Ominis Verification Engine example.

Run from the repository root:

    python examples/engine_quickstart.py acme
"""

from __future__ import annotations

import sys

from ominis_engine import verify_username


def main() -> int:
    username = sys.argv[1] if len(sys.argv) > 1 else "acme"
    result = verify_username(username, timeout=10, web_search=False)
    print(f"Verified {result.username}: {len(result.profiles)} profile(s)")
    for profile in result.profiles:
        print(f"- {profile.platform}: {profile.url} "
              f"[{profile.signal}] {profile.detail}")
    if result.clusters:
        print(f"Identity clusters: {len(result.clusters)}")
    if result.pivots:
        print("Suggested pivots: " + ", ".join(
            f"{p['kind']}:{p['value']}" for p in result.pivots[:10]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
