> **Note on historical entries:** counts, live-site sweep outcomes, test totals
> and scanning-alert states below describe observations at the time of each
> release. They are point-in-time observations, not guarantees about future
> third-party responses or current alert status; check the Security and Actions
> tabs for current state.

# Changelog

Notable changes to the Ominis command line suite and the Ominis Investigation
Workstation. The command line engine and the workstation are separate
downloads; each entry names both versions when they shipped together.

The full list of older releases and their assets is on the
[GitHub releases page](https://github.com/AnonCatalyst/Ominis-OSINT/releases).

## 1.7.3 - 2026-12-30

### Repository layout fix: installers back at the root, dependency manifests in `requirements/`

- **Installers and build scripts restored to the repository root.** `install.sh`,
  `install.bat`, `setup.iss`, `workstation.iss`, `installer.nsi`,
  `workstation.spec`, `cli_install.ps1`, `cli_uninstall.ps1` and the install
  guide (`INSTALL.md`) now live at the top level again, so
  `./install.sh` / `install.bat` / `ISCC.exe setup.iss` / `ISCC.exe workstation.iss`
  / `pyinstaller workstation.spec` work from the repository root as before.
- **`install/` renamed to `requirements/`.** The folder now contains only the
  12 hash-pinned dependency manifests (`requirements*.in` and `requirements*.txt`).
  CI workflows, Docker, Renovate, the SBOM inventory tool,
  `tests/test_packaging.py`, docs and README references were updated to the
  new `requirements/requirements*.txt` paths. No manifests were changed.
- **Path fixes in every installer.** `setup.iss`, `workstation.iss` and
  `workstation.spec` resolve their sources relative to the repository root;
  `install.bat` passes `-PayloadDir "%~dp0requirements"` and
  `-SourceDir "%~dp0."`; `install.sh` sets `ROOT="$HERE"` and reads
  `requirements/requirements.txt`; `installer.nsi` now only points at the root
  Inno Setup scripts.
- **InsightHub 1.3.2** bundles engine 1.7.3 and keeps the onedir build
  (`InsightHub.exe` + `_internal\\`) and all 1.3.x features unchanged.
- **Tests:** full offline suite **712 passed**; frozen InsightHub
  1.3.2 smoke **13 passed, 0 failed** (8 tabs); root `./install.sh` and
  `install.bat` source installs verified; Defender scan clean.

## 1.7.2 - 2026-12-30

### InsightHub 1.3.1 onedir build (fixes Defender quarantine), colored CLI live output and live-run screenshots

- **InsightHub 1.3.1 - desktop launch fixed.** Windows Defender was flagging
  the single-file PyInstaller `InsightHub.exe` as
  `Trojan:Win32/Sabsik.EN.A!ml` and quarantining the exe, shortcuts and
  uninstall entry when it was opened from the desktop. InsightHub now ships as
  an **onedir** PyInstaller build (`InsightHub.exe` + `_internal\` folder),
  packaged by the installer and portable zip. Microsoft Defender's command
  line scan reports no threats and the installed app launches normally.
  InsightHub 1.3.1 bundles engine 1.7.2.
- **Colored, calmer CLI live output.** Interactive terminals now get ANSI
  styling for live username/search runs: green `[found]` tags with blue URLs
  and gold platform labels, dim `[checked]` lines, muted slate `[error]` lines,
  bold green totals, cyan/gold/violet summary labels and cyan report paths.
  Redirected output stays plain text (`OMINIS_COLOR=always` or `0` overrides
  detection). InsightHub Results tables also grey out request-error rows with
  muted slate text, italic titles and a quiet slate tint instead of red.
- **README "See it run" replaced with two live client screenshots.** The four
  older summary-card links were removed; the section now shows two real
  Windows Terminal captures of a live `ominis username octocat` run: stage 1
  while checks and found profiles are streaming in, and stage 2 after the run
  completed with totals, signals, identifiers, clusters, suggested pivots and
  the written txt/json/md reports. Capture provenance is documented in
  `docs/captures/README.md` and `docs/screenshots/README.md`.
- **CodeQL alert #45 fixed.** `tests/test_insighthub_171.py` no longer uses a
  URL substring check (`"github.com" in page`); it parses the embedded
  `const GRAPH` JSON from the exported HTML and asserts on graph node values.
- **Tests:** full offline suite **712 passed**; frozen InsightHub
  1.3.1 smoke **13 passed, 0 failed** (8 tabs); Defender scan and installer
  upgrade/launch verified.

## 1.7.1 - 2026-12-30

### InsightHub 1.3.0 refresh, visual case graph, luxury theme and streaming fixes

- **Workstation becomes InsightHub.** The desktop app is officially named
  **InsightHub** (version 1.3.0, formerly Ominis Investigation Workstation
  1.2.0), bundling Ominis engine 1.7.1. The window title, brand mark, About
  dialog, shortcuts, installer, portable build and executable (`InsightHub.exe`)
  all use the new name while keeping existing settings compatible.
- **Cases tab and local case management.** InsightHub wraps the Ominis case
  engine with a Case workspace: create/open cases, import JSON reports, add
  the completed run automatically (with durable `sources/` snapshots), write
  notes, review suggested pivots, inspect timeline/sources, export reports and
  case JSON, bundle a case and verify bundles. The active case is shown in the
  status bar and remembered between sessions.
- **Maltego-style Graph tab.** A new interactive entity/link canvas renders the
  active case graph: colour-coded nodes for handles, domains, emails, phones,
  profiles, results, clusters and source queries; draggable nodes; pan/zoom;
  search and type filters; node details in the Inspector; double-click pivot
  loads a node as the next target; PNG export. `ominis_src.case.build_graph`
  produces the shared deterministic graph, and `ominis case graph` exports a
  standalone interactive HTML page or JSON (new `ominis case timeline` too).
- **Luxury WinterGate theme.** The existing dark navy interface keeps its
  structure and is refined with champagne-gold accents, sapphire gradients,
  softened glass cards, gold-focus inputs, richer table selection states and a
  midnight dot-grid graph canvas.
- **New UmbraForge icon.** A new InsightHub emblem (Sovereign Lens) was crafted
  with UmbraForge, exported as multi-resolution `icon.ico`, `icon.png`, and a
  reusable `insight-hub.umbra` project. It is the app/installer icon and the
  InsightHub header brand mark (replacing the old "IH" initials).
- **Live UI performance and cancellation fixes.** Live StyxNet result/profile
  updates are debounced so bursts of 50+ profile hits no longer trigger dozens
  of full table rebuilds. Pressing Stop cancels the streaming request via a
  shared cancel check instead of leaving a background thread emitting updates.
  Live result records now preserve platform/category/confidence metadata.
- **Server streaming refinements.** StyxNet deduplicates username hits across
  surface/deep lanes, caches username hits for cached stream replays (repeat
  handle queries return instantly), tightens keepalive to 5s for responsive
  cancellation, and keeps builder/search fixes from 1.7.0.
- **Installers refreshed and clearly named.** The CLI installer is
  `Ominis-OSINT-CLI-1.7.1-win64-setup.exe`; the desktop app installer is
  `InsightHub-Workstation-1.3.0-win64-setup.exe` (portable
  `InsightHub-Workstation-1.3.0-win64.zip`), so the two cannot be confused.
  The CLI installer creates an isolated Python 3.11+ virtual environment,
  installs hash-pinned dependencies plus the bundled wheel, adds `ominis` to
  the user PATH and cleans it on uninstall. `install\install.bat` and
  `install/install.sh` were rewritten for per-user, no-admin installs with
  safe PATH handling and uninstall modes; the legacy `installer.nsi` is
  deprecated. The InsightHub installer is per-user Inno Setup with desktop
  and Start-menu shortcuts on by default (also on upgrades), optional launch,
  the new icon, and a clean upgrade that removes the old Workstation build,
  folder and shortcuts before installing `%LOCALAPPDATA%\Programs\InsightHub`.
- **Automatic updates.** `ominis --update` (short `-up`, or `ominis update`)
  checks PyPI and the GitHub release feed, compares versions and upgrades the
  environment with pip; it prefers PyPI and installs a GitHub release wheel
  directly when that release is newer than PyPI. InsightHub adds
  **Help > Check for updates...**, a quiet startup check with a status-bar
  `Update <version>` pill, SHA-256 verification when a digest or
  `SHA256SUMS*` asset is published, and a **Restart now / Later** prompt so
  the app restarts to apply the update (or stays ready behind
  **Help > Restart to update...**). Closing with a pending update asks again.
- **Two install options and cleaner repository layout.** Installers, Inno
  Setup scripts, the PyInstaller spec, PowerShell helpers and the
  hash-pinned `requirements*.txt`/`.in` manifests now live under `install/`.
  Option 1 is the main installer: per-user Windows `setup.exe` or
  `install\install.bat`, and `./install/install.sh` on Linux/macOS (now with
  `--uninstall`, broken-venv recovery, distro-specific Python/venv guidance
  and PATH hints). The Windows helper searches the `py` launcher, PATH and
  standard Python folders, replaces broken or old environments, writes an
  ASCII `ominis.cmd`, verifies the import and edits user PATH once; the
  uninstaller removes that PATH entry. Option 2 is
  `python -m pip install ominis-osint-suite` (or `pipx`), documented next to
  the main installer. CI workflows, Docker, SBOM tooling, tests and docs
  were updated for the `install/` paths. InsightHub upgrades from earlier
  Workstation installs now remove the old build, folder and shortcuts before
  installing into `%LOCALAPPDATA%\Programs\InsightHub`.
- **CLI and case engine.** `case add` now handles username report `hits`;
  `case.add_payload` persists a source snapshot before importing; entity
  extraction covers username reports; `case graph`/`case timeline` added.
- **New InsightHub screenshots and README layout.** Six fresh Qt-rendered
  InsightHub showcase images (Overview, Cases, Graph, Results, Profiles, live
  StyxNet stream) now sit together in the InsightHub section of the README and
  the workstation guide; the "See it run" images remain CLI captures and the
  Help-menu image at the top is unchanged.
- **Documentation center and Documenter station.** Two new workspace tabs
  (**Documentation** and **Documenter**) plus a top **Docs** menu. The
  Documentation center bundles nine searchable offline topics (including
  mouse/clipboard help). The Documenter station ports and modernises the old
  InsightHub document tools and the DocMan station: **Document Archive**
  (browse, preview Markdown/HTML/text, new document/folder, import, rename,
  delete, open externally, copy path, Use case folder, Attach to case),
  **Documenter** (multi-tab editor with file name/type, live word/char
  counts, templates, Save/Save as/Save all, Export HTML, Close tab and
  Attach to case) and **Bundles** (create a checksummed ZIP bundle with
  `bundle.json` and `SHA256SUMS.txt`, load/inspect/verify a bundle, preview
  entries, extract selected/all verified files, import into the documents
  folder, attach verified entries to the active case). Bundle extraction
  validates member paths and only writes verified manifest entries.
- **Case documents, richer entities and case bundles.** `case.attach_document`
  / `case.detach_document` copy documents into `<case>/documents/` and link
  them in `case.json`; the Cases tab adds **Entities** and **Docs** tabs
  with attach/open/detach actions, and case bundles now include and verify
  attached documents (tampering is detected). Entity extraction now captures
  URLs, IP addresses, BTC/ETH wallets, account IDs and @mentions in addition
  to handles, domains, emails and phones, with matching graph colours/labels.
- **Auto-create case toggle, report folder fix and Profiles hardening.**
  "Auto-create case for runs" replaces the old always-on auto-add and is
  **off by default**; when enabled it adds a run to the active case or
  creates a new case named after the target. **Open report folder** now
  opens the configured output folder (creating it if needed) when no report
  has been written yet, with a system file-manager fallback and status
  feedback instead of doing nothing. The Profiles tab now derives rows from
  matched hits or platform-tagged results when `profiles` is missing, counts
  strong signals as confirmed when summary counts are absent, and shows
  helpful empty-state captions. UTF-8 BOM JSON reports are accepted by
  `case add`.
- **Expanded Settings, mouse menus and clipboard.** **Tools > Settings...**
  is now a card-based dialog covering report folder, auto-create case,
  StyxNet key/endpoint/engines/scopes, quiet update checks (plus Check now),
  documents folder and desktop shortcuts. Right-click menus were added to
  Results, Profiles, Overview leads, the case list, notes/pivots, entities,
  attached documents, the Document Archive, bundle entries and Inspector
  text (inspect, open, copy link/title/row, pivot, attach, extract);
  Inspector labels and previews support text selection and copy, `Ctrl+C`
  copies table selections, and buttons in Cases/Documenter/Bundles use
  tidy grid layouts so labels never overflow.
- **Tests.** Added `tests/test_insighthub_171.py` (case payload import, graph
  builder, CLI graph HTML/JSON, timeline, InsightHub Cases/Graph/pivot/auto-add
  UI, brand icon, StyxNet candidate inspector, PNG export) and
  `tests/test_updater.py` (version comparison, PyPI/GitHub release selection,
  `--update`/`-up`/`update`, pip upgrade success/failure, checksums, detached
  update helper, Restart now/Later/Exit flow), plus streaming cancel/cache
  tests. Added `tests/test_docs_bundle.py` for document bundles (round-trip,
  tamper detection, path-safety), case documents/bundles, richer entities,
  Documentation/Documenter/Bundles UI, Settings persistence and the new
  Cases/Profiles/Open-report-folder behaviours. Full offline suite:
  **711 passed**.
- **Docs/version:** bumped to 1.7.1 across setup, engine, README, StyxNet
  integration, workstation/InsightHub docs, installers, help-menu notes,
  changelog and version assertions. InsightHub version is 1.3.0.

## 1.7.0 - 2026-12-29

### StyxNet streaming downstream overhaul, live Workstation results and builder/search fixes

- **Ominis StyxNet client now streams live.** `ominis_src/styxnet.py` consumes
  StyxNet's `POST /api/search/stream` SSE endpoint by default with optional
  `on_event`, `on_result` and `on_profile` callbacks, parses progress/ETA and
  `results_batch` / `username_result` events, merges live profiles with the
  final payload, and falls back to the blocking `/api/search` endpoint on
  legacy servers or JSON responses. Requests use `Accept-Encoding: identity`
  so proxies do not gzip-buffer the stream. Client courtesy limits are
  unchanged.
- **Faster, cleaner StyxNet results.** The Ominis client no longer sends the
  blocking request path for normal runs and rejects unexpanded `{q}` URL
  templates, StackOverflow-style search/filter pages, Hacker News
  `/submitted` activity pages, Telegram `/s/` dump previews, search-parameter
  endpoints, GitHub repository/file URLs mislabeled as profiles and loose
  unknown-platform candidates (fallback tails must match the handle exactly).
  Xbox's modern `/play/user/<handle>` profile shape is now recognised, and
  live web previews are filtered to query-relevant rows. `search.run` forwards
  `styx_start`, `styx_progress`, `styx_result`, `styx_profile` and
  `styx_complete` live events to callers.
- **Workstation 1.2.0 live StyxNet integration.** The Workstation shows a
  determinate progress bar with engine counts and ETA, updates the status
  line with live result counts and ETA, streams preview results into the
  Results tab and candidate profiles into the Profiles tab while the run is
  still active, and updates tab counters. Selecting tabs is optional while
  results stream; the final ranked set still replaces previews and writes
  the report. The Workstation build bundles engine 1.7.0.
- **StyxNet server search/stream fixes.** The server stream emits live
  `username_result` events, auto-runs the username lane for handle-like
  queries, emits ranking/finalize phase events, reports true wall-clock
  `elapsed_ms`, waits for both surface/deep username lanes under one bounded
  deadline, caps virtual-engine waiting, sends `Cache-Control:
  no-cache, no-transform`, and caps second-wave/seed/validation work in the
  blocking path. Caddy was tuned to flush SSE immediately and skip
  compression for `/styxnet/api/*`.
- **StyxNet search/inventory fixes.** The wiki search parser now builds links
  from scheme+host instead of the templated engine URL (fixing malformed
  Wikidata links), and result post-processing drops any remaining `{q}`
  template URLs.
- **PassiveBuilder fixes and enablement.** Fixed `_mine_forums_wikis` and
  `_discover_engines_via_ddgs` returning `None` (breaking numeric cycle
  totals), fixed DDGS discovery's invalid `self._infer_scopes` call and
  marked discovered engines pending under the pool cap, fixed dead-link
  recovery to load existing `alt_links` and use a parameterized exclusion,
  bounded store/forum/fallback fetches with `_safe_fetch`, fixed probe
  metadata initialization, corrected builder sleep-reason reporting and
  enabled the PassiveBuilder under the existing throttle
  (`DS_BUILDER_ENABLED=1`, ramp cap 4, 600s restock grace). Onion engine,
  username source, proxy validator and proxy feed builders remain active.
- **Tests.** Added streaming/ETA/profile-filter tests to
  `tests/test_styxnet.py`, live event forwarding tests to
  `tests/test_search.py` and `tests/test_workstation.py`, plus
  `tests/test_renovate_config.py` and server-side PassiveBuilder regression
  tests. Full offline suite: **667 passed**.
- **Docs/version:** bumped to 1.7.0 across `setup.py`,
  `ominis_src/__init__.py`, README, `docs/STYXNET_INTEGRATION.md`,
  workstation docs, `workstation.iss`, help-menu notes, changelog and
  version assertions. Workstation version bumped to 1.2.0 (engine 1.7.0).

## 1.6.9 - 2026-12-27

### CI reliability patch (no-cancel required checks) and 1.6.8 validation carry-over

- **Required CI checks are never cancelled.** `.github/workflows/tests.yml`
  previously used `concurrency: group: tests-${{ github.ref }}` with
  `cancel-in-progress: true`. A same-repo pull request plus a push/bot commit on
  its branch could cancel the in-flight **Workstation (Windows, headless Qt)**
  check, leaving a commit with a cancelled required status even though the same
  code passed on the other event. The workflow now groups by
  `github.workflow + event + ref + sha` and uses `cancel-in-progress: false`, so
  duplicate runs queue and finish instead of cancelling non-cancellable required
  checks.
- **Regression coverage.** Added `tests/test_workflow_safety_169.py` asserting
  the Tests workflow never cancels in-progress runs, keeps the Windows headless
  Qt job and offscreen Qt env, and that no workflow YAML uses
  `cancel-in-progress: true`. Full offline suite: 649 passed.
- **Carries 1.6.8 validation fixes:** hidden HTML templates (`hidden`,
  `hidden="until-found"`, inline `display:none` / `visibility:hidden`) are
  excluded from extracted visible text; GitHub handles such as `octocat`,
  `torvalds` and `defunkt` validate as `profile_match`; generic stray
  error/soft-404-head wording no longer rejects strong handle-bound profiles
  while genuine error/login/search/CAPTCHA/rate-limit/maintenance/weak pages
  stay strict.
- **Docs/version:** version 1.6.9 across setup, engine, README, workstation
  docs, `workstation.iss`, help-menu notes and version assertions.

## 1.6.8 - 2026-12-27

### False-negative validation patch (hidden templates and stray error notices)

- **Hidden-template false negatives fixed.** `username.parse_page_info`,
  `page_inspector.extract_evidence` and `validation._clean_html_text` now strip
  hidden HTML elements (`hidden` / `hidden="until-found"`, inline
  `display:none` / `visibility:hidden`) alongside scripts, styles, templates
  and SVG before extracting visible page text. Frameworks such as GitHub ship
  hidden error notices ("Something went wrong, please refresh the page to try
  again") that previously matched the error-page guard and falsely rejected
  real profiles. GitHub handles such as `octocat`, `torvalds` and `defunkt` now
  validate as `profile_match`.
- **Stray generic error notices no longer reject strong profiles.** On HTTP 200
  pages with strong handle-bound profile proof (title names the handle plus at
  least two structural profile signals: real avatar, follower/following counts
  or bio markup), a generic visible "try again later" / "something went wrong"
  notice no longer triggers the blocked, error-page or soft-404-head gates in
  `check_one` and `page_inspector`. Login-wall, search-page, CAPTCHA / bot
  challenge, rate-limit, maintenance and hard block markers remain strict, and
  weak pages without structural profile proof are still rejected.
- **Regression coverage.** Added `tests/test_false_negatives_168.py` covering
  hidden error templates (`hidden`, `hidden="until-found"`, `display:none`,
  `visibility:hidden`, `<template>`, `<script>`), visible error notices on
  strong profiles, hidden soft-404 markers, genuine error pages and weak echo
  pages. Full offline suite: 647 passed.
- **StyxNet alignment.** The StyxNet host (v3.9.0) runs the same Ominis 1.6.8
  validation primitives in its vendored copy and two-handle precision layer.

## 1.6.7 - 2026-12-26

### Documentation corrections and catalog merge verification

- **Corrected Maigret 2026-12 study (report version 1.2).** Regenerated
  `docs/approach/audits/maigret-2026-12/MAIGRET-VALIDATION-STUDY.md` and
  `MAIGRET-VALIDATION-STUDY.pdf` with:
  - Section 3.7 merge table label corrected to **Primary accepted (post-audit,
    7,559)** (pre-audit 7,541; +18 net after audit reconciliation, Section 7.3);
  - Section 10.4 retry arithmetic fixed: 4,247 blocked_unverified + 3,458
    error_unverified = **7,705** stayed unverified at the retry stage; after the
    audit re-check the final unverified totals are 4,427 blocked_unverified +
    3,133 error_unverified = **7,560** (the retry table now carries the same
    "retry stage vs final taxonomy" footnote);
  - added a **"Reading the detail tables"** findings summary: login wall/form
    pages are the #1 failure mode at 7,830 of 29,484 (26.6%) vs 483 explicit
    HTTP 404 (1.6%); structured engine checks survive (DiscourseJson 79.4%,
    Discourse 74.6%, Gitea 69.4%) while generic forum templates collapse
    (phpBB/Search 0.8%, Invision 0.5%, SMF 2.0%, uCoz 1.8%); check-type nuance
    (status_code 38.3% vs message 21.0%, with 1,582 blocked + 859 error
    unverified on status_code); rescue 14,217 → 266 (1.9%);
  - confirmed manifest values: `data.json` SHA-256 `a7045b14…1ceca` and the
    synthetic Pass 2 handle `usr_x7k2m9q4z8v1` are consistent across PDF,
    Markdown, CSV and receipt manifest.
- **Study PDF presentation and layout refresh (report version 1.2).**
  Re-themed the official PDF in a dark palette (dark page background,
  high-contrast tables and cards, readable footer) and branded it for
  **AnonCatalyst** and the **WinterGate Intelligence Collective (WIC)** while
  keeping the **Ominis-OSINT** identity (cover emblem, header strip). Added a
  “Document map — how to read and explore this report” section with clickable
  guide cards, a “Find it fast” question index, an expanded two-column
  key-terms glossary, a clickable contents list, a full Appendix A legend +
  column guide, per-row colour bars in the ledger and PDF bookmarks for every
  section and appendix part. Fixed wide-table overflow (the synthetic-handle
  “Matched marker” and persistent-false-positive tables previously pushed
  content off the right edge and corrupted the page flow) with fixed-layout
  tables that wrap inside the page margins; added plain-language “how to read”
  notes for check types, CLAIMED/AVAILABLE/definitive/FP rate, presence
  markers and hard-phase/untestable terms. The GitHub Release v1.6.7 PDF asset
  (and tagged source snapshot) was replaced with the refreshed build (report
  version 1.2; wheel/sdist unchanged).
- **Base catalog backup and merge integrity.** Added
  `docs/approach/audits/maigret-2026-12/data/platform_catalog-base-5110.json`, a
  backup of the pre-merge 5,110-entry catalog from commit `ad4ccdb` (SHA-256
  `6a752d78…80a37`). Added `tools/maigret_study/maigret_verify_merge.py`
  (`data/merge-integrity-167.json`): the first 5,110 entries of the shipped
  catalog are byte-for-value identical to the backup; the 7,390 added entries
  are schema-valid, unique, disjoint from base URLs and all accepted
  merge-input templates are present; 12,500 entries / 12,322 unique URL
  templates (loader: +155 legacy `urls.txt` templates = 12,477). To roll back,
  copy the backup over `ominis_src/platform_catalog.json`.
- **Live smoke of newly merged platforms.** Added
  `tools/maigret_study/maigret_smoke_merged.py`
  (`data/merge-live-smoke-167.json`): 30 newly merged templates across 12
  engines plus rescue and hard-phase picks re-checked live with the same
  two-handle rule — 28 confirmed (claimed
  `profile_match` + control `not_found`), 2 not confirmed (site-side DNS/connection
  errors, unverified).
- **Tests and CI carry-over.** `tests/test_maigret_study.py` now also asserts
  the base backup hash, base preservation, added-entry schema/uniqueness and
  loader counts/merge integrity/live-smoke records. The 1.6.6 follow-up commit
  `dd49d35` (LF-normalized study checksums, changelog relative link, gitleaks
  allowlist for captured telemetry, sdist test skip) is included in this
  release.

## 1.6.6 - 2026-12-25

### Security and verification hardening

- **Full falsification audit of Maigret's username database.** Audited all
  **30,130** entries in the 25 December 2026 Maigret snapshot
  (`soxoj/maigret` commit `bb649b9a`): **29,484** testable entries were run
  through Ominis's two-handle evidence-first protocol and **646**
  untestable entries are documented individually with their reasons (645 attempted
  in a documented hard phase; Byond supplies no test handles). The study, the
  official PDF with the full 30,130-row ledger, raw data, the published
  harness and a separate negative dataset live under
  [docs/approach/audits/maigret-2026-12/](../approach/audits/maigret-2026-12/README.md).
- **Accepted evidence, not status codes.** **7,825** of 29,484 testable
  entries (26.5%) were accepted (7,559 primary +
  266 after multi-username rescue): claimed handle `profile_match`
  plus unclaimed control `not_found`. Another **4,427** blocked-unverified and
  **3,133** error-unverified entries are kept separate and are never counted as
  rejected: "unverified" means the check could not be completed (WAF/CAPTCHA/login/
  403/429 or timeout/TLS/DNS/5xx after retry), so the link is unusable for
  verification coverage — not proven dead or fake. **14,099** rejected
  entries cover the four evidence-failure buckets. **7,390** new validated templates were merged into the
  shipped catalog, which grows from **5,110** to **12,500** entries
  (12,322 unique URL templates; 7,390 added, 0 skipped at merge).
- **Retry, rescue, audit and receipts.** 17,246 transient outcomes were
  retried (2,819 accepted, 6,722 rejected,
  7,705 still unverified); 14,217 rejected claimed-not-found/weak
  sources were retried with up to two alternate real claimed handles and two
  unclaimed controls (266 accepted,
  1,726 rescue attempts unverified); a final
  audit/receipt pass re-checked 15,400 rows lacking receipts
  (14,357 consistent, 1,043 differences disclosed and reconciled in
  the report; latest observation wins: 198 previously accepted rows did not re-confirm
  and are not accepted, 216 previously non-accepted rows were confirmed accepted,
  plus 4 already rescue-accepted; net primary accepted 7,541 → 7,559,
  +18). Every accepted row carries claimed and unclaimed `fetched_at` +
  `content_sha256` receipts; pre-audit outcomes are preserved in the CSV.
- **Synthetic-handle false-positive evidence.** Two guaranteed-nonexistent
  handles were swept across the 28,471 enabled testable entries per pass
  using Maigret's own decision rules and error-page detector: Pass 1 CLAIMED
  **56 of 18,389 definitive Pass 1 responses (0.3%)**, Pass 2 CLAIMED **59 of 18,904 definitive Pass 2 responses (0.3%)**; **52** of
  17,615 sites definitive in both passes claimed the impossible
  handle in both passes (0.3% persistent).
  Two passes were completed in this release window (not a 24–48 h schedule);
  raw per-site telemetry is published under `docs/approach/audits/maigret-2026-12/data/`.
- **Separate community negative dataset.** `docs/approach/audits/maigret-2026-12/negative-dataset/` ships
  SQLite, CSV and JSONL of **22,201** non-accepted sources with
  explicit classes (rejected, unclaimed-control, blocked/error unverified,
  weak/echo, untestable/hard phase), plus `negative_summary.json` and README.
  Blocked/errored rows stay unverified, never rejected; accepted sources are excluded.
- **Reproducible harness.** The published scripts and reproduction order are
  under `tools/maigret_study/`, with checksums in
  `docs/approach/audits/maigret-2026-12/SHA256SUMS.txt`.

### Documentation

- Added the Maigret 2026-12 study report and official PDF, linked from README,
  approach notes and the evidence-first methodology. The study is point-in-time
  and makes no allegation about maintainer intent; it cites Maigret's own
  `sites.md` statistics and changelog false-positive fixes (0.6.7: up to 318
  status-only forums fixed; #3814, #3824, #3845).

## 1.6.5 - 2026-12-25

### Added

- **SBOM reconciliation and machine-readable inventory.** Added
  `docs/SBOM.md`, `docs/SBOM.csv` and `tools/sbom_inventory.py`. The current
  manifests contain **128** components = **87** Python package components +
  **41** CI workflow action references (16 upstream action repositories). The
  docs reconcile the SPR baseline **24**, the 1.6.2/1.6.3 free-review **25**
  (14 package + 11 action references) and the current **128** as tree
  differences rather than leaving the apparent drift unexplained.
- **Complete third-party licence inventory.** `docs/legal/THIRD_PARTY_LICENSES.md`
  now records observed upstream licence metadata for the 87 package components
  and 41 workflow action references (16 action repositories): 75 components
  carry PyPI licence fields/expressions and 12 carry published classifiers or
  upstream GitHub repository licences; missing fields are recorded explicitly
  rather than guessed. It is generated by `tools/sbom_inventory.py` and paired
  with `docs/SBOM.csv`.
- **Syft license enrichment configuration.** Added `.syft.yaml` with
  `python.search-remote-licenses: true` so Syft 1.58+ run from the repository
  root can enrich requirements components with PyPI licence metadata. The SPR
  free review's pinned scanner at commit `7e039e1` still reported `0 of 87`
  package licences and `41` action references not evaluated; this limitation
  is documented honestly in `docs/SOFTWARE_PASSPORT.md` and `docs/SBOM.md`
  alongside the human-reviewable observed inventory.
- **Help menu presentation.** Added `docs/HELP_MENU.md` with screenshots of
  `ominis --help`, `ominis help search`, the Arch/plain fallback and the
  plain-text transcript in `docs/screenshots/help-menu-1.6.5.txt`.

### Changed

- **README listing badge and unsigned installer note.** Added the
  OSINTtools.io listing badge to the README header; the Windows workstation
  installer remains unsigned and no code-signing claim is made.
- **Documentation names and claim language.** Renamed `docs/TRUE OSINT/` to
  `docs/evidence-first-osint/` and `docs/The New Standard/` to `docs/approach/`
  (including `WHY-EVIDENCE-FIRST.md`) with links updated. Softened absolute
  claims across README/docs (false-positive counts, "verified" output labels,
  "obsolete" comparisons, alert totals and live-sweep results) into
  point-in-time observations with stated limitations; historical entries are
  marked as snapshots.

### Fixed

- **v1.6.3 GitHub Release Links block.** Repaired the v1.6.3 release notes
  Links block to use inline full URLs like the v1.6.2 block so it renders as a
  complete block instead of looking empty on the release page.
- **Docs consistency.** `docs/SOFTWARE_PASSPORT.md`, README onboarding,
  command reference and support links now point to the SBOM reconciliation and
  full licence inventory; the README removed older 1.6.2-and-below "What's
  new" sections while retaining the full changelog.

### Verification and caveats

- Offline suite: **635 tests passing** on Python 3.11/3.12 and Windows headless
  Qt; `twine check` passes for the wheel and sdist.
- SPR registry state remains **observed**, not verified; next refresh
  2027-01-23. The observed licence inventory is not a legal opinion and does
  not claim that SPR's automated licensing score has changed.

## 1.6.4 - 2026-12-25

### Added

- **Branded help and ASCII art.** `-h` / `--help` on the top-level CLI and
  every command or subcommand prints an original Ominis ASCII-art wordmark
  with author, version, motto and support links. `ominis help [command]`
  resolves command paths (including nested subcommands). Help on Arch Linux
  shows a clean plain header instead of ASCII art; `OMINIS_PLAIN_HELP=1`
  forces plain output and `OMINIS_ASCII_ART=1` forces the art off Arch.
- **Full command reference and onboarding.** Added `docs/COMMANDS.md` with the
  complete command tree, options, exit codes, environment variables, examples
  and StyxNet troubleshooting, plus `docs/COMMANDS.csv` for a machine-readable
  command list. README now gives onboarding guidance and direct links instead
  of a long command list.
- **StyxNet support in `username`/`usr`/`verify`.** Those commands now accept
  `--styxnet`, `--styxnet-key`, `--styxnet-engines`, `--styxnet-scopes` and
  `--max-results`, resolve keys from the flag/environment/key file, report
  missing or invalid keys as usage errors and print StyxNet mode.
- **StyxNet courtesy status in `doctor`.** `ominis doctor` now prints the
  StyxNet endpoint and local quota (hourly/daily usage, cooldown, active lease)
  and marks an invalid key format as a failed check without printing the key.

### Fixed

- **Username lane ignored StyxNet limits.** `--styxnet-engines` and
  `--styxnet-scopes` are now forwarded through `username.run()` and the
  orchestrator instead of silently using the defaults.
- **StyxNet rate-limit and transport handling.** HTTP 429 now honours
  `Retry-After` and raises a typed `StyxNetRateLimited` error before falling
  back to local engines; 5xx retry responses are closed; bad endpoints and
  client-construction errors are wrapped as `StyxNetError` so CLI fallback
  works. Unknown scopes and non-HTTP(S) endpoints are rejected by config and
  client validation.
- **Corrupt or partial StyxNet state.** State files with `requests: null`,
  non-numeric/non-finite entries or broken lease fields no longer crash;
  lock/state-write failures are wrapped as `StyxNetError`; key files tolerate
  BOM, comments, matching quotes and `STYXNET_ACCESS_KEY=...` / `export ...`
  lines.
- **Corrected Discord invite.** Replaced the invalid invite with
  <https://discord.gg/Rh2mzmMjMp> in the CLI, workstation, docs and README.
- **Minimum Python 3.11.5.** Python 3.10 is end-of-life and has no fixed
  `soupsieve` release for the published selector-parser advisories; locks now
  resolve `soupsieve==4.1.6` and `validators==0.36.0`, and CI/branch protection
  use Python 3.11/3.12.

### Security and automation carried into 1.6.4

- Python dependencies are hash-pinned lock files generated from
  `requirements*.in` with `uv` (`requirements.txt`, `requirements-test.txt`,
  `requirements-workstation-test.txt`, `requirements-build.txt`,
  `requirements-pip-audit.txt`, `requirements-fuzz.txt`); every CI/install pip
  command uses `--require-hashes`, and the `Dockerfile` base image is pinned by
  digest.
- Renovate uses the `pip-compile` manager over the six lock-file headers
  (uv), has `vulnerability_alerts: read`, and Dependency Dashboard #141
  detects all `.in` inputs with no repository problems.
- Added Atheris fuzz target `fuzz/fuzz_parsers.py`, ClusterFuzzLite
  configuration (`.clusterfuzzlite/`) and `fuzz.yml`; added Hadolint Dockerfile
  analysis (`hadolint.yml`).
- OpenSSF Scorecard: at the 1.6.4 release no open code-scanning alerts were
  reported (41 fixed; 3 structural alerts dismissed with documented rationale:
  Branch-Protection score 8/10 with solo-maintainer admin bypass, Code-Review
  solo-maintainer limitation, CII-Best-Practices no badge claimed). Current
  state is on the Security tab. Branch protection requires strict checks,
  linear history, conversation resolution, code-owner review, stale-review
  dismissal and last-push approval.

### Verification and caveats

- Offline suite: **633 tests passing** on Python 3.11/3.12 and Windows headless
  Qt; `twine check` passes for the wheel and sdist.
- SPR registry state remains **observed**, not verified; next refresh
  2027-01-23. This release adds no new SPR verdict. See
  `docs/SOFTWARE_PASSPORT.md`.

## 1.6.3 - 2026-12-24

### Added

- **WIC Account API key support for the upstream StyxNet API.** Ominis accepts
  WIC Account API keys / login tokens (64 hex characters) in addition to
  legacy `sgn_...` StyxNet keys through `--styxnet-key`, `STYXNET_ACCESS_KEY`,
  `OMINIS_STYXNET_KEY` and `~/.config/ominis/styxnet-key.txt`. Keys are sent
  to StyxNet as `Authorization: Bearer <key>`.
- `styxnet.is_wic_key`, `styxnet.key_kind` and `styxnet.is_valid_key_format`
  make key validation explicit without exposing a key. `ominis doctor` reports
  the key kind (StyxNet key or WIC Account key) and the workstation key form
  accepts both formats.
- StyxNet API v3.8.1 accepts WIC Account keys through `Authorization: Bearer`,
  `X-API-Key` and `X-WIC-Token`; legacy `sgn_` keys continue to work. Its
  `/api/health` and `/api/status` responses include the documentation URL and
  supported auth headers.

### Changed

- README, workstation guide and `docs/STYXNET_INTEGRATION.md` document the
  upstream StyxNet auth contract and WIC Account key support.
- `setup.py`, package version and tests updated to 1.6.3. Carries all 1.6.2
  SPR hardening, pinned metadata and provenance workflow changes.

### Verification and caveats

- SPR registry state remains observed, not verified; next refresh 2027-01-23.
  This release adds upstream WIC key compatibility and makes no new SPR claim.
- No search, username, email or case engine logic changed from 1.6.2.

## 1.6.2 - 2026-12-24

Hardening and metadata release driven by the Software Passport Registry (SPR)
observations at baseline commit `020c634`. Registry state remains **observed**,
not verified; next SPR refresh is 2027-01-23.

### Security

- **BUG-162-01 (configuration):** no API key or token is shipped in the runtime
  tree. API keys are resolved only at runtime through the environment/config
  loader (`config.env_secret`, `Settings.from_env`, CLI flags). SerpBase key
  and endpoint are environment-controlled (`SERPBASE_API_KEY`, optional
  `OMINIS_SERPBASE_ENDPOINT`); an empty key stays empty instead of using a
  bundled default.
- Added `tests/test_security_config.py` to reject high-confidence literal
  credential shapes in shipped runtime code and to assert defaults stay empty.
- Engine behaviour is unchanged for users who supply keys through environment
  variables or CLI flags.

### Licensing and metadata

- **BUG-162-02 / BUG-162-03:** pinned runtime, test and optional workstation
  dependencies in `setup.py` to the tested versions; added the MIT licence
  classifier and normalized project URLs (`Homepage`, `Source`, `Bug Tracker`,
  `Changelog`, `Documentation`, `Security Policy`).
- Added `docs/legal/THIRD_PARTY_LICENSES.md` with the licence metadata observed
  on PyPI for each pinned dependency. Missing or incomplete fields are recorded
  as observed classifiers or absent, never guessed. Third-party findings close
  only when SPR observes refreshed metadata.

### Provenance

- **BUG-162-04:** `.github/workflows/publish.yml` now builds the wheel and sdist
  in a dedicated `dist` job, runs `twine check`, emits a GitHub artifact
  build-provenance attestation for their digests and uploads the same artifacts
  for distribution. The manual PyPI job downloads and uploads those exact
  attested files.
- This is artifact provenance, not Windows code signing. SPR signature evidence
  remains 0 and provenance remains UNKNOWN until SPR re-observes a signed
  commit/attestation.

### Documentation

- Added `docs/SOFTWARE_PASSPORT.md` and a README Software Passport section with
  the registry entry, 14 observed findings, remediation status, limits and links
  to SPR methodology. Documented explicitly that absence of a finding is not
  proof of safety and missing evidence is never shown as safe, trusted or
  compliant.
- Updated version references to 1.6.2 and clarified the artifact-attestation
  scope in `docs/legal/CODE_SIGNING.md`.

### Verification and caveats

- SPR registry state: observed, not verified. Verified evidence: 0; signature
  evidence: 0 at observation. The 13 medium findings are licence-not-observed,
  not runtime vulnerabilities. Next SPR refresh: 2027-01-23.

### Upgrade notes

- No new required environment variable: `SERPBASE_API_KEY`, `HIBP_API_KEY` and
  the StyxNet key variables keep working. `OMINIS_SERPBASE_ENDPOINT` is an
  optional endpoint override. Reinstall dependencies to pick up the pinned
  versions.

## 1.6.1 - 2026-12-24

### Changed

- Refreshed README and package metadata for the PyPI project page; updated the
  PyPI badge cache-buster and release metadata.
- No engine behaviour changed from 1.6.0.

## 1.6.0 - 2026-12-22

### Added

- **Portable case evidence bundles (PR #139 by @Sanket-builds):** new
  `ominis_src/case_bundle.py` and CLI commands `ominis case bundle <case>
  --out <zip>` / `ominis case verify <zip>`. Bundles package `case.json`, the
  original imported JSON reports under `sources/NNNN.json`, and a manifest
  (`ominis.case-bundle/1`) recording SHA-256 and byte size for every file.
  Export refuses when a source report is missing or changed since import, or
  when the destination would overwrite the case file or a source report
  (including hardlinks and resolved paths).
- **Offline bundle verification:** `ominis case verify` does not extract
  files. It validates manifest schema, entry paths, sizes and hashes, checks
  `case.json` against the manifest source list, and reports missing, changed
  or unexpected entries with a nonzero exit code.
- **Atomic case publication and portable imports:** `case.atomic_output`
  stages `case.json` writes and bundle exports on the destination filesystem
  before replacing the target, so concurrent readers see the previous complete
  file and a failed export preserves an existing bundle. `case.add_report`
  stores absolute report paths locally, while exports rewrite them to relative
  archive paths; legacy relative paths still fall back to the case directory.
- **Documentation and tests:** README documents the commands, portability and
  legacy relative-path behavior, full-report/notes inclusion, offline checks,
  size limits (8 MiB manifest, 64 MiB case, 512 MiB per report) and the
  unsigned-manifest limitation. Tests cover portability, same-size tampering,
  input/hardlink protection, failed-export preservation, atomic publication,
  missing/unexpected entries, source cross-checks, unsafe/duplicate manifest
  paths, legacy paths, empty cases, corrupt archives and size limits.

### Changed

- Version bump to 1.6.0 in `ominis_src`, `setup.py`, console/doctor version
  checks, workstation metadata and release/standards documentation;
  workstation source remains 1.1.0-compatible.
- Reference docs now cite 1.6.0 and the updated regression test count.

### Fixed

- `case verify` returns concise failed results instead of tracebacks for
  missing, corrupt, non-ZIP, truncated or malformed bundles.
- Case updates no longer expose partial `case.json` writes to readers, and a
  failed bundle export cannot corrupt an existing bundle or replace evidence
  inputs.

## 1.5.9 - 2026-12-16

### Added

- **Email validation and registration intelligence** (`email_intel.py`,
  `email_probes.py`): practical syntax validation, IDN/display-name parsing,
  type classification (`invalid`/`disposable`/`role`/`free`/`corporate`),
  flags, canonicalisation, typo suggestions, DoH MX/provider lookup, Gravatar
  SHA-256 public profile/account links, optional HIBP breach lookup, and
  Holehe-inspired read-only public registration probes (GitHub commit-email
  search, Proton keyserver) with strict `registered`/`not_registered`/
  `rate_limited`/`unknown` states and custom `EmailProbe` support.
- **CLI email support**: `ominis email`/`eml` subcommand for multiple
  addresses, `--json`, report formats, `--no-dns`, `--no-gravatar`,
  `--no-probes`, `--hibp-key`; standalone `ominis search --email` flag
  (multiple/repeated/comma-separated) usable without a query or web search and
  combinable with `--web`/`--usr`; `--email` ignored web lane by default.
- **SDK email helpers**: `verify_email`, `verify_email_async`, `verify_emails`
  and `VerificationEngine.verify_email*` methods with transport/config
  propagation.
- **PFP validation** (`pfp.py`): static placeholder/missing/unknown
  classification, pure-Python PNG/GIF/JPEG/WebP/BMP dimension parsing, remote
  image verification with caching, duplicate URL dedup, SVG/icon/small-pixel
  rejection, 404-missing vs 403/unknown handling, and no placeholder upgrades.
  New `has_pfp`, `pfp_status`, `pfp_reason`, `pfp_width`, `pfp_height` fields
  across Evidence/Hit/ProfileFinding, reports, SDK and workstation payload/UI.
- Integration guide updated with email APIs/CLI and PFP schema fields; About
  document updated with email/PFP capabilities.

### Fixed

- GitHub CodeQL high alerts #10-#13 (`py/incomplete-url-substring-sanitization`)
  in `tests/test_quality_of_life.py` by using hostname/path parsing instead of
  URL substring assertions; new test URL routing also uses hostname/path checks.
- `search --email` email-only runs no longer fail with "a search needs a query".
- PFP false-positive risks: placeholder URLs never become present, tiny images
  are placeholders, unknown/unreachable images remain unknown. Default Open
  Graph placeholder images flagged by the page parser now stay `placeholder`
  even if their URL has a custom-looking filename.
- Email CLI now prints every written report path for multi-address runs;
  embeddable SDK exports `verify_emails_async` alongside `verify_emails`.

### Changed

- Version bump to 1.5.9; workstation source remains 1.1.0-compatible.

## 1.5.8 - 2026-12-16

### Added

- **Modular Embeddable Verification Engine SDK (`ominis_engine`)**: separate
  integration-first package with `VerificationEngine`, sync/async one-call
  helpers, custom `Source` metadata, batch verification, events, progress
  callbacks, plugins, local `inspect_html`/`validate_html`, standalone
  `build_clusters`/`suggest_pivots`/`available_platforms`, stable
  `ominis.verification/1` result schema and report writing.
- **Integration docs and examples**: `docs/integration/README.md`,
  `examples/engine_quickstart.py`, `examples/engine_custom_sources.py`.
- **Engine core hooks**: `username.run` accepts `platform_meta` and optional
  httpx transport for custom sources and embedded integration.

### Changed

- `setup.py` packages include `ominis_engine`; MANIFEST includes integration
  docs and examples; version bump to 1.5.8.

## 1.5.7 - 2026-12-16

### Added

- **Case correlation and provenance:** reports imported into cases merge
  verified `clusters` and `pivots` (deduped, renumbered) and preserve
  forensic/metadata fields (`fetched_at`, `content_sha256`, `join_date`,
  `social_handles`, `jsonld`, `canonical_url`). Case summaries/open/show/list/
  add report cluster and pivot counts; `case export` includes `clusters` and
  `pivots`; `case pivots` prioritizes verified metadata pivots.
- **Correlation refinements:** URL-shaped and `@`-prefixed social handles
  normalize; Mastodon host hints added; email addresses yield domain pivots;
  placeholder-avatar detection uses boundary tokens.
- **Validation refinements:** image placeholder checks inspect source URLs only
  (real photos with `avatar icon` classes are kept; SVG icons and icon/logo
  path tokens are excluded); login-wall wording expanded; a username named
  `search` is not rejected as a search-results page by its own title.

### Fixed

- Platform filter short tokens (e.g. `--platform x`) matched unrelated catalog
  entries via substring/wildcard host collisions; filters now match platform
  name words, host/subdomain or host labels.
- Case imports dropped forensic provenance and newer profile fields; case
  exports omitted clusters/pivots.
- Correlation gaps for Mastodon hosts, URL social handles and email domains.
- Real avatars with `icon`/`logo` class or alt words were not counted as
  structural profile evidence.

### Changed

- Version bump to 1.5.7; workstation source remains 1.1.0-compatible (released
  Workstation 1.1.0 bundles engine 1.5.5).

## 1.5.6 - 2026-12-16

### Added

- **Cross-profile identity correlation** (`ominis_src/correlate.py`): confirmed
  profiles are clustered by shared email, non-placeholder avatar, external link,
  cross-linked social handle, non-generic display name and long bio, with
  reasons and confidence. Pivots (emails, domains, URLs, alternate handles) are
  deduplicated, exclude the searched handle, and come only from verified
  metadata.
- **Forensic evidence fields**: `fetched_at` and `content_sha256` on inspected
  pages/evidence rows and hits, preserved across JSON, JSONL, CSV, Markdown,
  text, HTML and workstation payloads.
- **Correlation in reports and CLI**: username reports and structured reports
  include `clusters` and `pivots`; CLI prints cluster and pivot summaries;
  workstation payload exposes them.
- **New documents**: `docs/Evidence-First Approach/README.md` +
  `docs/Evidence-First Approach/WHY-EVIDENCE-FIRST.md` (brute-force enumerators vs evidence-first
  Ominis); `docs/Evidence-First OSINT/README.md` (the practice standard and new username
  enumeration standard); `docs/Evidence-First OSINT/SIGNAL-IDENTIFICATION.md` (how evidence
  becomes classified signals using Ominis functionality as reference).
- **GitHub security setup**: `.github/SECURITY.md` pointer makes the security
  policy active; secret scanning, push protection and private vulnerability
  reporting enabled; no open code-scanning or Dependabot alerts were reported
  by the checks used at that time.
- **Workstation spec** bundles `ominis_src.correlate` for future builds.

### Fixed

- **Development sweep across the shipped catalog** (5,087 unique templates
  from catalog + legacy list at the time) surfaced false-positive cases and
  validation gaps (including Xbox Cloud Gaming SSR login-wall echo); those
  cases were addressed and covered by regression tests:
  - title-based search-results rejection independent of search form markup;
  - soft-404 wordings: "No player ... found", "not a registered member",
    MediaWiki "not registered"/"no text in this page" and related phrases;
  - raw JSON/API echo responses (Wayback availability etc.) rejected unless
    explicit profile identity fields are present;
  - metadata-only echo pages rejected without catalog metadata; redirects need
    destination content evidence;
  - generic `"username"` JSON route/query echoes require rendered profile
    content; explicit structured identity keys stay strong;
  - embedded missing-state parity (`notFound`, `errorPage`, error objects)
    between template checker and page inspector;
  - placeholder/default avatars and navigation-only follower labels excluded
    from structural scoring; boundary-aware handle context (no substring
    matches);
  - inline script/style/error text ignored by soft-404 and error-page checks;
    handle self-markers (e.g. username `404`) do not soft-404 their own page.
  - Final post-fix sweeps at that time did not report confirmed false
    positives; this is a point-in-time observation, not a guarantee for future
    responses.

### Changed

- Version bump to 1.5.6. Engine 1.5.6 remains compatible with Workstation
  1.1.0 (bundled engine 1.5.5); workstation source/spec updated for next build.

## 1.5.5 - 2026-12-16

### Added

- **Ominis Investigation Workstation 1.1.0** updated for engine 1.5.5:
  full live username verification pipeline, reliable-only/platform/category
  filters, live page inspection cap, concurrency default 32, full profile
  metadata inspector, pipeline summary metrics, bundled `platform_catalog.json`
  and lazy pipeline modules in the PyInstaller spec.
- **Security hardening:** HTML report links restricted to http(s) schemes;
  workstation table/inspector link opening restricted to http(s).
- **Verification deepening:** Next.js empty-state/query-handle echo rejection,
  strong structured identity vs generic `username` echo handling, Figma
  platform detection and additional false-positive tests.
- **Docs reorganization:** root markdown files except README moved into `docs/` (`docs/legal/` for governance/legal files, `docs/changelog/CHANGELOG.md` for changelog, `docs/reports/PYPI-BUG_REPORT.md` for the PyPI notice).

### Fixed

- GitHub CodeQL alerts `py/incomplete-url-substring-sanitization` in two tests.
- Workstation frozen build missing platform catalog and lazy pipeline modules.
- Workstation username progress/filter/log/payload mismatch with live engine.
- Cross-platform links and installer metadata updated to the new branding.

### Changed

- Version bump to 1.5.5; Workstation version 1.1.0.

## 1.5.4 - 2026-12-16

### Added

- **Renamed to Ominis-OSINT Identity Verification Engine.** CLI version
  output, help text, wizard banner, report headings/HTML and package metadata
  reflect the evolved identity; context explains web search is now one lane of
  a broader verification engine.
- **`ominis verify` alias** for the username verifier and `--verify` alias for
  `--username`/`--usr` on `search`.
- **Source filters and limits for username verification:** `--platform
  NAME_OR_HOST` and `--category CAT` (repeatable), `--reliable-only`, and
  `--max-pages N`. Filters work with `search --usr` as well and reject
  conflicting `--urls` usage clearly.
- **Richer username HTML reports** with followers/following, join date,
  location, verification flag, links and emails under the new branding.
- **Doctor diagnostics:** reports engine version plus platform catalog source
  and category counts.
- **Quality-of-life test suite** covering aliases, filters, branding, doctor
  output, report HTML cards and config format expansion.

### Fixed

- Web-search HTML report summary cards now use the real detection/summary keys
  (Verified, Scanned, Page matches) instead of showing zero, and profile rows
  render the detected handle instead of a blank username.
- Guided wizard username branch now runs the full verification pipeline
  instead of passing a raw platform list that skipped live search and metadata.
- `Settings.from_env()` now expands `OMINIS_FORMATS=all` correctly.
- Case phone entity normalization simplified/stable.
- README documents only the current release; older notes live in CHANGELOG.

## 1.5.3 - 2026-12-16

### Added

- **Multi-layer false-positive validation** shared by the direct template
  checker and page inspector: multilingual soft-404/internal-404 wording and
  embedded JSON 404 flags, bot/CAPTCHA/Cloudflare/DDoS-Guard/Vercel/Incapsula
  blocking markers, login-wall/search-results/landing/error-page rejection,
  redirect target checks, known hosted-template domain checks, unrendered
  template placeholder checks, app-shell/unsupported-browser shells, parked
  domain pages, Telegram placeholder detection, GETTR template detection,
  LiveTrack24 empty-shell detection, structural profile evidence requirements
  and visible-text profile-context checks. Only rows passing every layer are
  emitted as `profile_match`; unconfirmed 200 responses are discarded from the
  found set.
- **Richer profile metadata**: join date, SOCID/Maigret-style per-platform
  extractors (X/Twitter, GitHub, Reddit, Instagram, Bluesky, Twitch, TikTok,
  YouTube, LinkedIn, Pinterest, SoundCloud, Steam, Medium, Discourse,
  StackOverflow, Keybase, Gravatar), mailto emails, boilerplate link filtering,
  GitHub location/avatar user ID, follower/following parsing from rendered
  text, and placeholder-avatar handling.

### Fixed

- Twitch SPA shell pages with only a handle-shaped canonical URL and no
  profile content no longer count as found; Twitch real profiles still match
  via title/OG/metadata. Canonical links are supporting evidence only.
- Redirect-only matches now require destination page content evidence, so
  app-shell redirects (e.g. Garmin Connect) are not false positives.
- Metadata-only echo pages no longer confirm a profile when catalog metadata
  is present; structured identity, rendered profile content or visible
  profile-context evidence is required.
- Generic "User - handle" placeholder pages, parked/domain-for-sale pages,
  unrendered `{{...}}` template pages, unsupported-browser/JavaScript app
  shells, GETTR template pages, Telegram placeholder pages, LiveTrack24 empty
  user shells and third-party bot-verification viewer pages are rejected even
  when they return HTTP 200.
- Username report metadata now includes join dates, full SOCID-style fields,
  mailto emails, GitHub/Instagram/Threads external-link cleanup, placeholder
  avatar detection and GitHub/X/Twitch/Pinterest profile details.

### Changed

- Version bump to 1.5.3.
- README now only documents the current release; older release sections stay
  in this changelog.

## 1.5.2 - 2026-12-16

### Added

- **`--usr` alias for `--username` with optional value.** On `search`,
  `--usr`/`--username` checks the input query when left bare, or the supplied
  handle when a value follows. `--web` runs the web lane only; username flags
  run username-only unless `--web` is also passed. `ominis usr` is a
  subcommand alias for `ominis username`.
- **Dual-engine username live-search pipeline** with modular components:
  `engine_queriers` (per-engine DuckDuckGo/Bing/StyxNet queriers and parsers,
  concurrent aggregation, rate limiting/backoff, rotated headers),
  `url_normalizer` (canonical URL normalization + per-run deduplication with
  `source_engines`), `page_inspector` (page-fetch evidence schema with
  `profile_match` / `weak_mention` / `not_found` / `blocked` / `error`
  signals, metadata, JSON-LD and identity fields), `proxy_manager` (opt-in
  proxy harvesting/validation/rotation with class-only logs),
  `report_writer` and `orchestrator`.
- **5,110-entry username source catalog** imported from StyxNet
  `platform_db` (`platform_catalog.json`), with profile metadata extraction
  (display name, bio, avatar, user ID, verified, followers/following,
  location, external links, emails, social handles, JSON-LD).
- **Username reports support html/jsonl and case import** (`--case`).
- **Canonical URL deduplication and hardened request headers** for username
  template checks (retry once on 403/429/503).

### Fixed

- `username --case` was ignored; now imports the username JSON report into
  the case workspace and extracts entities from username profiles.
- `username --format html,jsonl` wrote plain text content under those
  extensions; proper HTML and JSONL writers added.
- Case report import now reads `username`/`summary.username` provenance and
  profile `url`/`bio`/`emails`/`external_links` fields.
- Username concurrency default raised to 32 for the 5,000+ source catalog.
- `ominis search --help` crashed with an argparse format error because
  `%USERPROFILE%` / `%APPDATA%` in the `--styxnet-key` help text were not
  escaped; help now renders for all commands.
- `setup.py` package version was stale at 1.2.8; now 1.5.2.

### Changed

- Version bump to 1.5.2. Proxies remain off by default; `proxy_manager` is
  opt-in.

## 1.5.1 - 2026-12-09

### Added

- **Multi-case workspace support.** ominis case list <root> discovers cases
  under a workspace root; ominis case open <case> re-opens a case, updates
  last_opened_at, and shows a summary.
- **Pivot suggestions.** ominis case pivots <case> suggests next search/username
  pivots from case entities (domains, handles, emails, phones), with JSON output.
- **Full case export.** ominis case export <case> writes a full case JSON
  payload (case metadata + merged observations) for handoff/backup.

### Fixed

- search --case now creates the output directory when --format none is used
  but a JSON report must be written for case import.
- JSON report payloads now use a shared s_payload() helper (consistent schema).

### Changed

- Version bump to 1.5.1.

## 1.5.0 - 2026-12-09

### Added

- **Local investigation case workspace (ominis case).** New case commands for
  investigation workflows: case init, case add, case note, case show,
  and case report. Cases store imported report sources, notes, timeline
  events, and merged observations in a local case.json.
- **Case report import/export.** case add imports Ominis JSON reports,
  dedupes records/profiles/entities across runs, and preserves source/provenance
  metadata. case report exports merged case observations as 	xt/json/csv/md/html/jsonl.
- **Search-to-case integration.** ominis search --case <path> auto-imports
  the run's JSON report into a case (writes JSON if needed).
- **Entity extraction for case correlation.** Imported reports extract
  lightweight entities (domains, handles, emails, phones) for cross-run pivoting.
- **Report model fields for investigations.** SearchReport/JSON now carry
  entities and captures fields (backward-compatible) for investigation
  exports.

### Changed

- Version bump to 1.5.0.

## 1.4.0 - 2026-12-08

### Added

- **Machine-readable doctor output.** ominis doctor --json prints structured
  check results (Python, imports, TLS CA, StyxNet key status, direct HTTPS
  check) for automation and troubleshooting.
- **JSONL report export.** --format jsonl writes one JSON object per line
  (summary, results, profiles) for pipeline-friendly ingestion.
- **ll format alias.** --format all exports every supported report format
  (	xt,json,csv,md,html,jsonl) in one run.

### Changed

- JSON reports now include 	ool and 	ool_version in summary for
  provenance.
- Version bump to 1.4.0.

## 1.3.0 - 2026-12-08

### Added

- **Self-contained HTML report export.** --format html (or combined with
  	xt,json,csv,md,html) writes a shareable HTML report with summary cards,
  mention/profile/entity tables, detection signals, and capture details. No
  external assets or scripts.
- **Full multi-format CLI reporting.** Reports can be exported as 	xt, json,
  csv, md, and html (or 
one for raw console-only runs), with safe
  file names for any query.

### Changed

- Version bump to 1.3.0.

## 1.2.8 - 2026-11-22

### Fixed

- Known profiles from StyxNet now merge page-scan evidence from matching search
  records. Verified status, page signal, and confidence are preserved instead
  of being discarded by `setdefault`.

### Added

- Documented downstream StyxNet integration in `docs/STYXNET_INTEGRATION.md`.
- Clarified that Ominis is free and standalone, and that `--styxnet` is optional.

### Changed

- Removed unused source imports and unused local variables.
- No standalone Ominis search or username behavior changed by the cleanup.


## 1.2.7 / Workstation 1.0.7 - 2026-11-09

### Added

- Search and username results on the command line now report the same detection
  depth as the workstation. Each profile row carries its handle, category,
  confidence, detecting signal, and lead strength, and each report summarizes
  matched leads and results that resolve to a profile. The console and the
  `txt`, `json`, `csv`, and `md` writers all include the new fields, so
  `--format none` still prints them.
- Search enriches records the page scan did not reach, and merges detection
  depth when a duplicate profile appears, instead of keeping whichever record
  arrived first.
- `ominis doctor` reports whether a StyxNet key is ready and which source
  supplied it, without printing the key.

### Changed

- A StyxNet key can come from `--styxnet-key`, `STYXNET_ACCESS_KEY`,
  `OMINIS_STYXNET_KEY`, `~/.config/ominis/styxnet-key.txt`
  (`%USERPROFILE%\.config\ominis\styxnet-key.txt` on Windows), or
  `%APPDATA%\ominis\styxnet-key.txt` when the first file is absent. A key from
  any of these is sufficient; no other configuration is required, and
  `--styxnet` remains the switch that routes the search.

## 1.2.6 / Workstation 1.0.6 - 2026-11-08

### Fixed

- `ominis username --urls FILE` prints one clear line and exits 2 when the
  platform list is missing, unreadable, or contains no URLs. A missing file
  used to raise a `FileNotFoundError` traceback; an empty file used to report
  success after checking nothing.
- `ominis search --proxy ...` validates the endpoint before any request. An
  unsupported scheme or malformed value now exits 2 with a clear message,
  matching the username command, instead of a per-engine warning and exit 1.
- `ominis proxy harvest --out` rejects an existing directory before
  downloading, and a write failure prints one error line instead of a
  traceback.

## 1.2.5 / Workstation 1.0.5 - 2026-11-08

### Fixed

- Windows input files saved with a UTF-8 BOM (Notepad, PowerShell) are read
  correctly. A BOM no longer breaks the first platform URL, the first proxy
  endpoint, or a saved StyxNet key.
- `ominis username` exits non-zero when every checked platform failed, such as
  with a dead proxy. It used to report success with no matches.
- An `--out` path that is an existing file is rejected before the network run
  instead of crashing with a raw traceback afterwards. A report write failure
  now prints one error line.
- An explicitly supplied `--proxy-file` with no endpoints is a usage error
  instead of silently searching without a proxy.
- A reversed `--since`/`--until` range is a usage error instead of a silent
  empty search.
- Username checks no longer print a phantom Windows asyncio traceback
  (`_ProactorBasePipeTransport._call_connection_lost`) when a site resets a
  pooled connection. The site itself is still reported normally.

### Documentation

- The README now shows one current release summary and links here for history
  instead of stacking every version on the project page.

## 1.2.4 / Workstation 1.0.4 - 2026-11-07

### Fixed

- The Windows asyncio proactor no longer prints an `ERROR` traceback when a
  checked site resets a pooled socket during username checks. Only that
  callback is ignored; other loop errors still surface.

## 1.2.3 / Workstation 1.0.3 - 2026-11-07

### Fixed

- Explicit proxy runs work in the windowed workstation. The legacy
  "enable proxy rotation display?" prompt tried to read standard input, which
  a windowed build does not have. Non-interactive callers keep the display off
  and use the proxy; a terminal user can still opt in.
- A leading `@` is accepted in username checks and is treated as notation,
  so `ominis username @AnonCatalyst` checks `AnonCatalyst`. Unsafe names are
  still rejected.
- Workstation executable metadata reports the same version in the fixed and
  string fields.

## 1.2.2 / Workstation 1.0.2 - 2026-11-05

This is the full suite. It is published alongside the patched original
(`v0.5.0`) so anyone relying on the old layout can keep it.

### Added

- Page inspection: the default scan pass fetches the top results and records
  what each page shows: metadata, canonical URL, structured handle
  fields, redirect target, and visible text. Reports carry HTTP status, final
  URL, signal, and detail per row, and profiles inherit that evidence.
  `--no-scan-pages` turns it off; `--scan-limit` caps it.
- Raw-only output: `--format none` prints results and writes no report files.
  The workstation has a matching "Save report files" switch.
- Optional StyxNet search through `--styxnet`, using WinterGate's engine pool.
- Real filters: language, country, and date ranges are passed to each engine
  instead of being accepted and ignored.
- Optional SerpBase-compatible results API for the Google leg.
- Report formats: `txt`, `json`, `csv`, and `md`, with file names that are safe
  for any query.
- A scriptable CLI with subcommands, exit codes, and a `doctor` check.

### Changed

- Environment proxies are opt-in. `HTTP_PROXY`, `HTTPS_PROXY`, and `ALL_PROXY`
  are ignored unless `--use-env-proxy` is passed, so a stale value cannot
  empty every engine.
- Canonical URLs collapse duplicate engine hits, engines are paged in
  lockstep, search plumbing is filtered out, and mentions are counted as whole
  words, including multi-word queries.
- Username checks read Open Graph metadata, canonical links, and structured
  handle fields, so valid TikTok, Twitch, and YouTube profiles are found
  without trusting a footer mention or a soft 404.
- Deep detection keeps the curated platform registry, the original wide
  `social_platforms.json` table, and generic Discourse/Fediverse/forum rules.
- Username checks share one HTTPX client instead of starting a Chromium
  session per URL.

## Earlier releases

Versions before 1.2.2 are documented on the
[GitHub releases page](https://github.com/AnonCatalyst/Ominis-OSINT/releases).
