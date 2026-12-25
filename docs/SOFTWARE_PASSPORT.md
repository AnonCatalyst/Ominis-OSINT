# Software Passport (SPR) - release 1.6.2

Registry entry: **AnonCatalyst/Ominis-OSINT**  
Registry state: **observed** (not verified)  
Observation date: 2026-12-17, refreshed 2026-12-24  
Baseline commit observed by SPR: `020c6342a1de45fe97c9a4eb2b3ff6858bdf2308`  
Next SPR refresh: 2027-01-23

Releases 1.6.3 and 1.6.4 are additive updates on top of 1.6.2: 1.6.3 added WIC
Account API key support between the upstream StyxNet API (v3.8.1) and the
Ominis client; 1.6.4 adds StyxNet fixes, branded help, command docs and
supply-chain hardening (hash-pinned locks, fuzzing, SAST). Neither release adds
a new SPR verdict. The SPR observations and 1.6.2 remediation below remain the
record for the registry refresh.

Ominis-OSINT is listed in the Software Passport Registry. This page records
what SPR observed, what release 1.6.2 changes, and what remains unverified.
SPR's registry entry is the authority for the registry state; vendor statements
do not replace direct observation.

## What SPR observed at the baseline commit

| Field | Observation |
| --- | --- |
| SBOM components | 24 |
| Open findings | 14 (0 critical, 1 high, 13 medium, 0 low) |
| Evidence items | 22 recorded, 0 verified |
| Signature evidence | 0 (provenance UNKNOWN) |
| Licence detection | 0 of 24 components |

## Findings and remediation in 1.6.2

| ID | Severity | Finding | Work in 1.6.2 | Status |
| --- | --- | --- | --- | --- |
| BUG-162-01 | High | Static API key-like configuration value in the repository tree. | No API key is shipped in the runtime tree. API keys and tokens are resolved only through the environment/config loader (`config.env_secret`, `Settings.from_env`, CLI flags). SerpBase endpoint and key are environment-controlled defaults with no bundled credential, and `tests/test_security_config.py` fails if a high-confidence credential shape appears in shipped code. | Fixed in 1.6.2; pending SPR re-observation on 2027-01-23. |
| BUG-162-02 | Medium x 13 | Licence metadata not observed for 13 SBOM components. | Added the MIT licence classifier to package metadata, and recorded the licence metadata actually published for each pinned dependency in [THIRD_PARTY_LICENSES.md](legal/THIRD_PARTY_LICENSES.md). Entries whose upstream metadata is incomplete are marked as observed classifiers rather than guessed. Third-party metadata can only be fixed upstream. | Partially mitigated; closes when SPR observes the refreshed metadata. |
| BUG-162-03 | Info | SBOM metadata gaps: 17 of 24 components had a version and package URL; 7 lacked them. | Runtime, test and optional workstation dependencies are pinned to the tested versions in `setup.py` and the requirements files; project URLs are normalized (`Homepage`, `Source`, `Bug Tracker`, `Changelog`, `Documentation`, `Security Policy`). The 1.6.2 wheel and sdist expose the version, licence and URLs. | Addressed in metadata; re-observation pending. |
| BUG-162-04 | Info | Provenance UNKNOWN; 0 verified evidence items and 0 signature evidence. | The release workflow builds Python distributions, runs `twine check`, emits a GitHub artifact build-provenance attestation for their digests and uploads the same artifacts for distribution. The registry can still show UNKNOWN until SPR observes a signed commit or attestation. | SPR remains UNKNOWN until re-observation. Absence of signature evidence is not proof that nothing is signed. |

## Evidence and limits

- SPR registry state is **observed**, not verified.
- The 13 medium findings are licence-not-observed findings, not runtime
  vulnerabilities.
- A missing finding is not proof of safety. Missing evidence is never shown
  here as safe, trusted or compliant.
- The next observation window is **2027-01-23**. Until then, the 1.6.2 changes
  are release work, not a new SPR verdict.

## Links

- Software Passport Registry entry: `AnonCatalyst/Ominis-OSINT`
- SPR methodology: "How SPR analyses an SBOM" and "How SPR verifies evidence"
  (published by the Software Passport Registry)
- Source: <https://github.com/AnonCatalyst/Ominis-OSINT>
- Release assets: <https://github.com/AnonCatalyst/Ominis-OSINT/releases/tag/v1.6.2>
