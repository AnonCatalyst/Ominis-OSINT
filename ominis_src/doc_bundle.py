"""Document bundle create / inspect / extract helpers for InsightHub.

A document bundle is a portable ZIP that holds a manifest (``bundle.json``),
a ``SHA256SUMS.txt`` checksum list and the bundled files under ``files/``.
Everything is local and path-safe: member names are validated before reading
or extracting so a hostile archive cannot write outside the destination.
"""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

BUNDLE_SCHEMA = "insighthub.documents.bundle/1"
MANIFEST_NAME = "bundle.json"
SUMS_NAME = "SHA256SUMS.txt"
FILES_PREFIX = "files/"
MAX_BUNDLE_FILES = 2000
MAX_BUNDLE_BYTES = 512 * 1024 * 1024
MAX_PREVIEW_BYTES = 256 * 1024
MAX_INSPECT_ENTRIES = 5000


class BundleError(ValueError):
    """Raised when a document bundle cannot be created, read or extracted."""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _iso(timestamp: float) -> str:
    try:
        return datetime.fromtimestamp(timestamp, timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
    except (OSError, OverflowError, ValueError):
        return ""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | Path, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_member_path(name: str) -> str:
    """Validate and normalise a relative path inside a bundle.

    Raises :class:`BundleError` for absolute paths, drive letters, backslashes
    used to escape, ``..`` segments, NUL bytes and empty names.
    """
    raw = str(name or "")
    if not raw or "\x00" in raw:
        raise BundleError("empty or invalid bundle member name")
    normalised = raw.replace("\\", "/")
    if normalised.startswith("/") or re.match(r"^[A-Za-z]:", normalised):
        raise BundleError(f"absolute bundle member path is not allowed: {raw!r}")
    parts = [part for part in normalised.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise BundleError(f"unsafe bundle member path: {raw!r}")
    return "/".join(parts)


def _resolve_within(base: Path, relative: str) -> Path:
    clean = safe_member_path(relative)
    target = (base / clean).resolve()
    root = base.resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise BundleError(f"path escapes destination: {relative!r}") from exc
    if target == root:
        raise BundleError(f"invalid destination path: {relative!r}")
    return target


def _iter_files(folder: Path, skip: set[Path]) -> Iterable[Path]:
    for path in sorted(folder.rglob("*")):
        try:
            if path.is_symlink() or not path.is_file():
                continue
            resolved = path.resolve()
        except OSError:
            continue
        if resolved in skip:
            continue
        if any(part in {".git", "__pycache__", ".venv", "venv"}
               for part in path.relative_to(folder).parts):
            continue
        yield path


def create_documents_bundle(folder: str | Path, out_path: str | Path) -> dict[str, Any]:
    """Package every regular file under *folder* into a verified ZIP bundle."""
    source = Path(folder).expanduser()
    if not source.is_dir():
        raise BundleError(f"documents folder does not exist: {source}")
    target = Path(out_path).expanduser()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise BundleError(f"could not create bundle folder: {exc}") from exc
    try:
        skip = {target.resolve()}
    except OSError:
        skip = set()
    files: list[dict[str, Any]] = []
    blobs: list[tuple[str, bytes]] = []
    total = 0
    for path in _iter_files(source, skip):
        relative = path.relative_to(source).as_posix()
        clean = safe_member_path(relative)
        try:
            data = path.read_bytes()
            stat = path.stat()
        except OSError as exc:
            raise BundleError(f"could not read {relative}: {exc}") from exc
        if len(files) >= MAX_BUNDLE_FILES:
            raise BundleError(
                f"too many files (limit {MAX_BUNDLE_FILES}); bundle a smaller folder")
        total += len(data)
        if total > MAX_BUNDLE_BYTES:
            raise BundleError(
                f"documents folder is too large to bundle (limit {MAX_BUNDLE_BYTES} bytes)")
        files.append({
            "path": clean,
            "size": len(data),
            "sha256": _sha256_bytes(data),
            "modified": _iso(stat.st_mtime),
        })
        blobs.append((clean, data))
    manifest = {
        "schema": BUNDLE_SCHEMA,
        "created_at": _now(),
        "source": source.name or str(source),
        "file_count": len(files),
        "total_bytes": total,
        "files": files,
    }
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    sums_lines = [f"{_sha256_bytes(manifest_bytes)}  {MANIFEST_NAME}"]
    sums_lines.extend(f"{item['sha256']}  {FILES_PREFIX}{item['path']}" for item in files)
    sums_bytes = ("\n".join(sums_lines) + "\n").encode("utf-8")
    tmp = target.with_name(target.name + ".part")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            archive.writestr(MANIFEST_NAME, manifest_bytes)
            archive.writestr(SUMS_NAME, sums_bytes)
            for clean, data in blobs:
                archive.writestr(FILES_PREFIX + clean, data)
        tmp.replace(target)
    except OSError as exc:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise BundleError(f"could not write bundle: {exc}") from exc
    return {
        "path": str(target),
        "name": target.name,
        "file_count": len(files),
        "total_bytes": total,
        "size": target.stat().st_size,
        "sha256": sha256_file(target),
        "schema": BUNDLE_SCHEMA,
    }


def _read_manifest(archive: zipfile.ZipFile) -> dict[str, Any]:
    try:
        info = archive.getinfo(MANIFEST_NAME)
    except KeyError as exc:
        raise BundleError("bundle.json is missing; not a document bundle") from exc
    if info.file_size > 8 * 1024 * 1024:
        raise BundleError("bundle manifest is too large")
    try:
        payload = json.loads(archive.read(info).decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise BundleError(f"bundle manifest is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("schema") != BUNDLE_SCHEMA:
        raise BundleError("unsupported document bundle schema")
    return payload


def _member_hashes(archive: zipfile.ZipFile, name: str,
                   max_bytes: int = MAX_BUNDLE_BYTES) -> tuple[str, int]:
    try:
        info = archive.getinfo(name)
    except KeyError as exc:
        raise BundleError(f"missing bundle member: {name}") from exc
    if info.file_size > max_bytes:
        raise BundleError(f"bundle member exceeds size limit: {name}")
    digest = hashlib.sha256()
    size = 0
    with archive.open(info, "r") as handle:
        while True:
            chunk = handle.read(1 << 16)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                raise BundleError(f"bundle member exceeds size limit: {name}")
            digest.update(chunk)
    return digest.hexdigest(), size


def inspect_bundle(bundle_path: str | Path) -> dict[str, Any]:
    """Inspect and verify a document bundle without extracting anything."""
    path = Path(bundle_path).expanduser()
    result: dict[str, Any] = {
        "path": str(path),
        "name": path.name,
        "schema": "",
        "created_at": "",
        "source": "",
        "file_count": 0,
        "total_bytes": 0,
        "size": 0,
        "bundle_sha256": "",
        "manifest_ok": False,
        "verified": False,
        "entries": [],
        "unlisted": [],
        "errors": [],
    }
    if not path.is_file():
        result["errors"].append(f"bundle not found: {path}")
        return result
    try:
        result["size"] = path.stat().st_size
        result["bundle_sha256"] = sha256_file(path)
    except OSError as exc:
        result["errors"].append(str(exc))
        return result
    try:
        with zipfile.ZipFile(path, "r") as archive:
            infos = archive.infolist()
            if len(infos) > MAX_INSPECT_ENTRIES:
                raise BundleError("bundle contains too many entries")
            manifest = _read_manifest(archive)
            result["schema"] = str(manifest.get("schema") or "")
            result["created_at"] = str(manifest.get("created_at") or "")
            result["source"] = str(manifest.get("source") or "")
            files = manifest.get("files")
            if not isinstance(files, list):
                raise BundleError("bundle manifest has no file list")
            result["file_count"] = len(files)
            expected_members: set[str] = set()
            total = 0
            all_ok = True
            for entry in files:
                if not isinstance(entry, dict):
                    all_ok = False
                    continue
                try:
                    clean = safe_member_path(str(entry.get("path") or ""))
                except BundleError as exc:
                    result["errors"].append(str(exc))
                    all_ok = False
                    continue
                member = FILES_PREFIX + clean
                expected_members.add(member)
                expected_sha = str(entry.get("sha256") or "").lower()
                try:
                    expected_size = int(entry.get("size") or 0)
                except (TypeError, ValueError):
                    expected_size = -1
                if expected_size < 0 or expected_size > MAX_BUNDLE_BYTES:
                    result["errors"].append(
                        f"{clean}: declared size is out of range")
                    all_ok = False
                row = {
                    "path": clean,
                    "size": expected_size,
                    "sha256": expected_sha,
                    "modified": str(entry.get("modified") or ""),
                    "present": False,
                    "verified": False,
                    "status": "Missing",
                }
                if member in archive.NameToInfo:
                    row["present"] = True
                    try:
                        actual_sha, actual_size = _member_hashes(archive, member)
                    except (BundleError, OSError, zipfile.BadZipFile) as exc:
                        row["status"] = "Error"
                        result["errors"].append(f"{clean}: {exc}")
                        all_ok = False
                    else:
                        total += actual_size
                        if total > MAX_BUNDLE_BYTES * 2:
                            row["status"] = "Error"
                            result["errors"].append(
                                "bundle content exceeds size limit")
                            all_ok = False
                        elif actual_sha == expected_sha and actual_size == expected_size:
                            row["verified"] = True
                            row["status"] = "Verified"
                        else:
                            row["status"] = "Mismatch"
                            all_ok = False
                            result["errors"].append(
                                f"{clean}: checksum or size mismatch")
                else:
                    all_ok = False
                    result["errors"].append(f"{clean}: missing from archive")
                result["entries"].append(row)
            result["total_bytes"] = total
            # Verify SHA256SUMS.txt against the manifest and file entries.
            sums_ok = False
            if SUMS_NAME in archive.NameToInfo:
                try:
                    sums_text = archive.read(SUMS_NAME).decode("utf-8", "replace")
                except (OSError, zipfile.BadZipFile):
                    sums_text = ""
                parsed: dict[str, str] = {}
                for line in sums_text.splitlines():
                    parts = line.strip().split(None, 1)
                    if len(parts) == 2 and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
                        parsed[parts[1].strip().lstrip("*")] = parts[0].lower()
                expected_map = {MANIFEST_NAME: _sha256_bytes(
                    archive.read(MANIFEST_NAME))}
                expected_map.update({
                    FILES_PREFIX + row["path"]: row["sha256"]
                    for row in result["entries"] if row.get("sha256")
                })
                sums_ok = bool(parsed) and all(
                    parsed.get(name) == digest
                    for name, digest in expected_map.items())
                if not sums_ok:
                    result["errors"].append("SHA256SUMS.txt does not match the manifest")
            else:
                result["errors"].append("SHA256SUMS.txt is missing")
            result["manifest_ok"] = sums_ok
            listed = {info.filename for info in infos}
            result["unlisted"] = sorted(
                name for name in listed
                if name not in expected_members and name not in {MANIFEST_NAME, SUMS_NAME}
                and not name.endswith("/"))
            result["verified"] = bool(all_ok and sums_ok and not result["unlisted"])
    except BundleError as exc:
        result["errors"].append(str(exc))
    except (zipfile.BadZipFile, OSError) as exc:
        result["errors"].append(f"could not open bundle: {exc}")
    return result


def read_bundle_text(bundle_path: str | Path, relative_path: str,
                     max_bytes: int = MAX_PREVIEW_BYTES) -> str | None:
    """Return preview text for a bundle entry, or ``None`` for binary/missing."""
    clean = safe_member_path(relative_path)
    try:
        with zipfile.ZipFile(Path(bundle_path).expanduser(), "r") as archive:
            info = archive.getinfo(FILES_PREFIX + clean)
            with archive.open(info, "r") as handle:
                raw = handle.read(max_bytes + 1)
    except (KeyError, OSError, zipfile.BadZipFile, BundleError):
        return None
    if b"\x00" in raw[:2048]:
        return None
    text = raw[:max_bytes].decode("utf-8-sig", errors="replace")
    if len(raw) > max_bytes:
        text += "\n\n... (preview truncated)"
    return text


def extract_bundle(bundle_path: str | Path, dest_dir: str | Path,
                   names: Iterable[str] | None = None, *,
                   overwrite: bool = False) -> list[str]:
    """Safely extract verified bundle entries into *dest_dir*.

    Returns the list of extracted file paths (relative to *dest_dir*). Only
    entries listed in the manifest whose content matches the manifest hash are
    extracted; ``bundle.json`` / ``SHA256SUMS.txt`` are never written out.
    """
    info = inspect_bundle(bundle_path)
    if not info["entries"] and info["errors"]:
        raise BundleError("; ".join(info["errors"][:3]))
    selected = None
    if names is not None:
        selected = {safe_member_path(name) for name in names}
    destination = Path(dest_dir).expanduser()
    destination.mkdir(parents=True, exist_ok=True)
    extracted: list[str] = []
    verified = {row["path"] for row in info["entries"] if row.get("verified")}
    wanted = sorted(verified if selected is None else (verified & selected))
    with zipfile.ZipFile(Path(bundle_path).expanduser(), "r") as archive:
        for clean in wanted:
            target = _resolve_within(destination, clean)
            if target.exists() and not overwrite:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".part")
            try:
                with archive.open(FILES_PREFIX + clean, "r") as src, \
                        open(tmp, "wb") as dst:
                    while True:
                        chunk = src.read(1 << 16)
                        if not chunk:
                            break
                        dst.write(chunk)
                tmp.replace(target)
            except (OSError, KeyError, zipfile.BadZipFile) as exc:
                try:
                    tmp.unlink()
                except OSError:
                    pass
                raise BundleError(f"could not extract {clean}: {exc}") from exc
            extracted.append(clean)
    return extracted
