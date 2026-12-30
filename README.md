# Ominis-OSINT: Identity Verification Engine

[![PyPI](https://img.shields.io/pypi/v/ominis-osint-suite.svg?v=1.7.2)](https://pypi.org/project/ominis-osint-suite/)
[![Tests](https://github.com/AnonCatalyst/Ominis-OSINT/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/AnonCatalyst/Ominis-OSINT/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Listed on OSINTtools.io](https://osinttools.io/badges/listed-on-osinttools.svg)](https://osinttools.io/tools/ominis-osint/?ref=badge)

**Ominis-OSINT has evolved from its original "Web Hunter" form into a full
Identity Verification Engine.** It started as a helper for finding online
mentions of a query. Today it verifies usernames and profiles across 12,500+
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

## Design approach

Ominis-OSINT adds page-level checks to public-source lookups. It treats an
HTTP 200 response as a claim to inspect rather than proof of an account, and
records whether a result was matched, only weakly mentioned, not found,
blocked or errored. Third-party sites change their markup, access controls and
anti-bot behaviour frequently; signals describe the inspected response at
fetch time and are not a guarantee about an account or a person.

- **Platform catalog:** the shipped catalog lists 12,500 sources:
  5,110 from the StyxNet-derived catalog plus 7,390 entries that passed the
  evidence-first validation of the 25 December 2026 Maigret database
  ([study](docs/approach/audits/maigret-2026-12/MAIGRET-VALIDATION-STUDY.md), [PDF](docs/approach/audits/maigret-2026-12/MAIGRET-VALIDATION-STUDY.pdf),
  [data and negative dataset](docs/approach/audits/maigret-2026-12/README.md)). Availability,
  markup and validation outcomes vary by site and change over time. Validation
  rules and regression tests are development checks, not a warranty of zero
  false positives.
- **Coverage is not verification.** The same audit ran every testable entry of
  the 30,130-entry Maigret snapshot through the two-handle evidence-first
  protocol: 7,825 of 29,484 testable entries were accepted
  (26.5%; 7,559 primary + 266 after
  multi-username rescue), 7,390 new templates were merged, and the rest are
  published with their discard reasons plus a separate negative dataset.
- **Five result states:** `profile_match`, `weak_mention`, `not_found`,
  `blocked`, `error`, each with a detail explaining why.
- **Page checks:** soft-404s, embedded missing state, login/search walls,
  CAPTCHA/rate-limit pages, app shells, parked domains, raw JSON/API echoes,
  metadata-only echoes and placeholder avatars are rejected or downgraded by
  the shared validation layer.
- **Profile pictures:** checks flag common default/generated/SVG placeholders
  and read image dimensions/bytes; ambiguous or missing images remain
  unclassified rather than being promoted.
- **Email checks:** syntax/type classification, typo suggestions, MX/mail
  provider lookup, optional Gravatar, optional HIBP and read-only probes with
  explicit `registered` / `not_registered` / `rate_limited` / `unknown` states.
- **Evidence and provenance:** inspected pages can carry `fetched_at` and
  `content_sha256`; reports are available in JSON, JSONL, CSV, Markdown, text
  and self-contained HTML.
- **Embeddable SDK and case workspace:** `ominis_engine` exposes the pipeline
  as a Python SDK; `ominis case` stores local case notes, sources and exports.
- **Repository checks:** the project includes an offline test suite and GitHub
  Actions workflows. See the Actions and Security tabs for current results;
  release-specific checks are recorded in the changelog and release notes.

> If a tool prints "found" solely because a server returned 200 - or "not found"
> because it hit a rate limit - the result should be treated as an observation
> to check. Ominis records the observed response and labels uncertainty.

## Official WIC Support Server

- **Need help?** Ask in the WinterGate Discord.
- **Want StyxNet access?** Request a key there.
- **Stay updated?** Follow releases and announcements.

**Join:** <https://discord.gg/Rh2mzmMjMp>

## Free and standalone

Ominis is free, MIT-licensed, and usable without StyxNet.

- Local search and username checks need **no key and no account**.
- `--styxnet` is **optional** and off by default.
- StyxNet is an additional provider for users who have access; it is not a requirement for Ominis.
- If StyxNet is unavailable, Ominis falls back to its local engines.

## Capabilities

- **Result pages are read, not just snippets.** The default scan pass fetches
  the top results and records what each page shows: metadata,
  canonical URL, structured handle fields, redirect target, and visible text.
  Reports carry the HTTP status, final URL, signal, and detail per row, and
  profiles inherit that evidence. Turn it off with `--no-scan-pages`, and cap
  it with `--scan-limit`.
- **Environment proxies are opt-in.** `HTTP_PROXY`, `HTTPS_PROXY`, and
  `ALL_PROXY` are ignored unless `--use-env-proxy` is passed. A stale dead
  proxy is not used to silently override the direct route. Explicit `--proxy`/`--proxy-file` pools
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

### Help menu at a glance

<p align="center">
  <a href="https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/screenshots/help-menu-styled.png">
    <img src="https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/screenshots/help-menu-styled.png" alt="Ominis-OSINT help menu overview" width="800">
  </a>
</p>

A styled overview of the real `ominis --help` output. Raw terminal captures
and the plain-text transcript are in
[`docs/HELP_MENU.md`](docs/HELP_MENU.md).

## WIC integration — StyxNet

StyxNet, the WinterGate Intelligence Collective's OSINT platform, uses Ominis page-inspection primitives as a downstream validation layer for profile-like search results. It applies the same page-reading approach to confirm handle linkage, classify results as Confirmed, Linkage-confirmed, or Unverified, and prioritise stronger evidence.

This is a downstream integration note; it does not change Ominis' standalone CLI or workstation behaviour. Ominis 1.7.2 treats StyxNet as the upstream search/auth API and accepts both legacy `sgn_` StyxNet keys and WIC Account API keys / login tokens (64 hex characters). StyxNet API v3.9.0 accepts those WIC keys through `Authorization: Bearer`, `X-API-Key` or `X-WIC-Token` and exposes Ominis two-handle precision (`/api/precision/verify`). Ominis 1.7.0 consumes StyxNet `/api/search/stream` events for live progress, ETA, results and candidate profiles, with automatic fallback to the blocking `/api/search` endpoint on legacy servers.

- StyxNet documentation: https://github.com/WinterGate-IC/StyxNet
- Integration notes: [docs/STYXNET_INTEGRATION.md](docs/STYXNET_INTEGRATION.md)

### See it run

Two stages of a live **Ominis-OSINT CLI** run in Windows Terminal. In stage 1
the username sweep is still running and checks/results are streaming in; in
stage 2 the run has completed with match totals, detection signals,
identifiers, lead strength, identity clusters, suggested pivots and the written
report files. See [`docs/captures`](docs/captures) for how the capture was
produced. The desktop app screenshots are in the InsightHub section below.

<p align="center">
  <a href="https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/screenshots/live-run-stage1.png">
    <img src="https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/screenshots/live-run-stage1.png" alt="Ominis-OSINT CLI live run - stage 1: checks and found profiles streaming in while the run is still active" width="900">
  </a><br>
  <sub><b>Stage 1 - live run in progress:</b> platform checks and found profiles stream into the terminal while the sweep is still running.</sub>
</p>

<p align="center">
  <a href="https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/screenshots/live-run-stage2.png">
    <img src="https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/screenshots/live-run-stage2.png" alt="Ominis-OSINT CLI live run - stage 2: completed run with summary, signals, clusters, pivots and written reports" width="900">
  </a><br>
  <sub><b>Stage 2 - completed run:</b> totals, detection signals, identifiers, lead strength, clusters, pivots and the written txt/json/md reports.</sub>
</p>

Full gallery: [`docs/screenshots/index.html`](docs/screenshots/index.html).
How each capture was produced: [`docs/captures/README.md`](docs/captures/README.md).

## InsightHub (Windows)

**InsightHub** (formerly Ominis Investigation Workstation) is a separate
desktop product for Windows: a native **Qt window application**, not a browser
page and not an embedded web view. It wraps the same engine in one desk for
identity verification, web search, live username verification across 12,500
sources, profile metadata inspection, StyxNet streaming, local case management
(with attached documents and case bundles), a Maltego-style visual entity
graph, an offline Documentation center and a Documenter station with document
bundles.

- Latest InsightHub: **1.3.1** (bundles engine 1.7.2) · Current engine: **1.7.2**
- Installer: [`InsightHub-Workstation-1.3.1-win64-setup.exe`](https://github.com/AnonCatalyst/Ominis-OSINT/releases/tag/insighthub-v1.3.1)
- Portable: [`InsightHub-Workstation-1.3.1-win64.zip`](https://github.com/AnonCatalyst/Ominis-OSINT/releases/tag/insighthub-v1.3.1)
- Guide and detection-signal table: [`docs/workstation/README.md`](docs/workstation/README.md)
- Updates: **Help > Check for updates...** in the app downloads the next
  release, verifies its SHA-256 when published and lets you restart
  InsightHub to apply it.

| | |
|---|---|
| [![InsightHub overview](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/workstation/screenshots/01-overview.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/workstation/screenshots/01-overview.png) | [![InsightHub cases workspace](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/workstation/screenshots/02-cases.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/workstation/screenshots/02-cases.png) |
| [![InsightHub case graph](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/workstation/screenshots/03-graph.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/workstation/screenshots/03-graph.png) | [![InsightHub results](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/workstation/screenshots/04-results.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/workstation/screenshots/04-results.png) |
| [![InsightHub profiles](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/workstation/screenshots/05-profiles.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/workstation/screenshots/05-profiles.png) | [![InsightHub live StyxNet stream](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/workstation/screenshots/06-styxnet-live.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/workstation/screenshots/06-styxnet-live.png) |

The InsightHub build is unsigned and no signing is claimed. It is a separate
release from the command line suite; installing one does not install the other.
InsightHub keeps the existing dark WinterGate style with champagne-gold
accents, adds persistent Cases and Graph tabs, and ships with a new UmbraForge
crafted app icon.

**New pages in 1.3.x** - the in-app **Documentation** center, the
**Documenter** station (Document Archive, multi-tab editor and verified
document Bundles), attached case documents and the expanded Settings dialog:

| | |
|---|---|
| [![Documentation center](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/workstation/screenshots/07-documentation.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/workstation/screenshots/07-documentation.png) | [![Document Archive](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/workstation/screenshots/08-documenter-archive.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/workstation/screenshots/08-documenter-archive.png) |
| [![Documenter editor](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/workstation/screenshots/09-documenter-editor.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/workstation/screenshots/09-documenter-editor.png) | [![Document Bundles](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/workstation/screenshots/10-bundles.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/workstation/screenshots/10-bundles.png) |
| [![Settings](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/workstation/screenshots/11-settings.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/workstation/screenshots/11-settings.png) | [![Case documents](https://raw.githubusercontent.com/AnonCatalyst/Ominis-OSINT/main/docs/workstation/screenshots/12-cases-documents.png)](https://github.com/AnonCatalyst/Ominis-OSINT/blob/main/docs/workstation/screenshots/12-cases-documents.png) |

## Install

Two supported ways to install the CLI. Option 1 is the main installer
(recommended); option 2 is pip.

### Option 1 - main installer (recommended)

**Windows:** download `Ominis-OSINT-CLI-1.7.2-win64-setup.exe` from the
[latest release](https://github.com/AnonCatalyst/Ominis-OSINT/releases) and run
it. It is per-user (no administrator rights), locates and checks Python 3.11.5+,
creates an isolated environment in `%LOCALAPPDATA%\Programs\Ominis-OSINT\venv`,
installs the hash-pinned dependencies and bundled wheel, writes an
`ominis.cmd` launcher, adds `ominis` to your user PATH once (open a new
terminal afterwards) and uninstalls cleanly from **Settings > Apps**. From a
source checkout the same installer runs with:

```bat
install\install.bat
```

**Linux / macOS:** from a source checkout run:

```sh
./install/install.sh
```

It creates a virtual environment under `~/.local/share/ominis-osint/venv`
(override with `OMINIS_INSTALL_DIR`), installs the hash-pinned dependencies
and the bundled wheel (or the checkout itself), writes the `ominis` wrapper to
`~/.local/bin` (override with `OMINIS_BIN_DIR`) and prints the one-line PATH
export for your shell when that folder is not on PATH yet. On Debian/Ubuntu
install `python3-venv` first (`sudo apt install python3 python3-venv
python3-pip`). Uninstall with `./install/install.sh --uninstall`, or
`install\install.bat --uninstall` on Windows.

### Option 2 - pip

```sh
python -m pip install ominis-osint-suite
# or isolated:
pipx install ominis-osint-suite
```

For a source checkout with hash-pinned dependencies:

```sh
git clone https://github.com/AnonCatalyst/Ominis-OSINT
cd Ominis-OSINT
python -m pip install --require-hashes -r install/requirements.txt
```

The old `Ominis-OSINT` name on PyPI is still the 2024 `0.4.8` build and is no
longer updated. Prefer `ominis-osint-suite`, one of the installers above, or a
release archive.

Python 3.11.5 or newer is required (Python 3.10 is end-of-life and has no
fixed `soupsieve` release).

### Update automatically

Installed copies update themselves with `ominis --update` (short form
`ominis -up`, or `ominis update`): it compares the installed version with PyPI
and the GitHub release feed, then upgrades the environment with pip. InsightHub
checks for its own desktop releases from **Help > Check for updates...** and
offers to restart the app when you are ready to apply a downloaded update.

## Start here: onboarding

New here? Run `ominis doctor` first, then one of the quick-start commands below.
**The complete command and option reference lives in
[docs/COMMANDS.md](docs/COMMANDS.md) (machine-readable:
[docs/COMMANDS.csv](docs/COMMANDS.csv))** - this README stays an overview.

```sh
python ominis.py doctor
python ominis.py search "acme corp" --max-results 20
python ominis.py username acme --reliable-only
python ominis.py help search
```

Every command accepts `-h` / `--help` and prints the branded ASCII-art header
(plain header on Arch Linux; `OMINIS_PLAIN_HELP=1` forces plain output) with
author, version, motto and support links. `python ominis.py help <command>`
shows the same help directly.

### Common workflows

| Goal | Command | Full details |
| --- | --- | --- |
| Local web search | `python ominis.py search "acme corp" --country US --format txt,json,md` | [Search](docs/COMMANDS.md#ominis-search) |
| Username verification | `python ominis.py username acme --reliable-only` | [Username](docs/COMMANDS.md#ominis-username-aliases-usr-verify) |
| StyxNet search | `python ominis.py search "acme corp" --styxnet` | [StyxNet](docs/COMMANDS.md#styxnet-guide-and-troubleshooting) |
| StyxNet username lane | `python ominis.py verify acme --styxnet --styxnet-scopes surface` | [StyxNet](docs/COMMANDS.md#styxnet-guide-and-troubleshooting) |
| Email verification | `python ominis.py email alice@example.com` | [Email](docs/COMMANDS.md#ominis-email-alias-eml) |
| Case workspace | `python ominis.py case init cases/acme` | [Case](docs/COMMANDS.md#ominis-case) |
| Update automatically | `ominis --update` (short: `ominis -up`) | [Update](docs/COMMANDS.md#ominis-update) |
| Install, key and quota check | `python ominis.py doctor` | [Doctor](docs/COMMANDS.md#ominis-doctor) |
| Branded help | `python ominis.py --help` or `python ominis.py help <command>` | [Help](docs/COMMANDS.md#ominis-help) / [screenshots](docs/HELP_MENU.md) |

### Guided mode

`python ominis.py` with no arguments on an interactive terminal walks through a
search and offers a username check at the end. Every prompt has a default;
proxies default to off. Piped runs print the branded help instead.

### StyxNet (optional)

`--styxnet` is the only StyxNet switch. It is off by default and local search
works without a key. Keys (legacy `sgn_...` or 64-hex WIC Account API keys)
can be supplied via `--styxnet-key`, `STYXNET_ACCESS_KEY`,
`OMINIS_STYXNET_KEY`, `~/.config/ominis/styxnet-key.txt` or
`%APPDATA%\ominis\styxnet-key.txt`. Request access in the WinterGate Discord:
<https://discord.gg/Rh2mzmMjMp>. The client enforces courtesy limits per
machine (one search at a time, 10 seconds apart, 20/hour, 100/day), reports
service `Retry-After` limits, shows local quota in `ominis doctor`, and falls
back to local engines on failure. Full details and troubleshooting:
[docs/COMMANDS.md](docs/COMMANDS.md#styxnet-guide-and-troubleshooting) and
[docs/STYXNET_INTEGRATION.md](docs/STYXNET_INTEGRATION.md).

### Platform detection, proxies and TLS

- Search results classify URLs via a curated profile registry, then
  `social_platforms.json`, then generic Discourse/Fediverse/forum rules;
  reserved words, substring matches and canonical-only links are rejected.
- Proxies are **off by default**. `--proxy`/`--proxy-file` use explicit pools
  (not silently bypassed); environment proxies are ignored unless
  `--use-env-proxy` is passed. `proxy harvest` is opt-in.
- TLS verification is on; set `SSL_CERT_FILE` for a private CA. `--no-verify`
  exists for debugging only.

### Support

- Command reference: [docs/COMMANDS.md](docs/COMMANDS.md) | [CSV](docs/COMMANDS.csv)
- Help menu screenshots: [docs/HELP_MENU.md](docs/HELP_MENU.md)
- SBOM and licensing: [docs/SBOM.md](docs/SBOM.md) | [third-party licences](docs/legal/THIRD_PARTY_LICENSES.md)
- Community/support: <https://discord.gg/Rh2mzmMjMp>
- Issues: <https://github.com/AnonCatalyst/Ominis-OSINT/issues>
- Changelog: [docs/changelog/CHANGELOG.md](docs/changelog/CHANGELOG.md)
- Maigret 2026-12 validation study: [report](docs/approach/audits/maigret-2026-12/MAIGRET-VALIDATION-STUDY.md) | [PDF](docs/approach/audits/maigret-2026-12/MAIGRET-VALIDATION-STUDY.pdf) | [data + negative dataset](docs/approach/audits/maigret-2026-12/README.md)

## Try it from GitHub Actions

The **Ominis demo** workflow runs a search or username check on GitHub's
runners and uploads the report as an artifact. No clone, no install:

1. Open **Actions → Ominis demo → Run workflow**.
2. Pick `search`, `username`, or `both`, and fill in the query.
3. Download `ominis-results` when it finishes.

It uses `contents: read`, passes inputs through environment variables rather
than interpolating them into shell code, and does not use sudo or Tor.

## Configuration

Environment variables mirror CLI options and are listed with defaults in
[docs/COMMANDS.md](docs/COMMANDS.md#environment-variables): `OMINIS_ENGINES`,
`OMINIS_MAX_RESULTS`, `OMINIS_TIMEOUT`, `OMINIS_FORMATS`, `OMINIS_OUTPUT_DIR`,
`OMINIS_PROXY_POOL`, `SERPBASE_API_KEY`, `STYXNET_ACCESS_KEY` /
`OMINIS_STYXNET_KEY`, `OMINIS_STYXNET`, `OMINIS_STYXNET_ENDPOINT`,
`OMINIS_STYXNET_ENGINES`, `OMINIS_STYXNET_SCOPES` and `OMINIS_CASE`.
Arguments win over environment variables. Secrets are resolved at runtime only
and are not written to reports or printed.

## Output

| File | Contents |
| --- | --- |
| `Results/<query>.txt` | human-readable results and summary |
| `Results/<query>.json` | summary, results, profiles |
| `Results/<query>.csv` | one row per result |
| `Results/<query>.md` | Markdown brief |
| `Results/username-<name>.<ext>` | username matches and errors |

`<query>` is a slug: letters, digits, `.`, `-` and `_` only, at most 60
characters. `../../notes` becomes `notes`, so a query cannot choose the
directory a report is written to.

## Software Passport

- [Software Passport record](docs/SOFTWARE_PASSPORT.md) - SPR registry entry
  `AnonCatalyst/Ominis-OSINT`, the 14 observed findings at baseline `020c634`,
  the remediation status carried through 1.6.4, next refresh 2027-01-23 and the limits of
  observed (not verified) evidence.
- [SBOM reconciliation](docs/SBOM.md) - reproducible manifest-derived component
  counts (87 packages + 41 action refs = 128 at 1.6.5–1.7.2) and the 24/25/128 history.
- [Third-party licence metadata](docs/legal/THIRD_PARTY_LICENSES.md) - observed
  upstream licence metadata for every package component and workflow action
  reference, with classifier-only or missing PyPI fields recorded explicitly
  rather than guessed.

SPR registry state is **observed**, not verified. Evidence items are recorded,
not verified; signature evidence remains absent until SPR observes it. A
missing finding is not proof of safety, and missing evidence is never shown as
safe, trusted or compliant.

## Methodology and approach notes

- [About Ominis-OSINT](docs/about/README.md) - evergreen, version-independent
  overview of the project, principles, ecosystem and reusable descriptions.
- [Approach notes](docs/approach/README.md) - project notes on evidence-first
  username verification.
- [Why Ominis-OSINT uses this approach](docs/approach/WHY-EVIDENCE-FIRST.md) -
  comparison, false-positive discussion and pipeline detail (project position).
- [Evidence-First OSINT](docs/evidence-first-osint/README.md) - the project's
  methodology notes and guidelines for username checks.
- [Signal Identification in OSINT](docs/evidence-first-osint/SIGNAL-IDENTIFICATION.md) -
  how Ominis classifies and explains observed signals.
- [Verification Engine Integration Guide](docs/integration/README.md) -
  embedding the modular `ominis_engine` SDK in your own tools and services.
- [OSINT upstream sources](docs/OSINT_SOURCES.md) - OpenOSINT, OSINT
  Framework and awesome-osint references with the automated inventory refresh.

## Development

```sh
python -m pip install --require-hashes -r install/requirements-test.txt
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
  username.py          identity verification lane + 12,500-source catalog
  validation.py        shared false-positive validation brain
  pfp.py               profile-picture classification/verification
  email_intel.py       email validation/classification/metadata
  email_probes.py      read-only email registration probes
  page_inspector.py    live page-evidence inspection + metadata
  orchestrator.py      live search pipeline (dual-engine + inspection)
  correlate.py         identity clusters and pivot extraction
  report.py            safe file names and writers
  report_writer.py     structured pipeline reports
  platform_catalog.json  12,500-source platform catalog
  proxy_handler.py     opt-in harvesting and validation
  wizard.py            guided first run
  tools_handler.py     legacy scraping API (kept for compatibility)
  utils.py             mentions, profiles, forums
tests/                 offline test suite
docs/approach/           evidence-first positioning notes
docs/evidence-first-osint/  methodology notes + signal identification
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
