"""Report writer for the structured username search pipeline.

Writes per-search reports to ``Results/`` in txt, json, csv and md (plus
optional html/jsonl for CLI parity).  Every row carries the query, engine(s),
HTTP status, final URL, signal, detail and extracted identity fields.  The
summary header reports total engines queried, raw results, deduplicated
results, pages fetched and the count by signal.  Reports are per-run outputs;
nothing is appended to a persistent URL index.
"""

from __future__ import annotations

import csv
import html as _html
import json
from pathlib import Path
from typing import Any, Iterable, Mapping

from . import __version__, report

ROW_COLUMNS = [
    "query", "username", "engine", "source_engines", "status", "url",
    "final_url", "signal", "detail", "platform", "category", "handle",
    "title", "meta_description", "og_title", "og_description", "og_image",
    "canonical", "display_name", "bio", "avatar_url", "user_id", "verified",
    "followers", "following", "join_date", "location", "external_links",
    "emails", "social_handles", "jsonld", "error", "fetched_at",
    "content_sha256", "has_pfp", "pfp_status", "pfp_reason", "pfp_width",
    "pfp_height",
]


def _as_dict(report_obj: Any) -> dict[str, Any]:
    if hasattr(report_obj, "to_dict"):
        data = report_obj.to_dict()
    elif isinstance(report_obj, Mapping):
        data = dict(report_obj)
    else:
        raise TypeError("report must be a StructuredReport or mapping")
    if "summary" not in data and hasattr(report_obj, "summary"):
        data["summary"] = report_obj.summary()
    return data


def _rows(data: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = data.get("records")
    if rows is None:
        rows = data.get("rows")
    if rows is None:
        rows = []
    return [dict(row) for row in rows if isinstance(row, Mapping)]


def _summary(data: Mapping[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    if isinstance(data.get("summary"), Mapping):
        return dict(data["summary"])
    counts: dict[str, int] = {}
    for row in rows:
        key = str(row.get("signal") or "error")
        counts[key] = counts.get(key, 0) + 1
    return {
        "query": data.get("query") or data.get("username") or "",
        "username": data.get("username") or data.get("query") or "",
        "started": data.get("started") or "",
        "finished": data.get("finished") or "",
        "total_engines_queried": len(data.get("engines_queried") or []),
        "engines_queried": list(data.get("engines_queried") or []),
        "total_raw_results": int(data.get("raw_results") or 0),
        "total_deduplicated_results": len(data.get("dedup_results") or []),
        "total_pages_fetched": int(data.get("pages_fetched") or len(rows)),
        "signal_counts": counts,
        "count_by_signal": counts,
    }


def _join(value: Any) -> str:
    if isinstance(value, (list, tuple)):
        return ", ".join(str(item) for item in value)
    if isinstance(value, Mapping):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    if value is None:
        return ""
    return str(value)


def _csv_value(value: Any) -> str:
    if isinstance(value, (list, tuple, dict)):
        return json.dumps(value, ensure_ascii=False)
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _safe_stem(directory: Path, username: str) -> Path:
    return report.results_path(directory, f"username-{username}", "")


def write_report(
    report_obj: Any,
    out_dir: str | Path = "Results",
    formats: Iterable[str] = ("txt", "json", "csv", "md"),
) -> dict[str, str]:
    """Write the structured username report and return ``{format: path}``."""
    data = _as_dict(report_obj)
    rows = _rows(data)
    summary = _summary(data, rows)
    username = str(data.get("username") or summary.get("username") or "username")
    chosen = tuple(str(name).strip().lower() for name in formats
                   if str(name).strip())
    if not chosen:
        return {}
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    stem = _safe_stem(directory, username)
    written: dict[str, str] = {}
    payload: dict[str, Any] = dict(data)
    payload["tool"] = "ominis"
    payload["tool_version"] = __version__
    payload["summary"] = summary
    payload["rows"] = rows
    payload["records"] = rows
    payload["results"] = rows
    for name in chosen:
        path = stem.with_name(f"{stem.name}.{name}")
        if name == "json":
            path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8")
        elif name == "jsonl":
            lines = [json.dumps({"type": "summary", **payload["summary"]},
                                ensure_ascii=False)]
            for row in rows:
                lines.append(json.dumps({"type": "record", **row},
                                        ensure_ascii=False))
            if data.get("clusters"):
                lines.append(json.dumps({"type": "clusters",
                                         "clusters": list(data.get("clusters") or [])},
                                        ensure_ascii=False))
            if data.get("pivots"):
                lines.append(json.dumps({"type": "pivots",
                                         "pivots": list(data.get("pivots") or [])},
                                        ensure_ascii=False))
            for failure in data.get("failures") or []:
                lines.append(json.dumps({"type": "failure", "detail": failure},
                                        ensure_ascii=False))
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        elif name == "csv":
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=ROW_COLUMNS,
                                        extrasaction="ignore")
                writer.writeheader()
                for row in rows:
                    writer.writerow({column: _csv_value(row.get(column))
                                     for column in ROW_COLUMNS})
        elif name == "md":
            path.write_text(_markdown(data, summary, rows), encoding="utf-8")
        elif name == "html":
            path.write_text(_html_document(data, summary, rows),
                            encoding="utf-8")
        else:
            path.write_text(_text(data, summary, rows), encoding="utf-8")
        written[name] = str(path)
    return written


write = write_report


def _summary_lines(summary: Mapping[str, Any]) -> list[str]:
    counts = summary.get("signal_counts") or summary.get("count_by_signal") or {}
    engines = summary.get("engines_queried") or []
    lines = [
        f"Query: {summary.get('query', '')}",
        f"Username: {summary.get('username', '')}",
        f"Started: {summary.get('started', '')}",
        f"Finished: {summary.get('finished', '')}",
        f"Engines queried: {summary.get('total_engines_queried', len(engines))}"
        + (f" ({', '.join(str(e) for e in engines)})" if engines else ""),
        f"Raw results: {summary.get('total_raw_results', 0)}",
        f"Deduplicated results: {summary.get('total_deduplicated_results', 0)}",
        f"Pages fetched: {summary.get('total_pages_fetched', 0)}",
        "Signals: " + ", ".join(f"{key}={value}" for key, value in counts.items()),
    ]
    if summary.get("clusters"):
        lines.append(f"Identity clusters: {summary.get('clusters')}")
    if summary.get("pivots"):
        lines.append(f"Suggested pivots: {summary.get('pivots')}")
    return lines


def _text(data: Mapping[str, Any], summary: Mapping[str, Any],
          rows: list[dict[str, Any]]) -> str:
    lines = _summary_lines(summary)
    failures = data.get("failures") or []
    notes = data.get("notes") or []
    if notes:
        lines.append("Notes: " + " | ".join(str(n) for n in notes))
    if failures:
        lines.append("Failures: " + str(len(failures)))
        for failure in failures:
            lines.append(f"  - {failure}")
    lines += ["=" * 78, "", "Evidence rows", "=" * 78]
    if not rows:
        lines.append("No evidence rows (no results were fetched).")
    for row in rows:
        lines.append(f"[{row.get('signal', '')}] {row.get('final_url') or row.get('url', '')}")
        lines.append(f"  Query: {row.get('query', '')}")
        lines.append(f"  Engine(s): {_join(row.get('source_engines') or row.get('engine'))}")
        lines.append(f"  HTTP: {row.get('status', '')}")
        lines.append(f"  Final URL: {row.get('final_url', '')}")
        lines.append(f"  Signal: {row.get('signal', '')}")
        lines.append(f"  Detail: {row.get('detail', '')}")
        if row.get("platform"):
            lines.append(f"  Platform: {row.get('platform')}")
        if row.get("handle"):
            lines.append(f"  Handle: {row.get('handle')}")
        for label, key in (("Display name", "display_name"), ("Bio", "bio"),
                           ("Avatar", "avatar_url"), ("User ID", "user_id"),
                           ("Verified", "verified"),
                           ("Followers", "followers"),
                           ("Following", "following"),
                           ("Location", "location"),
                           ("External links", "external_links"),
                           ("Emails", "emails"),
                           ("Title", "title"),
                           ("Description", "meta_description"),
                           ("OG image", "og_image"),
                           ("Canonical", "canonical"),
                           ("Fetched at", "fetched_at"),
                           ("Content SHA-256", "content_sha256"),
                           ("PFP status", "pfp_status"),
                           ("PFP reason", "pfp_reason"),
                           ("PFP width", "pfp_width"),
                           ("PFP height", "pfp_height")):
            value = row.get(key)
            if value not in (None, "", False, []):
                lines.append(f"  {label}: {_join(value)}")
        lines.append("-" * 78)
    for cluster in data.get("clusters") or []:
        if not isinstance(cluster, Mapping):
            continue
        lines += ["Identity cluster " + str(cluster.get("cluster_id", "")),
                  f"  size: {cluster.get('size', 0)}  confidence: {cluster.get('confidence', '')}"]
        for reason in cluster.get("reasons") or []:
            if isinstance(reason, Mapping):
                lines.append(f"  shared {reason.get('kind')}: {reason.get('value')}")
        for member in cluster.get("profiles") or []:
            if isinstance(member, Mapping):
                lines.append(f"  - {member.get('platform')}: {member.get('profile_url')}")
    if data.get("pivots"):
        lines.append("Suggested pivots")
        for pivot in data.get("pivots") or []:
            if isinstance(pivot, Mapping):
                lines.append(f"  {pivot.get('kind')}: {pivot.get('value')} "
                             f"({pivot.get('platform')})")
    lines.append(f"Found {summary.get('signal_counts', {}).get('profile_match', 0)} "
                 f"profile match(es) across {summary.get('total_pages_fetched', 0)} "
                 "inspected page(s).")
    return "\n".join(lines) + "\n"


def _md_escape(value: Any) -> str:
    return (str(value if value is not None else "")
            .replace("|", "\\|").replace("\n", " ").replace("\r", " "))


def _markdown(data: Mapping[str, Any], summary: Mapping[str, Any],
              rows: list[dict[str, Any]]) -> str:
    counts = summary.get("signal_counts") or {}
    lines = [f"# Username search: `{summary.get('username', '')}`", "",
             f"_Query: `{summary.get('query', '')}` — {summary.get('started', '')}_", "",
             "## Summary", ""]
    for line in _summary_lines(summary):
        lines.append(f"- {line}")
    failures = data.get("failures") or []
    notes = data.get("notes") or []
    if notes:
        lines += ["", "## Notes", ""] + [f"- {n}" for n in notes]
    if failures:
        lines += ["", "## Failures", ""] + [f"- {f}" for f in failures]
    clusters = data.get("clusters") or []
    if clusters:
        lines += ["", "## Identity clusters", ""]
        for cluster in clusters:
            if not isinstance(cluster, Mapping):
                continue
            members = ", ".join(
                f"[{member.get('platform') or member.get('profile_url')}]"
                f"({member.get('profile_url')})"
                for member in cluster.get("profiles") or []
                if isinstance(member, Mapping))
            reasons = ", ".join(
                f"{reason.get('kind')}: `{reason.get('value')}`"
                for reason in cluster.get("reasons") or []
                if isinstance(reason, Mapping))
            lines.append(
                f"- Cluster {cluster.get('cluster_id')} "
                f"(confidence {cluster.get('confidence')}, "
                f"{cluster.get('size')} profiles): {members} - shared {reasons}")
    pivots = data.get("pivots") or []
    if pivots:
        lines += ["", "## Suggested pivots", ""]
        for pivot in pivots:
            if isinstance(pivot, Mapping):
                lines.append(
                    f"- {pivot.get('kind')}: `{pivot.get('value')}` "
                    f"(from {pivot.get('platform')}: "
                    f"{pivot.get('source_profile')})")
    lines += ["", "## Evidence rows", "",
              "| Signal | HTTP | Final URL | Engine(s) | Detail | Handle |",
              "| --- | --- | --- | --- | --- | --- |"]
    for row in rows:
        lines.append(
            f"| {_md_escape(row.get('signal'))} | {row.get('status', '')} "
            f"| <{_md_escape(row.get('final_url') or row.get('url'))}> "
            f"| {_md_escape(_join(row.get('source_engines') or row.get('engine')))} "
            f"| {_md_escape(row.get('detail'))} | {_md_escape(row.get('handle'))} |")
    if not rows:
        lines.append("| — | — | — | — | No evidence rows | — |")
    lines += ["", "## Extracted identity fields", ""]
    for row in rows:
        if row.get("signal") != "profile_match":
            continue
        lines.append(f"### {row.get('platform') or 'Profile'} — {row.get('final_url') or row.get('url')}")
        for label, key in (("Handle", "handle"), ("Display name", "display_name"),
                           ("Bio", "bio"), ("Avatar", "avatar_url"),
                           ("User ID", "user_id"), ("Verified", "verified"),
                           ("Followers", "followers"), ("Following", "following"),
                           ("Location", "location"), ("External links", "external_links"),
                           ("Emails", "emails"), ("Title", "title"),
                           ("Fetched at", "fetched_at"),
                           ("Content SHA-256", "content_sha256"),
                           ("PFP status", "pfp_status"),
                           ("PFP reason", "pfp_reason")):
            value = row.get(key)
            if value not in (None, "", False, []):
                lines.append(f"- {label}: {_join(value)}")
        lines.append("")
    lines.append(f"Found **{counts.get('profile_match', 0)}** profile match(es) "
                 f"across **{summary.get('total_pages_fetched', 0)}** inspected page(s).")
    return "\n".join(lines) + "\n"


def _safe_href(value: Any) -> str:
    """Only allow http(s) URLs in generated links (no javascript:/data: XSS)."""
    url = str(value or "").strip()
    return url if url.lower().startswith(("http://", "https://")) else ""


def _html_document(data: Mapping[str, Any], summary: Mapping[str, Any],
                   rows: list[dict[str, Any]]) -> str:
    esc = lambda value: _html.escape(str(value if value is not None else ""))
    counts = summary.get("signal_counts") or {}
    cards = "".join(
        f"<div class='card'><div class='num'>{esc(value)}</div>"
        f"<div class='lbl'>{esc(key)}</div></div>"
        for key, value in counts.items())
    summary_rows = "".join(
        f"<tr><th>{esc(line.split(':', 1)[0])}</th>"
        f"<td>{esc(line.split(':', 1)[1].strip() if ':' in line else line)}</td></tr>"
        for line in _summary_lines(summary))
    table_rows = []
    for row in rows:
        link_value = row.get("final_url") or row.get("url")
        href = _safe_href(link_value)
        link_html = (f"<a href='{esc(href)}' rel='noopener noreferrer'>{esc(link_value)}</a>"
                     if href else esc(link_value))
        table_rows.append(
            "<tr>"
            f"<td><span class='sig {esc(row.get('signal'))}'>{esc(row.get('signal'))}</span></td>"
            f"<td>{esc(row.get('status'))}</td>"
            f"<td>{link_html}</td>"
            f"<td>{esc(_join(row.get('source_engines') or row.get('engine')))}</td>"
            f"<td>{esc(row.get('detail'))}</td>"
            f"<td>{esc(row.get('handle'))}</td>"
            f"<td>{esc(row.get('display_name'))}</td>"
            f"<td>{esc(row.get('bio'))}</td>"
            f"<td>{esc(row.get('platform'))}</td>"
            f"<td>{esc(row.get('fetched_at'))}</td>"
            f"<td>{esc(row.get('content_sha256'))}</td>"
            "</tr>")
    failures = data.get("failures") or []
    failure_html = ("<h2>Failures</h2><ul>" +
                    "".join(f"<li>{esc(item)}</li>" for item in failures) +
                    "</ul>") if failures else ""
    cluster_html = ""
    clusters = data.get("clusters") or []
    if clusters:
        cluster_rows = []
        for cluster in clusters:
            if not isinstance(cluster, Mapping):
                continue
            members = ", ".join(
                (f"<a href='{esc(_safe_href(member.get('profile_url')))}' "
                 f"rel='noopener noreferrer'>{esc(member.get('platform') or member.get('profile_url'))}</a>"
                 if _safe_href(member.get("profile_url"))
                 else esc(member.get("platform") or member.get("profile_url") or ""))
                for member in cluster.get("profiles") or []
                if isinstance(member, Mapping))
            reasons = ", ".join(
                f"{esc(reason.get('kind'))}: {esc(reason.get('value'))}"
                for reason in cluster.get("reasons") or []
                if isinstance(reason, Mapping))
            cluster_rows.append(
                "<tr>"
                f"<td>{esc(cluster.get('cluster_id'))}</td>"
                f"<td>{esc(cluster.get('size'))}</td>"
                f"<td>{esc(cluster.get('confidence'))}</td>"
                f"<td>{members}</td><td>{reasons}</td></tr>")
        cluster_html = (
            "<h2>Identity clusters</h2>"
            "<table><thead><tr><th>#</th><th>Profiles</th><th>Confidence</th>"
            "<th>Members</th><th>Shared evidence</th></tr></thead><tbody>"
            + "".join(cluster_rows) + "</tbody></table>")
    pivot_html = ""
    pivots = data.get("pivots") or []
    if pivots:
        pivot_rows = "".join(
            "<tr>"
            f"<td>{esc(pivot.get('kind'))}</td>"
            f"<td>{esc(pivot.get('value'))}</td>"
            f"<td>{esc(pivot.get('platform'))}</td>"
            f"<td>{esc(pivot.get('source_profile'))}</td></tr>"
            for pivot in pivots if isinstance(pivot, Mapping))
        pivot_html = (
            "<h2>Suggested pivots</h2>"
            "<table><thead><tr><th>Kind</th><th>Value</th><th>Platform</th>"
            "<th>Source profile</th></tr></thead><tbody>"
            + pivot_rows + "</tbody></table>")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ominis Identity Verification Engine - {esc(summary.get('username', ''))}</title>
<style>
body{{font-family:system-ui,Segoe UI,Arial,sans-serif;background:#0d1117;color:#e6edf3;margin:0;padding:28px}}
h1{{margin:0 0 4px}} .muted{{color:#8b949e}}
.cards{{display:flex;flex-wrap:wrap;gap:10px;margin:18px 0}}
.card{{background:#161b22;border:1px solid #30363d;border-radius:10px;padding:12px 16px;min-width:120px}}
.num{{font-size:22px;font-weight:700}} .lbl{{font-size:11px;color:#8b949e;text-transform:uppercase}}
table{{width:100%;border-collapse:collapse;margin-top:12px;font-size:13px}}
th,td{{border:1px solid #30363d;padding:7px 8px;text-align:left;vertical-align:top}}
th{{background:#161b22}} a{{color:#58a6ff}}
.sig{{padding:2px 7px;border-radius:99px;font-size:11px;font-weight:600;background:#30363d}}
.sig.profile_match{{background:#1a7f37}} .sig.weak_mention{{background:#9e6a03}}
.sig.blocked{{background:#6e40c9}} .sig.error{{background:#8e1519}}
</style></head><body>
<h1>Ominis Identity Verification Engine: {esc(summary.get('username', ''))}</h1>
<p class="muted">Query: {esc(summary.get('query', ''))} · {esc(summary.get('started', ''))}</p>
<div class="cards">{cards}</div>
<table>{summary_rows}</table>
{failure_html}
<h2>Evidence rows</h2>
<table><thead><tr><th>Signal</th><th>HTTP</th><th>Final URL</th><th>Engine(s)</th>
<th>Detail</th><th>Handle</th><th>Display name</th><th>Bio</th><th>Platform</th>
<th>Fetched at</th><th>Content SHA-256</th></tr></thead>
<tbody>{''.join(table_rows) or '<tr><td colspan="11">No evidence rows</td></tr>'}</tbody></table>
{cluster_html}
{pivot_html}
<p class="muted">Generated by Ominis Identity Verification Engine {esc(__version__)}. Snippets are not evidence; every row above was fetched and inspected.</p>
</body></html>
"""
