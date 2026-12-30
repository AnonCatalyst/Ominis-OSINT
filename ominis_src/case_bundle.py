"""Portable, offline case bundles with source integrity checks."""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
import zlib
from pathlib import Path
from typing import BinaryIO

from . import case

SCHEMA = "ominis.case-bundle/1"
MAX_MANIFEST = 8 << 20
MAX_CASE = 64 << 20
MAX_REPORT = 512 << 20


def _stream(reader: BinaryIO, writer: BinaryIO | None = None) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    while chunk := reader.read(1 << 20):
        size += len(chunk)
        if size > MAX_REPORT:
            raise ValueError("report exceeds size limit")
        digest.update(chunk)
        if writer is not None:
            writer.write(chunk)
    return digest.hexdigest(), size


def _sources(data: dict) -> list[dict]:
    sources = data.get("sources")
    if data.get("schema") != case.CASE_SCHEMA or not isinstance(sources, list):
        raise ValueError("invalid case schema or sources")
    for source in sources:
        if (not isinstance(source, dict) or not isinstance(source.get("path"), str)
                or not source["path"]):
            raise ValueError("invalid case source path")
    return sources


def _encode(data: dict, limit: int) -> bytes:
    content = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()
    if len(content) > limit:
        raise ValueError("bundle metadata exceeds size limit")
    return content


def _protect_input(target: Path, original: Path) -> None:
    if target.resolve() == original.resolve() or (target.exists() and target.samefile(original)):
        raise ValueError(f"bundle destination would overwrite input: {original}")


def create_bundle(case_location: str | Path, destination: str | Path) -> Path:
    """Stream original reports into a staged ZIP before publishing it."""
    target = Path(destination)
    case_file = case.case_path(case_location)
    _protect_input(target, case_file)
    data = case.load_case(case_file)
    files = []
    with case.atomic_output(target) as staged:
        with zipfile.ZipFile(staged, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for index, source in enumerate(_sources(data), 1):
                path = Path(source["path"])
                # Older imports stored the caller's relative path.
                if not path.is_absolute() and not path.is_file():
                    path = case_file.parent / path
                _protect_input(target, path)
                name = f"sources/{index:04d}.json"
                with path.open("rb") as reader, archive.open(name, "w") as writer:
                    digest, size = _stream(reader, writer)
                if digest != source.get("sha256"):
                    raise ValueError(f"source report changed since import: {path}")
                source["path"] = name
                files.append({"path": name, "sha256": digest, "size": size})

            doc_entries = data.get("documents")
            if doc_entries is None:
                doc_entries = []
            if not isinstance(doc_entries, list):
                raise ValueError("invalid case documents")
            for index, entry in enumerate(doc_entries, 1):
                if (not isinstance(entry, dict)
                        or not isinstance(entry.get("path"), str)
                        or not entry["path"]):
                    raise ValueError("invalid case document entry")
                rel = entry["path"].replace("\\", "/")
                parts = [part for part in rel.split("/") if part]
                if (len(parts) != 2 or parts[0] != "documents"
                        or parts[1] in {".", ".."} or rel.startswith("/")
                        or ":" in parts[0]):
                    raise ValueError(f"invalid case document path: {entry['path']!r}")
                doc_path = case_file.parent / rel
                if doc_path.is_symlink():
                    raise ValueError(f"invalid case document: {rel}")
                if not doc_path.is_file():
                    raise ValueError(f"attached document is missing: {rel}")
                _protect_input(target, doc_path)
                safe = re.sub(r"[^A-Za-z0-9._-]+", "-", doc_path.name).strip(".-") or "document"
                name = f"documents/{index:04d}-{safe[:100]}"
                with doc_path.open("rb") as reader, archive.open(name, "w") as writer:
                    digest, size = _stream(reader, writer)
                entry["path"] = name
                entry["sha256"] = digest
                entry["size"] = size
                files.append({"path": name, "sha256": digest, "size": size})

            content = _encode(data, MAX_CASE)
            archive.writestr("case.json", content)
            files.append({"path": "case.json", "sha256": hashlib.sha256(content).hexdigest(),
                          "size": len(content)})
            manifest = _encode({"schema": SCHEMA, "files": files}, MAX_MANIFEST)
            archive.writestr("manifest.json", manifest)
    return target


def _object(content: bytes, name: str) -> dict:
    value = json.loads(content)
    if not isinstance(value, dict):
        raise ValueError(f"{name} must contain a JSON object")
    return value


def _verify(archive: zipfile.ZipFile) -> list[str]:
    names = set(archive.namelist())
    if len(names) != len(archive.infolist()):
        raise ValueError("archive has duplicate entries")
    if "manifest.json" not in names:
        raise ValueError("manifest.json is missing")
    if archive.getinfo("manifest.json").file_size > MAX_MANIFEST:
        raise ValueError("manifest exceeds size limit")
    manifest = _object(archive.read("manifest.json"), "manifest.json")
    if manifest.get("schema") != SCHEMA or not isinstance(manifest.get("files"), list):
        raise ValueError("unsupported bundle manifest")

    problems = []
    digests = {}
    data = None
    for entry in manifest["files"]:
        name = entry.get("path") if isinstance(entry, dict) else None
        if (not isinstance(name, str) or name in digests
                or not re.fullmatch(
                    r"case\.json|sources/[0-9]{4,}\.json|"
                    r"documents/[0-9]{4,}-[A-Za-z0-9._-]{1,120}", name)):
            raise ValueError("invalid or duplicate manifest path")
        digest, size = entry.get("sha256"), entry.get("size")
        if (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or type(size) is not int or size < 0):
            raise ValueError(f"invalid digest or size for {name}")
        digests[name] = digest
        if name not in names:
            problems.append(f"missing: {name}")
            continue
        actual_size = archive.getinfo(name).file_size
        if actual_size > (MAX_CASE if name == "case.json" else MAX_REPORT):
            raise ValueError(f"{name} exceeds size limit")
        if actual_size != size:
            problems.append(f"changed: {name}")
            continue
        if name == "case.json":
            content = archive.read(name)
            if hashlib.sha256(content).hexdigest() == digest:
                data = _object(content, name)
            else:
                problems.append("changed: case.json")
        else:
            with archive.open(name) as reader:
                if _stream(reader) != (digest, size):
                    problems.append(f"changed: {name}")

    if "case.json" not in digests:
        problems.append("manifest missing case.json")
    for name in sorted(names - digests.keys() - {"manifest.json"}):
        problems.append(f"unexpected: {name!r}")
    if data is not None:
        payloads = digests.copy()
        del payloads["case.json"]
        for source in _sources(data):
            name = source["path"]
            if name not in payloads or payloads.pop(name) != source.get("sha256"):
                problems.append(f"invalid case source: {name!r}")
        documents = data.get("documents")
        if documents is not None and not isinstance(documents, list):
            problems.append("invalid case documents list")
            documents = []
        for entry in documents or []:
            if not isinstance(entry, dict):
                problems.append("invalid case document entry")
                continue
            name = entry.get("path")
            if (not isinstance(name, str) or name not in payloads
                    or payloads.pop(name) != entry.get("sha256")):
                problems.append(f"invalid case document: {name!r}")
        if payloads:
            problems.append("case source list does not match manifest")
    return problems


def verify_bundle(bundle: str | Path) -> dict:
    """Verify without extracting files or following paths outside the ZIP."""
    try:
        with zipfile.ZipFile(bundle) as archive:
            problems = _verify(archive)
    except (OSError, ValueError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error) as exc:
        problems = [str(exc)]
    return {"ok": not problems, "problems": problems}
