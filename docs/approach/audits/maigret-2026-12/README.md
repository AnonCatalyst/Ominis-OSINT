# Maigret 2026-12 falsification audit

Point-in-time audit of the Maigret username database snapshot of 25 December 2026
(`soxoj/maigret` commit `bb649b9a`, `maigret/resources/data.json`: **30,130** entries;
29,108 enabled) against Ominis's evidence-first two-handle protocol. Shipped with
Ominis-OSINT 1.6.6. This folder is self-contained: report, PDF with the full
30,130-row ledger, raw data, the separate negative dataset, harness and checksums.

## Headline numbers (every percentage states its denominator)

| Metric | Entries | Denominator |
| --- | ---: | --- |
| Snapshot entries | 30,130 | all snapshot entries |
| Testable | 29,484 | 97.9% of all entries |
| Untestable (documented; 645 hard-phase attempted, 1 not attempted: Byond) | 646 | 2.1% of all entries |
| **Accepted (primary)** — claimed `profile_match` + unclaimed `not_found` | **7,559** | 25.6% of 29,484 testable |
| **Accepted after multi-username rescue** (separate bucket) | **266** | 0.9% of 29,484 testable |
| **Accepted total** | **7,825** | 26.5% of 29,484 testable; 26.0% of all entries |
| Rejected subtotal (four rejected_* buckets) | 14,099 | 47.8% of 29,484 testable |
| Blocked — unverified (never counted as rejected) | 4,427 | 15.0% of 29,484 testable |
| Error — unverified (never counted as rejected) | 3,133 | 10.6% of 29,484 testable |
| Merge-eligible new entries accepted for merge | 7,390 | primary 7,086 + rescue 206 + hard phase 98 |
| Ominis catalog after merge | 12,500 | 5,110 base + 7,390 added; 12,322 unique URL templates |

Stage results:

- **Retry pass:** 17,246 transient outcomes retried (all four claimed/unclaimed error+blocked buckets) → 2,819 accepted, 6,722 rejected, 7,705 stayed unverified.
- **Unclaimed control coverage:** claimed handle `profile_match` 8,365 of 29,484 testable (28.4%); unclaimed control ran 8,365 (28.4%); not run 21,119 (71.6%) because the claimed check did not match or errored. Controls ran only where the claimed handle matched.
- **Multi-username rescue:** 14,217 targets → 266 accepted (1.9% of rescue targets; 206 new merge-eligible); 1,726 rescue attempts blocked/errored (unverified); 2 unclaimed controls per matched case (287 cases).
- **Audit / receipt re-check (reconciliation: latest observation wins):** 15,400 rows lacking receipts re-checked → 14,357 consistent (93.2%), 1,043 differences disclosed and reconciled. 198 rows recorded accepted before the re-check did not re-confirm (error_unverified 184, rejected_claimed_not_found 7, blocked_unverified 6, rejected_claimed_weak_mention 1) and are not accepted in the final taxonomy; 220 rows not previously accepted were confirmed accepted on re-check (error_unverified 208, rejected_claimed_not_found 11, rejected_claimed_weak_mention 1; 216 added to primary accepted, 4 were rescue-accepted rows whose original claimed handle also passed). Net primary accepted 7,541 → 7,559 (+18). Pre-audit bucket/evidence preserved in `original_taxonomy_bucket` / `pre_audit_*` / `audit_*` columns. Every accepted row passes the receipt gate (`fetched_at` + `content_sha256` for claimed and unclaimed).
- **Hard phase:** 645 of 646 untestable entries attempted → 104 accepted, 98 new merge-eligible; 1 not attempted (Byond: no test usernames). Outcomes: {"error_unverified": 59, "rejected": 407, "blocked_unverified": 75, "accepted": 104}.
- **Synthetic-handle sweeps (enabled testable entries, 28,471 per pass):** Pass 1 CLAIMED 56 of 18,389 definitive (0.3%); Pass 2 CLAIMED 59 of 18,904 (0.3%); 52 of 17,615 definitive-in-both (0.3%) claimed the impossible handle in both passes. Exactly two passes were run in this window (not a 24–48 h schedule).
- **Negative dataset:** 22,201 non-accepted sources in explicit classes (rejected_claimed_not_found: 12,187, blocked_unverified: 4,427, error_unverified: 3,133, rejected_claimed_weak_mention: 1,889, hard_phase_rejected: 407, hard_phase_unverified: 134, rejected_unclaimed_profile_match: 16, rejected_unclaimed_weak_mention: 7, untestable: 1). Accepted sources are excluded; blocked/error rows are labelled unverified, never rejected.

## Contents

| Path | Contents |
| --- | --- |
| `README.md` | This index |
| `MAIGRET-VALIDATION-STUDY.md` | Full report in Markdown |
| `MAIGRET-VALIDATION-STUDY.pdf` | Official PDF: main report + Appendix A full 30,130-row ledger with receipts (SHA-256 prefixes + UTC fetch times; full hashes in CSV) |
| `data/validation-results-final.csv` | All 30,130 rows: taxonomy bucket, accepted split columns, signals, statuses, receipts, retry/rescue/audit/hard-phase fields |
| `data/validation-summary-final.json` | Machine-readable closure, taxonomy, acceptance split, merge breakdown, stage summaries |
| `data/synthetic-pass1.jsonl`, `data/synthetic-pass2.jsonl` | Raw per-site synthetic-handle telemetry (28,471 rows each) |
| `data/synthetic-combined.csv`, `data/synthetic-summary.json` | Combined per-site outcomes; FP rates by pass, check type, engine; cross-pass persistence |
| `data/multiuser-rescue-summary.json`, `data/multiuser-rescue-accepted-new.json` | Rescue outcomes and accepted rescue templates |
| `data/audit-summary.json`, `data/hard-summary.json`, `data/hard-accepted-new.json` | Audit/receipt pass and hard-phase summaries |
| `data/merge-summary.json`, `data/dedup-stats.json`, `data/untestable-entries.json` | Merge result, dedup stats, untestable manifest |
| `negative-dataset/maigret_negative.sqlite`, `NEGATIVE_DATASET.csv`, `NEGATIVE_DATASET.jsonl`, `negative_summary.json`, `README.md` | Separate community negative dataset (22,201 rows) |
| `SHA256SUMS.txt` | SHA-256 checksums; paths are relative to the repository root |
| `../../../tools/maigret_study/` (`tools/maigret_study/` in the repo) | Published harness, README with reproduction order |

## Verify the package

From the repository root:

```sh
# Linux/macOS
sha256sum -c docs/approach/audits/maigret-2026-12/SHA256SUMS.txt

# Windows PowerShell (equivalent)
Get-Content docs/approach/audits/maigret-2026-12/SHA256SUMS.txt | ForEach-Object {
  $h, $p = $_ -split '  ', 2
  if ((Get-FileHash $p -Algorithm SHA256).Hash.ToLower() -ne $h) { throw "mismatch: $p" }
}
```

Run `python -m pytest -q tests/test_maigret_study.py` for the automated consistency
checks (closure, accepted split, receipts, merge counts, negative dataset, checksums).

## Reading rules and caveats

- **Taxonomy is mutually exclusive.** `accepted` (claimed `profile_match` + unclaimed
  `not_found`, both ran), `accepted_after_multiuser_rescue` (separate bucket),
  `rejected_claimed_not_found`, `rejected_claimed_weak_mention`,
  `rejected_unclaimed_profile_match`, `rejected_unclaimed_weak_mention`,
  `blocked_unverified`, `error_unverified`, and `untestable` (kept out of the testable
  taxonomy sum). Rejected subtotal excludes blocked/errored unverified rows.
- **What "unverified" means — and what it does not.** `blocked_unverified`
  (4,427 rows) and `error_unverified` (3,133 rows) are checks
  that could not produce a page-evidence verdict, even after retry. For catalogue and
  coverage purposes these links are **unusable**: not accepted, not merged, no
  validated coverage; they are never counted as rejected. Unverified is not one
  thing, though. **Some sub-reasons are effectively dead or broken links:**
  1,358 TLS/SSL certificate failures (a verifying HTTPS client cannot use the
  link) and 402 DNS resolution failures (the domain did not resolve).
  **Others may be transient, throttled or protective, not dead:** 670
  timeouts, 242 connection failures, 118 HTTP 503 and
  343 other network/HTTP failures. The blocked bucket is mostly the
  site refusing automated checks while alive: CAPTCHA 2,192,
  bot-protection/JS challenge 981, HTTP 403 988, 401
  21, 429 12, rate-limited 10. Do not read
  `blocked_unverified` / `error_unverified` as evidence that no account exists or that
  the site is dead; read the recorded `reason_bucket` / `claimed_detail`.
- **What "rejected" means — and what it does not.** `rejected_*` means the
  claimed-handle probe (or the unclaimed control) failed the evidence rule at the
  recorded fetch — including non-200 responses such as 404/410 and
  500/502/520/521/530, soft-404/missing-page wording, login/search/app-shell/
  placeholder pages, HTTP 200 without profile evidence, or weak metadata-only
  mention. It is rejection for verification and catalogue purposes at that time, not
  a claim that the site is dead or that no account could exist under another handle.
- **Controls ran only where the claimed handle matched** (see coverage above); the
  `unclaimed_control_ran` column says which rows had a control.
- **Point-in-time.** Snapshot 2026-12-25 (`bb649b9a`), one network vantage point, direct unauthenticated GETs (no proxy, no evasion). Results can change with site markup and anti-bot policy.
- **No intent claim.** The audit is methodological; it cites Maigret's own `sites.md`
  metadata and its changelog false-positive fixes (0.6.7: up to 318 status-only
  forums/wikis fixed; #3814, #3824, #3845). No Maigret issue or PR mentioning Ominis
  was found during preparation. Maigret is MIT-licensed (© Soxoj); Ominis-OSINT is
  MIT-licensed (AnonCatalyst / WinterGate Intelligence Collective).
- **Not a certification.** Acceptance is evidence about the fetched response at the
  snapshot time, not a guarantee that a template or profile stays valid.
