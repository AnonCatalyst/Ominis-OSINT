---
mode: agent
description: Prepare and verify an Ominis-OSINT release bump and notes
---

Prepare the next Ominis-OSINT release using the checklist in
`.github/copilot-instructions.md`.

1. Bump the version in `ominis_src/__init__.py`, `setup.py`, README badge and
   current-engine line, `docs/changelog/CHANGELOG.md`, `install/workstation.iss`,
   `docs/workstation/README.md`, and the version assertions in tests.
2. Verify `setup.py` pins match `requirements*.txt`; update
   `docs/legal/THIRD_PARTY_LICENSES.md` only with observed metadata.
3. Add concise release notes. Keep SPR caveats accurate (observed, not
   verified; next refresh 2027-01-23) and never claim unverified evidence.
4. Run `python -m pytest -q`, then `python -m build --no-isolation --outdir dist_test`
   and `python -m twine check dist_test/*` (remove `dist_test` afterwards).
5. Run `git diff --check`, summarize changed files, test results and the exact
   tag/release steps still required by a maintainer.
