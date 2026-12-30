# Repository maintenance automation

Ominis-OSINT uses free GitHub automation plus Copilot/agent instructions so
maintenance does not depend on someone remembering every recurring chore.

## Bots and workflows

| Mechanism | Trigger | What it does |
| --- | --- | --- |
| `tests.yml` | Push, pull request | Offline pytest on Python 3.11/3.12, wheel build, Windows headless Qt workstation tests; installs from hash-pinned `requirements*.txt` with `--require-hashes` |
| `weekly-health.yml` | Weekly schedule, manual | Re-runs the offline suite on Python 3.11/3.12, builds sdist+wheel and runs `twine check` with hash-pinned `requirements/requirements-build.txt` |
| `publish.yml` | Version tag `v*`, manual | Builds and attests Python distributions (GitHub artifact provenance), publishes GHCR image; manual PyPI job reuses the attested files with hash-pinned build/upload tooling |
| `hadolint.yml` | Dockerfile changes, manual | Hadolint v3.5.0 static analysis of `Dockerfile` and `.clusterfuzzlite/Dockerfile` |
| `fuzz.yml` + `fuzz/fuzz_parsers.py` + `.clusterfuzzlite/` | Relevant push/PR, manual | Atheris 3.1.0 smoke-fuzzing of URL, report-filename and page-validation parsers (60 seconds per run); ClusterFuzzLite `Dockerfile` and `build.sh` included for longer runs |
| `labeler.yml` + `labeler.yml` config | Pull request | Labels PRs by area (`docs`, `tests`, `ci`, `dependencies`, `security`) |
| GitHub App **Ominis OSINT Maintainer** (`/opt/ominis-app/webhook.py`) | Issues, PRs, issue comments via hosted webhook | Applies issue area labels + `needs-triage`, first-time reporter welcome, PR size labels, first-time PR welcome and maintainer `/triage` command; logs minimal delivery metadata + health |
| `stale.yml` | Weekly schedule, manual | Marks issues/PRs stale after 90 days and closes after 30 more unless pinned/security/keep |
| `dependency-review.yml` | Pull request | Fails PRs introducing high-severity dependency advisories and comments summary |
| `scorecard.yml` | Weekly schedule, push to main, branch protection, manual | Runs OpenSSF Scorecard, publishes the score, uploads SARIF and sends it to code scanning |
| `gitleaks.yml` | Push, PR, weekly schedule, manual | Full-history Gitleaks v8.30.1 secret scan (official CLI, redacted output) |
| `pip-audit.yml` | PR on dependency files, weekly schedule, manual | pip-audit 2.10.1 (hash-pinned in `requirements/requirements-pip-audit.txt`) over runtime and test requirements |
| `links.yml` + `.lychee.toml` | Doc changes, weekly schedule, manual | Lychee link checker for Markdown docs/README |
| `renovate.yml` + `renovate.json` | Weekly schedule, manual | Self-hosted Renovate runs with the dedicated **Ominis Renovate** GitHub App token; uses the `pip-compile` manager (uv) to update `requirements*.in` and regenerate hash-pinned `requirements*.txt` locks with low PR concurrency. The Dependency Dashboard is disabled (`dependencyDashboard: false`) so scheduled updates open PRs without recreating a tracking issue |
| `osint-inventory.yml` + `tools/sync_osint_inventory.py` | Weekly schedule, manual | Refreshes `docs/osint/UPSTREAM_INVENTORY.*` from public GitHub metadata/README counts for OpenOSINT, OSINT Framework and awesome-osint; opens a PR when changed |
| Dependabot (`dependabot.yml`) | Weekly Monday | Updates GitHub Actions and Docker dependencies; Python requirements are split to Renovate to avoid duplicate PRs; Dependabot security updates remain enabled |
| GitHub secret scanning + push protection | Built-in | Enabled at repository level; non-provider/validity checks are requested where plan support allows |
| CodeRabbit | Pull requests | AI code review installed on `AnonCatalyst/Ominis-OSINT`; configured by `.coderabbit.yaml` (evidence-first validation, offline tests, SPR caveats guardrails). Onboarding completed; review profile used from repo config |
| LlamaPReview | Pull requests | Free public-repo AI reviewer installed on `AnonCatalyst/Ominis-OSINT` only; Apache-2.0 source; up to 3 admitted review attempts/repo/day within a shared 100/day limit; COMMENT reviews only |
| Dosu (`@dosubot`) | Issues, PRs, discussions | Installed on `AnonCatalyst/Ominis-OSINT` only; agent created in Mention mode for PRs/issues/discussions, grounded in the org Library with this repo added as a GitHub source; free/Pro trial tier |
| CodeQL | Push to main, PRs (GitHub default setup) | Static analysis for Python and GitHub Actions; Hadolint adds Dockerfile SAST in Scorecard |
| `copilot-setup-steps.yml` | Manual, edits to itself/instructions/requirements | Installs test dependencies, byte-compiles the package and runs fast offline smoke tests so GitHub Copilot coding agent starts ready |
| `.github/copilot-instructions.md`, `AGENTS.md`, `.github/instructions/`, `.github/prompts/` | Read by Copilot/agents | Project rules, test commands, release checklist, review checklist and reusable prompts for bugfix/release/review |
| `.github/github-app-manifest.json`, `.github/renovate-app-manifest.json` | Interactive registration | Least-privilege manifests for **Ominis OSINT Maintainer** (triage webhook) and **Ominis Renovate** (Renovate dependency PRs) |
| `app-maintenance.yml` | Weekly schedule, manual | Mints a short-lived installation token for **Ominis OSINT Maintainer** (`actions/create-github-app-token`), ensures maintenance labels exist and writes a repo audit summary |

## Using free Copilot / coding agents

- GitHub Copilot coding agent reads `AGENTS.md`,
  `.github/copilot-instructions.md` and `.github/instructions/*.instructions.md`
  from the default branch and runs the `copilot-setup-steps` workflow before
  editing. Assign an issue to Copilot (or use the Copilot PR review suggestions
  where available) with a focused prompt. Reusable prompts for common tasks
  live in `.github/prompts/` (`bugfix`, `release`, `review`).
- Ask agents to run `python -m pytest -q` and, for packaging or version edits,
  `python -m build` and `python -m twine check dist/*` before proposing a PR.
- Free/local coding agents can follow the same guide in `AGENTS.md`; no paid
  service is required.

## Labels used by automation

The workflows expect these labels to exist: `docs`, `tests`, `ci`,
`dependencies`, `security`, `stale`, `needs-triage`, and `size/XS`, `size/S`,
`size/M`, `size/L`, `size/XL`. Create them under Issues -> Labels if a fork
disables them; the workflows also create missing labels on first use.

## Release flow (maintainers)

1. Follow the release checklist in `.github/copilot-instructions.md` and bump
   every version reference.
2. Run the full offline suite locally (`QT_QPA_PLATFORM=offscreen` for the
   workstation tests on Windows).
3. Commit to `main`, create an annotated tag `vX.Y.Z` and push it.
4. Wait for the `Release` workflow `dist` job; it builds and signs provenance
   attestations for the wheel and sdist.
5. Download the attested `python-dist` artifact, upload those exact files to
   PyPI (`twine upload`), upload the same files plus `SHA256SUMS-vX.Y.Z.txt` to
   a non-draft GitHub Release, and verify PyPI/GitHub digests match.
6. Keep the StyxNet upstream auth compatibility tested (`sgn_...` keys and
   64-hex WIC Account API keys) and keep the SPR caveats in
   `docs/SOFTWARE_PASSPORT.md` current; the next SPR refresh is 2027-01-23.

## GitHub App: Ominis OSINT Maintainer

The **Ominis OSINT Maintainer** GitHub App is registered and installed on
`AnonCatalyst/Ominis-OSINT` only (`repository_selection: selected`):

- App id: `6387856`; slug: `ominis-osint-maintainer`; installation id:
  `197225711`.
- App page: <https://github.com/apps/ominis-osint-maintainer>
- Permissions: `metadata: read`, `issues: write`, `pull_requests: write`,
  `contents: read`, `checks: read`, `actions: read`.
- Events: `issues`, `pull_request`, `issue_comment`.
- Webhook: **active**, URL `https://wintergate.org/ominis-app/webhook`
  (content type JSON, SSL verification on, HMAC secret configured).
- Repo side wiring: repository variable `OMINIS_APP_ID` and encrypted secret
  `OMINIS_APP_PRIVATE_KEY`. The private key itself lives outside the repository
  in the restricted `.config/ominis` folder and is never committed or printed.
- `app-maintenance.yml` mints a short-lived installation token with
  `actions/create-github-app-token`, ensures maintenance labels exist and
  writes an audit summary on a weekly schedule or manual dispatch.

### Hosted webhook receiver and monitoring

The webhook receiver runs on the WinterGate VPS as
`ominis-app-webhook.service` (loopback `127.0.0.1:9984`, `www-data`, hardened
systemd unit):

- `/opt/ominis-app/webhook.py` verifies `X-Hub-Signature-256` HMAC, rejects
  bad signatures with 401, enforces a 1 MiB payload cap, stores only minimal
  delivery metadata in `/var/lib/ominis-app/events.db` (SQLite) and updates
  `/var/lib/ominis-app/status.json`. It never logs payload bodies or secrets.
  Retention is bounded: entries older than 30 days are pruned, the table is
  capped at 5,000 rows and SQLite WAL is checkpointed daily/at startup.
- Resource guards on `ominis-app-webhook.service`: `MemoryHigh=64M`,
  `MemoryMax=128M`, `MemorySwapMax=32M`, `TasksMax=32`, `LimitNOFILE=256`,
  `CPUQuota=10%`, `Nice=10`, `StartLimitIntervalSec=0`, journal rate limit
  50 lines / 30 s, `Restart=always` / `RestartSec=5`, and hardened systemd
  isolation (`www-data`, `ProtectSystem=strict`, `ReadWritePaths=/var/lib/ominis-app`).
  Current RSS is ~27 MB, well under the soft cap.
- Public reachability is an additive Caddy origin route `/ominis-app/*` ->
  `127.0.0.1:9984` (excluded from the WIC maintenance gate only for this
  webhook/health prefix; backup
  `/opt/wintergate/backups/Caddyfile.origin.pre-ominis-app-20261225_052431`).
- Health: `GET https://wintergate.org/ominis-app/health` (and loopback
  `/api/health` for autorecovery) returns service status, version, uptime and
  delivery count.
- Monitoring and reboot chain: `ominis-app-webhook-monitor.timer` runs every
  15 minutes and checks `http://127.0.0.1:9984/health` (oneshot unit also capped
  at `MemoryMax=32M`, `CPUQuota=5%`, `TimeoutStartSec=15`); failures log to
  journald. The service is enabled in `multi-user.target`, `Restart=always`
  with no start-rate lockout, is monitored by `wg-vps-autorecovery` (health
  port 9984, soft/hard memory watch 64/96 MB with auto-restart), and
  `wintergate-boot-check` verifies both the timer and `/health` at boot. Tested
  by stopping the unit: autorecovery restarted it and logged
  `RECOVERED successfully (active)`.
- Secret handling: `GITHUB_WEBHOOK_SECRET` is only in
  `/etc/ominis-app/webhook.env` (root-owned 0600) and loaded by systemd.
- End-to-end verification: GitHub delivery
  `3861554363170291712` (redelivered `ping`) returned HTTP 200 and was stored
  as delivery `a191d6e4-0022-11f2-9590-e6c926ea2499`. Retention test pruned
  >30-day and >5,000-row entries successfully.

The least-privilege manifest used to create the app (and available for
recreation/audit) is `.github/github-app-manifest.json`. If the app is ever
removed, the Actions bots above already cover labels, sizing, stale, dependency
review, Scorecard, Dependabot and Copilot setup without installing an app.

### GitHub App: Ominis Renovate

A second dedicated app, **Ominis Renovate** (id `6388075`, slug
`ominis-renovate`, installation `197231340`), is installed on
`AnonCatalyst/Ominis-OSINT` only:

- Permissions: `metadata`/`checks`/`statuses`/`vulnerability_alerts` read;
  `contents`, `pull_requests`, `workflows`, `issues` write. No webhook events.
- Repo wiring: variable `RENOVATE_APP_ID` and encrypted secret
  `RENOVATE_APP_PRIVATE_KEY`; manifest at `.github/renovate-app-manifest.json`.
- `renovate.yml` mints a short-lived installation token and runs
  `renovatebot/github-action` with `renovate.json`. Renovate manages
  `requirements*.txt` updates (grouped non-major, `prConcurrentLimit: 2`),
  while Dependabot keeps GitHub Actions/Docker current and security updates on.
  The Dependency Dashboard is disabled explicitly (`"dependencyDashboard": false`)
  because `config:recommended` enables it and Renovate kept reopening issue
  #141 for an awaiting-schedule pip-compile refresh; scheduled updates still
  open normal PRs. Verified: manual dispatch succeeded after the dashboard was
  disabled and did not recreate issue #141.

### Third-party review and AI apps

- **CodeRabbit** (`coderabbitai`): installed on the repo, onboarding completed,
  config in `.coderabbit.yaml`; it reviews pull requests using the repo guardrails.
- **LlamaPReview**: installed and restricted to `AnonCatalyst/Ominis-OSINT`.
  Free for public repos, COMMENT-only AI reviews, up to 3 admitted attempts per
  repo per UTC day within a shared 100/day capacity; no required merge check.
- **Dosu** (`dosubot`): installed on `AnonCatalyst/Ominis-OSINT` only; Library
  source added for this repo and an Agent created (Mention mode) covering pull
  requests, issues and discussions. Free/Pro trial; mention `@dosu` to ask it.

### Secret scan baseline

`gitleaks.yml` runs the official Gitleaks CLI over full history with
`.gitleaks.toml`. The config allowlists only (a) the synthetic repeated-hex WIC
test fixture under `tests/`, and (b) the known historical file
`src/api_key.json` at commit `28dacab...` (removed later in `78fb523`). Treat
that legacy key as exposed: rotate/revoke it with its upstream provider if it
was ever live. New secrets outside those baseline entries fail the workflow.

### Dependency pinning and fuzzing

- Direct Python inputs live in `requirements*.in`. The matching
  `requirements*.txt` files are `uv pip compile --universal --generate-hashes`
  locks (all platforms hashes, environment markers for Python 3.11.5+ where
  needed) and every CI/install command uses `--require-hashes`.
- `uv pip compile --universal --python-version=3.11.5 --generate-hashes requirements/requirements.in --output-file=requirements/requirements.txt`
  (and the analogous commands recorded in each lock header) regenerates a
  lock; Renovate's `pip-compile` manager runs the same header command when it
  updates a `.in` file.
- `Dockerfile` pins its Python base image by digest; Dependabot keeps Docker
  and GitHub Actions pins current.
- Fuzzing uses Atheris 3.1.0 on Linux (`requirements/requirements-fuzz.txt`) with a
  ClusterFuzzLite configuration (`.clusterfuzzlite/Dockerfile` base pinned by
  digest, `.clusterfuzzlite/build.sh` installs hash-pinned dependencies).
- `tests/test_packaging.py` reads the direct inputs from `requirements/requirements.in`;
  `.github/workflows/hadolint.yml` pins Hadolint by commit SHA.

### Scorecard status

At the time of the 1.6.4/1.6.5 documentation updates, the Security tab showed
**0 open code-scanning alerts**; check the Security tab for current state.
Pinned-Dependencies, Token-Permissions, Fuzzing, SAST and Vulnerabilities
alerts were fixed at that time. Three structural alerts were dismissed with
documented rationale:

- **Branch-Protection**: score 8/10. `main` enforces strict required checks,
  linear history, conversation resolution, force-push/deletion blocking, one
  code-owner approval, stale-review dismissal and last-push approval. Full
  10/10 would require `enforce_admins=true` and two reviewers, locking out the
  solo maintainer (no self-approval; CODEOWNERS is `@AnonCatalyst`), so admin
  bypass is intentionally retained.
- **Code-Review**: recent changesets are mainly direct/bot updates that cannot
  be independently approved retroactively; normal PRs now require code-owner
  review. This is a solo-maintainer limitation.
- **CII-Best-Practices**: no badge is claimed. Scorecard gives full credit only
  for Gold, and self-certifying the full Gold criteria is a separate audit.
- **Vulnerabilities** (addressed at the time): Scorecard had flagged `soupsieve==2.10` from the
  Python 3.10 branch. Minimum Python is now 3.11.5+ and every lock resolves
  `soupsieve==4.1.6`.

### CLI help and command reference

- `ominis -h`/`--help` and every subcommand help print the original ASCII-art
  wordmark, author, version, motto and support links via
  `ominis_src/branding.py`; `ominis help [command]` resolves command paths.
- Arch Linux is detected from `/etc/os-release`/`/etc/arch-release` and gets a
  plain header instead of ASCII art; `OMINIS_PLAIN_HELP=1` forces plain output
  anywhere and `OMINIS_ASCII_ART=1` forces the art off Arch.
- `docs/COMMANDS.md` is the full command/option guide with onboarding, exit
  codes, environment variables and StyxNet troubleshooting;
  `docs/COMMANDS.csv` is the machine-readable command list.
- `docs/HELP_MENU.md` presents the real help-menu screenshots under
  `docs/screenshots/help-menu-*.png`; `docs/SBOM.md` and `docs/SBOM.csv` are
  generated by `python tools/sbom_inventory.py` (with
  `docs/legal/THIRD_PARTY_LICENSES.md`) to reconcile the manifest-derived SBOM
  and record observed upstream licences. `.syft.yaml` enables Syft 1.58+
  PyPI licence enrichment from the repository root.

## Safety notes

- Automation does not receive live API keys except the private `PYPI_API_TOKEN`
  Actions secret used by the manual `pypi` job and the `OMINIS_APP_PRIVATE_KEY`
  secret used to mint short-lived GitHub App installation tokens.
- The webhook receiver only listens on loopback behind Caddy, verifies GitHub
  HMAC signatures and stores minimal delivery metadata; the webhook secret is
  root-owned 0600 in `/etc/ominis-app/webhook.env`.
- `pull_request_target` is used only for metadata bots (labeler and PR sizing);
  they do not check out or run pull-request code.
- Issue/PR triage and size bots only call the GitHub REST API for labels and
  comments; they do not receive secrets beyond `GITHUB_TOKEN`.
- Stale automation is configured not to close issues labelled `pinned`,
  `security` or `keep`.
