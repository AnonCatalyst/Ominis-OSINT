# Agent guide

See [`.github/copilot-instructions.md`](.github/copilot-instructions.md) for the
full coding-agent and maintainer guide.

Quick facts:

- Python 3.11.5+ package; run tests with `python -m pytest -q` (offline suite).
- Keep `setup.py` pins in sync with `requirements*.txt`; update
  `docs/legal/THIRD_PARTY_LICENSES.md` when versions change.
- Never commit secrets or live keys. API keys come from CLI flags, environment
  variables or the documented key file only.
- StyxNet upstream accepts legacy `sgn_...` keys and 64-hex WIC Account API
  keys / login tokens; keep both supported in `ominis_src/styxnet.py`,
  `ominis_src/config.py`, `ominis_src/cli.py` and the workstation backend.
- SPR state is **observed**, not verified. Keep `docs/SOFTWARE_PASSPORT.md`
  caveats and never claim unverified evidence is safe or verified.
- Release versions are immutable; bump every version reference listed in the
  guide, run all tests, tag, and verify PyPI/GitHub digests and attestations.
