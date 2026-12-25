#!/usr/bin/env python3
"""Refresh the OSINT upstream inventory from public GitHub metadata.

Reads only public repository metadata and README text; executes no upstream
code. Writes docs/osint/UPSTREAM_INVENTORY.{json,md} deterministically so the
weekly workflow opens a PR only when upstream data changes.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

SOURCES = [
    {
        "name": "OpenOSINT",
        "repo": "OpenOSINT/OpenOSINT",
        "url": "https://github.com/OpenOSINT/OpenOSINT",
        "note": "Open-source OSINT agent: 21 public-source tools behind a natural-language chat and MCP server.",
    },
    {
        "name": "OSINT Framework",
        "repo": "lockfale/OSINT-Framework",
        "url": "https://github.com/lockfale/OSINT-Framework",
        "note": "OSINT Framework taxonomy and tool data.",
    },
    {
        "name": "awesome-osint",
        "repo": "jivoi/awesome-osint",
        "url": "https://github.com/jivoi/awesome-osint",
        "note": "Curated list of OSINT tools and resources (upstream CC BY-SA 4.0).",
    },
]
OUT_DIR = Path(__file__).resolve().parents[1] / "docs" / "osint"
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "ominis-osint-inventory",
    **({"Authorization": "Bearer " + TOKEN} if TOKEN else {}),
}


def get_text(url: str, timeout: int = 25) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def get_json(url: str):
    return json.loads(get_text(url))


def readme_url(repo: str, branch: str) -> str:
    return f"https://raw.githubusercontent.com/{repo}/{branch}/README.md"


def collect() -> list[dict]:
    out = []
    for src in SOURCES:
        repo = src["repo"]
        meta = get_json(f"https://api.github.com/repos/{repo}")
        branch = str(meta.get("default_branch") or "main")
        try:
            readme = get_text(readme_url(repo, branch))
        except Exception:
            readme = ""
        bullet_count = len(re.findall(r"^\s*(?:[-*+]|\d+\.)\s+\S", readme, re.M))
        links = sorted(set(re.findall(r"https?://[^\s)>\"']+", readme)))
        out.append({
            "name": src["name"],
            "repo": repo,
            "url": src["url"],
            "note": src["note"],
            "description": str(meta.get("description") or ""),
            "license": (meta.get("license") or {}).get("spdx_id") or "NOASSERTION",
            "default_branch": branch,
            "stars": int(meta.get("stargazers_count") or 0),
            "pushed_at": str(meta.get("pushed_at") or ""),
            "readme_sha256": hashlib.sha256(readme.encode("utf-8")).hexdigest() if readme else "",
            "readme_bullet_items": bullet_count,
            "readme_unique_links": len(links),
        })
    return out


def write_outputs(items: list[dict]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    data = {
        "schema": "ominis.osint-upstreams/1",
        "note": "Observations from public GitHub metadata/README text; no upstream code executed.",
        "sources": items,
    }
    (OUT_DIR / "UPSTREAM_INVENTORY.json").write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    lines = [
        "# OSINT upstream inventory",
        "",
        "Automatically refreshed from public GitHub metadata and README text by",
        "`tools/sync_osint_inventory.py`; no upstream code is executed. Counts are",
        "observations, not a security review or endorsement.",
        "",
        "| Source | Upstream | Licence | Stars | Last push | README bullet items | README unique links |",
        "| --- | --- | --- | ---: | --- | ---: | ---: |",
    ]
    for it in items:
        lines.append(
            f"| {it['name']} | [{it['repo']}]({it['url']}) | {it['license']} | "
            f"{it['stars']} | {it['pushed_at'][:10]} | {it['readme_bullet_items']} | "
            f"{it['readme_unique_links']} |"
        )
    lines += [
        "",
        "## Notes",
        "",
    ]
    for it in items:
        lines.append(f"- **{it['name']}**: {it['note']} Upstream description: {it['description'][:200]}")
    lines.append("")
    (OUT_DIR / "UPSTREAM_INVENTORY.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    try:
        items = collect()
    except Exception as exc:
        print(f"inventory fetch failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    write_outputs(items)
    print(f"updated {OUT_DIR} with {len(items)} sources")
    for it in items:
        print(f"  {it['repo']}: license={it['license']} bullets={it['readme_bullet_items']} links={it['readme_unique_links']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
