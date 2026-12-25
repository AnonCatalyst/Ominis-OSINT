# Repository maintenance automation

Ominis-OSINT uses free GitHub automation plus Copilot/agent instructions so
maintenance does not depend on someone remembering every recurring chore.

## Bots and workflows

| Mechanism | Trigger | What it does |
| --- | --- | --- |
| `tests.yml` | Push, pull request | Offline pytest on Python 3.10/3.11/3.12, wheel build, Windows headless Qt workstation tests |
| `weekly-health.yml` | Weekly schedule, manual | Re-runs the offline suite on Python 3.10/3.12, builds sdist+wheel and runs `twine check` |
| `publish.yml` | Version tag `v*`, manual | Builds and attests Python distributions (GitHub artifact provenance), publishes GHCR image; manual PyPI job reuses the attested files |
| `labeler.yml` + `labeler.yml` config | Pull request | Labels PRs by area (`docs`, `tests`, `ci`, `dependencies`, `security`) |
| `issue-triage.yml` | New/edited issue or PR | Labels issues by area/keywords and `needs-triage` when no type label, labels PR size (`size/XS`..`size/XL`), welcomes first-time reporters/contributors with the offline test command |
| `stale.yml` | Weekly schedule, manual | Marks issues/PRs stale after 90 days and closes after 30 more unless pinned/security/keep |
| `dependency-review.yml` | Pull request | Fails PRs introducing high-severity dependency advisories and comments summary |
| `scorecard.yml` | Weekly schedule, push to main, branch protection, manual | Runs OpenSSF Scorecard, publishes the score, uploads SARIF and sends it to code scanning |
| Dependabot (`dependabot.yml`) | Weekly Monday | Groups pip runtime, GitHub Actions and Docker updates into PRs |
| CodeQL | Push to main, PRs (GitHub default setup) | Static analysis for Python and GitHub Actions |
| `copilot-setup-steps.yml` | Manual, edits to itself/instructions/requirements | Installs test dependencies, byte-compiles the package and runs fast offline smoke tests so GitHub Copilot coding agent starts ready |
| `.github/copilot-instructions.md`, `AGENTS.md`, `.github/instructions/`, `.github/prompts/` | Read by Copilot/agents | Project rules, test commands, release checklist, review checklist and reusable prompts for bugfix/release/review |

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

## Safety notes

- Automation never receives live API keys except the private `PYPI_API_TOKEN`
  Actions secret used by the manual `pypi` job.
- `pull_request_target` is used only for metadata bots (labeler and PR sizing);
  they do not check out or run pull-request code.
- Issue/PR triage and size bots only call the GitHub REST API for labels and
  comments; they never receive secrets beyond `GITHUB_TOKEN`.
- Stale automation never closes issues labelled `pinned`, `security` or `keep`.
