---
applyTo: "tests/**/*.py"
---

- Tests must be offline: use loopback servers, local certs, fixtures and
  monkeypatch; never call live third-party sites or require real keys.
- Prefer focused behavior tests over broad snapshot tests; assert the public
  result and important failure paths.
- Do not weaken assertions to accommodate a bug; fix the implementation or add
  an explicit regression case.
- Run `python -m pytest -q` before proposing a change. For workstation tests set
  `QT_QPA_PLATFORM=offscreen`.
