# TRUE OSINT

**Evidence first. Verification always. No manufactured certainty.**

TRUE OSINT is the discipline of turning public information into defensible
knowledge. It is not a race to collect the most links, and it is not a beauty
contest between scripts that fire thousands of requests and print whatever
returns HTTP 200.

I, **AnonCatalyst**, have been studying and practicing OSINT for years - long
before it became a popular genre of YouTube tutorials and template-sweeper
repositories. The principles in this folder are not a marketing slogan. They
are the standard I hold Ominis-OSINT to, and the reason the engine is built the
way it is.

## What TRUE OSINT is

TRUE OSINT is the practice of producing findings that another analyst can
verify, reproduce and defend. That means:

1. **Public, lawful sources only.** No credential stuffing, no private
   account access, no bypassing authentication, no harassment or doxxing.
   Ominis only reads public pages, and proxies remain off by default.
2. **Evidence over inference.** A finding is a claim backed by inspectable
   content, not a guess from a status code, favicon, search snippet or
   template match.
3. **Verification before conclusion.** Every positive result must survive
   explicit false-positive checks. If the evidence is ambiguous, the result is
   labelled ambiguous - not promoted to "found".
4. **Honest uncertainty.** "Blocked", "error", "weak mention" and "not found"
   are legitimate results. A truthful negative is worth more than a confident
   false positive.
5. **Reproducibility.** Rules are deterministic, shared across pipelines and
   covered by regression tests built from real anomalies.
6. **Provenance.** Findings carry a timestamp and a content hash so the
   inspected evidence can be audited later.
7. **Minimal intrusion.** Check only what is needed for the question, respect
   rate limits and site terms, and do not turn an investigation into a
   denial-of-service campaign.
8. **Analyst judgement.** Tooling narrows the search space and explains its
   reasoning; the human decides what the evidence means.

## What TRUE OSINT is not

- It is not **brute-force username enumeration** - firing URL templates at
  thousands of sites and calling every non-404 a hit.
- It is not **screenshot archaeology** - trusting a snippet, cached search
  result or unverified page title.
- It is not **certainty theatre** - hiding false positives behind a "found"
  column with no evidence class, no rejection reason and no confidence.
- It is not **doxxing with a nicer UI** - collecting personal data because it
  is technically reachable.
- It is not **tool worship** - a large platform list is not a methodology.

## The new standard for username enumeration

Ominis-OSINT 1.6.0 defines the standard that username enumeration should have
reached years ago. The standard has ten rules.

### Rule 1 - HTTP 200 is a claim, not evidence

Every 200 response is treated as untrusted input until it passes validation.
Redirects, canonical links and echoed URLs alone never confirm a profile.

### Rule 2 - Every candidate passes the shared false-positive gate

Both the direct template checker and the live search page inspector enforce
the same rules:

- blocking and bot challenges (CAPTCHA, Cloudflare, DDoS-Guard, Vercel,
  Incapsula, rate-limit/maintenance pages);
- soft-404 wording in many languages, including the searched handle itself not
  being mistaken for a marker;
- embedded missing state used by modern SPA/Next.js platforms;
- login, sign-up, search and utility redirects;
- parked/for-sale domains and unrendered template placeholders;
- JavaScript/unsupported-browser app shells;
- generic landing pages and "create an account" pages;
- platform-specific placeholder shells (Telegram, GETTR, LiveTrack24-style
  empty pages, and newly discovered cases);
- raw JSON/API availability or search responses without profile identity data;
- metadata-only echo pages and route/query JSON echoes with no rendered profile
  content;
- navigation-only labels and placeholder/default avatars that should never
  count as profile structure.

### Rule 3 - Positive evidence must be bound to the handle

A page becomes a `profile_match` only when profile evidence names the searched
handle in a credible context: rendered profile content with profile structure,
explicit structured identity keys, JSON-LD `Person`/`ProfilePage` data, or
metadata supported by rendered profile evidence. Incidental mentions are
`weak_mention`, not matches.

### Rule 4 - Every row has a signal and a reason

The engine never returns a silent boolean. Each checked row is one of:

- `profile_match` - verified profile with evidence and extracted identity data;
- `weak_mention` - the handle appears without sufficient profile evidence;
- `not_found` - page loaded but rejected or shows no profile;
- `blocked` - bot challenge, rate limit or access block;
- `error` - network/HTTP failure, distinct from a negative finding.

The human-readable `detail` explains why.

### Rule 5 - Extract the identity layer, not just the URL

A confirmed profile yields structured metadata: display name, bio, avatar, user
ID, verified status, followers/following, join date, location, external links,
emails, social handles and JSON-LD. This is the raw material for real
investigation.

### Rule 6 - Preserve forensic provenance

Fetched pages record `fetched_at` and `content_sha256`. A finding can be tied
to the exact inspected content at a point in time.

### Rule 7 - Correlate only confirmed profiles

Cross-profile clusters are built from verified hits that share strong identity
evidence - email, non-placeholder avatar, external link, cross-linked social
handle, display name or long bio - and carry explicit reasons and confidence.
Unrelated accounts with generic names or default avatars are never merged.

### Rule 8 - Pivot from verified metadata only

Suggested pivots come from the extracted identity layer: emails, external
domains, URLs and alternate handles. Duplicates are removed and the originally
searched handle is excluded from username pivots. Pivots are leads for the next
verification cycle, not conclusions.

### Rule 9 - Breadth serves depth

Ominis-OSINT ships 5,110 platform sources and runs concurrent live search, but
coverage is only useful because every candidate is verified. More platforms
without verification is more noise. More platforms with verification is more
coverage of reality.

### Rule 10 - Test against the real web

The engine is stress-swept against the full platform catalog with synthetic
handles. Every false-positive class found in the wild becomes a shared
validation rule and a regression test, and the raw sweep is repeated until the
catalog yields zero confirmed false positives.

## The standard in practice

TRUE OSINT is testable. Ominis-OSINT ships that proof in every release:

- **5,087 unique templates** from the 5,110-source catalog swept live with
  synthetic handles; final sweeps after validation hardening produced **0
  confirmed false positives**.
- **605 regression tests** covering shared validation, live search, PFP
  verification, email intelligence, the modular SDK, reports, cases, evidence
  bundles and CLI.
- **Explicit uncertainty everywhere:** `profile_match`, `weak_mention`,
  `not_found`, `blocked`, `error` for profiles; `registered`,
  `not_registered`, `rate_limited`, `unknown` for email probes; `present`,
  `placeholder`, `missing`, `unknown` for profile pictures.
- **Provenance on findings:** `fetched_at` and `content_sha256` on inspected
  evidence, plus evidence-based identity clusters and verified pivots.
- **Portable case bundles:** original imported reports are packaged with
  relative paths and SHA-256/size manifests, then verified offline without
  extraction for missing, changed or unexpected files.
- **No manufactured certainty:** placeholder PFPs are never upgraded, blocked
  pages are never called missing, and rate-limited email probes are never
  called "not registered".

## Why this matters

Investigators do not need another list of maybes. They need to know:

- what is actually there;
- why we believe it;
- what was rejected and why;
- how strong the link is between accounts;
- what to check next;
- and whether the finding can be reproduced later.

TRUE OSINT is the refusal to pretend that automation equals verification.
Ominis-OSINT is that refusal turned into working software.

## Related reading

- [Signal Identification in OSINT](SIGNAL-IDENTIFICATION.md) - how evidence
  becomes a signal, and how Ominis-OSINT identifies and explains signals.
- [The New Standard](../The%20New%20Standard/README.md)
- [Why Ominis-OSINT Is the New Standard](../The%20New%20Standard/WHY-OMINIS-IS-THE-NEW-STANDARD.md)
- [Project README](../../README.md)
