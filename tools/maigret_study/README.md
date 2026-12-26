# Maigret 2026-12 falsification study harness

Reproducible harness for the audit of the 25 December 2026 Maigret snapshot
(`soxoj/maigret` commit `bb649b9a`, `maigret/resources/data.json`, 30,130
entries). The results, receipts and negative dataset are published under
[`docs/approach/audits/maigret-2026-12/`](../../docs/approach/audits/maigret-2026-12/).

The harness runs against an Ominis-OSINT checkout (it imports
`ominis_src.username.check_one`) and makes ordinary unauthenticated GET
requests from one network vantage point. It is not a scanner and does not
attempt to defeat access controls. Rate-limit parameters are listed per stage
below; re-runs on another network or date are a new snapshot and are expected
to differ at the margins.

## Layout of the working directory

Set `MAIGRET_STUDY_DIR` to a working directory (default:
`<repo>/.maigret-study-work`) and `OMINIS_REPO` to the Ominis checkout (default:
the repository this folder belongs to). The working directory holds:

- `maigret/` - a clone of `https://github.com/soxoj/maigret` checked out at
  `bb649b9a` (the snapshot commit).
- `maigret_manifest.json`, `maigret_untestable.json` - resolved manifest
  (testable / untestable) written by the prep script.
- Intermediate checkpoints and outputs (`maigret_validation_initial.jsonl`,
  `maigret_validation_retry.jsonl`, `maigret_multiuser_results.jsonl`,
  `maigret_audit_results.jsonl`, `maigret_hard_results.jsonl`,
  `maigret_synthetic_pass1.jsonl`, `maigret_synthetic_pass2.jsonl`, ...).

The scripts resume from existing checkpoints per site name (latest-wins), so a
stage can be re-run safely after an interruption.

## Reproduction order

Run from the repository root with the project virtual environment
(`python -m pip install -r requirements.txt`):

| Step | Command | Scope | Rate limits |
|---|---|---|---|
| 0. Snapshot | `git clone https://github.com/soxoj/maigret "$MAIGRET_STUDY_DIR/maigret"` and `git -C "$MAIGRET_STUDY_DIR/maigret" checkout bb649b9a` | snapshot `data.json` (30,130 sites, 36 engines) + `sites.md` | - |
| 1. Resolve manifest | `python maigret_study/maigret_full_prep.py` (from `tools/`) | all 30,130 entries -> 29,484 testable + 646 untestable | offline |
| 2. Primary pass | `python maigret_study/maigret_full_run.py phase1 80 7.0` | 29,484 testable entries; claimed handle first, unclaimed control only when claimed = `profile_match` | 80 workers, 7 s timeout, no extra retries |
| 3. Retry pass | `python maigret_study/maigret_full_run.py retry 72 12.0` | all four transient buckets from primary (17,246 entries) | 72 workers, 12 s timeout, 1 retry |
| 4. Summary | `python maigret_study/maigret_full_run.py summary` | writes `maigret_validation_results.csv`, `maigret_validation_summary.json`, `maigret_accepted_new.json` | offline |
| 5. Multi-username rescue | `python maigret_study/maigret_multiuser_rescue.py 80 8.0` | 14,217 rows with claimed not_found/weak_mention; up to 2 alternate real claimed handles, 2 unclaimed controls on a match | 80 workers, 8 s timeout per request |
| 6. Audit / receipt backfill | `python maigret_study/maigret_audit_receipts.py 80 8.0` | 15,400 testable rows lacking stored receipts; fresh receipts + stability comparison | 80 workers, 8 s timeout, 1 retry |
| 7. Hard phase | `python maigret_study/maigret_hard_phase.py` | 646 untestable entries (645 attempted; Byond has no test usernames) | 24 workers, 15 s timeout, 1 retry |
| 8. Synthetic Pass 1 | `python maigret_study/maigret_synthetic_sweep.py void_9f8a7b6c5d4e2a1b pass1 60 8.0` | 28,471 enabled testable entries, Maigret's own decision rules | 60 workers, 8 s timeout |
| 9. Synthetic Pass 2 | `python maigret_study/maigret_synthetic_sweep.py usr_x7k2m9q4z8v1 pass2 60 8.0` | 28,471 enabled testable entries, second handle | 60 workers, 8 s timeout |
| 10. Synthetic summary | `python maigret_study/maigret_synthetic_summary.py` | `maigret_synthetic_summary.json`, `maigret_synthetic_combined.csv` | offline |
| 11. Finalize | `python maigret_study/maigret_finalize.py` | `maigret_validation_results_final.csv` (30,130 rows), `maigret_validation_summary_final.json`, `maigret_accepted_final_input.json`; asserts closure | offline |
| 12. Merge | `python maigret_study/maigret_merge.py --write` | merges accepted, new, non-upstream-disabled entries into `ominis_src/platform_catalog.json`; writes `maigret_merge_summary.json` | offline |
| 13. Negative dataset | `python maigret_study/maigret_build_negative_db.py` | writes `docs/approach/audits/maigret-2026-12/negative-dataset/{maigret_negative.sqlite,NEGATIVE_DATASET.csv,NEGATIVE_DATASET.jsonl,negative_summary.json}` | offline |
| 14. Report / PDF | `python maigret_study/maigret_report.py` | writes `MAIGRET-VALIDATION-STUDY.md` + `.pdf` (main report + Appendix A ledger with receipts); asserts closure and the receipt gate | offline (Chrome + reportlab + pypdf) |
| 15. Merge integrity | `python maigret_study/maigret_verify_merge.py --write` | verifies the merged catalog against the recorded pre-merge base backup (`docs/approach/audits/maigret-2026-12/data/platform_catalog-base-5110.json`): base entries preserved, added entries schema-valid/unique/disjoint, loader counts; writes `merge-integrity-167.json` | offline |
| 16. Live smoke of merged templates | `python maigret_study/maigret_smoke_merged.py` | re-checks a stratified sample of newly merged templates (2 per top engine + rescue + hard-phase picks) with the same two-handle rule; writes `merge-live-smoke-167.json` | 8 workers, 15 s timeout, 1 retry, + 2 retry rounds for error/blocked picks |

## Base catalog backup and restore

The pre-merge 5,110-entry catalog is preserved at
`docs/approach/audits/maigret-2026-12/data/platform_catalog-base-5110.json`
(SHA-256 `6a752d78214a18f9ce2b787fe6a58ae46e30fe868060e341e506f3ca19680a37`,
taken from commit `ad4ccdb`). The merged `ominis_src/platform_catalog.json` keeps
those 5,110 entries byte-for-value at the head of `platforms` and appends 7,390
new validated entries (12,500 entries; 12,322 unique URL templates). To roll
back, copy the backup over `ominis_src/platform_catalog.json` and run
`python -m pytest -q tests/test_username_pipeline.py`. Note that
`username.load_platforms()` also appends the legacy `ominis_src/urls.txt`
templates not already in the catalog (155), so it returns 12,477 templates
merged and 5,087 with the base-only catalog.

Notes:

- The primary pass in this study ran with 80 workers / 7.0 s timeout and took
  1h11m; the retry pass took 67.9m; rescue 81.5m; synthetic passes completed in
  73.8m and about 46m respectively.
- The primary runner version in flight did not persist `fetched_at` /
  `content_sha256` for primary-only rows; the audit pass (step 6) re-fetches
  those rows and backfills receipts. Accepted rows whose audit re-check
  conflicts are excluded from the merge (`stability_conflict`).
- `maigret_report.py` reads `maigret_validation_summary_final.json`,
  `maigret_validation_results_final.csv`, `maigret_synthetic_summary.json`,
  `maigret_merge_summary.json`, `maigret_audit_summary.json`,
  `maigret_hard_summary.json`, `maigret_multiuser_summary.json` and
  `docs/approach/audits/maigret-2026-12/negative-dataset/negative_summary.json`.
  It refuses to build if the receipt gate or taxonomy closure fails.
- `maigret_report.py`, `maigret_build_negative_db.py`, `maigret_merge.py` and
  `maigret_synthetic_summary.py` write into the repository (docs / catalog).
  Everything else writes only to `MAIGRET_STUDY_DIR`.
- `maigret_full_prep.py`, `maigret_full_run.py summary` and
  `maigret_multiuser_rescue.py` expect the Maigret clone at
  `$MAIGRET_STUDY_DIR/maigret` and the previous stage's outputs in
  `$MAIGRET_STUDY_DIR`.

## Key taxonomy rules encoded in the scripts

- Acceptance requires claimed `profile_match` **and** unclaimed control
  `not_found`, both checks run (`accepted_both_checks`).
- `blocked` / `error` outcomes after retry are `blocked_unverified` /
  `error_unverified`; they are never counted as rejected.
- Rescue acceptances are a separate bucket (`accepted_after_multiuser_rescue`),
  never mixed into primary `accepted`.
- Hard-phase attempts cover the 646 untestable entries (645 attempted; Byond
  has no test usernames) and are reported separately from the testable
  taxonomy.
- Synthetic-handle false-positive rates use definitive answers only
  (`claimed + available`); unknown, transport-error and regex-skipped rows are
  reported separately.

## Published data (no re-run needed for inspection)

See [`docs/approach/audits/maigret-2026-12/`](../../docs/approach/audits/maigret-2026-12/README.md)
and its `data/` and `negative-dataset/` folders, plus `SHA256SUMS.txt`.
