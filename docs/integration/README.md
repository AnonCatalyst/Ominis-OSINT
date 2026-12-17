# Ominis Verification Engine - Integration Guide

The **Ominis Verification Engine** (`ominis_engine`) is the modular,
embeddable form of the Ominis identity-verification engine. It is designed to
drop into any Python tool, service, worker or agent without invoking the
Ominis-OSINT CLI or the desktop workstation.

It provides:

- evidence-first username/profile verification against the shipped 5,110-source
  catalog or your own custom source templates, including PFP validation;
- email validation/classification and public metadata/registration resolution;
- local HTML page-evidence validation with no network I/O;
- stable `ominis.verification/1` result data with confirmed profiles,
  clusters, pivots, signals, reasons and forensic provenance;
- lifecycle events, progress callbacks and post-processing plugins;
- batch verification with bounded concurrency;
- proxies **off by default**.

## Install and import

From the repository checkout:

```python
from ominis_engine import verify_username
```

When installing the package distribution, `ominis_engine` is included alongside
`ominis_src`; no CLI entry point is required to use it.

## Quick start

```python
from ominis_engine import verify_username

result = verify_username("acme", timeout=10)
print(result.username)
print(len(result.profiles), "verified profile(s)")

for profile in result.profiles:
    print(profile.platform, profile.url, profile.signal, profile.detail)

data = result.to_dict()      # stable integration schema
print(data["schema"])        # ominis.verification/1
print(data["clusters"])
print(data["pivots"])
```

For async services:

```python
from ominis_engine import verify_username_async

result = await verify_username_async("acme", timeout=10)
```

By default the catalog lane is used. Pass `web_search=True` to run the live
DuckDuckGo/Bing search pipeline and inspect result pages as well.

## Custom sources

Use `Source` objects when your tool has its own platform list. Each source is a
profile URL template containing `{u}` or `{username}`:

```python
from ominis_engine import Source, VerificationEngine

engine = VerificationEngine(timeout=10, concurrency=16)
result = engine.verify_username(
    "acme",
    sources=[
        Source("Example", "https://example.org/@{u}", category="social"),
        Source("Internal directory", "https://directory.example/user/{username}",
               category="internal", reliable=True),
    ],
)
```

A plain list of URL template strings is accepted too:

```python
engine.verify_username("acme", platforms=["https://example.org/@{u}"])
```

Custom sources use the same validation brain as the catalog: soft-404s, login
and search walls, app shells, placeholder pages, metadata-only echoes, raw JSON
echoes and other false positives are rejected before a profile is confirmed.

## Batch verification

```python
engine = VerificationEngine(concurrency=32, timeout=10)
results = engine.verify_usernames(
    ["alice", "bob", "carol"],
    batch_concurrency=2,
    sources=[Source("Example", "https://example.org/@{u}")],
)
```

Module-level helpers `verify_usernames(...)`, `verify_username_async(...)` and
`verify_username(...)` accept the same options.

## Events, progress and plugins

```python
events = []

def on_event(event):
    # verify.start, hit, verify.complete, verify.error
    events.append(event)

def plugin(result):
    # Runs after correlation; returned dict(s) go into plugin_findings.
    return {"profile_count": len(result.profiles)}

engine = VerificationEngine(on_event=on_event, plugins=[plugin])
result = engine.verify_username(
    "acme",
    sources=[Source("Example", "https://example.org/@{u}")],
    emit_hits=True,
)
```

A `progress` callback can be passed per call to receive each checked `Hit`
(including rejections, blocks and errors). Callback and plugin exceptions are
isolated and never abort a verification run.

## Inspect HTML without network I/O

If your tool already fetched a page, run the same validation locally:

```python
from ominis_engine import inspect_html

evidence = inspect_html(
    html,
    "acme",
    url="https://example.org/acme",
    status=200,
    final_url="https://example.org/acme",
)
print(evidence["signal"], evidence["detail"])
```

`validate_html` is an alias. The returned dict includes:

- `signal`, `detail`, `error`, `status`, `url`, `final_url`;
- platform/category/handle guesses;
- extracted identity fields (`display_name`, `bio`, `avatar_url`, `user_id`,
  `verified`, `followers`, `following`, `join_date`, `location`,
  `external_links`, `emails`, `social_handles`, `jsonld`);
- forensic provenance (`fetched_at`, `content_sha256`).

## Email validation and registration discovery

```python
from ominis_engine import verify_email, verify_emails

report = verify_email("alice@example.com", timeout=10)
print(report.to_dict())       # valid, kind, flags, MX/provider, platform links

reports = verify_emails(
    ["alice@example.com", "admin@gmail.com"],
    check_probes=True,        # GitHub commit attribution + Proton keyserver
    check_gravatar=True,      # public Gravatar profile/links
    check_hibp=False,         # optional, needs hibp_api_key
)
```

Options include `check_dns`, `check_gravatar`, `check_probes`, `check_hibp`,
`hibp_api_key`, `registration_probes` (custom `EmailProbe` objects), `probes`
(custom link callbacks), `timeout` and `transport`.  Custom email probes can
be built with `ominis_src.email_probes.EmailProbe` and return a dict with
`exists`, `status`, `rate_limit`, `details`, `others` and `links`.

The CLI supports `ominis email a@example.com b@example.com` and the
standalone `ominis search --email a@example.com` form (no query or web search
required); both support multiple addresses and report writing.

## Correlation and pivots standalone

```python
from ominis_engine import build_clusters, suggest_pivots

clusters = build_clusters(profile_rows)
pivots = suggest_pivots(profile_rows, searched_username="acme")
```

Both functions are deterministic and make no network requests.

## Result schema

`result.to_dict()` returns the integration schema `ominis.verification/1`:

```json
{
  "schema": "ominis.verification/1",
  "engine": "ominis-verification-engine",
  "username": "acme",
  "query": "acme",
  "started": "2026-12-16T00:00:00+00:00",
  "finished": "2026-12-16T00:00:05+00:00",
  "summary": {"found": 1, "checked": 42, "clusters": 0, "pivots": 3},
  "signal_counts": {"profile_match": 1, "weak_mention": 0, "not_found": 40, "blocked": 1, "error": 0},
  "detections": {},
  "profiles": [
    {
      "platform": "Example",
      "url": "https://example.org/acme",
      "handle": "acme",
      "signal": "profile_match",
      "match": "metadata",
      "detail": "Handle found in page title or og:title.",
      "confidence": 90,
      "status": 200,
      "matched": true,
      "display_name": "Acme Person",
      "bio": "Open source builder",
      "avatar_url": "https://cdn.example/acme.png",
      "has_pfp": true,
      "pfp_status": "present",
      "pfp_reason": "Verified PNG profile image (128x128).",
      "pfp_width": 128,
      "pfp_height": 128,
      "external_links": [],
      "emails": [],
      "social_handles": {},
      "fetched_at": "2026-12-16T00:00:04+00:00",
      "content_sha256": "<64-hex-sha256>"
    }
  ],
  "clusters": [],
  "pivots": [],
  "errors": [],
  "failures": [],
  "notes": [],
  "engines_queried": [],
  "plugin_findings": []
}
```

`result.to_dict(include_all=True)` additionally includes every checked row as
`hits`/`records`.

Convenience methods:

- `result.profiles` / `result.found` - confirmed `ProfileFinding` objects;
- `result.by_signal("profile_match")` - filter findings by signal;
- `result.map(fn)` - apply a callback to every finding;
- `result.to_json(include_all=False)` - JSON text;
- `result.write(out_dir, formats=("json", "md", "html"))` - standard Ominis
  report files via `ominis_src.username.write`.

## Framework integration examples

### HTTP endpoint (FastAPI-style)

```python
from fastapi import FastAPI
from pydantic import BaseModel
from ominis_engine import verify_username

app = FastAPI()

class VerifyRequest(BaseModel):
    username: str
    web_search: bool = False

@app.post("/verify/username")
def verify_endpoint(request: VerifyRequest):
    result = verify_username(request.username, timeout=10,
                             web_search=request.web_search)
    return result.to_dict()
```

### Worker / queue job

```python
def verification_job(username: str) -> dict:
    result = verify_username(username, timeout=15)
    if not result.profiles:
        return {"username": username, "found": False}
    return result.to_dict()
```

### Existing tool / custom source

```python
from ominis_engine import Source, VerificationEngine

engine = VerificationEngine(timeout=8, concurrency=16)
result = engine.verify_username(
    "acme",
    sources=[Source("Our platform", "https://platform.example/u/{u}")],
)
if result.profiles:
    profile = result.profiles[0]
    update_crm(profile.url, profile.display_name, profile.bio,
               profile.avatar_url, profile.detail)
```

## Error handling

- `InvalidUsernameError` - unsafe/empty username (inherits `ValueError`).
- `ConfigError` - invalid engine options or empty source list.
- Network errors per platform are captured as `error` signals/rows, never
  raised as exceptions for a single site.

## Privacy and lawful use

- Proxies are off by default.
- Environment proxy variables are ignored unless `use_env_proxy=True`.
- Only public profile pages are requested.
- You remain responsible for lawful use, site terms and respecting rate limits;
  tune `concurrency` and `timeout` for your infrastructure.

## Report writing

```python
paths = result.write("Results", ("json", "md", "html"))
```

Reports include signals, explanations, identity metadata, clusters, pivots and
forensic provenance. JSON reports can be imported into a local investigation
case with `ominis case add`.
