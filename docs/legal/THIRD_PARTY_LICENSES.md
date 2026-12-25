# Third-party licence metadata

Ominis-OSINT itself is MIT licensed (see [LICENSE](../../LICENSE)). This table
records the licence metadata published on PyPI for the versions pinned in
`requirements*.in` (locked with hashes in the matching `requirements*.txt` files)
and `setup.py`, read on 2026-12-24. It is an observation, not legal advice and
not a substitute for each project's own licence files.

Where upstream PyPI metadata supplies an SPDX expression, it is shown as
published. Where only a trove classifier is published, that is stated instead
of guessing an SPDX identifier. Missing evidence is not treated as a permissive
licence.

| Component | Version | Licence metadata observed on PyPI |
| --- | --- | --- |
| beautifulsoup4 | 4.15.0 | MIT License (classifier: MIT) |
| colorama | 0.4.6 | BSD (classifier: BSD License; SPDX expression not supplied) |
| httpx | 0.29.0 | BSD-3-Clause (classifier: BSD License) |
| aiohttp | 3.14.5 | Apache-2.0 AND MIT (SPDX expression as published) |
| urllib3 | 2.8.1 | MIT (SPDX expression) |
| validators | 0.36.0 (Python >= 3.11) | MIT (classifier) |
| validators | 0.35.0 (Python < 3.11) | MIT (classifier) |
| pytest | 9.2.0 | MIT (SPDX expression) |
| pytest-asyncio | 1.5.0 | Apache-2.0 (SPDX expression) |
| trustme | 1.2.1 | MIT OR Apache-2.0 |
| build | 1.6.1 | MIT (SPDX expression) |
| setuptools | 84.2.1 | MIT (SPDX expression) |
| wheel | 0.48.0 | MIT (SPDX expression) |
| PySide6 | 6.12.1 (optional Windows workstation extra) | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (SPDX expression) |

## Components not bundled in the Python package

- SerpBase is an optional external results API. No SerpBase code or credential
  is included in the wheel.
- StyxNet is an optional external service. No StyxNet credential is included in
  the wheel.
- The Ominis Workstation installer bundles additional Qt/PySide6 runtime files;
  PySide6's upstream licence options above apply. The workstation release is
  distributed separately from the command line suite.

## Re-verification

When a pinned dependency changes, check its PyPI `info.license`,
`info.license_expression` and `License ::` classifiers and update this table.
If a field is absent, record that it is absent instead of inferring a licence.
