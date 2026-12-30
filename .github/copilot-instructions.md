# Copilot / coding-agent instructions

Ominis-OSINT is an evidence-first OSINT Identity Verification Engine (Python
3.11.5+, MIT). Keep changes small, testable and honest about what was verified.

## Local setup and tests

```sh
python -m pip install --require-hashes -r requirements/requirements-test.txt
python -m pytest -q
```

The full offline suite runs on Python 3.11 and 3.12. For the optional
Windows workstation tests also install `requirements/requirements-workstation-test.txt` and
set `QT_QPA_PLATFORM=offscreen`:

```sh
QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_workstation.py
```

Tests must stay offline. Use loopback servers, local certificates or fixed
fixtures; never require live third-party sites. Use `python -m build` and
`python -m twine check dist/*` when packaging changes.

## Hard rules

- Never commit secrets, live API keys, tokens or proxy credentials. API keys are
  read at runtime only through `config.env_secret`, `Settings.from_env`, CLI
  flags or the documented StyxNet key file.
- Do not weaken validation to make a test pass. HTTP 200 is a claim, not
  evidence: keep false-positive, soft-404, login-wall, placeholder-PFP and
  missing-profile checks strict.
- StyxNet is the optional upstream search/auth API. Ominis accepts both legacy
  `sgn_...` StyxNet keys and 64-character hex WIC Account API keys / login
  tokens. Keep both paths working.
- Keep dependencies pinned in `setup.py` and the `requirements*.txt` files in
  sync; update `docs/legal/THIRD_PARTY_LICENSES.md` when versions change and
  record missing metadata as missing, never guessed.
- Do not claim verification SPR has not performed. The registry state is
  **observed**, not verified; keep the caveats in `docs/SOFTWARE_PASSPORT.md`
  and release notes. Never present missing evidence as safe/trusted/compliant.
- Keep README claims (test counts, feature statements) true; update them only
  from an actual run.
- Do not edit generated build output (`build/`, `dist/`, `*.egg-info/`) or
  private local environments.

## Release checklist (maintainers)

A published version is immutable. Bump all of these together:

- `ominis_src/__init__.py` (`__version__`)
- `setup.py` (`version`)
- README badge `?v=X.Y.Z`, "Current engine" line and "What's new in X.Y.Z"
- `docs/changelog/CHANGELOG.md`, `workstation.iss` engine comment and
  `docs/workstation/README.md` current engine line
- version assertions in `tests/test_quality_of_life.py`,
  `tests/test_username_pipeline.py` and `tests/test_workstation.py`

Then run the full offline test suite, commit to `main`, create an annotated tag
`vX.Y.Z`, push the tag, and let `.github/workflows/publish.yml` build and attest
the distributions. Upload the attested wheel/sdist to PyPI and attach the same
files plus `SHA256SUMS-vX.Y.Z.txt` to the GitHub Release. Verify the digests on
PyPI and GitHub match the attested workflow artifact.

## Where things live

- `ominis_src/`: CLI engine (search, username verification, email intelligence,
  page inspection, validation, reports, case workspace, StyxNet client).
- `ominis_engine/`: embeddable SDK facade.
- `ominis_workstation/`: optional Windows Qt desktop front end.
- `tests/`: offline pytest suite; add a focused test for every behavior change.
- `docs/`: methodology, integration, legal/licence/SPR records, changelog.

When unsure, prefer a small additive change, run the tests, and describe what
was actually verified and what was not.
