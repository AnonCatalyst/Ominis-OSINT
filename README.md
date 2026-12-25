# Ominis-OSINT: Identity Verification Engine

[![PyPI](https://img.shields.io/pypi/v/ominis-osint-suite.svg?v=1.6.3)](https://pypi.org/project/ominis-osint-suite/)
[![Tests](https://github.com/AnonCatalyst/Ominis-OSINT/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/AnonCatalyst/Ominis-OSINT/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Ominis-OSINT has evolved from its original "Web Hunter" form into a full
Identity Verification Engine.** It started as a helper for finding online
mentions of a query. Today it verifies usernames and profiles across 5,000+
sources, inspects the pages themselves as evidence, extracts structured profile
metadata, cross-checks results through a dual-engine live-search pipeline,
correlates findings in investigation cases, and integrates with StyxNet. It
still performs local web search, but web search is now one lane of a broader
verification engine.

MIT licensed. Maintained by [AnonCatalyst](https://github.com/AnonCatalyst) with
the [WinterGate Intelligence Collective](https://wintergate.org).

> **Use it on your own presence or with permission.** Ominis only reads public
> pages, but a search can still be intrusive. You are responsible for the law,
> the site's terms, and the people whose data you touch.

## The bar just moved

**Ominis-OSINT is not a template sweeper with a nicer UI. It is an Identity
Verification Engine built on one rule: HTTP 200 is a claim, not evidence.**

Brute-force username sweepers call any non-404 response a hit and leave you to
clean up the false positives. Holehe-era email checks force binary
"exists / not exists" answers even when a site rate-limits you or changes its
flow. Ominis rejects that model completely:

- **5,110 sources · 5,087 unique templates stress-swept live with synthetic
  handles -> 0 confirmed false positives after validation hardening.**
- **Five honest signals** on every checked row: `profile_match`, `weak_mention`,
  `not_found`, `blocked`, `error` - each with the evidence detail explaining
  why.
- **Every 200 must survive validation:** soft-404s, embedded missing state, SSR
  login walls (Xbox Cloud Gaming), search-results pages (BuiltWith), "No player
  found" hiscores (RuneScape), unregistered-member/MediaWiki shells, raw
  JSON/API echoes, metadata-only echoes, generic JSON route echoes, parked
  domains, app shells and placeholder avatars are rejected or downgraded.
- **PFP verification that cannot be fooled by placeholders:** default/generated/
  SVG detection plus pure-Python PNG/GIF/JPEG/WebP/BMP dimensions and remote
  verification once per URL; placeholders are never upgraded; 404, 403 and
  unknown are handled honestly.
- **Email verification without the guesswork:** syntax/IDN/type classification,
  typo suggestions, MX/mail-provider resolution, Gravatar linked accounts,
  read-only GitHub commit and Proton keyserver probes with `registered` /
  `not_registered` / `rate_limited` / `unknown`, optional HIBP and custom
  probes.
- **Evidence with provenance:** `fetched_at` + `content_sha256`, verified
  identity clusters and pivots, and reports in JSON/JSONL/CSV/Markdown/text/HTML.
- **Built to embed:** `ominis_engine` SDK - custom sources, sync/async, batch
  verification, events, plugins, local HTML inspection, email APIs and a stable
  `ominis.verification/1` schema.
- **Verified in public:** **615 tests passing**, **0 open CodeQL alerts**,
  security policy active, and the full methodology in The New Standard and
  TRUE OSINT.

> If your tool prints "found" because a server returned 200 - or "not found"
> because it hit a rate limit - you are not verifying anything. Ominis-OSINT is
> what replaces that model.

# 🔗 **Official WIC Support Server**

• **Need Help?** Get assistance with our tools and services.
• **Want Access?** Request your StyxNet token here.
• **Stay Updated:** Track our latest releases and operations.

**Join now**: __https://discord.gg/Rh2mzmMjMp__

## What's new in 1.6.3

- **WIC Account API key support for StyxNet.** `--styxnet-key`,
  `STYXNET_ACCESS_KEY`, `OMINIS_STYXNET_KEY` and the saved key file now accept
  either a legacy StyxNet key (`sgn_...`) or a WIC Account API key / login token
  (64 hexadecimal characters). The key kind is shown by `ominis doctor` without
  exposing the secret, and the workstation accepts both formats.
- **Upstream StyxNet v3.8.1 auth compatibility.** The StyxNet API accepts
  WIC Account keys through `Authorization: Bearer`, `X-API-Key` and
  `X-WIC-Token` (legacy `sgn_` keys continue to work) and advertises the auth
  methods and documentation URL on `/api/health` and `/api/status`.
- **Carries the 1.6.2 SPR hardening.** No other search, username, email or case
  engine behaviour changed.

## What's new in 1.6.2

A hardening and metadata release driven by the Software Passport Registry (SPR)
observations at baseline commit `020c634`. It addresses the reported
configuration, licensing/metadata and provenance findings. It does not claim
that SPR has verified the release; the registry is still **observed** and the
next SPR refresh is 2027-01-23. See
[Software Passport](docs/SOFTWARE_PASSPORT.md) for the full finding record.

- **No static API key configuration.** API keys and tokens are read at runtime
  only through the environment/config loader (`config.env_secret`,
  `Settings.from_env`, CLI flags). SerpBase key and endpoint are environment
  controlled (`SERPBASE_API_KEY`, optional `OMINIS_SERPBASE_ENDPOINT`); a new
  regression test rejects literal credential shapes in the shipped runtime
  tree.
- **Licence and packaging metadata.** `setup.py` now pins runtime, test and
  optional workstation dependencies to the tested versions, adds the MIT
  licence classifier and normalizes project URLs. Observed third-party licence
  metadata is documented in
  [THIRD_PARTY_LICENSES.md](docs/legal/THIRD_PARTY_LICENSES.md); incomplete or
  absent upstream metadata is recorded as such rather than guessed.
- **Release provenance steps.** The release workflow builds the distributions,
  runs `twine check`, emits a GitHub artifact build-provenance attestation for
  their digests and uploads the same artifacts for distribution. Provenance in
  SPR remains UNKNOWN until SPR re-observes a signed commit/attestation.
- **Docs and caveats.** Added the Software Passport record and this release
  notes. A missing finding is not proof of safety; missing evidence is never
  shown as safe, trusted or compliant.
- **Engine behaviour unchanged.** No search, username, email or case engine
  logic changed from 1.6.1.

## What's new in 1.6.1

- **Documentation and release metadata refresh.** README cleanup, PyPI badge
  cache-busting and updated package metadata. No engine behaviour changed from
  1.6.0.

## What's new in 1.6.0

- **Portable case evidence bundles.** `ominis case bundle <case> --out
  <case>.zip` packages `case.json`, the original imported JSON reports under
  `sources/NNNN.json` and a SHA-256/size manifest (`ominis.case-bundle/1`)
  without modifying the source files. Bundling refuses to overwrite the case
  or an imported report and fails if a report is missing or no longer matches
  the SHA-256 recorded at import.
- **Offline verification.** `ominis case verify <bundle>.zip` validates the
  manifest and schema, entry names and sizes, SHA-256 digests, the `case.json`
  source list, missing files and unexpected entries without extracting the
  archive, returning a nonzero exit code on failure.
- **Integrity hardening.** Bundle writes and case updates publish atomically,
  imported report paths are stored as absolute local paths for later
  portability, legacy relative paths still fall back to the case directory,
  reports stream in bounded chunks, and ZIP metadata is capped at 8 MiB
  (manifest), 64 MiB (`case.json`) and 512 MiB (per report). The unsigned
  manifest proves consistency, not who created the bundle.
- **Case workspace docs and tests.** README documents commands, legacy
  relative-path behaviour, limits and the unsigned-manifest caveat; offline
  tests cover portability, tampering, missing/unexpected entries, source
  cross-checks, limit enforcement, atomic publication, protected inputs,
  legacy paths and malformed archives.

### Fixed in 1.6.0

- Case-file writes and bundle exports now replace the target atomically, so
  concurrent readers see the previous complete file until publication and a
  failed export leaves an existing bundle intact.
- `case add` now records absolute report paths, and `case bundle` refuses
  destinations that would overwrite the case file or an imported report
  (including hardlinks).
- `case verify` returns concise failures instead of tracebacks for corrupt,
  missing, truncated or invalid bundles.

Full history: [CHANGELOG.md](docs/changelog/CHANGELOG.md).

## Free and standalone

Ominis is free, MIT-licensed, and fully usable without StyxNet.

- Local search and username checks need **no key and no account**.
- `--styxnet` is **optional** and off by default.
- StyxNet is an additional provider for users who have access; it is not a requirement for Ominis.
- If StyxNet is unavailable, Ominis falls back to its local engines.

## Capabilities

- **Result pages are read, not just snippets.** The default scan pass fetches
  the top results and records what each page itself proves: metadata,
  canonical URL, structured handle fields, redirect target, and visible text.
  Reports carry the HTTP status, final URL, signal, and detail per row, and
  profiles inherit that evidence. Turn it off with `--no-scan-pages`, and cap
  it with `--scan-limit`.
- **Environment proxies are opt-in.** `HTTP_PROXY`, `HTTPS_PROXY`, and
  `ALL_PROXY` are ignored unless `--use-env-proxy` is passed. A stale dead
  proxy cannot empty every engine. Explicit `--proxy`/`--proxy-file` pools
  still work, and a failed proxy still fails instead of falling back.
- **Raw output is allowed.** `--format none` prints results and writes no
  report files. The workstation has a matching "Save report files" switch.
- **Optional StyxNet search.** `--styxnet` sends the query to WinterGate's
  engine pool; local DuckDuckGo/Bing remain the fallback.
- **Deep detection.** A curated platform registry runs first, then the original
  wide `social_platforms.json` table (still shipped), then generic
  Discourse/Fediverse/forum rules. False positives from substrings, reserved
  words, and canonical links are rejected.
- **Real filters.** Language, country, and date ranges are passed to each
  engine instead of being accepted and ignored.
- **Reports in five formats.** `txt`, `json`, `csv`, `md`, and self-contained `html`, with file names
  that are safe for any query. Or no files at all.
- **A real CLI and a real desktop app.** Scriptable subcommands, exit codes,
  and a `doctor` check, plus a native Qt workstation on Windows.

## WIC integration — StyxNet

StyxNet, the WinterGate Intelligence Collective's OSINT platform, uses Ominis page-inspection primitives as a downstream validation layer for profile-like search results. It applies the same page-reading approach to confirm handle linkage, classify results as Confirmed, Linkage-confirmed, or Unverified, and prioritise stronger evidence.

This is a downstream integration note; it does not change Ominis' standalone CLI or workstation behaviour. Ominis 1.6.3 treats StyxNet as the upstream search/auth API and accepts both legacy `sgn_` StyxNet keys and WIC Account API keys / login tokens (64 hex characters). StyxNet API v3.8.1 accepts those WIC keys through `Authorization: Bearer`, `X-API-Key` or `X-WIC-Token`.

- StyxNet documentation: https://github.com/WinterGate-IC/StyxNet
- Integration notes: [docs/STYXNET_INTEGRATION.md](docs/STYXNET_INTEGRATION.md)

### See it run

Every image below comes from a real run on Windows, generated from the JSON
reports in [`docs/captures`](docs/captures). There is no mocked data.

| | |
|---|---|
| [![Doctor](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/screenshots/01-doctor.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/screenshots/01-doctor.png) | [![Local search](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/screenshots/02-local-search.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/screenshots/02-local-search.png) |
| [![Username search](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/screenshots/03-username-search.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/screenshots/03-username-search.png) | [![StyxNet](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/screenshots/04-styxnet.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/screenshots/04-styxnet.png) |

Full gallery: [`docs/screenshots/index.html`](docs/screenshots/index.html).
How each capture was produced: [`docs/captures/README.md`](docs/captures/README.md).

## Ominis Investigation Workstation (Windows)

A separate desktop product for Windows: a native **Qt window application**, not
a browser page and not an embedded web view. It wraps the same engine in one
desk for identity verification, web search, live username verification
across 5,110 sources, profile metadata inspection, and StyxNet.

- Latest workstation: **1.1.0** (bundles engine 1.5.5) · Current engine: **1.6.3**
- Installer: [`Ominis-Workstation-1.1.0-win64-setup.exe`](https://github.com/AnonCatalyst/Ominis-OSINT/releases/tag/workstation-v1.1.0)
- Portable: [`Ominis-Workstation-1.1.0-win64.zip`](https://github.com/AnonCatalyst/Ominis-OSINT/releases/tag/workstation-v1.1.0)
- Guide and detection-signal table: [`docs/workstation/README.md`](docs/workstation/README.md)

| | |
|---|---|
| [![Workstation overview](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/workstation/screenshots/01-overview.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/workstation/screenshots/01-overview.png) | [![Detection signals](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/workstation/screenshots/06-username-checks.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/workstation/screenshots/06-username-checks.png) |

The workstation build is unsigned and no signing is claimed. It is a separate
release from the command line suite; installing one does not install the other.

## Install

```sh
git clone https://github.com/AnonCatalyst/Ominis-OSINT
cd Ominis-OSINT
python -m pip install --require-hashes -r requirements.txt
```

Install the released package from PyPI:

```sh
python -m pip install ominis-osint-suite
```

The old `Ominis-OSINT` name on PyPI is still the 2024 `0.4.8` build and is no
longer updated. Prefer `ominis-osint-suite`, the checkout above, or a release
archive.

Python 3.11.5 or newer is required (Python 3.10 is end-of-life and has no
fixed `soupsieve` release).

## Use

### Search

```sh
python ominis.py search "acme corp" --country US --lang en --max-results 40
```

Results are written to `Results/` (override with `--out`). Choose formats with
`--format txt,json,csv,md,html,jsonl (or ll)`. Use `--format none` to print results in the
terminal and write no files.

By default Ominis reads the top 10 result pages and stores what each page
proves: HTTP status, final URL, signal (metadata, canonical, structured,
redirect, body, or url), and a plain-language detail. Adjust the pass with
`--scan-limit N` or turn it off with `--no-scan-pages`.

Filters:

```sh
python ominis.py search "acme corp" --since 2025-01-01 --until 2025-12-31
```

Engines are `duckduckgo`, `bing`, and `serpbase`. The first two are scraped.
`serpbase` needs a key:

```sh
export SERPBASE_API_KEY=...            # PowerShell: $env:SERPBASE_API_KEY="..."
python ominis.py search "acme corp" --engine duckduckgo,serpbase
```

With a key, the Google leg is a JSON API call. Without one, the engine is
skipped with a clear message and the scraped engines still run. The API is
`POST https://api.serpbase.dev/google/search` with the key in `X-API-Key` and a
JSON body of `q`, `page`, `gl`, `hl`. Override the endpoint in
`ominis_src/config.py` if you use a compatible provider. Date filters are folded
into the query for this provider (`after:YYYY/MM/DD before:YYYY/MM/DD`), so the
other engines keep their native date parameters.

### Investigation case workspace

Create a local case, import reports, add notes, and export a merged investigation report:

```sh
python ominis.py case init cases/acme --name "Acme Investigation"
python ominis.py search "acme corp" --format json,html --case cases/acme
python ominis.py case add cases/acme Results/Acme-Corp.json
python ominis.py case note cases/acme --text "Review registrar and GitHub profile links"
python ominis.py case show cases/acme
python ominis.py case pivots cases/acme
python ominis.py case report cases/acme --format json,md,html --out cases/acme/exports
python ominis.py case export cases/acme
python ominis.py case bundle cases/acme --out cases/acme.zip
python ominis.py case verify cases/acme.zip
python ominis.py case list cases
python ominis.py case open cases/acme
```

Cases are stored locally (case.json) with source hashes, timeline events, and
merged records/profiles/entities for cross-run correlation.

The bundle is a portable ZIP containing `case.json`, the original imported
JSON reports under `sources/NNNN.json` and a manifest (`ominis.case-bundle/1`)
with SHA-256 and size for every file. Bundle creation fails if a source report
is missing or has changed since import, and refuses a destination that would
overwrite the case or a source report. `case verify` does not extract files; it
checks the bundle offline and returns a nonzero exit code if metadata is
invalid, a file is missing, changed or unexpected, or `case.json` does not
match the manifest source list. For older cases with relative report paths,
run the export from the original import directory. New imports record absolute
paths locally. The ZIP uses relative paths and includes the full reports and
notes. Its unsigned manifest checks consistency and cannot authenticate the
sender. Uncompressed limits are 8 MiB for the manifest, 64 MiB for the case
and 512 MiB per report.

### StyxNet search (optional)

`--styxnet` is the only StyxNet feature switch (pass `--no-styxnet` to override
`OMINIS_STYXNET`). It sends the query to WinterGate's StyxNet service, which
searches its own engine pool, and writes the same report shape. Nothing else in
Ominis contacts StyxNet.

```sh
python ominis.py search "acme corp" --styxnet --max-results 20
```

Access is free during the preview but needs a key. **Join the WinterGate
Discord at <https://discord.gg/tu5CynxjZq> and request StyxNet access** from
AnonCatalyst there; keys are issued by hand. A WIC Account API key / login token
(64 hex characters) works as well, and the upstream StyxNet API accepts both
forms. Access is free for now and will stay free for a while as the user base
grows.

Resolve a key in this order (either `sgn_...` or a 64-character WIC Account key):

1. `--styxnet-key KEY`
2. `STYXNET_ACCESS_KEY` in the environment
3. `OMINIS_STYXNET_KEY` in the environment
4. `~/.config/ominis/styxnet-key.txt`
   (`%USERPROFILE%\.config\ominis\styxnet-key.txt` on Windows)
5. `%APPDATA%\ominis\styxnet-key.txt` when the first file is absent

Request a key at <https://discord.gg/tu5CynxjZq>. The service is described at
<https://wintergate.org/styxnet/>. The key is never printed or written to a
report; environment and file loading both mask it in output.

`--styxnet-engines N` (default 35, maximum 200) caps one request, and
`--styxnet-scopes` takes a comma-separated subset of `surface`, `onion`, and
`deep` (default all three).

StyxNet is shared, so the client enforces courtesy limits for every terminal
on the machine: one search at a time, at least 10 seconds apart, 20 per rolling
hour, and 100 per rolling day. The counters live under `~/.config/ominis/`
and cannot be raised from the CLI. If StyxNet is rate limited, rejects the key,
or errors, Ominis prints the reason and falls back to the local engines rather
than returning nothing.

### Username search

```sh
python ominis.py username acme --format txt,json,md
python ominis.py search acme --usr                # username-only, query as handle
python ominis.py search acme --usr alice          # username-only, explicit handle
python ominis.py search "acme corp" --web         # web search only
python ominis.py search "acme corp" --web --usr   # both lanes
python ominis.py username acme --case mycase      # import into a case workspace
python ominis.py verify acme --reliable-only      # fast curated verification
python ominis.py verify acme --category dev       # filter catalog by category
python ominis.py verify acme --platform github    # filter by name/host
python ominis.py username acme --max-pages 5      # cap inspected result pages
```

`--username` is an alias for `--usr` and `--verify` on `search`; the username
flag is optional-value: leave it bare to use the input query, or pass a handle
after it. `username`/`--usr`/`--verify` runs username-only unless `--web` is
also given. `--web` alone runs only the web search lane. Source filters
`--platform`, `--category`, `--reliable-only` and `--max-pages` work with the
username subcommands and with `search --usr`.

The default source surface is the shipped `ominis_src/platform_catalog.json`
(5,110 platform sources, 4,900+ unique URL templates imported from the StyxNet
`platform_db` surface, custom and deep lists) merged with any legacy templates
from `ominis_src/urls.txt`. `--urls FILE` points at your own one-URL-per-line
list. Checks run concurrently (default 32), each with its own timeout, rotated
browser headers, and bounded retry on 403/429/503. `--all` prints and records
non-matches too.

The live pipeline queries DuckDuckGo and Bing concurrently (StyxNet first when
`--styxnet` is requested, falling back to local engines on failure),
deduplicates normalized URLs for that run only, fetches the top result pages
(default 10) and records page evidence: HTTP status, final URL, metadata,
canonical link, JSON-LD, handle, display name, bio, avatar, user ID, verified
flag, followers/following, location, external links, emails and social
handles. Every row carries a signal (`profile_match`, `weak_mention`,
`not_found`, `blocked`, `error`) and a detail explaining it. Snippets are not
evidence; only fetched pages count. Proxies remain off by default; explicit
`--proxy`/`--proxy-file` pools, `--use-env-proxy`, or the Python
`auto_proxies=True` option enable the proxy manager, which validates proxies
(TCP + live HTTP), prefers SOCKS5, rotates per request and logs only the proxy
class.

### Platform detection

Search reports classify result URLs in this order:

1. A curated registry of common profile shapes (GitHub, X, Reddit, Mastodon,
   forums, and so on), with category and confidence.
2. The original wide table in `ominis_src/social_platforms.json`, matched on
   an anchored host and the full path, so `github.com/features` is not a
   profile.
3. Generic Discourse, Fediverse, and forum rules.

Reserved words (`about`, `login`, `search`, `features`, `settings`, …),
substring matches, and links that only appear in a canonical tag do not count
as profiles. Both original data files, `social_platforms.json` and `urls.txt`,
remain part of the package.

### Proxies (opt-in)

```sh
python ominis.py proxy harvest --limit 50
python ominis.py search "acme corp" --proxy-file config/valid_proxies.txt
```

`proxy harvest` downloads candidates, validates them, and writes the working
pool. Nothing else in Ominis calls it. You can also pass endpoints directly:

```sh
python ominis.py search "acme corp" --proxy 127.0.0.1:8080 --proxy socks5://127.0.0.1:1080
```

Bare `host:port` entries are HTTP proxies. `http://`, `https://`, `socks5://`,
and `socks5h://` URLs are accepted, including authenticated forms. Credentials
are redacted from console output and error logs. An explicit pool is never
silently bypassed: if every proxy fails, the request fails.

Environment proxies are different: Ominis ignores `HTTP_PROXY`, `HTTPS_PROXY`,
and `ALL_PROXY` unless you pass `--use-env-proxy`. This is deliberate. A dead
proxy variable inherited from another tool used to make every search return
zero results with no clear error. The workstation has the same two controls,
and its environment check tests the direct route.

TLS verification is on. For a private CA set `SSL_CERT_FILE` (honoured
explicitly even though proxy environment variables are ignored).
`--no-verify` exists for debugging and is not recommended.

### Guided mode

`python ominis.py` with no arguments walks through a search and offers a
username check at the end. Every prompt has a default; proxies default to off.

### Health check

```sh
python ominis.py doctor
```

## Try it from GitHub Actions

The **Ominis demo** workflow runs a search or username check on GitHub's
runners and uploads the report as an artifact. No clone, no install:

1. Open **Actions → Ominis demo → Run workflow**.
2. Pick `search`, `username`, or `both`, and fill in the query.
3. Download `ominis-results` when it finishes.

It uses `contents: read`, passes inputs through environment variables rather
than interpolating them into shell code, and does not use sudo or Tor.

## Configuration

| Variable | Meaning | Default |
| --- | --- | --- |
| `OMINIS_ENGINES` | comma-separated engine list | `duckduckgo,bing` |
| `OMINIS_LANGUAGE` | language code, e.g. `en` | none |
| `OMINIS_COUNTRY` | country code, e.g. `US` | none |
| `OMINIS_SINCE`, `OMINIS_UNTIL` | `YYYY-MM-DD` bounds | none |
| `OMINIS_MAX_RESULTS` | total results to keep | `50` |
| `OMINIS_PROXY_POOL` | comma-separated proxy endpoints | off |
| `SERPBASE_API_KEY` | optional results API key | none |
| `OMINIS_SERPBASE_ENDPOINT` | optional SerpBase-compatible endpoint override | SerpBase API |
| `STYXNET_ACCESS_KEY` | StyxNet `sgn_` key or WIC Account API key (64 hex); only used with `--styxnet` | none |
| `OMINIS_STYXNET` | set truthy to enable StyxNet | off |
| `OMINIS_STYXNET_KEY` | alternate StyxNet key variable | none |
| `OMINIS_STYXNET_ENDPOINT` | StyxNet API base URL | WinterGate |
| `OMINIS_STYXNET_ENGINES` | engines per StyxNet request | `35` |
| `OMINIS_STYXNET_SCOPES` | `surface,onion,deep` | all |
| `OMINIS_OUTPUT_DIR` | report directory | `Results` |
| `OMINIS_FORMATS` | `txt,json,csv,md` | `txt,json` |
| `OMINIS_TIMEOUT` | seconds per request | `15` |

Arguments win over environment variables. The tool never writes secrets to
disk. No API key is bundled with the package; keys are resolved at runtime from
the flags, environment variables or the documented StyxNet key file, and a
missing key stays empty.

## Output

| File | Contents |
| --- | --- |
| `Results/<query>.txt` | human-readable results and summary |
| `Results/<query>.json` | summary, results, profiles |
| `Results/<query>.csv` | one row per result |
| `Results/<query>.md` | Markdown brief |
| `Results/username-<name>.<ext>` | username matches and errors |

`<query>` is a slug: letters, digits, `.`, `-` and `_` only, at most 60
characters. `../../notes` becomes `notes`, so a query can never choose the
directory a report is written to.

## Software Passport

- [Software Passport record](docs/SOFTWARE_PASSPORT.md) - SPR registry entry
  `AnonCatalyst/Ominis-OSINT`, the 14 observed findings at baseline `020c634`,
  the 1.6.2 remediation status, next refresh 2027-01-23 and the limits of
  observed (not verified) evidence.
- [Third-party licence metadata](docs/legal/THIRD_PARTY_LICENSES.md) - licence
  metadata observed on PyPI for every pinned dependency, with incomplete fields
  recorded as missing rather than guessed.

SPR registry state is **observed**, not verified. Evidence items are recorded,
not verified; signature evidence remains absent until SPR observes it. A
missing finding is not proof of safety, and missing evidence is never shown as
safe, trusted or compliant.

## The New Standard and TRUE OSINT

- [About Ominis-OSINT](docs/about/README.md) - evergreen, version-independent
  overview of the project, principles, ecosystem and reusable descriptions.
- [The New Standard](docs/The%20New%20Standard/README.md) - why brute-force
  username enumerators are obsolete and how Ominis-OSINT is different.
- [Why Ominis-OSINT Is the New Standard](docs/The%20New%20Standard/WHY-OMINIS-IS-THE-NEW-STANDARD.md) -
  full comparison, false-positive analysis and pipeline detail.
- [TRUE OSINT](docs/TRUE%20OSINT/README.md) - what TRUE OSINT is and the new
  standard for username enumeration.
- [Signal Identification in OSINT](docs/TRUE%20OSINT/SIGNAL-IDENTIFICATION.md) -
  how Ominis turns raw page observations into classified, explained signals.
- [Verification Engine Integration Guide](docs/integration/README.md) -
  embedding the modular `ominis_engine` SDK in your own tools and services.
- [OSINT upstream sources](docs/OSINT_SOURCES.md) - OpenOSINT, OSINT
  Framework and awesome-osint references with the automated inventory refresh.

## Development

```sh
python -m pip install --require-hashes -r requirements-test.txt
python -m pytest -q
```

The suite is offline. Transport tests run against loopback proxies and locally
generated certificates; engine and report tests parse fixed fixtures. CI runs
the same command on Python 3.11 and 3.12. CodeQL runs through the
repository default setup, with dependency updates from
`.github/dependabot.yml`. Bots, Copilot setup and maintenance workflows are
documented in [docs/MAINTENANCE.md](docs/MAINTENANCE.md).

See [CONTRIBUTING.md](docs/legal/CONTRIBUTING.md) for setup, style, and pull-request
expectations, and [CODE_OF_CONDUCT.md](docs/legal/CODE_OF_CONDUCT.md) for community rules.

Layout:

```
ominis.py              entry point (delegates to ominis_src.cli)
ominis_engine/         embeddable Verification Engine SDK (modular integration)
ominis_src/
  cli.py               subcommands and arguments
  config.py            settings, environment, proxy files
  engines.py           DuckDuckGo, Bing, SerpBase, parsers
  search.py            orchestration, de-duplication, reports
  username.py          identity verification lane + 5,110-source catalog
  validation.py        shared false-positive validation brain
  pfp.py               profile-picture classification/verification
  email_intel.py       email validation/classification/metadata
  email_probes.py      read-only email registration probes
  page_inspector.py    live page-evidence inspection + metadata
  orchestrator.py      live search pipeline (dual-engine + inspection)
  correlate.py         identity clusters and pivot extraction
  report.py            safe file names and writers
  report_writer.py     structured pipeline reports
  platform_catalog.json  5,110-source platform catalog
  proxy_handler.py     opt-in harvesting and validation
  wizard.py            guided first run
  tools_handler.py     legacy scraping API (kept for compatibility)
  utils.py             mentions, profiles, forums
tests/                 offline test suite
docs/The New Standard/  why brute-force enumerators are obsolete
docs/TRUE OSINT/        TRUE OSINT practice standard + signal identification
```

## Security

- Reports are plain text; do not paste them into public issues if they contain
  personal data.
- Proxy endpoints are untrusted input. The parser rejects malformed entries and
  never logs credentials.
- Please report vulnerabilities privately: see [SECURITY.md](docs/legal/SECURITY.md) or use
  the repository's Security tab. Never open a public issue with a live key.
- No API key, token or proxy credential is written to disk by the tool.

## Licence

MIT. See [LICENSE](LICENSE). The release workflow emits GitHub artifact
provenance attestations for the Python distributions produced there; see
[CODE_SIGNING.md](docs/legal/CODE_SIGNING.md) for the SHA-256 verification steps,
attestation scope and why there is no self-signed Windows certificate. A
registry provenance status remains UNKNOWN until independently observed. The
WinterGate names and logos are covered by
[TRADEMARKS.md](docs/legal/TRADEMARKS.md), not by the MIT licence.
