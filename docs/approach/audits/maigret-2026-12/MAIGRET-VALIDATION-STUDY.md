# Falsification Study: HTTP 200 vs. Identity Verification

**Official validation study — Ominis-OSINT 1.6.7 · 2026-12-25 · report version 1.1**

A complete audit of the 25 December 2026 Maigret username database (30,130 entries): two-handle evidence-first validation of every testable entry, retry delta, multi-username rescue, synthetic-handle falsification sweeps, hard-phase attempts, reproducibility receipts and the evidence-validated merge into Ominis-OSINT 1.6.7.

> **Scope note.** This study audits the **2026-12-25** Maigret snapshot (`soxoj/maigret` commit `bb649b9a`, `maigret/resources/data.json`): **30,130** entries / **29,108** enabled; **29,484** testable and **646** untestable. The 22 December 2026 snapshot (28,767 entries / 27,739 enabled / 41.52% weak-signal / 29.63% status-code-only) is retained in the timeline (Section 10.1). No allegation is made about intent; the measurements stand on their own.

**Official PDF:** [`MAIGRET-VALIDATION-STUDY.pdf`](MAIGRET-VALIDATION-STUDY.pdf) — includes Appendix A with all 30,130 per-source rows and receipts. Data: [`data/`](data/) · Negative dataset: [`negative-dataset/`](negative-dataset/) · Harness: `tools/maigret_study/`.

## 1. Scope and manifest

- **Snapshot:** `soxoj/maigret` commit `bb649b9a` (2026-12-25); `data.json` 30,130 site keys, 36 engines; `sites.md` 30,130 sites, 29,108 enabled (96.61%). SHA-256: `data.json` `a7045b14703f312ab35d1332ca74c4b16e852c5b87915eb650524a172921ceca`; `sites.md` `490905fc87e5840c715f90a3af6364218dc1b535c0256b2f373261f3dc98a217`.
- **Manifest:** 29,484 testable + 646 untestable = 30,130. Dedup latest-wins by site name: 29,932 raw lines → 29,484 unique (448 duplicates removed, 1.5%); 0 invalid; 0 missing.
- **Upstream-disabled:** 1,013 testable + 9 untestable; enabled testable scope 28,471 (synthetic sweeps).
- **Untestable reasons (646):**

| Untestable reason | Entries | % of 646 untestable | % of all 30,130 |
| --- | --- | --- | --- |
| test_handle_outside_ominis_charset | 595 | 92.1% | 2.0% |
| unsupported_identifier_type | 25 | 3.9% | 0.1% |
| non_get_request_method | 10 | 1.5% | 0.0% |
| relative_url_without_main | 7 | 1.1% | 0.0% |
| no_username_placeholder | 4 | 0.6% | 0.0% |
| regex_check_rejects_test_handle | 4 | 0.6% | 0.0% |
| missing_test_usernames | 1 | 0.2% | 0.0% |
| Total untestable | 646 | 100.0% | 2.1% |

Every percentage below states its denominator: of testable = of 29,484; of all entries = of 30,130; synthetic definitive = claimed + available only; of retried = of 17,246; of rescue targets = of 14,217; of attempted = of 645.


## 2. Methodology

- **Two-handle evidence-first protocol.** Each testable entry is fetched with Ominis `check_one` (five states: `profile_match`, `weak_mention`, `not_found`, `blocked`, `error`; HTTP 200 is a claim to inspect, never a hit). Only when the claimed handle returns `profile_match` is the Maigret-supplied unclaimed control fetched. Accepted only when claimed = `profile_match` AND unclaimed = `not_found`, both run; the split is explicit in `claimed_profile_match`, `unclaimed_control_ran`, `unclaimed_not_found`, `accepted_both_checks`.
- **Blocked/errored = unverified, never rejected.** After retry they remain `blocked_unverified` / `error_unverified`.
- **Primary pass:** 29,484 entries, 80 workers, 7 s timeout, no retries, 1h11m. **Retry pass:** all four transient buckets (claimed/unclaimed error + blocked), 17,246 entries, 72 workers, 12 s timeout, 1 retry, 67.9 min. **Rescue:** 14,217 rejected claimed-not-found/weak targets, up to 2 alternate real claimed handles, 2 unclaimed controls on a match, 80 workers, 8 s timeout, 81.5 min. **Audit/receipt pass:** 15,400 rows lacking receipts re-fetched, 80 workers, 8 s timeout, 1 retry; its outcome is the latest recorded observation for those rows (latest observation wins), pre-audit bucket/evidence preserved, 1,043 differences disclosed in Section 7.3. **Hard phase:** 645 of 646 untestable entries attempted (Byond has no test usernames), 24 workers, 15 s timeout, 1 retry. **Synthetic sweeps:** two guaranteed-nonexistent handles across 28,471 enabled testable entries, 60 workers, 8 s timeout, Maigret's own decision logic and error-page detector; exactly 2 passes in this window (3–5 passes over 24–48 h not performed).
- **Operational limits:** direct unauthenticated normal GETs, one vantage point, no proxy, no evasion.

## 3. Final outcomes and accepted split

| Taxonomy bucket | Entries | % of 29,484 testable | % of all 30,130 |
| --- | --- | --- | --- |
| accepted | 7,559 | 25.6% | 25.1% |
| accepted_after_multiuser_rescue | 266 | 0.9% | 0.9% |
| rejected_claimed_not_found | 12,187 | 41.3% | 40.4% |
| rejected_claimed_weak_mention | 1,889 | 6.4% | 6.3% |
| rejected_unclaimed_profile_match | 16 | 0.1% | 0.1% |
| rejected_unclaimed_weak_mention | 7 | 0.0% | 0.0% |
| blocked_unverified | 4,427 | 15.0% | 14.7% |
| error_unverified | 3,133 | 10.6% | 10.4% |
| Rejected subtotal (the four rejected_* buckets) | 14,099 | 47.8% | 46.8% |
| Unverified subtotal (blocked_unverified + error_unverified) | 7,560 | 25.6% | 25.1% |
| Testable subtotal | 29,484 | 100.0% | 97.9% |
| untestable (not testable under the documented protocol; see Section 6) | 646 | n/a | 2.1% |
| Grand total (all snapshot entries) | 30,130 | n/a | 100.0% |

**What "unverified" means — and what it does not.** `blocked_unverified` (4,427 rows) and `error_unverified` (3,133 rows) are checks that could not produce a page-evidence verdict, even after retry. For catalogue and coverage purposes these links are unusable: not accepted, not merged, no validated coverage; and they are never counted as rejected. But unverified is not one thing. Some sub-reasons are effectively dead or broken links: 1,358 TLS/SSL certificate failures and 402 DNS resolution failures. Others may be transient, throttled or protective, not dead: 670 timeouts, 242 connection failures, 118 HTTP 503, 343 other network/HTTP failures; the blocked bucket is mostly the site refusing automated checks while alive (CAPTCHA 2,192, bot-protection/JS challenge 981, HTTP 403 988, 401 21, 429 12, rate-limited 10). "Unverified" does not mean "no account exists" or automatically "dead": the study could not confirm or refute profile evidence from this vantage point. Rejection is bounded too: `rejected_*` means the probe/control failed the evidence rule at the recorded fetch (including non-200 responses such as 404/410 and 500/502/520/521/530), not a claim that the site is dead or that no account exists under another handle.


Unverified sub-reasons (observed):

| Unverified bucket | Observed reason | Entries | % of bucket |
| --- | --- | --- | --- |
| blocked_unverified | Blocked: CAPTCHA challenge | 2,192 | 49.5% |
| blocked_unverified | Blocked: HTTP 403 access denied/login/rate limit | 988 | 22.3% |
| blocked_unverified | Blocked: bot-protection/JS challenge | 981 | 22.2% |
| blocked_unverified | Blocked: Handle found in page title or og:title. | 216 | 4.9% |
| blocked_unverified | Blocked: HTTP 401 access denied/login/rate limit | 21 | 0.5% |
| blocked_unverified | Blocked: HTTP 429 access denied/login/rate limit | 12 | 0.3% |
| blocked_unverified | Blocked: rate limited | 10 | 0.2% |
| blocked_unverified | Blocked: Handle found in visible profile content. | 7 | 0.2% |
| error_unverified | Error: TLS/SSL certificate failure | 1,358 | 43.3% |
| error_unverified | Error/timeout: request timed out | 670 | 21.4% |
| error_unverified | Error: DNS resolution failure | 402 | 12.8% |
| error_unverified | Error: other network/HTTP failure | 343 | 10.9% |
| error_unverified | Error: connection failure | 242 | 7.7% |
| error_unverified | Error: HTTP 503 service unavailable | 118 | 3.8% |

**Accepted split columns (rows):**

| Bucket | Entries | claimed_profile_match = Y | unclaimed_control_ran = Y | unclaimed_not_found = Y | accepted_both_checks = Y |
| --- | --- | --- | --- | --- | --- |
| accepted | 7,559 | 7,559 | 7,559 | 7,559 | 7,559 |
| accepted_after_multiuser_rescue | 266 | 266 | 266 | 266 | 266 |
| rejected_claimed_not_found | 12,187 | 0 | 0 | 0 | 0 |
| rejected_claimed_weak_mention | 1,889 | 0 | 0 | 0 | 0 |
| rejected_unclaimed_profile_match | 16 | 16 | 16 | 0 | 0 |
| rejected_unclaimed_weak_mention | 7 | 7 | 7 | 0 | 0 |
| blocked_unverified | 4,427 | 231 | 231 | 0 | 0 |
| error_unverified | 3,133 | 286 | 286 | 0 | 0 |
| All testable | 29,484 | 8,365 | 8,365 | 7,825 | 7,825 |

**Merge (Ominis 1.6.7):**

| Merge metric | Value |
| --- | --- |
| Base Ominis catalog (StyxNet-derived, 1.6.5 baseline) | 5,110 |
| Accepted by evidence-first protocol (all, incl. overlap / upstream-disabled) | 7,825 |
| Accepted for merge (new, non-upstream-disabled, stable): primary | 7,086 |
| Accepted for merge: multi-username rescue | 206 |
| Accepted for merge: hard phase | 98 |
| Merge-eligible new entries fed to merge | 7,390 |
| Added to shipped catalog after merge dedupe | 7,390 |
| Skipped at merge (duplicate/invalid) | 0 |
| Catalog entries after merge (Ominis 1.6.7) | 12,500 |
| Unique URL templates after merge | 12,322 |

| Accepted group | Accepted | Merge-eligible | Not merged | Exclusive reason (upstream-disabled > overlap) |
| --- | --- | --- | --- | --- |
| Primary accepted (post-audit, 7,559) | 7,559 | 7,086 | 473 | overlap: 437; upstream_disabled: 36 |
| Rescue accepted (266) | 266 | 206 | 60 | overlap: 54; upstream_disabled: 6 |
| Hard-phase accepted (104) | 104 | 98 | 6 | overlap / upstream-disabled (hard-phase accepted, not new) |

Primary accepted is shown **post-audit reconciliation (7,559)**; the pre-audit primary count was 7,541 (+18 net; Section 7.3).


**By Maigret check type:**

| Effective Maigret check type | Testable | % of testable | Claimed profile_match | Accepted | Acceptance rate | Blocked (unverified) | Error (unverified) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| message | 19,919 | 67.6% | 4,589 | 4,184 | 21.0% | 2,819 | 2,263 |
| status_code | 9,473 | 32.1% | 3,761 | 3,626 | 38.3% | 1,582 | 859 |
| response_url | 92 | 0.3% | 15 | 15 | 16.3% | 26 | 11 |

**Reading the detail tables — the strongest findings:**

| Finding | Measured result |
| --- | --- |
| #1 failure mode: login wall/form page (not HTTP 404) | 7,830 of 29,484 testable (26.6%) vs HTTP 404 on claimed handle 483 (1.6%) — the "HTTP 200 != profile" thesis in one number |
| Engine quality varies sharply — structured JSON/API checks survive | DiscourseJson 79.4% (1,024 of 1,289); Discourse 74.6% (2,556 of 3,426); Gitea 69.4% (514 of 741) |
| Generic forum templates collapse | phpBB/Search 0.8% (41 of 5,030); Invision 0.5% (7 of 1,353); SMF 2.0% (32 of 1,591); uCoz 1.8% (13 of 709) |
| In-between engines | direct 33.0% (2,167 of 6,571); XenForo 33.6% (614 of 1,830) |
| Check-type nuance (status_code vs message) | status_code accepts 38.3% (3,626 of 9,473) vs message 21.0% (4,184 of 19,919); status_code outcomes include 1,582 blocked_unverified + 859 error_unverified (unresolved, excluded from the acceptance rate) |
| Multi-username rescue was bounded | 14,217 targets tested -> 266 accepted (1.9%); alternate handles did not rescue the bulk of rejected sources |

**Top reason buckets (non-accepted testable rows; % of 29,484 testable):**

| Reason bucket | Entries | % of 29,484 testable |
| --- | --- | --- |
| Login wall / login form (rejected non-profile page) | 7,830 | 26.6% |
| Blocked: CAPTCHA challenge | 2,192 | 7.4% |
| HTTP 200 metadata-only echo (weak_mention) | 1,552 | 5.3% |
| HTTP 200 page with no handle-bound profile evidence | 1,459 | 4.9% |
| Error: TLS/SSL certificate failure | 1,358 | 4.6% |
| HTTP 200 soft-404 / missing-page wording | 1,184 | 4.0% |
| Blocked: HTTP 403 access denied/login/rate limit | 988 | 3.4% |
| Blocked: bot-protection/JS challenge | 981 | 3.3% |
| Error/timeout: request timed out | 670 | 2.3% |
| HTTP 404 on claimed handle | 483 | 1.6% |
| Error: DNS resolution failure | 402 | 1.4% |
| Error: other network/HTTP failure | 343 | 1.2% |
| HTTP 200 incidental visible mention only (weak_mention) | 337 | 1.1% |
| Error: connection failure | 242 | 0.8% |
| Other rejected non-profile page | 228 | 0.8% |
| Blocked: Handle found in page title or og:title. | 216 | 0.7% |
| Generic hosted template (no structural evidence) | 206 | 0.7% |
| Search results page (rejected non-profile page) | 186 | 0.6% |

## 4. Retry delta

| Pre-retry bucket | Post-retry bucket | Entries | % of 17,246 retried |
| --- | --- | --- | --- |
| error_unverified | rejected_claimed_not_found | 6,202 | 36.0% |
| error_unverified | error_unverified | 3,421 | 19.8% |
| blocked_unverified | blocked_unverified | 3,256 | 18.9% |
| error_unverified | accepted | 2,796 | 16.2% |
| error_unverified | blocked_unverified | 991 | 5.7% |
| error_unverified | rejected_claimed_weak_mention | 481 | 2.8% |
| blocked_unverified | error_unverified | 37 | 0.2% |
| blocked_unverified | accepted | 23 | 0.1% |
| blocked_unverified | rejected_claimed_not_found | 19 | 0.1% |
| error_unverified | rejected_unclaimed_profile_match | 10 | 0.1% |
| blocked_unverified | rejected_claimed_weak_mention | 7 | 0.0% |
| error_unverified | rejected_unclaimed_weak_mention | 3 | 0.0% |

Retry summary: retried 17,246; moved to accepted 2,819; moved to rejected 6,722; stayed blocked_unverified 4,247; stayed error_unverified 3,458.


**Retry stage vs final taxonomy:** the retry figures above are before the audit/receipt reconciliation. The 4,247 blocked_unverified + 3,458 error_unverified = 7,705 stayed unverified at the retry stage; after the audit re-check the final unverified totals are **4,427 blocked_unverified + 3,133 error_unverified = 7,560** (Sections 3.1 and 7.3).


## 5. Controls and synthetic-handle sweeps

**Unclaimed-control coverage disclosure:**

| Control coverage metric | Entries | % of 29,484 testable |
| --- | --- | --- |
| Claimed handle returned `profile_match` (primary pass) | 7,971 | 27.0% |
| Unclaimed control ran (primary pass) | 7,971 | 27.0% |
| Unclaimed control not run (primary pass) | 21,513 | 73.0% |
| Final: claimed handle `profile_match` (primary + rescue winning handle) | 8,365 | 28.4% |
| Final: unclaimed control ran | 8,365 | 28.4% |
| Final: unclaimed control not run (claimed check did not match or errored) | 21,119 | 71.6% |

| Unclaimed control outcome among rows whose claimed handle matched | Entries | % of rows with claimed profile_match |
| --- | --- | --- |
| not_found | 7,825 | 93.5% |
| blocked | 231 | 2.8% |
| profile_match | 16 | 0.2% |
| error | 286 | 3.4% |
| weak_mention | 7 | 0.1% |

**Multi-username rescue:**

| Rescue outcome | Entries | % of 14,217 rescue targets |
| --- | --- | --- |
| no_alternate_match | 12,204 | 85.8% |
| rescue_blocked_or_error | 1,726 | 12.1% |
| accepted_after_multiuser_rescue | 266 | 1.9% |
| unconfirmed_control_blocked_or_error | 20 | 0.1% |
| rejected_control_fired | 1 | 0.0% |

**Synthetic-handle sweeps (enabled testable entries, 28,471 per pass):**

| Sweep | Synthetic handle | Rows probed | Definitive answers (claimed + available) | False-positive claims | FP rate (% of definitive) |
| --- | --- | --- | --- | --- | --- |
| Pass 1 | void_9f8a7b6c5d4e2a1b | 28,471 | 18,389 | 56 | 0.3% |
| Pass 2 | usr_x7k2m9q4z8v1 | 28,471 | 18,904 | 59 | 0.3% |

Pass 1 outcomes:

| Outcome | Sites | % of 28,471 probed |
| --- | --- | --- |
| CLAIMED (false positive under Maigret rules) | 56 | 0.2% |
| AVAILABLE | 18,333 | 64.4% |
| UNKNOWN (Maigret error detection: block/CAPTCHA/HTTP error) | 1,358 | 4.8% |
| TRANSPORT ERROR (timeout/DNS/TLS/connection) | 8,689 | 30.5% |
| SKIPPED (regexCheck rejects synthetic handle) | 35 | 0.1% |

Pass 2 outcomes:

| Outcome | Sites | % of 28,471 probed |
| --- | --- | --- |
| CLAIMED (false positive under Maigret rules) | 59 | 0.2% |
| AVAILABLE | 18,845 | 66.2% |
| UNKNOWN (Maigret error detection: block/CAPTCHA/HTTP error) | 1,380 | 4.8% |
| TRANSPORT ERROR (timeout/DNS/TLS/connection) | 8,156 | 28.6% |
| SKIPPED (regexCheck rejects synthetic handle) | 31 | 0.1% |

By check type:

| Pass | Check type | Definitive | Claimed (FP) | Available | FP rate (% of definitive) | Unknown | Transport error | Skipped (regexCheck) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Pass 1 | message | 11,491 | 14 | 11,477 | 0.1% | 909 | 6,812 | 18 |
| Pass 1 | response_url | 46 | 2 | 44 | 4.3% | 14 | 9 | 0 |
| Pass 1 | status_code | 6,852 | 40 | 6,812 | 0.6% | 435 | 1,868 | 17 |
| Pass 2 | message | 11,852 | 15 | 11,837 | 0.1% | 925 | 6,438 | 15 |
| Pass 2 | response_url | 46 | 2 | 44 | 4.3% | 13 | 10 | 0 |
| Pass 2 | status_code | 7,006 | 42 | 6,964 | 0.6% | 442 | 1,708 | 16 |

Cross-pass persistence:

| Cross-pass metric | Value |
| --- | --- |
| Sites present in both passes | 28,471 |
| Definitive in both passes (claimed or available in each) | 17,615 |
| Claimed in both passes (persistent false positives) | 52 |
| Claimed in either pass | 63 |
| Persistent FP rate (claimed both / definitive both) | 0.3% |

*Disclosure:* exactly two synthetic passes were completed in this release window; 3–5 passes over 24–48 h were not performed. Raw telemetry: `data/synthetic-pass1.jsonl`, `data/synthetic-pass2.jsonl`, `data/synthetic-combined.csv`, `data/synthetic-summary.json`.


## 6. Hard-phase results

| Untestable reason | Total | Attempted | Accepted | Rejected (no evidence) | Blocked (unverified) | Error (unverified) | Not attempted |
| --- | --- | --- | --- | --- | --- | --- | --- |
| test_handle_outside_ominis_charset | 595 | 595 | 101 | 378 | 63 | 53 | 0 |
| unsupported_identifier_type | 25 | 25 | 1 | 19 | 4 | 1 | 0 |
| non_get_request_method | 10 | 10 | 1 | 6 | 3 | 0 | 0 |
| relative_url_without_main | 7 | 7 | 0 | 1 | 1 | 5 | 0 |
| no_username_placeholder | 4 | 4 | 0 | 2 | 2 | 0 | 0 |
| regex_check_rejects_test_handle | 4 | 4 | 1 | 1 | 2 | 0 | 0 |
| missing_test_usernames | 1 | 0 | 0 | 0 | 0 | 0 | 1 |

Of 646 untestable entries, 645 were attempted (99.8%); 104 accepted (16.1% of attempted), of which 98 are new merge-eligible templates; 407 rejected; 75 blocked_unverified; 59 error_unverified; 1 not attempted (Byond: no test usernames).


## 7. Sampling and reproducibility receipts

- **Receipt coverage:** 26,755 testable rows with claimed receipt (SHA-256 + `fetched_at`); 2,729 error-unverified rows with no response (nothing to hash); 7,825 accepted rows with both claimed and unclaimed receipts; 0 accepted rows missing a receipt. Receipt gate asserted before the PDF is built.
- **Audit / receipt re-check reconciliation (latest observation wins):** 15,400 rows re-checked; 14,357 consistent (93.2% of tested); 1,043 differences (6.8%). 198 rows recorded accepted before the re-check did not re-confirm (error_unverified 184, rejected_claimed_not_found 7, blocked_unverified 6, rejected_claimed_weak_mention 1) and are not accepted in the final taxonomy; 220 rows previously not accepted were confirmed accepted on re-check (error_unverified 208, rejected_claimed_not_found 11, rejected_claimed_weak_mention 1; 216 added to primary accepted, 4 already rescue-accepted). Net primary accepted 7,541 → 7,559 (+18). Pre-audit bucket/evidence preserved in `original_taxonomy_bucket` / `pre_audit_*` / `audit_*` columns; every difference is counted in `audit_reconciliation`.

| Audit difference (pre-audit → audit taxonomy) | Rows |
| --- | --- |
| error_unverified → rejected_claimed_not_found | 252 |
| error_unverified → accepted | 208 |
| accepted → error_unverified | 184 |
| error_unverified → blocked_unverified | 153 |
| rejected_claimed_not_found → error_unverified | 133 |
| error_unverified → rejected_claimed_weak_mention | 42 |
| rejected_claimed_weak_mention → error_unverified | 18 |
| rejected_claimed_not_found → blocked_unverified | 18 |
| rejected_claimed_not_found → accepted | 11 |
| accepted → rejected_claimed_not_found | 7 |
| accepted → blocked_unverified | 6 |
| rejected_claimed_weak_mention → rejected_claimed_not_found | 4 |
| rejected_claimed_weak_mention → blocked_unverified | 3 |
| rejected_claimed_weak_mention → accepted | 1 |
| accepted → rejected_claimed_weak_mention | 1 |
| error_unverified → rejected_unclaimed_weak_mention | 1 |
| error_unverified → rejected_unclaimed_profile_match | 1 |
- **Dataset package:** `data/validation-results-final.csv` (30,130 rows), `data/validation-summary-final.json`, synthetic files/summaries, rescue/audit/hard/merge/dedup summaries; `negative-dataset/` (SQLite + CSV + JSONL + summary + README); `tools/maigret_study/` harness; `SHA256SUMS.txt`.

Sample receipts (full SHA-256 and UTC fetch times):

| Evidence source | Site | Claimed handle | Claimed signal/status | Claimed content SHA-256 | Claimed fetched_at (UTC) | Unclaimed content SHA-256 | Unclaimed fetched_at (UTC) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| primary accepted (receipt backfilled by audit re-fetch if absent) | 00k1.com | baly1314 | profile_match/200 | 9cb6caf2fd31417b799526ce66b4f5b3cb7a7a933579cc59dbc7f1708afaf681 | 2026-12-26T03:48:41+00:00 | a7200dd4752f99949727ede5afe276d9c771017562084ef823973ccd8be755f1 | 2026-12-26T03:48:52+00:00 |
| rescue accepted (winning handle + first control; second control in rescue_controls_tried) | 3dtoday | alex | profile_match/200 | a032ab39a4fd04f5945f182c478335a50371aba93dc6c191f0cc4472cf46260e | 2026-12-25T23:08:08+00:00 | 7d60bbf6273442241cb6bb20fa20b5105e5b352ba23b38b3f2cc481ff2547319 | 2026-12-25T23:08:19+00:00 |
| hard-phase accepted | 3rabnaar.com | profile_match (fallback probe) | profile_match/200 | 48c70054ea3dcea6a10e2921b81ab70f8601ddcf46af1fcf6b1ceb587fe0e85b | 2026-12-26T04:14:37+00:00 | ee48f375940d7061ec23e160a46e911a0dc02069dca2877b0f8364a858a46980 | 2026-12-26T04:14:38+00:00 |

## 8. Limitations

- Point-in-time snapshot (25 Dec 2026, `bb649b9a`); sites change. Single network vantage point, direct unauthenticated GETs, no proxy or evasion; blocked/errored outcomes are unverified, never rejected.
- Conservative validator produces false negatives (JS-heavy profiles, login-gated pages). Controls only ran where the claimed handle matched (8,365 of 29,484 testable rows; 21,119 not run).
- Retry was one extra pass; the audit re-check has a transient margin (1,043 differences disclosed in Section 7.3; final outcomes follow the latest observation: 198 previously accepted rows did not re-confirm, 216 were added to primary accepted). Rescue tried at most two alternates from the known-existing pool; blocked/errored alternates are unverified. Hard-phase fallbacks are not Maigret's native request method. Synthetic sweeps: two passes only, not a 24–48 h schedule; unknown/transport errors excluded from the FP denominator and reported separately.
- Rejection is not a claim about site quality or intent. Maigret actively fixes false positives (0.6.7, #3814, #3824, #3845).

## 9. SPR posture

SPR state remains **observed, not verified**; next refresh **2027-01-23**; this report adds **no new SPR verdict**. See `docs/SOFTWARE_PASSPORT.md`.


## 10. Case study

### 10.1 Timeline (Maigret sites.md readings)

| Snapshot date | Total sites | Enabled sites | Weak-signal checks | Status-code-only checks | Source commit |
| --- | --- | --- | --- | --- | --- |
| 2026-11-21 (Maigret changelog 0.6.7 announcement) | 11,071 | 10,335 | n/a | n/a | 0.6.7 changelog |
| 2026-12-19 | 28,593 | 27,563 (96.4%) | 11,347 (41.17%) | 8,070 (29.28%) | b4572e41 |
| 2026-12-22 | 28,767 | 27,739 (96.43%) | 11,518 (41.52%) | 8,219 (29.63%) | 4fc74159 |
| 2026-12-23 | 29,100 | 28,078 (96.49%) | 11,725 (41.76%) | 8,362 (29.78%) | d44b2ec9 |
| 2026-12-24 | 29,647 | 28,625 (96.55%) | 12,272 (42.87%) | 8,834 (30.86%) | 27e1395a |
| 2026-12-25 (study snapshot) | 30,130 | 29,108 (96.61%) | 12,741 (43.77%) | 9,247 (31.77%) | bb649b9a |

Maigret changelog 0.6.7 (21 Nov 2026): up to 318 forums and wikis briefly relied on HTTP status alone and were repaired. December 2026 fixes: #3814 "Fix nineteen checks that read every username as found", #3845 "Fix three checks the bot reported as false positives", #3824 removal citing no public profile signal. No Maigret issue or PR mentioning Ominis was found; no intent claim is made.


### 10.2 Maigret's own weak-signal metadata at the snapshot

| sites.md statistic | Value |
| --- | --- |
| Enabled sites | 29,108 / 30,130 = 96.61% |
| Check types | message 19,789 (67.98%), status_code 9,247 (31.77%), response_url 72 (0.25%) |
| Weak-signal checks | 12,741 / 29,108 = 43.77% (status-code checks, plus message checks missing a string) |
| Status-code-only checks | 9,247 / 29,108 = 31.77% (existence inferred from the HTTP code alone) |
| Message checks missing a string | 3,494 / 29,108 = 12.0% (presence or absence strings, not both) |
| Message checks without presence markers | 293 / 29,108 = 1.01% (absence strings are the only signal) |
| Sites with probing | 5,645 |
| Sites behind bot protection | 421 (tls_fingerprint 281, cf_js_challenge 58, ip_reputation 44, custom_bot_protection 23, cf_firewall 14, ddos_guard_challenge 1) |
| Sites with unreadable fields | 24 (errorUrl x22, caseSentitive x2) |

Top profile URL patterns:

| Pattern | Template | Sites |
| --- | --- | --- |
| phpBB/Search | {urlMain}{urlSubpath}/search.php?author={username} | 5,284 |
| Discourse | {urlMain}/u/{username}/summary | 3,459 |
| XenForo | {urlMain}{urlSubpath}/members/?username={username} | 1,892 |
| SMF | {urlMain}{urlSubpath}/index.php?action=profile;user={username} | 1,648 |
| Invision | {urlMain}{urlSubpath}/index.php?app=core&module=search&controller=search&type=core_members&q={username} | 1,353 |
| DiscourseJson | {urlMain}/u/{username} | 1,296 |
| Flarum | {urlMain}/u/{username} | 1,260 |
| /user/{username} | /user/{username} | 867 |
| DLE | {urlMain}{urlSubpath}/index.php?subaction=userinfo&user={username} | 827 |
| /{username} | /{username} | 743 |
| Gitea | {urlMain}/{username} | 741 |
| uCoz | {urlMain}/index/8-0-{username} | 709 |
| /profile/{username} | /profile/{username} | 633 |
| MediaWikiJson | {urlMain}{urlSubpath}/User:{username} | 565 |
| Discuz | {urlMain}{urlSubpath}/home.php?mod=space&username={username} | 551 |
| MyBB | {urlMain}{urlSubpath}/memberlist.php?username={username} | 516 |
| /@{username} | /@{username} | 506 |
| GitLab | {urlMain}/{username} | 504 |

### 10.3 Synthetic-handle protocol

Two random guaranteed-nonexistent handles (`void_9f8a7b6c5d4e2a1b`, `usr_x7k2m9q4z8v1`) swept 28,471 enabled testable entries each using Maigret's probe rule and decision logic; Maigret's error-page detector classified bot/CAPTCHA/login/HTTP errors as UNKNOWN. Definitive = claimed + available; skipped/regex, unknown and transport errors reported separately.


### 10.4 Results and reading

- **Scale vs evidence:** 30,130 raw → 29,484 testable → **7,825** accepted (26.5% of testable; 7,559 primary + 266 rescue) → **7,390** new merge-eligible → **12,500** catalog entries after merge.
- **Retry:** 17,246 transient entries → 2,819 accepted, 6,722 rejected, 7,705 still unverified at the retry stage (4,247 blocked + 3,458 error = 7,705; after audit reconciliation the final unverified totals are 4,427 blocked_unverified + 3,133 error_unverified = 7,560).
- **Controls:** among 8,365 final rows whose claimed handle matched, 16 unclaimed controls ALSO matched, 7 returned weak_mention, 517 were blocked or errored, 7,825 returned not_found (accepted). Pre-audit primary pass: 7,971 claimed matches, 15 control matches, 6 control weak mentions.
- **Rescue:** 266 accepted via alternate claimed handle + two clean controls (206 new merge-eligible).
- **Synthetic falsification:** Pass 1 CLAIMED 56 of 18,389 definitive Pass 1 responses (0.3%); Pass 2 CLAIMED 59 of 18,904 definitive Pass 2 responses (0.3%); persistent both-pass FPs 52 of 17,615 definitive-in-both (0.3%).
- **Refined thesis:** HTTP 200/2xx is obsolete as proof/verification of an account, but remains useful as a transport signal. Verification needs handle-bound page evidence, an unclaimed control and provenance.


### 10.5 Deliverable package

| Path (under docs/approach/audits/maigret-2026-12/ unless noted) | Contents |
| --- | --- |
| README.md | Folder index, headline numbers and verification instructions |
| MAIGRET-VALIDATION-STUDY.md / .pdf | This report; official PDF with Appendix A (30,130 rows + receipts) |
| data/validation-results-final.csv | All 30,130 rows with taxonomy, split columns, signals, receipts and stage fields |
| data/validation-summary-final.json | Final closure/taxonomy/acceptance split/merge breakdown |
| data/synthetic-pass1.jsonl, synthetic-pass2.jsonl, synthetic-combined.csv, synthetic-summary.json | Raw and summarised synthetic-handle telemetry |
| data/multiuser-rescue-summary.json, audit-summary.json, hard-summary.json, merge-summary.json, dedup-stats.json | Stage summaries |
| negative-dataset/maigret_negative.sqlite, NEGATIVE_DATASET.csv, NEGATIVE_DATASET.jsonl, negative_summary.json, README.md | Separate community negative dataset: 22,201 non-accepted sources |
| SHA256SUMS.txt | Checksums for PDF, Markdown, data, negative dataset and harness |
| tools/maigret_study/ (repo root) | Reproducible harness and README |

## 11. Conclusion and standard

A site count is a coverage metric, not a verification metric. Maigret's own `sites.md` reports 43.77% weak-signal checks (12,741 of 29,108 enabled) and 31.77% status-code-only checks (9,247); impossible synthetic handles were CLAIMED on 56 of 18,389 definitive Pass 1 responses (0.3%) and 59 of 18,904 definitive Pass 2 responses (0.3%), with 52 persistent across both passes. Under the evidence-first two-handle protocol, the 30,130-entry snapshot yielded **7,825** accepted entries of 29,484 testable (7,559 primary + 266 rescue), and **12,500** shipped catalog entries after merging 7,390 new validated entries into the 5,110-entry base. The critique is methodological, not personal: Maigret remains a useful template collection whose maintainers actively fix false positives, and this report reports point-in-time observations only, with no allegation about intent.

