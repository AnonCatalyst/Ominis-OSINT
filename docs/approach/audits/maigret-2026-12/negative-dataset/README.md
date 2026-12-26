# Maigret 2026-12 negative dataset

Separate community dataset of **non-accepted** sources from the 25 December 2026
Maigret snapshot audit (`soxoj/maigret` commit `bb649b9a`; 30,130 entries =
29,484 testable + 646 untestable). It contains **22,201** rows;
accepted sources — including accepted-but-not-merged overlap/upstream-disabled entries
and hard-phase accepted entries — are **excluded** and remain in the positive validation
dataset (`../data/validation-results-final.csv`).

Companion report: [`../MAIGRET-VALIDATION-STUDY.md`](../MAIGRET-VALIDATION-STUDY.md)
([PDF](../MAIGRET-VALIDATION-STUDY.pdf)).

## Files

| File | Contents |
| --- | --- |
| `maigret_negative.sqlite` | SQLite database: table `negative_sources` (one row per source) + table `metadata`; indexes on `name`, `negative_class`, `reason_bucket`, `check_type`, `engine`, `claimed_status`, `untestable_reason`, `hard_phase_outcome` |
| `NEGATIVE_DATASET.csv` | Same rows as CSV (UTF-8 with BOM), one header row |
| `NEGATIVE_DATASET.jsonl` | Same rows as JSON Lines (one object per line, UTF-8) |
| `negative_summary.json` | Class counts, totals, control-coverage and notes |
| `README.md` | This file |

## Classes (`negative_class`)

| Class | Rows | Share | Meaning |
| --- | ---: | ---: | --- |
| `rejected_claimed_not_found` | 12,187 | 54.9% of 22,201 | Claimed handle fetch produced no handle-bound profile evidence (non-200/404, soft-404, login/search/app-shell/placeholder, or HTTP 200 without profile evidence). |
| `blocked_unverified` | 4,427 | 19.9% of 22,201 | WAF / CAPTCHA / JS challenge / login / HTTP 401/403/407/429/999 or bot protection after retry. UNVERIFIED — not rejected evidence. |
| `error_unverified` | 3,133 | 14.1% of 22,201 | Timeout / TLS / DNS / connection / 5xx after retry. UNVERIFIED — not rejected evidence. |
| `rejected_claimed_weak_mention` | 1,889 | 8.5% of 22,201 | Claimed handle fetch returned HTTP 200 with only metadata-only or incidental handle mention (weak_mention), not a profile. |
| `hard_phase_rejected` | 407 | 1.8% of 22,201 | Untestable entry attempted in the hard phase; fallback attempt produced no handle-bound profile evidence. |
| `hard_phase_unverified` | 134 | 0.6% of 22,201 | Untestable entry attempted in the hard phase; fallback attempt was blocked or errored (unverified, not rejected). |
| `rejected_unclaimed_profile_match` | 16 | 0.1% of 22,201 | Claimed handle matched but the unclaimed control ALSO matched (echo / soft-404 template); rejected. |
| `rejected_unclaimed_weak_mention` | 7 | 0.0% of 22,201 | Claimed handle matched but the unclaimed control returned weak_mention; unconfirmed and rejected. |
| `untestable` | 1 | 0.0% of 22,201 | Untestable under the documented protocol and not attempted in the hard phase (Byond: no test usernames supplied by Maigret). |

**Important — what "unverified" means, and what it does not.**
`blocked_unverified`, `error_unverified` and `hard_phase_unverified` are rows where
the check could not produce a page-evidence verdict, even after retry. For catalogue
and coverage purposes these links are **unusable** (not accepted, not merged, no
validated coverage), and they are never counted as rejected. Unverified is not one
thing, though. **Some sub-reasons are effectively dead or broken links:**
1,358 TLS/SSL certificate failures (a verifying HTTPS client cannot use the link)
and 402 DNS resolution failures (the domain did not resolve). **Others may be
transient, throttled or protective, not dead:** 670 timeouts,
242 connection failures, 118 HTTP 503 and 343 other
network/HTTP failures. The blocked bucket is mostly the site refusing automated
checks while alive: CAPTCHA 2,192, bot-protection/JS challenge 981,
HTTP 403 988, 401 21, 429 12, rate-limited
10. Read the recorded `reason_bucket` / `claimed_detail` for each row.
Do not collapse unverified classes into `rejected_claimed_*` or treat them as
confirmed negatives, and do not assume every unverified row is a dead site.
Similarly, `hard_phase_rejected` means the fallback attempt produced no
handle-bound profile evidence at fetch time — not that the site is dead.

The rejected subtotal in the study's taxonomy (the four `rejected_*` testable classes)
is the evidence-failure count and excludes all unverified classes.

## Columns (main)

- Identity: `name`, `host`, `template`, `engine`, `check_type`, `upstream_disabled`, `overlap`
- Classification: `negative_class`, `taxonomy_bucket`, `taxonomy_sub_bucket`, `reason_bucket`, `reason`
- Claimed evidence: `claimed_username`, `claimed_signal`, `claimed_status`, `claimed_detail`, `claimed_final_url`, `claimed_title`, `claimed_content_sha256`, `claimed_fetched_at`
- Control evidence: `unclaimed_username`, `unclaimed_control_ran`, `unclaimed_signal`, `unclaimed_status`, `unclaimed_detail`, `unclaimed_final_url`, `unclaimed_content_sha256`, `unclaimed_fetched_at`
- Pass history: `retried`, `retry_history`
- Multi-username rescue: `rescue_target`, `rescue_outcome` (`no_alternate_match`, `rescue_blocked_or_error`, `unconfirmed_control_blocked_or_error`, `rejected_control_fired`), `rescue_winning_handle`, `rescue_reason`, `rescue_alternatives_tried`, `rescue_controls_tried`
- Audit: `audit_taxonomy`, `audit_consistent`, `audit_conflict`
- Untestable / hard phase: `untestable_reason`, `hard_phase_attempted`, `hard_phase_attempt_kind`, `hard_phase_outcome`, `hard_phase_claimed_signal`, `hard_phase_claimed_status`, `hard_phase_claimed_detail`, `hard_phase_unclaimed_signal`, `hard_phase_unclaimed_status`, `hard_phase_unclaimed_detail`, `hard_phase_reason`, `hard_phase_note`, `hard_phase_claimed_content_sha256`
- Provenance: `snapshot` (`maigret-2026-12-25`), `snapshot_commit` (`bb649b9a`), `study_version` (`1.0`)

Signals: `profile_match`, `weak_mention`, `not_found`, `blocked`, `error` (plus
`not_tested` where a control did not run). Status may be empty for errors that
received no HTTP response.

## Example queries

```sql
-- class distribution
SELECT negative_class, COUNT(*) AS n FROM negative_sources GROUP BY negative_class ORDER BY n DESC;

-- rejected claimed-not-found sources with observed detail
SELECT name, template, claimed_username, claimed_signal, claimed_status, reason_bucket, claimed_detail
FROM negative_sources WHERE negative_class = 'rejected_claimed_not_found' LIMIT 25;

-- claimed matched but the unclaimed control also matched (echo / soft-404 templates)
SELECT name, template, unclaimed_status, unclaimed_final_url
FROM negative_sources WHERE negative_class = 'rejected_unclaimed_profile_match';

-- sources whose rescue attempts were blocked/errored (unverified rescue, not rejection)
SELECT name, template, rescue_outcome, rescue_reason
FROM negative_sources WHERE rescue_outcome = 'rescue_blocked_or_error' LIMIT 25;

-- hard-phase outcomes
SELECT hard_phase_outcome, COUNT(*) FROM negative_sources
WHERE negative_class LIKE 'hard_phase_%' GROUP BY hard_phase_outcome;
```

## Caveats

- **Point-in-time.** Snapshot 25 December 2026 (`bb649b9a`), fetched on that date (UTC) from a single network vantage point with direct, unauthenticated GETs (no proxy, no evasion). Anti-bot responses and site markup vary by network, location and time.
- **Conservative validator → false negatives exist.** A rejection means no handle-bound profile evidence was observed for the supplied handle under Ominis's protocol at that time; it is not a claim that the site is dead, malicious, or that no account exists under another handle.
- **Multi-username rescue was bounded.** Rescue targets tried at most two alternate real claimed handles from Maigret's known-existing pool. `rescue_outcome = rescue_blocked_or_error` rows remain unverified; `rescue_outcome = no_alternate_match` means no alternate matched under the protocol.
- **Untestable/hard-phase rows are kept separate** from the testable taxonomy and are labelled with their own classes.
- **Accepted sources are not in this dataset.** Use `../data/validation-results-final.csv` for the complete 30,130-row ledger (accepted + non-accepted + receipts).
- **No intent claim.** The dataset is methodological; Maigret is MIT-licensed (© Soxoj), Ominis-OSINT is MIT-licensed (AnonCatalyst / WinterGate Intelligence Collective). Snapshot statistics are cited from Maigret's own `sites.md` and changelog.

## Provenance

Built by `tools/maigret_study/maigret_build_negative_db.py` from
`docs/approach/audits/maigret-2026-12/data/validation-results-final.csv`; checksums are
listed in [`../SHA256SUMS.txt`](../SHA256SUMS.txt). Summary: `negative_summary.json`.
