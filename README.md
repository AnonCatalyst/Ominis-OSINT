# Ominis-OSINT: Web Hunter 

[![PyPI](https://img.shields.io/pypi/v/ominis-osint-suite.svg)](https://pypi.org/project/ominis-osint-suite/)
[![Tests](https://github.com/AnonCatalyst/Ominis-OSINT/actions/workflows/tests.yml/badge.svg)](https://github.com/AnonCatalyst/Ominis-OSINT/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Discover online mentions of a query or username, and map the social profiles
and forums that surface with them. Ominis searches public web results, reports
what it finds, and gets out of the way.

MIT licensed. Maintained by [AnonCatalyst](https://github.com/AnonCatalyst) with
the [WinterGate Intelligence Collective](https://wintergate.org).

> **Use it on your own presence or with permission.** Ominis only reads public
> pages, but a search can still be intrusive. You are responsible for the law,
> the site's terms, and the people whose data you touch.

# 🔗 **Official WIC Support Server**

• **Need Help?** Get assistance with our tools and services.
• **Want Access?** Request your StyxNet token here.
• **Stay Updated:** Track our latest releases and operations.

**Join now**: __https://discord.gg/Rh2mzmMjMp__


## What's new in 1.5.2

- **`--usr` alias for `--username` with optional value.** `ominis search "acme" --usr`
  and `--username` check the input query as the username. Passing a value
  (`--usr acme`, `--username acme`) checks that username instead. `--web`
  runs the web lane alone; `--username`/`--usr` runs username-only unless
  `--web` is also given, and `ominis search "acme" --web --usr` runs both.
  `ominis usr acme` is accepted as a subcommand alias for `ominis username`.
- **Username live-search pipeline.** The username search is now a modular
  dual-engine pipeline adapted from the web search methodology:
  - `engine_queriers`: concurrent DuckDuckGo + Bing querying with per-engine
    parsers (redirect wrappers, pagination), StyxNet routed first when
    requested with fallback to local scraping, rotated browser headers, and
    per-engine rate limiting with exponential backoff on 429/503. Engine
    failures are logged and never abort the other engines.
  - `url_normalizer`: canonical URL normalization (lowercase scheme/host,
    tracking-parameter stripping, default ports, trailing slashes, sorted
    query parameters) and per-run deduplication keeping `source_engines`.
    No persistent URL index is written.
  - `page_inspector`: fetches the top N deduplicated pages (default 10) and
    extracts evidence directly from the page: HTTP status, final URL,
    metadata, canonical link, JSON-LD, handle, display name, bio, avatar,
    user ID, verified flag, follower/following counts, location, external
    links, emails, social handles, and a `signal` (`profile_match`,
    `weak_mention`, `not_found`, `blocked`, `error`) with a human-readable
    `detail`. Search snippets are never treated as evidence.
  - `proxy_manager`: opt-in proxy pool harvesting/validation (TCP connect +
    live HTTP check, dead/slow/blocked dropped, SOCKS5 preferred, per-request
    rotation, retry once on a different proxy, class-only run logs). Proxies
    remain off by default, as before.
  - `report_writer`: per-search txt/json/csv/md (plus html/jsonl) reports with
    a summary header (engines queried, raw results, deduplicated results,
    pages fetched, count by signal) and row-by-row evidence fields.
  - `orchestrator`: runs aggregation, deduplication, top-N inspection and
    returns the structured report; every component is independently testable.
- **5,000+ username sources from StyxNet.** The StyxNet `platform_db` surface,
  custom and deep platform lists are now shipped as `platform_catalog.json`
  and used by the username search (5,110 platform sources, 4,900+ unique URL
  templates). Profile checks also extract Maigret-style metadata (display
  name, bio, avatar, user ID, followers/following, location, external links,
  social handles, emails, JSON-LD).
- **Canonical URLs and hardened request layer for username checks.**
  Username template checks now send rotating browser headers, retry once on
  403/429/503, canonicalize final profile URLs, and deduplicate by canonical
  URL key. Every username report now includes full identity metadata.
- **Username reports work with cases and every output format.** `ominis
  username ... --case <case>` imports the username JSON report into the case
  workspace (timeline + entities), including `--format none` runs. HTML and
  JSONL outputs for username reports are now real HTML/JSONL (previously the
  text writer was used under those extensions).

### Fixed in 1.5.2

- `username --case` was accepted by the shared options but ignored; it now
  imports the report into the case workspace and extracts entities from
  username profile URLs/metadata.
- `username --format html,jsonl` wrote plain text under those extensions;
  proper HTML and JSONL writers are now implemented.
- Username `--concurrency` default raised to 32 for the 5,000+ source catalog.
- `ominis search --help` crashed on unescaped `%USERPROFILE%` placeholders in
  the `--styxnet-key` help text; help now renders for every command.
- `setup.py` package version was stale at 1.2.8; it now matches 1.5.2.
- Case report import uses the username report's `username`/`summary.query`
  for provenance instead of an empty query.

## Previous (1.5.1)

- **Investigation case workspace.** ominis case init/add/note/show/report/open/list
  manages local cases (case.json) with imported report sources, investigator
  notes, timeline events, and merged records/profiles/entities.
- **Multi-case workflow.** ominis case list <root> discovers cases; case open
  re-opens a case and updates last_opened_at.
- **Pivots & export.** case pivots suggests next search/username pivots from
  entities; case export writes a full case JSON (metadata + merged observations).
- **Search-to-case workflow.** ominis search ... --case <case> auto-imports
  the run's JSON report into a case for cross-run correlation.
- **Bug fixes.** search --case --format none now writes the needed JSON import
  file correctly; report JSON payload generation is unified.

## Previous (1.4.0)

- **Machine-readable diagnostics.** ominis doctor --json outputs structured
  install/health checks for automation and troubleshooting.
- **JSONL report export.** --format jsonl writes one JSON object per line
  (summary/results/profiles) for pipelines.
- **ll format alias.** --format all exports every supported report format
  in one run.
- **Report provenance metadata.** JSON reports include 	ool and
  	ool_version in summary.

## Previous (1.3.0)

- **HTML report export (CLI).** `--format html` writes a self-contained,
  shareable HTML report (summary cards, mentions, profiles, entities, detection
  signals, captures) with no external assets or scripts.
- **Full multi-format CLI reports.** Export results as `txt`, `json`, `csv`,
  `md`, or `html` (or `none` for console-only/raw runs) with safe file names.

## Previous (1.2.8)

- **Profile evidence merging fixed.** Known profiles from StyxNet now inherit
  page-scan evidence, verified status, and higher confidence from matching
  search records instead of keeping only the original lead.
- **Free and standalone clarified.** Ominis works without StyxNet. Local search
  and username checks need no key, no account, and no WinterGate service.
  `--styxnet` is optional and off by default.
- **StyxNet integration documented.** Added a downstream integration note for
  users who want to see how the WinterGate platform uses Ominis page inspection.
- **Internal cleanup.** Removed unused source imports and variables; no
  standalone behavior changed by that cleanup.

Full history: [CHANGELOG.md](CHANGELOG.md).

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

This is a downstream integration note; it does not change Ominis' standalone CLI or workstation behaviour.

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
desk for web search, username checks, and StyxNet, and it labels every profile
with the signal that detected it.

- Latest workstation: **1.0.7** · Current engine: **1.5.2**
- Installer: [`Ominis-Workstation-1.0.7-win64-setup.exe`](https://github.com/AnonCatalyst/Ominis-OSINT/releases/tag/workstation-v1.0.7)
- Portable: [`Ominis-Workstation-1.0.7-win64.zip`](https://github.com/AnonCatalyst/Ominis-OSINT/releases/tag/workstation-v1.0.7)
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
python -m pip install -r requirements.txt
```

Install the released package from PyPI:

```sh
python -m pip install ominis-osint-suite
```

The old `Ominis-OSINT` name on PyPI is still the 2024 `0.4.8` build and is no
longer updated. Prefer `ominis-osint-suite`, the checkout above, or a release
archive.

Python 3.10 or newer is required.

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

`sh
python ominis.py case init cases/acme --name "Acme Investigation"
python ominis.py search "acme corp" --format json,html --case cases/acme
python ominis.py case add cases/acme Results/Acme-Corp.json
python ominis.py case note cases/acme --text "Review registrar and GitHub profile links"
python ominis.py case show cases/acme
python ominis.py case pivots cases/acme
python ominis.py case report cases/acme --format json,md,html --out cases/acme/exports
python ominis.py case export cases/acme
python ominis.py case list cases
python ominis.py case open cases/acme
`

Cases are stored locally (case.json) with source hashes, timeline events, and
merged records/profiles/entities for cross-run correlation.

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
AnonCatalyst there; keys are issued by hand. Access is free for now and will
stay free for a while as the user base grows.

Resolve a key in this order:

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
```

`--username` is an alias for `--usr` on `search`; the username flag is
optional-value: leave it bare to use the input query, or pass a handle after
it. `username`/`--usr` runs username-only unless `--web` is also given.
`--web` alone runs only the web search lane.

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
| `STYXNET_ACCESS_KEY` | StyxNet key; only used with `--styxnet` | none |
| `OMINIS_STYXNET` | set truthy to enable StyxNet | off |
| `OMINIS_STYXNET_KEY` | alternate StyxNet key variable | none |
| `OMINIS_STYXNET_ENDPOINT` | StyxNet API base URL | WinterGate |
| `OMINIS_STYXNET_ENGINES` | engines per StyxNet request | `35` |
| `OMINIS_STYXNET_SCOPES` | `surface,onion,deep` | all |
| `OMINIS_OUTPUT_DIR` | report directory | `Results` |
| `OMINIS_FORMATS` | `txt,json,csv,md` | `txt,json` |
| `OMINIS_TIMEOUT` | seconds per request | `15` |

Arguments win over environment variables. The tool never writes secrets to
disk.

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

## Development

```sh
python -m pip install -r requirements-test.txt
python -m pytest -q
```

The suite is offline. Transport tests run against loopback proxies and locally
generated certificates; engine and report tests parse fixed fixtures. CI runs
the same command on Python 3.10, 3.11, and 3.12. CodeQL runs through the
repository default setup, with dependency updates from
`.github/dependabot.yml`.

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, style, and pull-request
expectations, and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) for community rules.

Layout:

```
ominis.py              entry point (delegates to ominis_src.cli)
ominis_src/
  cli.py               subcommands and arguments
  config.py            settings, environment, proxy files
  engines.py           DuckDuckGo, Bing, SerpBase, parsers
  search.py            orchestration, de-duplication, reports
  username.py          profile checks
  report.py            safe file names and writers
  proxy_handler.py     opt-in harvesting and validation
  wizard.py            guided first run
  tools_handler.py     legacy scraping API (kept for compatibility)
  utils.py             mentions, profiles, forums
tests/                 offline tests
```

## Security

- Reports are plain text; do not paste them into public issues if they contain
  personal data.
- Proxy endpoints are untrusted input. The parser rejects malformed entries and
  never logs credentials.
- Please report vulnerabilities privately: see [SECURITY.md](SECURITY.md) or use
  the repository's Security tab. Never open a public issue with a live key.
- No API key, token or proxy credential is written to disk by the tool.

## Licence

MIT. See [LICENSE](LICENSE). This release is not code-signed; see
[CODE_SIGNING.md](CODE_SIGNING.md) for the SHA-256 verification steps and why
there is no self-signed certificate. The WinterGate names and logos are covered
by [TRADEMARKS.md](TRADEMARKS.md), not by the MIT licence.
