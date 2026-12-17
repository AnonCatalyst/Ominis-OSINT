# The New Standard

Ominis-OSINT is not another template sweeper. It is an **Identity Verification
Engine** built on a different premise: an HTTP 200 is a claim, not evidence.

This folder explains the position behind that premise and why the old
brute-force username enumerators - Maigret, Sherlock and the many tools built
on the same status-code/template model - no longer represent the standard for
serious username investigation.

## Read this first

- [Why Ominis-OSINT Is the New Standard](WHY-OMINIS-IS-THE-NEW-STANDARD.md) -
  the full comparison: brute-force enumeration, false positives, missing
  verification, and what Ominis does differently.

## The short version

| Old model (Maigret / Sherlock-style sweepers) | Ominis-OSINT Identity Verification Engine |
| --- | --- |
| Requests a URL template and treats "not 404" as a hit | Fetches the page and inspects the evidence before calling anything a profile |
| Breadth measured in site count alone | Breadth across 5,110 sources **plus** live page-evidence verification |
| Soft-404s, login walls, SPAs, parked domains and JS shells become "found" | Soft-404s, embedded 404s, login/search walls, app shells, placeholders, parked domains, CAPTCHA/rate-limit pages and redirect shells are rejected |
| A snippet or title match is enough | Positive results require evidence bound to the handle in rendered profile content, structured identity data, JSON-LD, or metadata **with** rendered profile support |
| No provenance for a finding | Every fetched page can carry `fetched_at` and `content_sha256` forensic fields |
| One URL equals one isolated result | Confirmed profiles across platforms are correlated into identity clusters with shared reasons and next-step pivots |
| Output is a list of maybe-accounts | Output separates `profile_match`, `weak_mention`, `not_found`, `blocked` and `error` |

## Where this leads

The companion folder [TRUE OSINT](../TRUE%20OSINT/README.md) defines the
practice standard behind the engine: evidence-first, verification-first,
reproducible and honest about uncertainty.

- [Signal Identification in OSINT](../TRUE%20OSINT/SIGNAL-IDENTIFICATION.md) -
  the reference explanation of how Ominis turns evidence into classified,
  explained signals.

Ominis-OSINT 1.5.8 is the reference implementation of that standard.
