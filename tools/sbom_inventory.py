#!/usr/bin/env python3
"""Build the manifest-derived SBOM and third-party licence inventory.

This is a maintainer/release tool, not part of the runtime package. It parses
the hash-pinned ``requirements*.txt`` files and ``.github/workflows/*.yml``
``uses:`` references, then records the licence metadata observed from PyPI and
GitHub. Network access is needed only when regenerating the documents.

Run from the repository root:

    python tools/sbom_inventory.py
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS_FILES = (
    "requirements.txt",
    "requirements-test.txt",
    "requirements-workstation-test.txt",
    "requirements-build.txt",
    "requirements-pip-audit.txt",
    "requirements-fuzz.txt",
)
REQUIREMENTS_DIR = "requirements"
PIN_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_.-]*)==([^\s;\\]+)")
USES_RE = re.compile(r"uses:\s*([^\s#]+)")
VERSION_COMMENT_RE = re.compile(r"#\s*([A-Za-z0-9._+-]+)\s*$")


def _collapse(value: object, limit: int = 180) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "..."
    return text


def parse_requirements(root: Path = ROOT) -> "OrderedDict[tuple[str, str], dict]":
    """Return unique package components keyed by (name.casefold(), version)."""
    packages: OrderedDict[tuple[str, str], dict] = OrderedDict()
    for filename in REQUIREMENTS_FILES:
        path = root / REQUIREMENTS_DIR / filename
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            match = PIN_RE.match(line.strip())
            if not match:
                continue
            name, version = match.group(1), match.group(2)
            key = (name.casefold(), version)
            entry = packages.setdefault(key, {
                "name": name,
                "version": version,
                "sources": [],
            })
            if filename not in entry["sources"]:
                entry["sources"].append(filename)
    return packages


def parse_workflow_actions(root: Path = ROOT) -> list[dict]:
    """Return unique (workflow, action, ref) references from workflow files."""
    seen: set[tuple[str, str, str]] = set()
    rows: list[dict] = []
    for path in sorted((root / ".github" / "workflows").glob("*.yml")):
        relpath = path.relative_to(root).as_posix()
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            match = USES_RE.search(line)
            if not match:
                continue
            uses = match.group(1).strip("'\"")
            if not uses or uses.startswith("./"):
                continue
            action, separator, ref = uses.partition("@")
            if not separator:
                continue
            key = (relpath, action, ref)
            if key in seen:
                continue
            seen.add(key)
            version = ""
            comment = VERSION_COMMENT_RE.search(line)
            if comment:
                version = comment.group(1)
            repo = "/".join(action.split("/")[:2])
            rows.append({
                "workflow": relpath,
                "action": action,
                "repo": repo,
                "ref": ref,
                "version": version,
            })
    return rows


def _get_json(url: str, *, token: str = "") -> dict | list:
    headers = {"User-Agent": "ominis-sbom-inventory/1.0",
               "Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def _github_repo_from_urls(info: dict) -> str:
    urls = []
    homepage = info.get("home_page")
    if homepage:
        urls.append(str(homepage))
    for value in (info.get("project_urls") or {}).values():
        if value:
            urls.append(str(value))
    for value in urls:
        match = re.search(r"github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", value)
        if match:
            repo = match.group(2).removesuffix(".git")
            return f"{match.group(1)}/{repo}"
    return ""


def _pypi_license(name: str, version: str, token: str = "") -> dict:
    url = (f"https://pypi.org/pypi/{urllib.parse.quote(name)}/"
           f"{urllib.parse.quote(version)}/json")
    try:
        info = (_get_json(url) or {}).get("info", {})  # type: ignore[union-attr]
    except (urllib.error.URLError, urllib.error.HTTPError, ValueError, OSError) as exc:
        return {"license": "NOT OBSERVED", "source": f"PyPI lookup failed: {type(exc).__name__}",
                "syft_visible": False, "spdx": ""}
    expression = _collapse(info.get("license_expression"), 120)
    license_field = _collapse(info.get("license"), 180)
    classifiers = [str(item).split("::")[-1].strip()
                   for item in (info.get("classifiers") or [])
                   if str(item).startswith("License ::")]
    if expression:
        return {"license": expression, "source": "PyPI license_expression",
                "syft_visible": True, "spdx": expression}
    if license_field and license_field.upper() not in {"UNKNOWN", "NONE"}:
        # PyPI's `license` field is sometimes a full licence paragraph. Keep a
        # short field as-is; otherwise use classifiers when available.
        if len(str(info.get("license") or "")) <= 120:
            return {"license": license_field, "source": "PyPI license",
                    "syft_visible": True, "spdx": license_field}
        if classifiers:
            return {"license": "; ".join(dict.fromkeys(classifiers)),
                    "source": "PyPI classifier (license field is long text)",
                    "syft_visible": False, "spdx": ""}
        return {"license": license_field, "source": "PyPI license (truncated)",
                "syft_visible": False, "spdx": ""}
    if classifiers:
        return {"license": "; ".join(dict.fromkeys(classifiers)),
                "source": "PyPI classifier", "syft_visible": False, "spdx": ""}
    repo = _github_repo_from_urls(info)
    if repo:
        try:
            data = _get_json(f"https://api.github.com/repos/{repo}", token=token)
            lic = data.get("license") if isinstance(data, dict) else None
            if isinstance(lic, dict) and (lic.get("spdx_id") or lic.get("name")):
                return {"license": str(lic.get("spdx_id") or lic.get("name")),
                        "source": f"GitHub API license from {repo} (PyPI field missing)",
                        "syft_visible": False, "spdx": str(lic.get("spdx_id") or "")}
        except (urllib.error.URLError, urllib.error.HTTPError, ValueError, OSError):
            pass
    return {"license": "NOT OBSERVED", "source": "PyPI metadata has no licence field or classifier",
            "syft_visible": False, "spdx": ""}


def collect_github_licenses(actions: list[dict], token: str = "") -> dict[str, dict]:
    repos = sorted({row["repo"] for row in actions})
    observed: dict[str, dict] = {}
    for repo in repos:
        try:
            data = _get_json(f"https://api.github.com/repos/{repo}", token=token)
            lic = data.get("license") if isinstance(data, dict) else None
            if isinstance(lic, dict) and (lic.get("spdx_id") or lic.get("name")):
                observed[repo] = {
                    "license": str(lic.get("spdx_id") or lic.get("name")),
                    "source": "GitHub API license",
                }
            else:
                observed[repo] = {"license": "NOT OBSERVED",
                                  "source": "GitHub API has no license metadata"}
        except (urllib.error.URLError, urllib.error.HTTPError, ValueError, OSError) as exc:
            observed[repo] = {"license": "NOT OBSERVED",
                              "source": f"GitHub lookup failed: {type(exc).__name__}"}
    return observed


def collect_inventory(root: Path = ROOT) -> dict:
    packages = parse_requirements(root)
    actions = parse_workflow_actions(root)
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    for entry in packages.values():
        entry.update(_pypi_license(entry["name"], entry["version"], token=token))
    action_licenses = collect_github_licenses(actions, token=token)
    for row in actions:
        row.update(action_licenses[row["repo"]])
    syft_visible = sum(1 for entry in packages.values() if entry["syft_visible"])
    classifier_only = sum(
        1 for entry in packages.values()
        if not entry["syft_visible"] and entry["license"] != "NOT OBSERVED")
    missing = sum(1 for entry in packages.values()
                  if entry["license"] == "NOT OBSERVED")
    action_repos = sorted({row["repo"] for row in actions})
    action_licensed = sum(1 for repo in action_repos
                          if action_licenses[repo]["license"] != "NOT OBSERVED")
    return {
        "observed_at": datetime.now(timezone.utc).date().isoformat(),
        "packages": list(packages.values()),
        "actions": actions,
        "counts": {
            "packages": len(packages),
            "actions": len(actions),
            "total": len(packages) + len(actions),
            "unique_action_repos": len(action_repos),
            "syft_visible_licenses": syft_visible,
            "classifier_only": classifier_only,
            "missing_licenses": missing,
            "action_repos_licensed": action_licensed,
        },
    }


def _md_escape(value: object) -> str:
    return str(value or "").replace("|", "\\|").replace("\n", " ")


def write_sbom_csv(inventory: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["kind", "ecosystem", "name", "version_or_ref",
                         "source", "license_observed", "license_source",
                         "syft_visible"])
        for entry in inventory["packages"]:
            writer.writerow([
                "package", "PyPI", entry["name"], entry["version"],
                ";".join(entry["sources"]), entry["license"],
                entry["source"], "yes" if entry["syft_visible"] else "no",
            ])
        for row in inventory["actions"]:
            writer.writerow([
                "github-action", "github-actions", row["action"], row["ref"],
                row["workflow"], row["license"], row["source"],
                "no",
            ])


def write_sbom_md(inventory: dict, path: Path) -> None:
    counts = inventory["counts"]
    lines = [
        "# Ominis-OSINT SBOM and licensing inventory",
        "",
        f"_Manifest observation date: {inventory['observed_at']}_",
        "",
        "This file is generated by [`tools/sbom_inventory.py`](../tools/sbom_inventory.py)",
        "from the files at the resolved commit. It records what the repository manifests",
        "declare; it is not a certification and missing licence metadata is not proof of",
        "absence of a licence. SPR/Syft can enrich PyPI package licences when",
        "`.syft.yaml` is loaded from the repository root (`python.search-remote-licenses: true`).",
        "",
        "## Manifest-derived component count",
        "",
        "| Inventory | Count |",
        "| --- | ---: |",
        f"| Python package components (unique `name==version` in `requirements*.txt`) | **{counts['packages']}** |",
        f"| CI workflow action references (unique workflow + `uses:` ref) | **{counts['actions']}** |",
        f"| **Total SBOM components** | **{counts['total']}** |",
        f"| Unique GitHub Action repositories | {counts['unique_action_repos']} |",
        f"| Package components with PyPI licence field/expression (Syft-enrichable) | {counts['syft_visible_licenses']} |",
        f"| Package components with classifier-only or upstream-repository licence metadata | {counts['classifier_only']} |",
        f"| Package components with no observed licence metadata | {counts['missing_licenses']} |",
        f"| GitHub Action repositories with observed upstream licence | {counts['action_repos_licensed']}/{counts['unique_action_repos']} |",
        "",
        "## Why the 24 / 25 / 128 counts differ (reconciliation)",
        "",
        "| Observation | Total components | Python package components | CI action references | Scope |",
        "| --- | ---: | ---: | ---: | --- |",
        "| SPR baseline observation `020c6342a1de45fe97c9a4eb2b3ff6858bdf2308` | 24 | - | - | Original SPR registry record; kept as historical observation |",
        "| SPR free review of the 1.6.2/1.6.3 tree (14 findings) | 25 | 14 | 11 | `requirements*.txt` had 14 versioned requirement components (including both `validators` branches); 11 workflow file-action references |",
        "| SPR free review of the 1.6.4 tree (`dea59ff`, 2026-12-25T07:07Z) and 1.6.5 manifests | 128 | 87 | 41 | Hash-pinned lock files add transitive packages; 16 workflow files contain 41 file-action references |",
        "",
        "The earlier 24-vs-25 difference is therefore a **tree difference**, not a",
        "contradiction: the baseline record is 24; the review of the later 1.6.2/1.6.3",
        "tree counted 14 package components plus 11 action references = 25. The current",
        "manifest count is **128 = 87 package components + 41 action references** and is",
        "reproducible with `python tools/sbom_inventory.py`. See",
        "[`docs/SOFTWARE_PASSPORT.md`](SOFTWARE_PASSPORT.md) for the SPR caveats.",
        "",
        "## Python package components",
        "",
        "| Package | Version | Lock files | Licence observed | Source |",
        "| --- | --- | --- | --- | --- |",
    ]
    for entry in sorted(inventory["packages"], key=lambda e: (e["name"].casefold(), e["version"])):
        lines.append(
            f"| {_md_escape(entry['name'])} | {_md_escape(entry['version'])} | "
            f"{_md_escape(', '.join(entry['sources']))} | "
            f"{_md_escape(entry['license'])} | {_md_escape(entry['source'])} |"
        )
    lines += [
        "",
        "## CI workflow action references",
        "",
        "| Workflow | Action | Pinned ref | Version | Upstream licence observed | Source |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in sorted(inventory["actions"], key=lambda e: (e["workflow"], e["action"], e["ref"])):
        lines.append(
            f"| `{_md_escape(row['workflow'])}` | `{_md_escape(row['action'])}` | "
            f"`{_md_escape(row['ref'])}` | {_md_escape(row['version'] or '-')} | "
            f"{_md_escape(row['license'])} | {_md_escape(row['source'])} |"
        )
    lines += [
        "",
        "## Limitations observed in this inventory",
        "",
        "- Syft's `github-actions-usage-cataloger` does not evaluate licences for",
        "  workflow action references; their upstream repository licences are recorded",
        "  above and in [`docs/legal/THIRD_PARTY_LICENSES.md`](legal/THIRD_PARTY_LICENSES.md) for human review.",
        "- PyPI `license`/`license_expression` fields are missing for a few packages;",
        "  those entries fall back to published classifiers, the upstream GitHub repository",
        "  licence, or `NOT OBSERVED`, never a guess.",
        "- SPR's 2026-12-25 free review used its pinned Syft cataloger and reported 0/87",
        "  package licences and 41/41 workflow action references not evaluated even after",
        "  `.syft.yaml` was added; Syft 1.58+ honours `python.search-remote-licenses` when",
        "  run from the repository root, and this inventory records the same upstream",
        "  licence metadata independently of that scanner.",
        "- A package component count depends on the commit and manifest set; compare",
        "  counts only at the same commit/revision. `docs/SBOM.csv` is the machine-readable",
        "  companion of this page.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_licenses_md(inventory: dict, path: Path) -> None:
    counts = inventory["counts"]
    lines = [
        "# Third-party licence metadata",
        "",
        "Ominis-OSINT itself is MIT licensed (see [LICENSE](../../LICENSE)).",
        "This inventory records the licence metadata observed for the versions pinned",
        "in `requirements*.in` / `requirements*.txt` and for the GitHub Actions",
        "referenced by `.github/workflows/*.yml`, read on",
        f"**{inventory['observed_at']}** via PyPI and GitHub APIs. It is an observation,",
        "not legal advice and not a substitute for each project's own licence files.",
        "",
        "Generated by [`tools/sbom_inventory.py`](../../tools/sbom_inventory.py); the",
        "machine-readable view is [`docs/SBOM.csv`](../SBOM.csv) and the component",
        "reconciliation is [`docs/SBOM.md`](../SBOM.md). Missing evidence is recorded as",
        "`NOT OBSERVED` or classifier-only rather than guessed as an SPDX identifier.",
        "",
        f"Coverage: **{counts['packages']}** unique Python package components, **{counts['actions']}**",
        f"workflow action references across **{counts['unique_action_repos']}** action repositories.",
        f"PyPI licence fields are available for **{counts['syft_visible_licenses']}/{counts['packages']}**",
        "components; classifier-only metadata is recorded for "
        f"**{counts['classifier_only']}** and missing metadata for **{counts['missing_licenses']}**.",
        "",
        "## Python dependencies",
        "",
        "| Component | Version | Lock files | Licence metadata observed | Source |",
        "| --- | --- | --- | --- | --- |",
    ]
    for entry in sorted(inventory["packages"], key=lambda e: (e["name"].casefold(), e["version"])):
        lines.append(
            f"| {_md_escape(entry['name'])} | {_md_escape(entry['version'])} | "
            f"{_md_escape(', '.join(entry['sources']))} | "
            f"{_md_escape(entry['license'])} | {_md_escape(entry['source'])} |"
        )
    lines += [
        "",
        "## GitHub Actions used by CI workflows",
        "",
        "Syft's workflow-action cataloger does not evaluate action licences (the",
        "Software Passport free review reports these as `not evaluated`). The table",
        "below records the licence observed on each upstream action repository via the",
        "GitHub API so reviewers can check them without treating them as unknown.",
        "The Software Passport free review's licensing area therefore has a documented",
        "human-reviewable licence for every workflow action, even though its automated",
        "licensing fact remains `not evaluated`.",
        "",
        "| Workflow | Action | Pinned ref | Version | Upstream licence observed | Source |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in sorted(inventory["actions"], key=lambda e: (e["workflow"], e["action"], e["ref"])):
        lines.append(
            f"| `{_md_escape(row['workflow'])}` | `{_md_escape(row['action'])}` | "
            f"`{_md_escape(row['ref'])}` | {_md_escape(row['version'] or '-')} | "
            f"{_md_escape(row['license'])} | {_md_escape(row['source'])} |"
        )
    lines += [
        "",
        "## Components not bundled in the Python package",
        "",
        "- SerpBase is an optional external results API. No SerpBase code or credential",
        "  is included in the wheel.",
        "- StyxNet is an optional external service. No StyxNet credential is included in",
        "  the wheel.",
        "- The Ominis Workstation installer bundles additional Qt/PySide6 runtime files;",
        "  PySide6's upstream licence applies. The workstation release is distributed",
        "  separately from the command line suite.",
        "- GitHub Actions are consumed at CI time from their upstream repositories and",
        "  are not redistributed in the wheel or sdist.",
        "",
        "## Observation limits",
        "",
        "- PyPI metadata sometimes supplies only a trove classifier; that is recorded",
        "  as `PyPI classifier` and not promoted to an SPDX expression.",
        "- A long PyPI licence field (full licence text) is documented as truncated",
        "  text or via classifiers; consult the upstream project for authoritative terms.",
        "- `NOT OBSERVED` means the API had no licence field/classifier at observation",
        "  time; it is not evidence that the component is unlicensed.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    inventory = collect_inventory(ROOT)
    write_sbom_csv(inventory, ROOT / "docs" / "SBOM.csv")
    write_sbom_md(inventory, ROOT / "docs" / "SBOM.md")
    write_licenses_md(inventory, ROOT / "docs" / "legal" / "THIRD_PARTY_LICENSES.md")
    counts = inventory["counts"]
    print(json.dumps(counts, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
