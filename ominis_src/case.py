"""Local investigation case workspace.

A case is a plain JSON file on disk that aggregates imported Ominis reports,
operator notes, extracted entities, and a timeline. It is designed for
defensible, local-first investigations: no cloud service, no hidden state.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__, report, utils

CASE_SCHEMA = "ominis.case/1"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def case_path(path: str | Path) -> Path:
    p = Path(path)
    if p.is_dir():
        return p / "case.json"
    # If it looks like a case.json file, keep it; otherwise treat as case directory.
    if p.suffix.lower() == ".json":
        return p
    if p.exists():
        return p
    return p / "case.json"


def load_case(path: str | Path) -> dict[str, Any]:
    p = case_path(path)
    data = json.loads(p.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not str(data.get("schema", "")).startswith("ominis.case/"):
        raise ValueError(f"not an Ominis case file: {p}")
    return data


@contextmanager
def atomic_output(target: Path):
    """Publish a complete file on the same filesystem, even with concurrent readers."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        staged = Path(folder) / "staged"
        yield staged
        staged.replace(target)


def save_case(path: str | Path, data: dict[str, Any]) -> Path:
    p = case_path(path)
    data["updated_at"] = _now()
    with atomic_output(p.resolve()) as staged:
        staged.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def init_case(path: str | Path, name: str = "") -> dict[str, Any]:
    p = case_path(path)
    if p.exists():
        raise ValueError(f"case already exists: {p}")
    data = {
        "schema": CASE_SCHEMA,
        "name": name or Path(path).name,
        "created_at": _now(),
        "updated_at": _now(),
        "last_opened_at": _now(),
        "tool_version": __version__,
        "notes": [],
        "sources": [],
        "documents": [],
        "timeline": [],
        "observations": {"records": [], "profiles": [], "entities": [],
                         "clusters": [], "pivots": []},
    }
    _append_timeline(data, "case.init", f"Case created: {data['name']}")
    save_case(p, data)
    return data


def open_case(path: str | Path) -> dict[str, Any]:
    data = load_case(path)
    data["last_opened_at"] = _now()
    _append_timeline(data, "case.open", f"Case opened: {data.get('name','')}")
    save_case(path, data)
    return data


def list_cases(root: str | Path) -> list[dict[str, Any]]:
    base = Path(root)
    if not base.exists():
        return []
    items: list[dict[str, Any]] = []
    candidates = []
    if base.is_file() and base.name == "case.json":
        candidates = [base]
    else:
        candidates = sorted(base.rglob("case.json"))
    for p in candidates:
        try:
            data = load_case(p)
        except Exception:
            continue
        summ = summary(data)
        summ["path"] = str(p)
        items.append(summ)
    items.sort(key=lambda x: str(x.get("updated_at") or ""), reverse=True)
    return items


def _append_timeline(data: dict[str, Any], event: str, detail: str = "") -> None:
    data.setdefault("timeline", []).append({"time": _now(), "event": event, "detail": detail})


def add_note(path: str | Path, text: str) -> dict[str, Any]:
    data = load_case(path)
    note = {"time": _now(), "text": str(text).strip()}
    data.setdefault("notes", []).append(note)
    _append_timeline(data, "note.add", note["text"][:200])
    save_case(path, data)
    return data


def attach_document(path: str | Path, document_path: str | Path, *,
                    title: str = "") -> dict[str, Any]:
    """Attach a document file to a case (copied into ``<case>/documents/``)."""
    p = case_path(path)
    data = load_case(p)
    source = Path(document_path).expanduser()
    if not source.is_file():
        raise ValueError(f"document not found: {source}")
    case_dir = p.parent
    docs_dir = case_dir / "documents"
    docs_dir.mkdir(parents=True, exist_ok=True)
    try:
        source_res = source.resolve()
        docs_res = docs_dir.resolve()
    except OSError as exc:
        raise ValueError(f"could not resolve document path: {exc}") from exc
    if docs_res in source_res.parents:
        target = source_res
    else:
        raw_name = _re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", source.name).strip(" .")
        raw_name = raw_name or "document.txt"
        stem = Path(raw_name).stem[:80] or "document"
        suffix = Path(raw_name).suffix[:16]
        try:
            source_bytes = source.read_bytes()
        except OSError as exc:
            raise ValueError(f"could not read document: {exc}") from exc
        candidate = docs_dir / f"{stem}{suffix}"
        index = 2
        while candidate.exists() and candidate.read_bytes() != source_bytes:
            candidate = docs_dir / f"{stem}-{index}{suffix}"
            index += 1
        if not candidate.exists():
            candidate.write_bytes(source_bytes)
        target = candidate
    blob = target.read_bytes()
    digest = hashlib.sha256(blob).hexdigest()
    rel = target.relative_to(case_dir).as_posix()
    documents = data.setdefault("documents", [])
    existing = next((entry for entry in documents
                     if isinstance(entry, dict) and entry.get("path") == rel), None)
    if existing is not None:
        if existing.get("sha256") == digest and existing.get("size") == len(blob):
            return {"entry": existing, "added": False, "document_path": str(target)}
        existing.update({
            "title": title or existing.get("title") or target.stem,
            "sha256": digest,
            "size": len(blob),
            "attached_at": _now(),
        })
        entry = existing
    else:
        entry = {
            "title": title or target.stem,
            "path": rel,
            "sha256": digest,
            "size": len(blob),
            "attached_at": _now(),
            "original_path": str(source),
        }
        documents.append(entry)
    _append_timeline(data, "document.attach",
                     f"{entry.get('title') or target.name} ({rel})")
    save_case(p, data)
    return {"entry": entry, "added": True, "document_path": str(target)}


def detach_document(path: str | Path, document_ref: str, *,
                    delete_file: bool = True) -> dict[str, Any]:
    """Remove an attached document entry (and its copied file) from a case."""
    p = case_path(path)
    data = load_case(p)
    documents = data.setdefault("documents", [])
    kept: list[Any] = []
    removed: dict[str, Any] | None = None
    for entry in documents:
        if isinstance(entry, dict) and removed is None and (
                entry.get("path") == document_ref
                or entry.get("title") == document_ref):
            removed = entry
        else:
            kept.append(entry)
    if removed is None:
        raise ValueError(f"document is not attached to this case: {document_ref}")
    data["documents"] = kept
    rel = str(removed.get("path") or "")
    if delete_file and rel.replace("\\", "/").startswith("documents/"):
        case_dir = p.parent.resolve()
        try:
            target = (p.parent / rel).resolve()
            target.relative_to(case_dir / "documents")
        except (OSError, ValueError):
            target = None
        if target is not None and target.is_file():
            try:
                target.unlink()
            except OSError:
                pass
    _append_timeline(data, "document.detach",
                     f"{removed.get('title') or removed.get('path') or 'document'}")
    save_case(p, data)
    return {"removed": removed, "documents": len(kept)}


def _norm_entity(kind: str, value: str) -> tuple[str, str] | None:
    kind = str(kind or "").strip().lower()
    value = str(value or "").strip()
    if not kind or not value:
        return None
    if kind in {"email", "domain", "host"}:
        value = value.lower()
    if kind == "handle":
        value = value.lstrip("@").lower()
    if kind == "phone":
        value = re_sub_phone(value)
    if not value:
        return None
    return kind, value


def re_sub_phone(value: str) -> str:
    # keep leading + and digits only
    plus = value.startswith("+")
    digits = "".join(ch for ch in value if ch.isdigit())
    if not digits:
        return ""
    return ("+" + digits) if plus else digits


def extract_entities(payload: dict[str, Any]) -> list[dict[str, str]]:
    """Extract lightweight entities from a report payload."""
    out: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, value: str, source: str = "") -> None:
        norm = _norm_entity(kind, value)
        if not norm:
            return
        if norm in seen:
            return
        seen.add(norm)
        out.append({"type": norm[0], "value": norm[1], "source": source})

    def scan_text(text: str, source: str, *, mentions: bool = True) -> None:
        if not text:
            return
        for email in _EMAIL_RE.findall(text):
            add("email", email, source)
        for phone in _PHONE_RE.findall(text):
            digits = re_sub_phone(phone).lstrip("+")
            if len(digits) >= 7:
                add("phone", phone, source)
        for url in _URL_RE.findall(text):
            url = url.rstrip(".,;:!?)")
            add("url", url, source)
            host = _host(url)
            if host:
                add("domain", host, source)
        for ip in _IP_RE.findall(text):
            add("ip", ip, source)
        for wallet in _BTC_RE.findall(text):
            add("wallet", "btc:" + wallet, source)
        for wallet in _ETH_RE.findall(text):
            add("wallet", "eth:" + wallet.lower(), source)
        if mentions:
            for handle in _MENTION_RE.findall(text):
                add("handle", handle, source)

    source_rows = (payload.get("results")
                   if payload.get("results") is not None
                   else payload.get("rows")
                   if payload.get("rows") is not None
                   else payload.get("records")
                   if payload.get("records") is not None
                   else payload.get("hits"))
    for rec in source_rows or []:
        if not isinstance(rec, dict):
            continue
        url = str(rec.get("url") or rec.get("profile_url") or "")
        final = str(rec.get("final_url") or "")
        for u in (url, final):
            host = _host(u)
            if host:
                add("domain", host, "result.url")
        handle = str(rec.get("handle") or "").strip()
        platform = str(rec.get("platform") or "").strip()
        if handle:
            add("handle", handle, platform or "result")
        text = " ".join(str(rec.get(k) or "") for k in (
            "title", "snippet", "page_title", "page_description",
            "description", "detail"))
        scan_text(text, "result.text")
        for field in ("url", "final_url"):
            value = str(rec.get(field) or "").strip()
            if value.startswith(("http://", "https://")):
                add("url", value, "result.url")
    for prof in payload.get("profiles", []) or []:
        if not isinstance(prof, dict):
            continue
        handle = str(prof.get("handle") or "").strip()
        platform = str(prof.get("platform") or "").strip()
        if handle:
            add("handle", handle, platform or "profile")
        url = str(prof.get("profile_url") or prof.get("url") or "")
        host = _host(url)
        if host:
            add("domain", host, "profile.url")
        text = " ".join(str(prof.get(k) or "") for k in (
            "title", "description", "bio", "meta_description", "detail"))
        scan_text(text, "profile.text")
        profile_url = str(prof.get("profile_url") or prof.get("url") or "").strip()
        if profile_url.startswith(("http://", "https://")):
            add("url", profile_url, "profile.url")
        for email in prof.get("emails") or []:
            if isinstance(email, str):
                add("email", email, "profile.email")
        for link in prof.get("external_links") or []:
            if isinstance(link, str):
                if link.startswith(("http://", "https://")):
                    add("url", link, "profile.link")
                link_host = _host(link)
                if link_host:
                    add("domain", link_host, "profile.link")
        if prof.get("user_id"):
            add("user_id", str(prof.get("user_id")), platform or "profile")
        social = prof.get("social_handles")
        if isinstance(social, dict):
            for network, value in list(social.items())[:20]:
                if not isinstance(value, str):
                    continue
                if value.startswith(("http://", "https://")):
                    add("url", value, f"profile.{network}")
                    host = _host(value)
                    if host:
                        add("domain", host, f"profile.{network}")
                else:
                    add("handle", value, str(network or "profile"))
    # also carry explicit entities from payload
    for ent in payload.get("entities", []) or []:
        if isinstance(ent, dict):
            add(str(ent.get("type") or ent.get("kind") or ""), str(ent.get("value") or ""), str(ent.get("source") or "report"))
    return out


import re as _re
_EMAIL_RE = _re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = _re.compile(r"(?<!\w)(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?){2,4}\d{2,4}(?!\w)")
_URL_RE = _re.compile(r"https?://[^\s<>\"')\]},]+", _re.I)
_IP_RE = _re.compile(
    r"(?<![\w.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}"
    r"(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\w.])")
_BTC_RE = _re.compile(
    r"\b(?:bc1[a-zA-HJ-NP-Z0-9]{25,62}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b")
_ETH_RE = _re.compile(r"\b0x[a-fA-F0-9]{40}\b")
_MENTION_RE = _re.compile(
    r"(?<![\w/@.])@([A-Za-z0-9_](?:[A-Za-z0-9_.-]{0,30}[A-Za-z0-9_])?)")


def _host(url: str) -> str:
    try:
        from urllib.parse import urlsplit
        host = (urlsplit(url).hostname or "").lower().strip(".")
        if host.startswith("www."):
            host = host[4:]
        return host
    except Exception:
        return ""


def _record_key(rec: dict[str, Any]) -> str:
    url = str(rec.get("final_url") or rec.get("url") or "").strip()
    return utils.canonical_url(url) or url.lower()


def _profile_key(prof: dict[str, Any]) -> str:
    url = str(prof.get("profile_url") or prof.get("url") or "").strip()
    platform = str(prof.get("platform") or "").strip().lower()
    handle = str(prof.get("handle") or "").strip().lower()
    if url:
        return (platform + "|" + (utils.canonical_url(url) or url.lower())).strip("|")
    if platform and handle:
        return f"{platform}|{handle}"
    return ""


def _cluster_key(cluster: dict[str, Any]) -> str:
    members = sorted(
        str(member.get("profile_url") or member.get("url") or "").strip().rstrip("/").lower()
        for member in (cluster.get("profiles") or [])
        if isinstance(member, dict)
        and str(member.get("profile_url") or member.get("url") or "").strip())
    if members:
        return "members|" + "|".join(members)
    reasons = sorted(
        f"{str(reason.get('kind') or '').lower()}:{str(reason.get('value') or '').lower()}"
        for reason in (cluster.get("reasons") or [])
        if isinstance(reason, dict))
    return "reasons|" + "|".join(reasons)


def add_report(path: str | Path, report_path: str | Path, label: str = "") -> dict[str, Any]:
    data = load_case(path)
    rp = Path(report_path)
    payload = json.loads(rp.read_text(encoding="utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError(f"report is not a JSON object: {rp}")

    summary_payload = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    source = {
        "path": str(rp.absolute()),
        "sha256": _sha256(rp),
        "imported_at": _now(),
        "query": str(summary_payload.get("query") or payload.get("query")
                     or payload.get("username") or summary_payload.get("username") or ""),
        "label": label or rp.name,
    }
    data.setdefault("sources", []).append(source)

    obs = data.setdefault("observations", {})
    records = obs.setdefault("records", [])
    profiles = obs.setdefault("profiles", [])
    entities = obs.setdefault("entities", [])

    # merge records
    seen_records = {_record_key(r): i for i, r in enumerate(records) if isinstance(r, dict)}
    added_records = 0
    payload_records = payload.get("results")
    if payload_records is None:
        payload_records = payload.get("rows")
    if payload_records is None:
        payload_records = payload.get("records")
    if payload_records is None:
        payload_records = payload.get("hits")
    for rec in payload_records or []:
        if not isinstance(rec, dict):
            continue
        k = _record_key(rec)
        if not k:
            continue
        if k in seen_records:
            existing = records[seen_records[k]]
            # merge engines/snippets
            ex_eng = str(existing.get("engine") or "")
            for eng in str(rec.get("engine") or "").split(","):
                eng = eng.strip()
                if eng and eng not in ex_eng.split(","):
                    ex_eng = f"{ex_eng},{eng}" if ex_eng else eng
            existing["engine"] = ex_eng
            for field in ("snippet", "title", "status", "final_url", "signal",
                          "detail", "page_title", "page_description",
                          "platform", "category", "handle", "fetched_at",
                          "content_sha256", "canonical_url", "description",
                          "username", "source", "error"):
                if not existing.get(field) and rec.get(field):
                    existing[field] = rec.get(field)
            if rec.get("matched"):
                existing["matched"] = True
            existing["confidence"] = max(int(existing.get("confidence") or 0), int(rec.get("confidence") or 0))
        else:
            item = dict(rec)
            item["_source_query"] = source["query"]
            item["_source_report"] = rp.name
            records.append(item)
            seen_records[k] = len(records) - 1
            added_records += 1

    # merge profiles
    seen_profiles = {_profile_key(p): i for i, p in enumerate(profiles) if isinstance(p, dict)}
    added_profiles = 0
    for prof in payload.get("profiles", []) or []:
        if not isinstance(prof, dict):
            continue
        k = _profile_key(prof)
        if not k:
            k = "raw|" + json.dumps(prof, sort_keys=True, ensure_ascii=False)[:200]
        if k in seen_profiles:
            existing = profiles[seen_profiles[k]]
            for field in ("platform", "profile_url", "category", "handle",
                          "source", "page_signal", "title", "description",
                          "status", "url", "final_url", "signal", "detail",
                          "display_name", "bio", "avatar_url", "user_id",
                          "location", "engine", "join_date", "canonical_url",
                          "fetched_at", "content_sha256"):
                if not existing.get(field) and prof.get(field):
                    existing[field] = prof.get(field)
            for field in ("external_links", "emails", "source_engines",
                          "social_handles", "jsonld"):
                if not existing.get(field) and prof.get(field):
                    existing[field] = prof.get(field)
            existing["verified"] = bool(existing.get("verified") or prof.get("verified"))
            existing["confidence"] = max(int(existing.get("confidence") or 0), int(prof.get("confidence") or 0))
            if prof.get("followers") is not None and existing.get("followers") is None:
                existing["followers"] = prof.get("followers")
            if prof.get("following") is not None and existing.get("following") is None:
                existing["following"] = prof.get("following")
        else:
            item = dict(prof)
            item["_source_query"] = source["query"]
            profiles.append(item)
            seen_profiles[k] = len(profiles) - 1
            added_profiles += 1

    # merge entities
    seen_entities = {(str(e.get("type") or ""), str(e.get("value") or "")) for e in entities if isinstance(e, dict)}
    added_entities = 0
    for ent in extract_entities(payload):
        k = (ent["type"], ent["value"])
        if k in seen_entities:
            continue
        entities.append(ent)
        seen_entities.add(k)
        added_entities += 1

    # merge verified identity clusters and pivots from username reports
    clusters = obs.setdefault("clusters", [])
    seen_clusters = set()
    for cluster in clusters:
        if not isinstance(cluster, dict):
            continue
        seen_clusters.add(_cluster_key(cluster))
    added_clusters = 0
    for cluster in payload.get("clusters", []) or []:
        if not isinstance(cluster, dict):
            continue
        k = _cluster_key(cluster)
        if not k or k in seen_clusters:
            continue
        item = dict(cluster)
        item["_source_query"] = source["query"]
        item["_source_report"] = rp.name
        clusters.append(item)
        seen_clusters.add(k)
        added_clusters += 1
    for index, cluster in enumerate(clusters, start=1):
        if isinstance(cluster, dict):
            cluster["cluster_id"] = index
    pivots = obs.setdefault("pivots", [])
    seen_pivots = {
        (str(p.get("kind") or "").casefold(), str(p.get("value") or "").casefold())
        for p in pivots if isinstance(p, dict)
    }
    added_pivots = 0
    for pivot in payload.get("pivots", []) or []:
        if not isinstance(pivot, dict):
            continue
        k = (str(pivot.get("kind") or "").casefold(),
             str(pivot.get("value") or "").casefold())
        if not k[0] or not k[1] or k in seen_pivots:
            continue
        item = dict(pivot)
        item["_source_query"] = source["query"]
        item["_source_report"] = rp.name
        pivots.append(item)
        seen_pivots.add(k)
        added_pivots += 1

    _append_timeline(data, "report.import", f"{rp.name} (query={source['query']!r}, +{added_records} records, +{added_profiles} profiles, +{added_entities} entities, +{added_clusters} clusters, +{added_pivots} pivots)")
    save_case(path, data)
    return {"source": source, "added_records": added_records,
            "added_profiles": added_profiles,
            "added_entities": added_entities,
            "added_clusters": added_clusters,
            "added_pivots": added_pivots, "case": data}


def add_payload(path: str | Path, payload: dict[str, Any], label: str = "") -> dict[str, Any]:
    """Import an in-memory Workstation report payload into a case.

    A durable JSON snapshot is written under ``<case>/sources/`` first so the
    case keeps provenance (path + SHA-256) even when the caller did not write
    report files. Then it goes through the same importer as ``case add``.
    """
    if not isinstance(payload, dict):
        raise ValueError("report payload must be a JSON object")
    case_file = case_path(path)
    sources_dir = case_file.parent / "sources"
    sources_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    summary_payload = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    query = str(summary_payload.get("query") or payload.get("target")
                or payload.get("query") or payload.get("username")
                or summary_payload.get("username") or "workstation")
    slug = _re.sub(r"[^A-Za-z0-9_.-]+", "-", query).strip("-")[:40] or "run"
    name = f"{stamp}-{slug}.json"
    candidate = sources_dir / name
    index = 2
    while candidate.exists():
        candidate = sources_dir / f"{stamp}-{slug}-{index}.json"
        index += 1
    with atomic_output(candidate.resolve()) as staged:
        staged.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n",
                          encoding="utf-8")
    return add_report(path, candidate, label=label or f"InsightHub: {query}")


def build_graph(data: dict[str, Any], max_records: int = 80) -> dict[str, Any]:
    """Build a Maltego-style entity/link graph from a case JSON document.

    Nodes are entities, profiles, records, clusters and query/source nodes;
    edges carry a human-readable relation. Output is deterministic and safe
    for both the desktop graph view and the standalone HTML exporter.
    """
    obs = data.get("observations") or {}
    records = [r for r in (obs.get("records") or []) if isinstance(r, dict)]
    profiles = [p for p in (obs.get("profiles") or []) if isinstance(p, dict)]
    entities = [e for e in (obs.get("entities") or []) if isinstance(e, dict)]
    clusters = [c for c in (obs.get("clusters") or []) if isinstance(c, dict)]
    nodes: dict[str, dict[str, Any]] = {}
    edges: dict[tuple[str, str, str], dict[str, Any]] = {}

    def add_node(node_id: str, kind: str, label: str, **extra: Any) -> str:
        if node_id not in nodes:
            item = {"id": node_id, "kind": kind, "label": label}
            item.update({k: v for k, v in extra.items() if v not in (None, "")})
            nodes[node_id] = item
        return node_id

    def add_edge(source: str, target: str, relation: str) -> None:
        if not source or not target or source == target:
            return
        if source not in nodes or target not in nodes:
            return
        key = (source, target, relation)
        if key not in edges:
            edges[key] = {"source": source, "target": target,
                          "relation": relation, "weight": 1}
        else:
            edges[key]["weight"] += 1

    def entity_node(kind: str, value: str, origin: str = "") -> str:
        kind = (kind or "other").strip().lower()
        value = str(value or "").strip()
        if not value:
            return ""
        if kind not in {"handle", "domain", "email", "phone", "url", "ip",
                        "wallet", "user_id", "other"}:
            kind = "other"
        nid = f"entity:{kind}:{value.casefold()}"
        return add_node(nid, kind, value, value=value, group="entity",
                        origin=origin)

    def source_node(query: str) -> str:
        query = str(query or "").strip()
        if not query:
            return ""
        return add_node(f"source:{query.casefold()}", "source", query,
                        value=query, group="source")

    for ent in entities:
        entity_node(str(ent.get("type") or "other"), str(ent.get("value") or ""),
                    str(ent.get("source") or "report"))

    profile_url_map: dict[str, str] = {}
    for prof in profiles:
        platform = str(prof.get("platform") or "Profile").strip()
        handle = str(prof.get("handle") or "").strip()
        url = str(prof.get("profile_url") or prof.get("url") or "").strip()
        key = _profile_key(prof) or url.lower()
        if not key:
            continue
        pid = f"profile:{key}"
        label = f"{platform} · @{handle}" if handle else (url or platform)
        add_node(pid, "profile", label[:80], group="profile", platform=platform,
                 handle=handle, url=url, value=url or handle,
                 confidence=int(prof.get("confidence") or 0),
                 verified=bool(prof.get("verified")),
                 category=str(prof.get("category") or ""))
        if url:
            profile_url_map[url.rstrip("/").lower()] = pid
        if handle:
            add_edge(pid, entity_node("handle", handle, "profile"), "handle")
        host = _host(url)
        if host:
            add_edge(pid, entity_node("domain", host, "profile"), "domain")
        emails = [e for e in (prof.get("emails") or []) if isinstance(e, str)]
        for email in emails:
            add_edge(pid, entity_node("email", email, "profile"), "email")
        for link in (prof.get("external_links") or [])[:12]:
            if isinstance(link, str) and link.startswith(("http://", "https://")):
                link_host = _host(link)
                if link_host:
                    add_edge(pid, entity_node("domain", link_host, "profile"), "link")
        query = str(prof.get("_source_query") or "")
        if query:
            add_edge(source_node(query), pid, "found")

    # Keep the graph readable: matched records first, then position order.
    ranked_records = sorted(
        enumerate(records),
        key=lambda pair: (
            0 if pair[1].get("matched") else 1,
            int(pair[1].get("position") or pair[0] + 1)))
    for index, rec in ranked_records[:max(0, int(max_records))]:
        url = str(rec.get("final_url") or rec.get("url") or "").strip()
        if not url:
            continue
        title = str(rec.get("title") or url).strip()
        engine = str(rec.get("engine") or "web")
        rid = f"record:{index}:{_host(url) or url[:40]}"
        add_node(rid, "record", title[:80], group="record", title=title,
                 url=url, engine=engine, value=url,
                 confidence=int(rec.get("confidence") or 0),
                 matched=bool(rec.get("matched")),
                 scanned=bool(rec.get("scanned")))
        host = _host(url)
        if host:
            add_edge(rid, entity_node("domain", host, "record"), "domain")
        handle = str(rec.get("handle") or "").strip()
        if handle:
            add_edge(rid, entity_node("handle", handle, "record"), "handle")
        profile_target = profile_url_map.get(url.rstrip("/").lower())
        if profile_target:
            add_edge(rid, profile_target, "profile")
        query = str(rec.get("_source_query") or "")
        if query:
            add_edge(source_node(query), rid, "returned")

    for idx, cluster in enumerate(clusters, start=1):
        if not isinstance(cluster, dict):
            continue
        cid = f"cluster:{idx}"
        label = str(cluster.get("label") or cluster.get("name")
                    or f"Identity cluster {idx}")
        add_node(cid, "cluster", label[:80], group="cluster",
                 value=label, cluster_id=idx)
        for member_url in (cluster.get("profile_urls") or []):
            target = profile_url_map.get(str(member_url).rstrip("/").lower())
            if target:
                add_edge(cid, target, "cluster")
        for member in (cluster.get("profiles") or []):
            if not isinstance(member, dict):
                continue
            url = str(member.get("profile_url") or member.get("url") or "")
            target = profile_url_map.get(url.rstrip("/").lower())
            if target:
                add_edge(cid, target, "cluster")
        for reason in (cluster.get("reasons") or []):
            if isinstance(reason, dict):
                rkind = str(reason.get("kind") or "other")
                rvalue = str(reason.get("value") or "")
                if rvalue:
                    add_edge(cid, entity_node(rkind, rvalue, "cluster"), "reason")

    node_list = sorted(nodes.values(), key=lambda n: (n["kind"], n["label"].casefold(), n["id"]))
    edge_list = sorted(edges.values(), key=lambda e: (e["source"], e["target"], e["relation"]))
    by_kind: dict[str, int] = {}
    for node in node_list:
        by_kind[node["kind"]] = by_kind.get(node["kind"], 0) + 1
    return {
        "schema": "ominis.case.graph/1",
        "case": str(data.get("name") or ""),
        "generated_at": _now(),
        "nodes": node_list,
        "edges": edge_list,
        "stats": {"nodes": len(node_list), "edges": len(edge_list),
                  "by_kind": dict(sorted(by_kind.items()))},
    }


def build_report(data: dict[str, Any]) -> report.SearchReport:
    """Build a merged SearchReport from case observations (for reuse of writers)."""
    obs = data.get("observations") or {}
    records = []
    for i, rec in enumerate(obs.get("records", []) or [], start=1):
        if not isinstance(rec, dict):
            continue
        clean = {k: v for k, v in rec.items() if not k.startswith("_")}
        clean.setdefault("position", i)
        # only keep fields SearchRecord knows
        allowed = {f.name for f in report.SearchRecord.__dataclass_fields__.values()}
        records.append(report.SearchRecord(**{k: clean.get(k) for k in allowed if k in clean}))
    # renumber
    for i, rec in enumerate(records, start=1):
        rec.position = i
    profiles = [p for p in (obs.get("profiles", []) or []) if isinstance(p, dict)]
    entities = [e for e in (obs.get("entities", []) or []) if isinstance(e, dict)]
    name = str(data.get("name") or "case")
    out = report.SearchReport(query=f"case:{name}", engines=["case"], proxies_used=False)
    out.records = records
    out.profiles = profiles
    out.entities = entities
    out.started = str(data.get("created_at") or out.started)
    out.finished = _now()
    # enrich summary via as_payload consumers; keep errors empty
    return out


def summary(data: dict[str, Any]) -> dict[str, Any]:
    obs = data.get("observations") or {}
    records = obs.get("records", []) or []
    profiles = obs.get("profiles", []) or []
    entities = obs.get("entities", []) or []
    clusters = obs.get("clusters", []) or []
    pivots = obs.get("pivots", []) or []
    return {
        "schema": data.get("schema"),
        "name": data.get("name"),
        "created_at": data.get("created_at"),
        "updated_at": data.get("updated_at"),
        "last_opened_at": data.get("last_opened_at"),
        "sources": len(data.get("sources", []) or []),
        "documents": len(data.get("documents", []) or []),
        "notes": len(data.get("notes", []) or []),
        "timeline": len(data.get("timeline", []) or []),
        "records": len(records),
        "profiles": len(profiles),
        "entities": len(entities),
        "clusters": len(clusters),
        "pivots": len(pivots),
        "entity_types": _count_types(entities),
    }


def _count_types(entities: list[Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for e in entities:
        if isinstance(e, dict):
            t = str(e.get("type") or "unknown")
            counts[t] = counts.get(t, 0) + 1
    return dict(sorted(counts.items()))

def suggest_pivots(data: dict[str, Any], limit: int = 25) -> list[dict[str, str]]:
    """Suggest next investigation pivots from case entities."""
    obs = data.get("observations") or {}
    entities = [e for e in (obs.get("entities", []) or []) if isinstance(e, dict)]
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, str]] = []

    def add(kind: str, value: str, reason: str) -> None:
        k = (kind.casefold(), value.casefold())
        if not value or k in seen:
            return
        seen.add(k)
        out.append({"kind": kind, "value": value, "reason": reason})

    # Verified metadata pivots imported from username reports come first: they
    # are grounded in matched profile metadata rather than entity heuristics.
    for pivot in obs.get("pivots", []) or []:
        if not isinstance(pivot, dict):
            continue
        kind = str(pivot.get("kind") or "search").strip()
        value = str(pivot.get("value") or "").strip()
        platform = str(pivot.get("platform") or "profile").strip()
        if kind and value:
            add(kind, value, f"verified metadata ({platform})")

    for e in entities:
        etype = str(e.get("type") or "").lower()
        value = str(e.get("value") or "").strip()
        if not value:
            continue
        if etype == "domain":
            add("search", value, "domain entity")
            add("search", f"site:{value}", "domain-scoped search")
        elif etype == "handle":
            add("username", value, "handle entity")
            add("search", value, "handle search")
        elif etype == "email":
            add("search", value, "email entity")
            domain = value.split("@")[-1] if "@" in value else ""
            if domain:
                add("search", domain, "email domain")
        elif etype == "phone":
            add("search", value, "phone entity")
        else:
            add("search", value, f"{etype} entity")
    return out[:max(1, limit)]


def case_report_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Full case export payload (case metadata + merged observations)."""
    merged = build_report(data)
    payload = report.as_payload(merged)
    obs = data.get("observations") or {}
    payload["clusters"] = list(obs.get("clusters", []) or [])
    payload["pivots"] = list(obs.get("pivots", []) or [])
    payload["case"] = {
        "schema": data.get("schema"),
        "name": data.get("name"),
        "created_at": data.get("created_at"),
        "updated_at": data.get("updated_at"),
        "sources": data.get("sources", []),
        "documents": data.get("documents", []),
        "notes": data.get("notes", []),
        "timeline": data.get("timeline", []),
        "summary": summary(data),
    }
    return payload

