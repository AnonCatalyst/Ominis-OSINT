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
| `stale.yml` | Weekly schedule, manual | Marks issues/PRs stale after 90 days and closes after 30 more unless pinned/security/keep |
| `dependency-review.yml` | Pull request | Fails PRs introducing high-severity dependency advisories and comments summary |
| Dependabot (`dependabot.yml`) | Weekly Monday | Groups pip runtime and GitHub Actions updates into PRs |
| CodeQL | Push to main, PRs (GitHub default setup) | Static analysis for Python and GitHub Actions |
| `copilot-setup-steps.yml` | Manual, edits to itself | Pre-installs test dependencies so GitHub Copilot coding agent can run tests immediately |
| `.github/copilot-instructions.md`, `AGENTS.md`, `.github/instructions/` | Read by Copilot/agents | Project rules, test commands, release checklist and validation/SPR guardrails |

## Using free Copilot / coding agents

- GitHub Copilot coding agent reads `AGENTS.md` and
  `.github/copilot-instructions.md` from the default branch and runs the
  `copilot-setup-steps` workflow before editing. Assign an issue to Copilot (or
  use the Copilot PR review suggestions where available) with a focused prompt.
- Ask agents to run `python -m pytest -q` and, for packaging or version edits,
  `python -m build` and `python -m twine check dist/*` before proposing a PR.
- Free/local coding agents can follow the same guide in `AGENTS.md`; no paid
  service is required.

## Labels used by automation

The workflows expect these labels to exist: `docs`, `tests`, `ci`,
`dependencies`, `security`, `stale`. Create them under Issues -> Labels if a
fork disables them; `actions/labeler` will also create missing labels on its
next run.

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
- `pull_request_target` is used only for the labeler, which does not check out
  or run pull-request code.
- Stale automation never closes issues labelled `pinned`, `security` or `keep`.
