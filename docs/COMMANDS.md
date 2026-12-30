# Ominis-OSINT command reference

This is the full command and option guide for the `ominis` command line suite.
The README stays focused on onboarding; this file is the detailed reference.
A machine-readable one-row-per-command summary is in
[`COMMANDS.csv`](COMMANDS.csv).

- **Author:** AnonCatalyst / WinterGate Intelligence Collective
- **Support:** <https://discord.gg/Rh2mzmMjMp>
- **Issues:** <https://github.com/AnonCatalyst/Ominis-OSINT/issues>
- **Changelog:** [`docs/changelog/CHANGELOG.md`](changelog/CHANGELOG.md)

## Start here (onboarding)

1. **Install** the CLI. Option 1 is the main installer (recommended);
   option 2 is pip.

   *Option 1 - main installer:*

   ```sh
   # Windows: download Ominis-OSINT-CLI-1.7.1-win64-setup.exe from the releases page,
   # or from a source checkout:
   install\install.bat
   # Linux / macOS from a source checkout:
   ./install/install.sh
   ```

   The Windows installer is per-user, finds Python 3.11.5+, creates an
   isolated virtual environment, installs hash-pinned dependencies plus the
   bundled wheel, adds `ominis` to the user PATH once and uninstalls cleanly
   (`install\install.bat --uninstall` from a checkout). The Unix script creates
   a virtual environment under `~/.local/share/ominis-osint`, writes the
   `ominis` wrapper to `~/.local/bin` and supports
   `./install/install.sh --uninstall`; on Debian/Ubuntu install
   `python3-venv` first.

   *Option 2 - pip:*

   ```sh
   python -m pip install ominis-osint-suite
   # or, from a checkout (hash-pinned dependencies):
   python -m pip install --require-hashes -r install/requirements.txt
   ```

   Update an installed copy at any time with `ominis --update` (short:
   `ominis -up`, or `ominis update`).

2. **Check the install** (offline checks, Python version, StyxNet key source
   and local courtesy quota; makes one direct HTTPS request to example.com):

   ```sh
   ominis doctor
   ```

3. **Run a first local search** (no key, no account, proxies off):

   ```sh
   ominis search "example query" --max-results 10
   ```

4. **Verify a username** (curated catalog plus live page evidence):

   ```sh
   ominis username example --reliable-only
   ```

5. **Read the output.** Reports default to `Results/` in `txt,json`; choose
   formats with `--format` or print only with `--format none`.

6. **Ask for help anywhere.** Every command accepts `-h` / `--help`; the help
   screen shows the Ominis branding, ASCII art and author on normal terminals
   and a plain header on Arch Linux (or with `OMINIS_PLAIN_HELP=1`):

   ```sh
   ominis --help
   ominis help search
   ominis help case init
   ominis username --help
   ```

7. **Optional StyxNet access.** Keys are issued through the WinterGate Discord
   at <https://discord.gg/Rh2mzmMjMp>. Put a legacy `sgn_...` key or a
   64-character WIC Account API key in `--styxnet-key`, `STYXNET_ACCESS_KEY`,
   `OMINIS_STYXNET_KEY`, or `~/.config/ominis/styxnet-key.txt` (Windows also
   checks `%APPDATA%\ominis\styxnet-key.txt`), then add `--styxnet`:

   ```sh
   ominis search "example query" --styxnet
   ominis username example --styxnet --styxnet-engines 35
   ```

## Command tree

```text
ominis                              guided mode (TTY) or help (piped)
ominis search [QUERY ...]           web search, username lane, email lane, or both
ominis username USERNAME            verify a username (aliases: usr, verify)
ominis email ADDRESS ...            validate/resolve email (alias: eml)
ominis proxy harvest                opt-in proxy download and validation
ominis doctor                       local install, StyxNet key and quota check
ominis case SUBCOMMAND ...          local investigation case workspace
ominis help [COMMAND ...]           branded help for a command or subcommand
ominis --update / -up / update      check releases and upgrade with pip
ominis --version                    print the engine version
```

## Global options

| Option | Meaning |
| --- | --- |
| `-h`, `--help` | Show branded help for the current command and exit |
| `--version` | Print `Ominis OSINT Identity Verification Engine <version>` |
| `--update`, `-up` | Check PyPI and the GitHub release feed and upgrade this install automatically with pip (same as `ominis update`) |

## `ominis search`

`search` runs one or more lanes: local web search (DuckDuckGo/Bing/SerpBase),
username verification, and email verification. With no lane flag it runs web
search only. `--web` forces web search; `--no-web` disables it.

```sh
ominis search "acme corp" --country US --lang en --max-results 40
ominis search "acme corp" --web --usr alice
ominis search acme --usr
ominis search --email alice@example.com
```

| Argument / option | Meaning |
| --- | --- |
| `query` | Query words (optional when only `--username`/`--email` is used) |
| `--web`, `--no-web` | Enable/disable the web-search lane |
| `--username [USERNAME]`, `--usr [USERNAME]`, `--verify [USERNAME]` | Username lane. Bare flag uses the query as handle; no value after the flag also uses the query |
| `--email ADDRESS ...` | Validate/resolve one or more addresses; repeatable, space- or comma-separated |
| `--engine LIST` | Comma-separated local engines: `duckduckgo`, `bing`, `serpbase` |
| `--lang CODE`, `--country CODE` | Language/country hints (for example `en`, `US`) |
| `--since YYYY-MM-DD`, `--until YYYY-MM-DD` | Date bounds (passed to engines that support them) |
| `--max-results N` | Maximum results to keep (1-1000, default 50) |
| `--serpbase-key KEY` | SerpBase key (prefer `SERPBASE_API_KEY`) |
| `--scan-pages`, `--no-scan-pages` | Read top result pages for evidence (default on) |
| `--scan-limit N` | Number of result pages to inspect (default 10) |
| `--quiet` | Do not print each result |
| `--platform NAME_OR_HOST` | Limit username sources (repeatable) |
| `--category CAT` | Limit username sources by category (repeatable) |
| `--reliable-only` | Only use curated reliable username sources |
| `--max-pages N` | Maximum username result pages to inspect (default 10) |
| `--proxy URL`, `--proxy-file FILE` | Explicit proxy endpoint(s); off by default |
| `--no-verify` | Skip TLS verification (debugging only) |
| `--use-env-proxy` | Honour `HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY` (off by default) |
| `--timeout SECONDS` | Per-request timeout (default 15) |
| `--format LIST` | `txt,json,csv,md,html,jsonl`, `all`, or `none` (no report files) |
| `--out DIR` | Results directory (default `Results`) |
| `--case PATH` | Import the JSON report into a local case workspace |

Email options (also used by `ominis email`):

| Option | Meaning |
| --- | --- |
| `--no-dns` | Skip MX/DNS mail-provider lookup |
| `--no-gravatar` | Skip public Gravatar lookup |
| `--no-probes` | Skip read-only registration probes |
| `--hibp-key KEY` | Optional Have I Been Pwned key (or `HIBP_API_KEY`) |

StyxNet options (also used by `ominis username`):

| Option | Meaning |
| --- | --- |
| `--styxnet`, `--no-styxnet` | Enable/disable StyxNet (default off; env `OMINIS_STYXNET`) |
| `--styxnet-key KEY` | StyxNet `sgn_...` key or 64-hex WIC Account API key |
| `--styxnet-engines N` | Engines per request, 1-200 (default 35) |
| `--styxnet-scopes LIST` | Comma-separated subset of `surface,onion,deep` (default all) |

## `ominis username` (aliases: `usr`, `verify`)

Sweeps the shipped platform catalog and (unless disabled by a custom list)
runs the live evidence pipeline. `--styxnet` makes the live lane query StyxNet
first and fall back to local engines on failure. Source filters apply to the
catalog sweep.

```sh
ominis username acme --format txt,json,md
ominis verify acme --reliable-only
ominis verify acme --category dev --platform github
ominis username acme --styxnet --styxnet-engines 50 --styxnet-scopes surface
ominis username acme --case cases/acme
```

| Argument / option | Meaning |
| --- | --- |
| `username` | Handle to verify (letters, digits, `.`, `_`, `-`) |
| `--urls FILE` | Custom one-URL-per-line platform template list (cannot be combined with source filters) |
| `--concurrency N` | Concurrent platform checks (default 32) |
| `--all` | Print/write every checked URL, not only matches |
| `--quiet` | Suppress per-hit progress output |
| `--max-results N` | Maximum deduplicated live results to keep (default 50) |
| StyxNet options | See the StyxNet table above |
| Source filters | `--platform`, `--category`, `--reliable-only`, `--max-pages` |
| Common options | `--proxy`, `--proxy-file`, `--timeout`, `--no-verify`, `--use-env-proxy`, `--format`, `--out`, `--case` |

## `ominis email` (alias: `eml`)

Validates syntax/IDN/type, suggests typo fixes, resolves MX/mail providers,
optionally checks Gravatar, Have I Been Pwned and read-only registration
probes. Addresses can be passed as arguments or separated by commas/newlines.

```sh
ominis email alice@example.com --json
ominis email alice@example.com bob@example.org --format md --out Results
```

Options: `addresses` plus `--json`, `--out`, `--format`, `--timeout`, and the
email options table above.

## `ominis proxy harvest`

Opt-in downloader/validator for free proxy candidates. Nothing else calls it.

```sh
ominis proxy harvest --limit 50 --out config/valid_proxies.txt
```

| Option | Meaning |
| --- | --- |
| `--limit N` | Candidate limit (default 200) |
| `--out FILE` | Output proxy file (default `config/valid_proxies.txt`) |
| `--no-validate` | Save candidates without checking them |

## `ominis doctor`

Checks engine version, Python, platform catalog, required imports, TLS CA,
direct HTTPS connectivity, StyxNet key source/kind, StyxNet endpoint and the
local StyxNet courtesy quota. The key itself is not printed.

```sh
ominis doctor
ominis doctor --json
```

`--json` prints `{"ok": bool, "checks": [{"name", "ok", "detail"}]}`.

## `ominis update`

Checks PyPI and the GitHub release feed for a newer engine release, then
upgrades the current Python environment with pip. All three spellings are
equivalent:

```sh
ominis --update
ominis -up
ominis update
```

- When both feeds are reachable, PyPI is authoritative
  (`pip install --upgrade ominis-osint-suite==<version>`). If a GitHub
  release is newer than PyPI, the wheel published on that release is
  installed directly.
- If the installed version is already the latest, it prints so and exits 0
  without running pip. If both feeds are unreachable or pip fails, it exits
  non-zero and leaves the install untouched.
- `--timeout SECONDS` changes the per-request lookup timeout (default 15) and
  `--use-env-proxy` honours `HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY` for the
  lookup (direct connections remain the default).
- Run `ominis --version` in a new terminal afterwards to confirm the update.

## `ominis case`

Local investigation workspace commands. Cases are stored in `case.json` with
source hashes, timeline events, merged records/profiles/entities, clusters and
pivots.

| Command | Purpose | Key options |
| --- | --- | --- |
| `case init PATH` | Create a case directory/file | `--name NAME` |
| `case add CASE REPORT` | Import a JSON report | `--label LABEL` |
| `case note CASE --text TEXT` | Append an investigator note | `--text` required |
| `case show CASE` | Show case summary | `--json` |
| `case report CASE` | Export a merged case report | `--format LIST`, `--out DIR` (default `<case>/exports`) |
| `case pivots CASE` | Suggest next pivots from entities | `--limit N`, `--json` |
| `case export CASE` | Export full case JSON | `--out FILE` |
| `case bundle CASE --out ZIP` | Package case + original reports with SHA-256 manifest | `--out` required |
| `case verify BUNDLE.zip` | Verify a bundle offline | none |
| `case open CASE` | Re-open a case and show its summary | `--json` |
| `case list [ROOT]` | List cases under a workspace root | `--json` |
| `case graph CASE` | Export an interactive entity-link graph | `--format html\|json`, `--out FILE`, `--max-records N` |
| `case timeline CASE` | Show the case activity timeline | `--json`, `--limit N` |

```sh
ominis case init cases/acme --name "Acme Investigation"
ominis search "acme corp" --format json,html --case cases/acme
ominis case pivots cases/acme
ominis case report cases/acme --format json,md,html
ominis case bundle cases/acme --out cases/acme.zip
ominis case verify cases/acme.zip
```

Case bundles are unsigned consistency manifests (`ominis.case-bundle/1`), not
sender authentication. Limits: manifest 8 MiB, `case.json` 64 MiB, each report
512 MiB uncompressed.

## `ominis help`

Prints branded help. With no topic it shows top-level help; otherwise resolve a
command path (nested subcommands supported; unique prefixes accepted).

```sh
ominis help
ominis help search
ominis help case
ominis help case init
```

## Output formats and files

| Format | File | Contents |
| --- | --- | --- |
| `txt` | `Results/<query>.txt` | Human-readable results and summary |
| `json` | `Results/<query>.json` | Structured summary, detections, results, profiles |
| `csv` | `Results/<query>.csv` | One row per result with evidence fields |
| `md` | `Results/<query>.md` | Markdown brief |
| `html` | `Results/<query>.html` | Self-contained HTML report |
| `jsonl` | `Results/<query>.jsonl` | One JSON object per line |
| `none` / `raw` | none | Print to terminal only |

`--format all` expands to every concrete format. Query names are slugged to
letters, digits, `.`, `-` and `_` (max 60 characters) so reports cannot escape
the output directory.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success |
| `1` | Runtime/network/write failure (or all engines/platforms failed) |
| `2` | Usage or configuration error (bad flag, missing key, invalid date/proxy) |
| `130` | Interrupted with Ctrl+C |

## Environment variables

| Variable | Meaning | Default |
| --- | --- | --- |
| `OMINIS_ENGINES` | Comma-separated local engines | `duckduckgo,bing` |
| `OMINIS_LANGUAGE`, `OMINIS_COUNTRY` | Language/country hints | none |
| `OMINIS_SINCE`, `OMINIS_UNTIL` | `YYYY-MM-DD` date bounds | none |
| `OMINIS_MAX_RESULTS` | Maximum results to keep | `50` |
| `OMINIS_TIMEOUT` | Seconds per request | `15` |
| `OMINIS_FORMATS` | Report formats | `txt,json` |
| `OMINIS_OUTPUT_DIR` | Report directory | `Results` |
| `OMINIS_PROXY_POOL` | Comma-separated proxy endpoints | off |
| `OMINIS_USE_ENV_PROXY` | Honour environment proxy variables | off |
| `OMINIS_SCAN_PAGES`, `OMINIS_SCAN_LIMIT` | Page-evidence scan switch/limit | on, `10` |
| `OMINIS_MAX_PAGES` | Username result pages inspected | `10` |
| `OMINIS_USER_AGENT` | Override browser user agent | built-in |
| `SERPBASE_API_KEY` | Optional SerpBase key | none |
| `OMINIS_SERPBASE_ENDPOINT`, `SERPBASE_ENDPOINT` | SerpBase-compatible endpoint | SerpBase API |
| `STYXNET_ACCESS_KEY` | StyxNet `sgn_` key or WIC Account key (64 hex); only used with `--styxnet` | none |
| `OMINIS_STYXNET_KEY` | Alternate StyxNet key variable | none |
| `OMINIS_STYXNET` | Truthy enables StyxNet | off |
| `OMINIS_STYXNET_ENDPOINT` | StyxNet API base URL | `https://wintergate.org/styxnet/api` |
| `OMINIS_STYXNET_ENGINES` | Engines per StyxNet request | `35` |
| `OMINIS_STYXNET_SCOPES` | `surface,onion,deep` subset | all |
| `OMINIS_STYXNET_STATE_DIR` | Override local quota/state directory | `~/.config/ominis` |
| `OMINIS_PLAIN_HELP` | Set truthy to skip ASCII art in help | off |
| `OMINIS_ASCII_ART` | Set truthy to force ASCII art (overrides Arch fallback) | off |

Arguments take precedence over environment variables. Secrets are resolved at
runtime only and are not written to reports or printed.

## StyxNet guide and troubleshooting

- **What `--styxnet` does:** sends the query to WinterGate's StyxNet engine
  pool; local search is the fallback if StyxNet is rate limited, rejects the
  key, or errors. `username --styxnet` uses StyxNet first for its live lane.
- **Keys:** either a legacy `sgn_...` StyxNet key or a 64-character WIC Account
  API key / login token. Keys are accepted in `--styxnet-key`,
  `STYXNET_ACCESS_KEY`, `OMINIS_STYXNET_KEY`, `~/.config/ominis/styxnet-key.txt`
  or `%APPDATA%\ominis\styxnet-key.txt`. Key files tolerate a BOM, comments,
  matching quotes and `STYXNET_ACCESS_KEY=...` / `export ...` lines.
- **Local courtesy limits** apply per machine across terminals: one search at
  a time, 10 seconds between searches, 20/hour and 100/day. `ominis doctor`
  shows the current local usage and cooldown; the limits cannot be raised from
  the CLI.
- **Rate limited by the service:** Ominis reports the `Retry-After` wait and
  falls back to local engines. If you have a key error, check `ominis doctor`
  (it shows the key source and kind without revealing the key) and request a
  key at <https://discord.gg/Rh2mzmMjMp>.
- **Proxy and TLS:** environment proxies are ignored unless `--use-env-proxy`
  is passed; explicit `--proxy`/`--proxy-file` pools are not silently
  bypassed. Set `SSL_CERT_FILE` for a private CA.

## Related documentation

- [`README.md`](../README.md) - quick start and project overview
- [`docs/HELP_MENU.md`](HELP_MENU.md) - screenshots of the branded help menu
- [`docs/SBOM.md`](SBOM.md) - SBOM component counts and licence inventory
- [`docs/STYXNET_INTEGRATION.md`](STYXNET_INTEGRATION.md) - upstream StyxNet notes
- [`docs/MAINTENANCE.md`](MAINTENANCE.md) - automation, security scans and release flow
- [`docs/legal/CONTRIBUTING.md`](legal/CONTRIBUTING.md) - development setup and PR rules
- [`COMMANDS.csv`](COMMANDS.csv) - machine-readable command summary
