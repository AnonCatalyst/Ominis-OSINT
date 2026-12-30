# InsightHub (formerly Ominis Investigation Workstation)

**InsightHub** is the official name of this native Windows desktop application for the Ominis engine. It is a real Qt
window built with PySide6 — **not a browser page, not a local web server, and
not an Electron shell**. There is no embedded browser: search results, profile
checks, StyxNet runs, local cases, entity graphs and reports all happen inside one desktop window.

- InsightHub version: **1.3.1**
- Engine bundled in the 1.3.1 build: **Ominis OSINT Identity Verification Engine 1.7.2**
- Platform: Windows 10/11, 64-bit
- License: MIT

![Workstation overview](screenshots/01-overview.png)

## Download and install

Download `InsightHub-Workstation-1.3.1-win64-setup.exe` and run it. The installer is
per-user by default, so it does not need administrator rights. It adds a
**Desktop** shortcut, a **Start menu** entry, and an entry under **Settings >
Apps** so the app can be uninstalled normally.

A portable `InsightHub-Workstation-1.3.1-win64.zip` is also published. Unpack it and
run `InsightHub.exe` (keep the `_internal` folder next to it) if you do not
want an installed copy. The 1.3.1 build uses an onedir layout
(`InsightHub.exe` + `_internal\`) instead of a single-file executable, which
avoids the false-positive quarantine that endpoint security tools sometimes
apply to packed one-file PyInstaller builds.

### Updates

Use **Help > Check for updates...** in InsightHub. The app checks the GitHub
release feed (`insighthub-v*` tags), shows the new version and release notes,
and downloads `InsightHub-Workstation-<version>-win64-setup.exe` (installed build) or
`InsightHub-Workstation-<version>-win64.zip` (portable build). When a `SHA256SUMS*` asset
or GitHub asset digest is published, the download is verified before it is
offered. You choose **Restart now**, **Later**, or **Exit without
installing**; choosing **Later** keeps the update ready behind
**Help > Restart to update...** and the status-bar pill so you can restart
when it suits you. The detached update helper waits for InsightHub to exit,
installs silently (or replaces the portable files) and reopens the new
version. A background check runs quietly a few seconds after launch; set
`INSIGHTHUB_DISABLE_UPDATE_CHECK=1` to turn it off.

Upgrading from an earlier Workstation install reuses the same installer
identity, removes the old Workstation build and shortcuts, and installs
InsightHub into its own `%LOCALAPPDATA%\Programs\InsightHub` folder.

If you use the portable build, or move the folder after installing, run
**Tools > Install desktop shortcut...** (also in Settings) to recreate the
Desktop and Start menu shortcuts against the current executable.

The installed app keeps window preferences in the registry and writes reports
only where you ask. The optional StyxNet key file stays in your user profile.
Uninstalling removes the program and its shortcuts; it leaves case reports,
saved preferences, and the StyxNet key file alone.

The build is **unsigned**. Windows SmartScreen may show a warning for an
unknown publisher. No code signing is claimed; see `docs/legal/CODE_SIGNING.md` in the
repository for why.

SHA-256 digests for every release asset are published with the release.

## Three modes

| Mode | What it does |
|---|---|
| **Web search** | Scrapes DuckDuckGo and Bing locally, or calls SerpBase when a key is set. Results are canonicalised, and profiles are detected from URLs plus the page evidence collected by the inspection pass. |
| **Username** | Live identity-verification pipeline: checks 12,500 platform sources over HTTPS (with optional reliable-only/platform/category filters), queries DuckDuckGo+Bing concurrently, deduplicates URLs, inspects the top result pages, extracts full profile metadata (display name, bio, avatar, user ID, followers/following, join date, location, links, emails) and rejects soft-404s, login/search/placeholder/app-shell false positives. |
| **StyxNet** | Streams live progress, ETA, organic results and candidate profiles from WinterGate's engine pool. Results and profiles appear in the Results and Profiles tabs while the run is still in progress. Candidate confidence is capped until you open the profile. |

StyxNet uses the `/api/search/stream` SSE endpoint with live status-bar progress
and ETA, and falls back to the blocking `/api/search` endpoint on older servers.
StyxNet replaces the local engines for that run and falls back to them if the
service errors. It is optional and never enabled by default.

### Access to StyxNet

Access is free right now and will stay free for the foreseeable future. Join
the WinterGate Discord and ask for a key:

<https://discord.gg/Rh2mzmMjMp>

The key is stored in `~/.config/ominis/styxnet-key.txt` (or
`%USERPROFILE%\.config\ominis\styxnet-key.txt`) with the file permissions
tightened to the current account. Both a StyxNet key (`sgn_...`) and a WIC
Account API key / login token (64 hex characters) are accepted. An existing key in
`%APPDATA%\ominis\styxnet-key.txt` is also accepted. Settings never display the
key again; it shows only whether a key is saved and how many characters it has.
You can also use `STYXNET_ACCESS_KEY` or `OMINIS_STYXNET_KEY` if you prefer
environment variables. Client-side limits (one search at a time, 20 per hour,
100 per day, 10 seconds between searches, 200 engines per request) are enforced
by the engine, not by the window, so they hold across terminals too.

## Detection signals

Every profile row says **how** it was detected. The same vocabulary is used in
the results table, the profile table, and the inspector.

| Signal | Meaning | Strength |
|---|---|---|
| **Page metadata** | The page title or Open Graph metadata named the handle at a word boundary. | Strong |
| **Canonical URL** | The page's canonical URL points at the handle, which a soft 404 would not do. | Strong |
| **Redirect** | The template URL redirected to the handle's profile instead of a not-found page. | Strong |
| **Structured data** | JSON-LD or another structured block named the handle. | Strong |
| **Page content** | The handle appears in visible profile content, not a footer mention. | Medium |
| **URL pattern** | The URL shape matched the curated platform registry. The page was not inspected. | Medium |
| **StyxNet candidate** | Returned by StyxNet. Unverified until you open it. | Candidate |
| **No match** | The page loaded but nothing matched the handle. | None |
| **Request error** | The check did not complete. Neither a match nor a confirmed absence. | Error |

The interface carries the same information visually:

- a **Signal** column with a colour per detection type;
- a tinted confidence cell and a numeric confidence, with `—` when the host has
  no registry confidence;
- a **◆** mark on search results that resolve to a detected profile;
- **✓** for found username checks, **✗** for errors, **·** for checked misses;
- an inspector with a confidence meter, the signal in plain language, and a
  reminder that StyXNet results are leads, not proof;
- **Help → Detection signals** (or F1) for the full reference, with the same
  explanation used in the tooltips and the inspector.

Rows are tinted by the strength of the evidence. A checked miss stays neutral,
so confirmed rows stand out. Links open in your default system browser; the
workstation never embeds a web view.

Confidence is not a probability. It reflects the strength of the signal and
the registry entry for that host. Treat anything below 70 as a lead to verify.

## Screenshots

All images are rendered by Qt itself from InsightHub. They show a representative
demo investigation ("Acme Labs") built from synthetic sample data; no real
personal data is shown.

| | |
|---|---|
| ![Overview](screenshots/01-overview.png) | ![Cases workspace](screenshots/02-cases.png) |
| ![Case graph](screenshots/03-graph.png) | ![Results](screenshots/04-results.png) |
| ![Profiles](screenshots/05-profiles.png) | ![Live StyxNet stream](screenshots/06-styxnet-live.png) |

- **Overview:** a completed run with result/profile/engine/elapsed cards, mention
  and detection summaries, and the top leads list.
- **Cases workspace:** local cases with record/profile/entity/source counts,
  investigator notes, pivots, timeline, source provenance and export/bundle tools.
- **Case graph:** the Maltego-style entity/link canvas with the inspector showing
  the selected profile node and its relationships.
- **Results:** page-evidenced results with signal labels, snippet detail and the
  inspector explaining why a row is a lead.
- **Profiles:** detected profiles across platforms with confidence and metadata.
- **Live StyxNet stream:** a run in progress with engine progress, live results,
  live tab counters and candidate profiles.

New pages in 1.3.0:

| | |
|---|---|
| ![Documentation center](screenshots/07-documentation.png) | ![Document Archive](screenshots/08-documenter-archive.png) |
| ![Documenter editor](screenshots/09-documenter-editor.png) | ![Bundles](screenshots/10-bundles.png) |
| ![Settings](screenshots/11-settings.png) | ![Case documents](screenshots/12-cases-documents.png) |

## Cases, graph, documentation and documenter

- **Cases workspace:** create/open/import cases, add runs manually with
  **Add run**, or turn on **Auto-create case for runs** to save each
  completed run automatically (the toggle is **off by default**; if no case
  is active a new case named after the target is created). Detail tabs show
  Notes, Pivots, Timeline, Sources, **Entities** and **Docs**. Entities
  captures handles, domains, emails, phones, URLs, IP addresses, BTC/ETH
  wallets and account IDs. Attached documents are copied into `documents/`
  inside the case, included in case bundles and checked by bundle verify.
- **Entity graph:** colour-coded nodes for every entity kind above plus
  profiles, results, clusters and source queries; drag, pan/zoom, filters,
  inspector details, double-click pivot and PNG export.
- **Documentation:** an offline Documentation center (9 topics, search,
  links to the Documenter and documents folder). Open it from the
  **Documentation** tab or the **Docs** menu.
- **Documenter station:** three pages under the **Documenter** tab:
  **Document Archive** (browse/preview/create/import/rename/delete files and
  folders, **Attach to case**, **Use case folder**), **Documenter** (multi-tab
  editor with file name/type, word and character counts, templates, Save,
  Save as, Save all, Export HTML and **Attach to case**) and **Bundles**
  (create a checksummed ZIP bundle of the documents folder, load a bundle to
  explore its manifest and entries, verify checksums, preview text entries,
  extract selected/all verified files, import into documents, attach verified
  entries to the active case). Unsafe archive paths are rejected.
- **Settings:** **Tools > Settings...** covers report folder, auto-create
  case, StyxNet key/endpoint/engines/scopes, quiet update checks (and Check
  now), documents folder and desktop shortcuts. **Open report folder**
  (`Ctrl+O`) opens the last report folder, or the configured output folder
  when no reports have been written yet.
- **Mouse and clipboard:** right-click menus in Results, Profiles, Overview
  leads, the case list, entity/pivot/document lists, the Document Archive,
  bundle entries, graph nodes and Inspector text offer quick actions
  (inspect, open, copy link/title/row, pivot, attach, extract). Inspector and
  preview text is selectable; `Ctrl+C` copies table selections and standard
  copy/paste works in every text field.

## Page inspection

Web searches fetch the top result pages by default and record what each page
shows. The case panel controls the pass:

- **Read result pages and verify profiles** turns the pass on or off.
- **Pages to inspect** caps how many of the top results are fetched.

The results table gains a **Signal** column once pages have been read, and the
inspector shows the HTTP status, final URL after redirects, page title, and a
plain-language detail. A profile returned only by a URL shape is kept as a lead
but its confidence is capped until page evidence confirms it. Pages that block
the client are reported as errors, not matches.

## Username verification controls

The **Username check** panel exposes the live identity-verification pipeline:

- **Reliable curated sources only** limits the check to the curated reliable
  platform set for faster runs; leave unchecked to sweep the full 12,500-source
  catalog.
- **Platform filter** (comma-separated names or hosts, e.g. `github, x.com`)
  and **Category filter** (e.g. `dev, social`) narrow the catalog.
- **Live pages to inspect** caps how many deduplicated search-result pages are
  fetched and inspected.
- **Parallel checks** controls concurrency (default 32).

The overview summarizes raw results, deduplicated results, pages fetched and
signal counts; the Profiles inspector shows the full extracted profile
metadata alongside the verification evidence.

## Reports

Every finished run writes the formats selected in the case panel (`txt`,
`json`, `md`, and optionally `csv`) to the chosen folder. The default is
`Documents\Ominis Cases`. **Open report folder** opens the last run's folder.
Clear **Save report files** to keep results in the window only: no folder is
created and no files are written.

Reports are plain files. Nothing is uploaded anywhere. The StyxNet key is never
written into a report. Scanned rows include the HTTP status, final URL, signal,
detail, and page title/description fields.

## Proxies

Proxies are optional and off by default. The workstation never downloads,
validates, or scrapes a proxy list on its own. The case panel has two separate
controls:

- **Route through a proxy pool** enables the endpoint box. One endpoint per
  line; bare `host:port` is treated as HTTP, and `http://`, `https://`,
  `socks5://`, and `socks5h://` are accepted. Entries stay in memory for the
  session and are not written to a report or the activity log.
- **Use system proxy environment** honours `HTTP_PROXY`, `HTTPS_PROXY`, and
  `ALL_PROXY`, but only while the pool control is enabled. Without it, those
  variables are ignored, so a stale value cannot silently empty a run.

An explicit pool is not silently bypassed. If the available endpoints fail, the request fails
and the activity log says so. **Environment check** tests the direct route and
shows whether proxy variables are set without printing their values (they can
contain credentials).

## Run from source

Python 3.11.5 or newer:

```sh
python -m pip install --require-hashes -r install/requirements.txt
python -m pip install PySide6
python ominis_workstation.py
```

or:

```sh
python -m ominis_workstation
```

Verify a build without touching the network:

```sh
python -m ominis_workstation --smoke build-smoke.txt
```

The smoke report checks the window, icon, stylesheet, tabs, and imports, and
exits non-zero if the window itself did not come up. Add a `.png` path to save
a render of the window instead.

## Build the executable

On Windows, in the repository root:

```sh
python -m pip install PyInstaller
pyinstaller --noconfirm --clean install\workstation.spec
```

The result is `dist\InsightHub\InsightHub.exe` plus the `dist\InsightHub\_internal\`
folder, containing the Qt runtime, the Ominis engine, both detection tables,
the case workspace and entity-graph view. The spec builds an onedir bundle
(not a single-file self-extracting exe) and excludes Qt WebEngine on purpose:
there is no browser in this application.

## Build the installer

Install [Inno Setup 6](https://jrsoftware.org/isinfo.php), then compile
`install\workstation.iss` from the repository root after PyInstaller:

```sh
ISCC.exe install\workstation.iss
```

Installer/build scripts and the hash-pinned requirement manifests live in
`install/`; see [`install/README.md`](../../install/README.md) for the full
layout and the CLI installer (`install/setup.iss`).

The result is `dist\InsightHub-Workstation-1.3.1-win64-setup.exe`. The installer is
per-user, so testing it does not require an administrator shell. It contains
the same `InsightHub.exe` + `_internal\` files as the portable zip plus
`README.md`, `LICENSE`, `docs/legal/TRADEMARKS.md`,
`docs/legal/CODE_SIGNING.md` and `insight-hub.umbra`.

## Tests

InsightHub keeps the existing left-hand run options, tabbed workspace, right
inspector and activity log, and adds:

- **Cases tab:** choose a workspace folder, create/open cases, import JSON
  reports, add the current run automatically, write investigator notes,
  review suggested pivots, read the timeline/sources, export reports/JSON,
  bundle a case and verify bundles. Case data stays local in `case.json` plus
  a `sources/` snapshot folder.
- **Graph tab:** a Maltego-style entity/link canvas built from the active case.
  Nodes are colour-coded by type (handle, domain, email, phone, profile, result,
  cluster, source query). Drag nodes, scroll to zoom, drag the background to
  pan, search/filter by type, inspect a node in the right panel, double-click a
  node to load it as the next investigation target, and export the graph as PNG.
- **Live StyxNet stream:** determinate progress bar with engine counts and ETA,
  live result/profile previews in their tabs and live tab counters.
- **Luxury WinterGate theme:** the existing dark navy style refined with
  champagne-gold accents and subtle sapphire gradients.

The headless Qt tests cover payload mapping, detection labels, default sort
order, the inspector, mode synchronisation, live graph updates, case
management, pivot loading, and key handling:

```sh
python -m pytest tests/test_workstation.py -q
```

The full suite covers the command line engine:

```sh
python -m pytest -q
```

## Identity and licence

MIT licensed. Maintained by [AnonCatalyst](https://github.com/AnonCatalyst) with
the [WinterGate Intelligence Collective](https://wintergate.org). The
collective is independent and unincorporated. This project is not affiliated
with any platform it checks.

Use it on your own presence or with permission. Ominis only reads public pages,
but a search can still be intrusive. You are responsible for the law, the
site's terms, and the people whose data you touch.
