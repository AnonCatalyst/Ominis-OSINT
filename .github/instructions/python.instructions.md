---
applyTo: "**/*.py"
---

- Target Python 3.10+ syntax; the suite is tested on 3.10, 3.11 and 3.12.
- Keep tests offline: no live network calls or real credentials.
- Prefer small pure helpers and explicit error messages; preserve existing
  public function signatures unless the change requires otherwise.
- Validate external input at boundaries; never log or echo API keys, tokens or
  proxy credentials.
- For search/username validation, follow the existing evidence model: HTTP 200
  alone is never a positive match.
- If you change packaging or pinned dependency versions, update
  `docs/legal/THIRD_PARTY_LICENSES.md` and run the full offline suite.
