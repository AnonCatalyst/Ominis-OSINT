# Ominis-OSINT: Identity Verification Engine

[![PyPI](https://img.shields.io/pypi/v/ominis-osint-suite.svg?v=1.6.4)](https://pypi.org/project/ominis-osint-suite/)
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
- **Verified in public:** **633 tests passing**, **0 open CodeQL alerts**,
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

## What's new in 1.6.4

### Help, branding and onboarding
- Original ASCII-art help banner with the Ominis/OSINT wordmark, author
  AnonCatalyst / WinterGate Intelligence Collective, version, motto and support
  links, printed above `-h`/`--help` for the top-level CLI and every command or
  subcommand, plus `ominis help [command]`.
- Help detects Arch Linux and shows a clean plain header instead of ASCII art
  there; `OMINIS_PLAIN_HELP=1` forces plain output anywhere and
  `OMINIS_ASCII_ART=1` forces the art when off Arch.
- New full command reference in [docs/COMMANDS.md](docs/COMMANDS.md) and
  machine-readable [docs/COMMANDS.csv](docs/COMMANDS.csv), with onboarding,
  exit codes, environment variables, StyxNet troubleshooting and examples.
  README slimmed to onboarding and direct links instead of a long command list.

### StyxNet fixes and features
- `username`/`usr`/`verify` now accept `--styxnet`, `--styxnet-key`,
  `--styxnet-engines`, `--styxnet-scopes` and `--max-results`; the username
  lane now forwards engines and scopes instead of silently ignoring them.
- `--styxnet` on `username` resolves the key from the flag/environment/key
  file with clear usage errors for missing or invalid keys and prints the
  StyxNet mode.
- StyxNet HTTP 429 now honours `Retry-After` with a typed rate-limit error and
  falls back to local engines; 5xx retry responses are closed; bad endpoints
  and client-construction errors are wrapped so fallback works; unknown scopes
  and bad endpoints are rejected by config validation.
- Corrupt or partial local state (`requests: null`, non-numeric/non-finite
  entries, broken lease) is tolerated; lock/state-write failures are wrapped
  as `StyxNetError`; key files tolerate BOM, comments, matching quotes and
  `STYXNET_ACCESS_KEY=...` / `export ...` lines.
- `ominis doctor` now shows the StyxNet endpoint and local courtesy quota
  (hourly/daily usage, cooldown, lease) and marks an invalid key format as a
  failed check without exposing the key.
- Corrected the WinterGate Discord invite to
  <https://discord.gg/Rh2mzmMjMp> across the CLI, workstation, docs and README.

### Everything added since 1.6.3 (carried into 1.6.4)
- Hash-pinned dependency locks generated from `requirements*.in` with `uv`
  (runtime, test, workstation, build, pip-audit, fuzz) and `--require-hashes`
  on every CI/install pip command; `Dockerfile` base image pinned by digest.
- Renovate moved to the `pip-compile` manager over six lock files (uv header
  commands) with vulnerability-alert read access; Dependency Dashboard #141
  detects all `.in` inputs with no repository problems.
- Minimum Python raised to 3.11.5 to resolve the published `soupsieve` parser
  advisories (`soupsieve==4.1.6`, `validators==0.36.0`); Python 3.10 removed
  from CI and branch-protection checks.
- Added Atheris fuzz target (`fuzz/fuzz_parsers.py`), ClusterFuzzLite config
  (`.clusterfuzzlite/`) and `fuzz.yml` smoke run; added Hadolint Dockerfile
  static analysis (`hadolint.yml`).
- OpenSSF Scorecard remediation: 0 open code-scanning alerts (41 fixed; 3
  structural alerts dismissed with documented rationale: Branch-Protection
  score 8/10 with solo-maintainer admin bypass, Code-Review solo-maintainer
  limitation, CII-Best-Practices no badge claimed). Branch protection now
  requires strict checks, linear history, conversation resolution, code-owner
  review, stale-review dismissal and last-push approval.
- Expanded docs (`MAINTENANCE.md`, `CHANGELOG.md`, `CONTRIBUTING.md`,
  `SECURITY.md`, `THIRD_PARTY_LICENSES.md`, `docs/COMMANDS.*`) and release
  metadata; SPR remains observed, not verified, next refresh 2027-01-23.

## What's new in 1.6.3

- **WIC Account API key support for StyxNet.** `--styxnet-key`,
  `STYXNET_ACCESS_KEY`, `OMINIS_STYXNET_KEY` and the saved key file accept
  either a legacy StyxNet key (`sgn_...`) or a WIC Account API key / login token
  (64 hexadecimal characters). `ominis doctor` reports the key kind without
  exposing the secret.
- **Upstream StyxNet v3.8.1 auth compatibility.** StyxNet accepts WIC Account
  keys through `Authorization: Bearer`, `X-API-Key` and `X-WIC-Token` (legacy
  `sgn_` keys continue to work) and advertises the auth methods and
  documentation URL on `/api/health` and `/api/status`.
- **Carries earlier SPR hardening.** No other search, username, email or case
  engine behaviour changed.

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

This is a downstream integration note; it does not change Ominis' standalone CLI or workstation behaviour. Ominis 1.6.4 treats StyxNet as the upstream search/auth API and accepts both legacy `sgn_` StyxNet keys and WIC Account API keys / login tokens (64 hex characters). StyxNet API v3.8.1 accepts those WIC keys through `Authorization: Bearer`, `X-API-Key` or `X-WIC-Token`.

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

- Latest workstation: **1.1.0** (bundles engine 1.5.5) · Current engine: **1.6.4**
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
| Install, key and quota check | `python ominis.py doctor` | [Doctor](docs/COMMANDS.md#ominis-doctor) |
| Branded help | `python ominis.py --help` or `python ominis.py help <command>` | [Help](docs/COMMANDS.md#ominis-help) |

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
  (never silently bypassed); environment proxies are ignored unless
  `--use-env-proxy` is passed. `proxy harvest` is opt-in.
- TLS verification is on; set `SSL_CERT_FILE` for a private CA. `--no-verify`
  exists for debugging only.

### Support

- Command reference: [docs/COMMANDS.md](docs/COMMANDS.md) | [CSV](docs/COMMANDS.csv)
- Community/support: <https://discord.gg/Rh2mzmMjMp>
- Issues: <https://github.com/AnonCatalyst/Ominis-OSINT/issues>
- Changelog: [docs/changelog/CHANGELOG.md](docs/changelog/CHANGELOG.md)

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
and are never written to reports or printed.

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
  the remediation status carried through 1.6.4, next refresh 2027-01-23 and the limits of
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
