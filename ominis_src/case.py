"""Local investigation case workspace.

A case is a plain JSON file on disk that aggregates imported Ominis reports,
operator notes, extracted entities, and a timeline. It is designed for
defensible, local-first investigations: no cloud service, no hidden state.
"""

from __future__ import annotations

import hashlib
import json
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
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not str(data.get("schema", "")).startswith("ominis.case/"):
        raise ValueError(f"not an Ominis case file: {p}")
    return data


def save_case(path: str | Path, data: dict[str, Any]) -> Path:
    p = case_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    data["updated_at"] = _now()
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
        "tool_version": __version__,
        "notes": [],
        "sources": [],
        "timeline": [],
        "observations": {"records": [], "profiles": [], "entities": []},
    }
    save_case(p, data)
    _append_timeline(data, "case.init", f"Case created: {data['name']}")
    save_case(p, data)
    return data


def _append_timeline(data: dict[str, Any], event: str, detail: str = "") -> None:
    data.setdefault("timeline", []).append({"time": _now(), "event": event, "detail": detail})


def add_note(path: str | Path, text: str) -> dict[str, Any]:
    data = load_case(path)
    note = {"time": _now(), "text": str(text).strip()}
    data.setdefault("notes", []).append(note)
    _append_timeline(data, "note.add", note["text"][:200])
    save_case(path, data)
    return data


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
        value = "".join(ch for ch in value if ch.isdigit() or (ch == "+" and not value[value.index(ch)+1:].count("+")))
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

    for rec in payload.get("results", []) or []:
        if not isinstance(rec, dict):
            continue
        url = str(rec.get("url") or "")
        final = str(rec.get("final_url") or "")
        for u in (url, final):
            host = _host(u)
            if host:
                add("domain", host, "result.url")
        handle = str(rec.get("handle") or "").strip()
        platform = str(rec.get("platform") or "").strip()
        if handle:
            add("handle", handle, platform or "result")
        text = " ".join(str(rec.get(k) or "") for k in ("title", "snippet", "page_title", "page_description"))
        for email in _EMAIL_RE.findall(text):
            add("email", email, "result.text")
        for phone in _PHONE_RE.findall(text):
            add("phone", phone, "result.text")
    for prof in payload.get("profiles", []) or []:
        if not isinstance(prof, dict):
            continue
        handle = str(prof.get("handle") or "").strip()
        platform = str(prof.get("platform") or "").strip()
        if handle:
            add("handle", handle, platform or "profile")
        url = str(prof.get("profile_url") or "")
        host = _host(url)
        if host:
            add("domain", host, "profile.url")
        text = " ".join(str(prof.get(k) or "") for k in ("title", "description"))
        for email in _EMAIL_RE.findall(text):
            add("email", email, "profile.text")
    # also carry explicit entities from payload
    for ent in payload.get("entities", []) or []:
        if isinstance(ent, dict):
            add(str(ent.get("type") or ent.get("kind") or ""), str(ent.get("value") or ""), str(ent.get("source") or "report"))
    return out


import re as _re
_EMAIL_RE = _re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = _re.compile(r"(?<!\w)(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?){2,4}\d{2,4}(?!\w)")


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


def add_report(path: str | Path, report_path: str | Path, label: str = "") -> dict[str, Any]:
    data = load_case(path)
    rp = Path(report_path)
    payload = json.loads(rp.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"report is not a JSON object: {rp}")

    source = {
        "path": str(rp),
        "sha256": _sha256(rp),
        "imported_at": _now(),
        "query": str((payload.get("summary") or {}).get("query") or payload.get("query") or ""),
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
    for rec in payload.get("results", []) or []:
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
            for field in ("snippet", "title", "status", "final_url", "signal", "detail", "page_title", "page_description", "platform", "category", "handle"):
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
            for field in ("platform", "profile_url", "category", "handle", "source", "page_signal", "title", "description", "status"):
                if not existing.get(field) and prof.get(field):
                    existing[field] = prof.get(field)
            existing["verified"] = bool(existing.get("verified") or prof.get("verified"))
            existing["confidence"] = max(int(existing.get("confidence") or 0), int(prof.get("confidence") or 0))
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

    _append_timeline(data, "report.import", f"{rp.name} (query={source['query']!r}, +{added_records} records, +{added_profiles} profiles, +{added_entities} entities)")
    save_case(path, data)
    return {"source": source, "added_records": added_records, "added_profiles": added_profiles, "added_entities": added_entities, "case": data}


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
    return {
        "schema": data.get("schema"),
        "name": data.get("name"),
        "created_at": data.get("created_at"),
        "updated_at": data.get("updated_at"),
        "sources": len(data.get("sources", []) or []),
        "notes": len(data.get("notes", []) or []),
        "timeline": len(data.get("timeline", []) or []),
        "records": len(records),
        "profiles": len(profiles),
        "entities": len(entities),
        "entity_types": _count_types(entities),
    }


def _count_types(entities: list[Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for e in entities:
        if isinstance(e, dict):
            t = str(e.get("type") or "unknown")
            counts[t] = counts.get(t, 0) + 1
    return dict(sorted(counts.items()))
