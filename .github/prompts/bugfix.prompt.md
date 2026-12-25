---
mode: agent
description: Diagnose and fix a reported Ominis-OSINT bug with offline tests
---

Fix the reported bug with the smallest safe change.

1. Read `.github/copilot-instructions.md` and `AGENTS.md`.
2. Reproduce the bug with an offline test first when possible.
3. Identify the smallest affected module in `ominis_src/`, `ominis_engine/` or
   `ominis_workstation/`. Do not weaken validation or false-positive rules to
   make a test pass.
4. Add or update focused tests under `tests/`. Keep all tests offline.
5. Run `python -m pytest -q` (and `QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_workstation.py` if the workstation changed).
6. Summarize the root cause, the files changed, the exact tests run, and any
   part that was not verified.
