"""Portable, offline case bundles with source integrity checks."""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from pathlib import Path

from . import case

SCHEMA = "ominis.case-bundle/1"
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def create_bundle(case_location: str | Path, destination: str | Path) -> Path:
    """Write a ZIP containing the case and unchanged copies of its reports."""
    data = case.load_case(case_location)
    case_file = case.case_path(case_location).resolve()
    members: list[tuple[str, bytes]] = []
    for index, source in enumerate(data.get("sources", []), 1):
        source_path = Path(source["path"])
        if not source_path.is_absolute() and not source_path.is_file():
            source_path = case_file.parent / source_path
        content = source_path.read_bytes()
        if _hash(content) != source.get("sha256"):
            raise ValueError(f"source report changed since import: {source_path}")
        name = f"sources/{index:04d}.json"
        source["path"] = name
        members.append((name, content))

    case_bytes = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    members.insert(0, ("case.json", case_bytes))
    manifest = {"schema": SCHEMA, "files": [
        {"path": name, "sha256": _hash(content), "size": len(content)}
        for name, content in members
    ]}
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in members:
            archive.writestr(name, content)
        archive.writestr("manifest.json", json.dumps(manifest, indent=2) + "\n")
    return target


def verify_bundle(bundle: str | Path) -> dict:
    """Check archive membership, hashes, sizes and case source references."""
    problems: list[str] = []
    try:
        with zipfile.ZipFile(bundle) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise ValueError("archive has duplicate entries")
            if "manifest.json" not in names:
                raise ValueError("manifest.json is missing")
            manifest = json.loads(archive.read("manifest.json"))
            if manifest.get("schema") != SCHEMA or not isinstance(manifest.get("files"), list):
                raise ValueError("unsupported bundle manifest")
            entries = manifest["files"]
            expected = {"manifest.json"}
            digests = {}
            for entry in entries:
                name = entry.get("path") if isinstance(entry, dict) else None
                if (not isinstance(name, str) or name != "case.json" and not
                        re.fullmatch(r"sources/[0-9]{4,}\.json", name) or name in expected):
                    raise ValueError("invalid or duplicate manifest path")
                expected.add(name)
                digest = entry.get("sha256")
                size = entry.get("size")
                if not isinstance(digest, str) or not _DIGEST.fullmatch(digest) or type(size) is not int or size < 0:
                    raise ValueError(f"invalid digest or size for {name}")
                digests[name] = digest
                if name not in names:
                    problems.append(f"missing: {name}")
                    continue
                content = archive.read(name)
                if len(content) != size or _hash(content) != digest:
                    problems.append(f"changed: {name}")
            for name in sorted(set(names) - expected):
                problems.append(f"unexpected: {name}")
            if "case.json" in names and "case.json" in expected and not any(
                    problem == "changed: case.json" for problem in problems):
                data = json.loads(archive.read("case.json"))
                sources = data.get("sources", [])
                if not isinstance(sources, list):
                    raise ValueError("invalid case sources")
                source_names = set()
                for source in sources:
                    name = source.get("path") if isinstance(source, dict) else None
                    if name not in digests or name == "case.json" or source.get("sha256") != digests[name]:
                        problems.append(f"invalid case source: {name}")
                    else:
                        source_names.add(name)
                if source_names != set(digests) - {"case.json"}:
                    problems.append("case source list does not match manifest")
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, json.JSONDecodeError) as exc:
        problems.append(str(exc))
    return {"ok": not problems, "problems": problems}
