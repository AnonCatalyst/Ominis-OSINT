# Evidence-First OSINT (project methodology)

**Evidence first. Explain uncertainty.**

Evidence-First OSINT is the Ominis project's name for an evidence-first approach to
public-source work: turning public information into findings that another
analyst can inspect, reproduce and challenge. It is a project methodology, not
an externally certified standard, and it is not a claim that other tools do
nothing useful.

I, **AnonCatalyst**, have practiced OSINT for years and use these principles as
the guidelines I hold Ominis-OSINT to.

## What Evidence-First OSINT means here

Evidence-First OSINT is the practice of producing findings that another analyst can
review, reproduce and discuss. That means:

1. **Public, lawful sources only.** No credential stuffing, no private account
   access, no bypassing authentication, no harassment or doxxing. Ominis reads
   public pages, and proxies remain off by default.
2. **Evidence over inference.** A finding is a claim backed by inspectable
   content, not a guess from a status code, favicon, search snippet or template
   match alone.
3. **Checks before a conclusion.** Positive results pass explicit
   false-positive checks where possible. Ambiguous evidence is labelled
   ambiguous rather than promoted to "found".
4. **Honest uncertainty.** "Blocked", "error", "weak mention" and "not found"
   are valid results. A truthful uncertain result is more useful than a
   confident false positive.
5. **Reproducibility.** Rules are deterministic and shared across pipelines,
   with regression tests built from observed anomalies. Third-party sites
   change, so tests are point-in-time checks.
6. **Provenance.** Findings can carry a timestamp and content hash so inspected
   evidence can be reviewed later.
7. **Minimal intrusion.** Check only what is needed, respect rate limits and
   site terms, and do not turn an investigation into a denial-of-service
   campaign.
8. **Analyst judgement.** Tooling narrows the search space and explains its
   reasoning; the human decides what the evidence means.

## What Evidence-First OSINT is not

- It is not **status-code-only username enumeration** - firing URL templates at
  many sites and treating every non-404 response as a confirmed hit.
- It is not **screenshot archaeology** - trusting a snippet, cached search
  result or unverified page title without checking the page.
- It is not **certainty theatre** - presenting a "found" column with no
  evidence class, rejection reason or confidence context.
- It is not **doxxing with a nicer UI** - collecting personal data merely
  because it is technically reachable.
- It is not **tool worship** - a large platform list is not a methodology.

## Rules for evidence-first username checks

Ominis-OSINT 1.6.x follows these ten project guidelines. They describe how the
tool is designed to behave; they are not a guarantee about third-party sites or
an external certification.

### Rule 1 - HTTP 200 is a claim, not evidence

HTTP 200 responses are treated as input to check until they pass validation.
Redirects, canonical links and echoed URLs alone do not confirm a profile.

### Rule 2 - Candidate checks share the false-positive gate

Both the direct template checker and the live search page inspector apply the
same shared rules:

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
- navigation-only labels and placeholder/default avatars that should not count
  as profile structure.

### Rule 3 - Positive evidence should be bound to the handle

A page is classified as `profile_match` when profile evidence names the
searched handle in a credible context: rendered profile content with profile
structure, explicit structured identity keys, JSON-LD `Person`/`ProfilePage`
data, or metadata supported by rendered profile evidence. Incidental mentions
are `weak_mention`, not matches.

### Rule 4 - Each row has a state and a reason

The engine does not return a silent boolean. Each checked row is one of:

- `profile_match` - profile evidence with details and extracted public fields
  where available;
- `weak_mention` - the handle appears without sufficient profile evidence;
- `not_found` - page loaded but rejected or shows no profile;
- `blocked` - bot challenge, rate limit or access block;
- `error` - network/HTTP failure or request problem, distinct from a negative
  result.

The human-readable `detail` explains the known reason.

### Rule 5 - Extract the public identity layer, not just the URL

When available, a matched profile can yield structured metadata: display name,
bio, avatar, user ID, verification status, followers/following, join date,
location, external links, public emails, social handles and JSON-LD. Missing
fields are left empty rather than inferred.

### Rule 6 - Preserve provenance for inspected pages

Fetched pages can record `fetched_at` and `content_sha256`, tying a finding to
the inspected response at a point in time. These fields describe capture
metadata; they do not prove that an account belongs to a person.

### Rule 7 - Correlate matched profiles with shared evidence

Cross-profile clusters are built from matched rows that share identity evidence
- email, non-placeholder avatar, external link, cross-linked social handle,
display name or longer bio - and carry reasons and a confidence value.
Unrelated accounts with generic names or default avatars should not be merged.
Clusters are leads for review, not proof of common ownership.

### Rule 8 - Pivot from extracted metadata

Suggested pivots come from the extracted identity layer: public emails,
external domains, URLs and alternate handles. Duplicates are removed and the
originally searched handle is excluded from username pivots. Pivots are leads
for the next verification cycle, not conclusions.

### Rule 9 - Breadth serves context

Ominis-OSINT ships a catalog of 12,500 platform entries and can run concurrent
live search. Coverage is useful only when paired with page checks; third-party
availability and markup vary over time.

### Rule 10 - Test against observed cases

The engine has been exercised against the catalog with synthetic handles during
development. False-positive classes observed in those sweeps were added to the
shared validation layer with regression tests. Third-party sites change, so
those sweeps are point-in-time development checks, not a warranty of zero false
positives. The 25 December 2026 audit of the Maigret database
([study](../approach/audits/maigret-2026-12/MAIGRET-VALIDATION-STUDY.md)) applied the
two-handle protocol to all 30,130 entries and published the raw data and negative dataset.

## How the project applies these principles

- **Catalog:** 12,500 platform entries, roughly 12,322 unique URL templates as
  shipped. Development sweeps with synthetic handles surfaced false-positive
  classes that were added to validation and tests; later sites or responses can
  still differ.
- **Offline regression suite:** covers validation, live pipeline, profile
  pictures, email intelligence, the SDK, reports, cases, evidence bundles and
  CLI. Release notes record the test count at release time.
- **Explicit uncertainty:** `profile_match`, `weak_mention`, `not_found`,
  `blocked`, `error` for profiles; `registered`, `not_registered`,
  `rate_limited`, `unknown` for email probes; `present`, `placeholder`,
  `missing`, `unknown` for profile pictures.
- **Provenance fields:** `fetched_at` and `content_sha256` on inspected
  evidence where captured, plus evidence-based identity clusters and pivots.
- **Portable case bundles:** imported reports are packaged with relative paths
  and SHA-256/size manifests and checked offline. The manifest is unsigned and
  proves consistency, not sender identity.
- **No manufactured certainty:** placeholder profile pictures remain
  placeholder-classified; blocked pages are kept distinct from missing profiles;
  rate-limited email probes are not reported as "not registered".

## Why this matters

For an investigation, it helps to know:

- what was observed;
- why the tool classified it that way;
- what was rejected and why;
- how strong the link is between accounts;
- what to check next;
- and whether the observation can be reviewed later.

Automation assists the analyst; it does not replace judgement. Ominis-OSINT
tries to keep its evidence and uncertainty visible.

## Related reading

- [Signal Identification in OSINT](SIGNAL-IDENTIFICATION.md) - how Ominis
  classifies and explains observed signals.
- [Evidence-First Approach](../approach/README.md) - project positioning
  notes.
- [Why Ominis-OSINT uses this approach](../approach/WHY-EVIDENCE-FIRST.md)
- [Project README](../../README.md)
