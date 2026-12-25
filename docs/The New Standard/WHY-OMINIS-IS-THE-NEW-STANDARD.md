# Why Ominis-OSINT Is the New Standard

**A technical position on brute-force username enumeration, false positives,
and evidence-first identity verification.**

## 1. The old model is brute force wearing a results table

Tools such as **Maigret**, **Sherlock**, and the long tail of clones and forks
built on the same design work the same way:

1. Ship a list of URL templates (`https://site.example/{username}`).
2. Fire one HTTP request per template.
3. Decide membership from the status code, a redirect, or a small string match
   against the response.
4. Print every non-404 response as a discovered account.

That model was useful when the public web was mostly server-rendered HTML and a
missing profile reliably returned `404`. The web has not worked that way for
years. Modern sites return `200` for missing users, redirect unknown handles to
login or search pages, render empty SPA shells, show cookie/consent interstitials,
serve "not found" copy in twenty languages, or put a generic avatar and
navigation labels in the template. A brute-force template sweeper has no
concept of any of that. It sees `200` and calls it a hit.

The result is predictable: **a wall of false positives**. An investigator who
must manually open every "found" profile to see whether it is real has gained
nothing and lost hours. A tool that produces more candidates than a human can
adjudicate is not an intelligence tool; it is a noise generator.

## 2. Why Maigret, Sherlock and similar tools are obsolete for verification

These tools were important for their time. They are no longer the right
instrument for identity verification because of what they fundamentally do not
do:

### 2.1 They are brute-force first

They equate coverage with value. More templates means more requests, not more
truth. A single handle produces thousands of requests and hundreds of
unverified "hits" in the worst case. The method is a sweep, not an
investigation.

### 2.2 They have no real page-evidence pipeline

A verified profile requires reading the page. That means parsing the document,
checking what the site is actually saying, detecting:

- soft-404 copy in many languages;
- embedded page state that marks the account missing (`notFound`, `httpStatus:
  404`, error objects, empty Next.js props);
- login walls, sign-up walls, search-results pages and auth redirects;
- CAPTCHAs, rate-limiting, Cloudflare/DDoS-Guard/Vercel/Incapsula and other
  bot challenges that still arrive with HTTP 200;
- parked/for-sale domains and unrendered template placeholders;
- JavaScript app shells that echo the handle in the URL or a JSON route field
  but render no profile;
- generic landing pages and "create an account" pages;
- HTTP 200 pages that only repeat the handle in a title or meta description.

Status-code sweeps do not do this. Even when a tool includes a few filters, it
does not run the full evidence chain on every candidate, and it does not give
the investigator a verifiable signal for why a candidate is believed.

### 2.3 They have no false-positive support at the point of decision

This is the killer. In the brute-force model, a result row says "found" with
no evidence class, no rejection reason, and no distinction between:

- a confirmed profile with rendered content and metadata;
- an ambiguous mention;
- a blocked page that proves nothing;
- an error that must be retried;
- a page that only echoed the handle.

Ominis-OSINT assigns a signal to every checked row:
`profile_match`, `weak_mention`, `not_found`, `blocked` or `error`. It also
returns a human-readable `detail` explaining the rejection or confirmation.
There is never a silent 200-only "found".

### 2.4 They do not extract the identity layer

A username check is usually the beginning of an investigation, not the end.
The useful question is not only "does this account exist?" but "what identity
does it expose?". Brute-force enumerators generally stop at URL and status.
Ominis-OSINT extracts and returns:

- display name, bio and avatar;
- user ID, verified-account status;
- followers, following, join date and location;
- external links, emails and cross-linked social handles;
- JSON-LD / structured profile fields;
- the verification signal and the evidence detail that produced the match.

That metadata is what turns a username hit into an actual lead.

### 2.5 They cannot correlate or pivot

Brute-force results are isolated rows. Ominis-OSINT 1.6.0 adds:

- **Cross-profile correlation**: confirmed profiles are clustered when they
  share strong identity evidence - matching email, matching non-placeholder
  avatar, shared external links, cross-linked social handles, matching display
  name and matching long bio. Each cluster carries reasons and a confidence
  score.
- **Pivot extraction**: verified emails, external domains, URLs and alternate
  handles become next-step pivots, with duplicate suppression and the searched
  handle excluded from username pivots.
- **Forensic provenance**: fetched pages record `fetched_at` and
  `content_sha256` so a finding can be tied to the exact inspected content and
  timestamp.

These are not features a status-code enumerator can bolt on meaningfully,
because they depend on confirmed evidence in the first place.

### 2.6 No reproducible evidence chain

Ominis-OSINT's validation rules are shared by both the direct template checker
and the live search page inspector. Every rule is covered by regression tests
built from real false-positive cases discovered in live sweeps. When a new
false-positive class is found, it is fixed in the shared validation layer and a
test is added, so both lanes reject it permanently. That is an engineering
process for truth; brute-force tools rely on template maintenance alone.

## 3. "But Ominis covers more platforms than Maigret"

Coverage is part of the story, but it is the smallest part. Yes, Ominis-OSINT
ships a **5,110-source platform catalog** and runs live search across
DuckDuckGo/Bing plus up to 10 deduplicated result pages by default. But the
reason it is the new standard is not "more URLs in a text file". It is that
**every source goes through verification**.

Consider two tools checking the same template:

- Tool A returns `200`, prints the URL, and moves on.
- Ominis-OSINT fetches the page, rejects soft-404s and embedded missing state,
  rejects login/search/app-shell/placeholder/parked pages, rejects metadata-only
  echoes, rejects raw JSON/API echoes, rejects CAPTCHA/rate-limit pages, requires
  handle-bound rendered or structured identity evidence, extracts the profile
  metadata, attaches a timestamp and content hash, and labels the result with
  the signal that confirmed it.

Tool A's extra platforms are extra false positives. Ominis's extra platforms are
extra verified leads. The difference is not the size of the list; it is what
happens after the HTTP request returns.

## 4. Head-to-head summary

| Capability | Brute-force enumerators (Maigret / Sherlock-style) | Ominis-OSINT 1.6.0 |
| --- | --- | --- |
| Primary method | URL template sweep | Dual-engine live search + 5,110-source catalog + page evidence |
| HTTP 200 handling | Treated as a hit | Must pass multi-layer validation first |
| Soft-404 detection | Minimal / language-limited | Multilingual wording, embedded state, short-text 404 handling |
| SPA / app-shell detection | Typically none | App-shell markers, empty-state/route-echo rejection, generic JSON echo rejection |
| Login/search/utility wall rejection | Partial at best | Explicit severe rejection plus utility-URL path analysis |
| Parked/template placeholder rejection | Rare | Shared rules for parked domains, template tokens, Telegram/GETTR/LiveTrack24-style shells |
| Raw JSON/API echo rejection | None | Raw JSON without explicit profile identity fields is rejected |
| Metadata-only echo pages | Accepted | Rejected as `weak_mention` without rendered/structured profile evidence |
| Placeholder/default avatars and nav labels | Can inflate confidence | Excluded from structural scoring |
| Identity metadata extraction | URL/status at most | Display name, bio, avatar, user ID, verified, counts, joined, location, links, emails, social handles |
| Signal taxonomy | "found / not found" | `profile_match`, `weak_mention`, `not_found`, `blocked`, `error` + `detail` |
| Provenance | Usually none | `fetched_at`, `content_sha256` |
| Cross-profile correlation | None | Evidence-based identity clusters with reasons/confidence |
| Pivot extraction | None | Verified emails, domains, URLs, alternate handles |
| Outputs | Text/CSV/JSON list | JSON/JSONL/CSV/Markdown/text/HTML with clusters and pivots |
| Proxies default | Variable | **Off by default** |
| Verification testing | Template checks | Shared validation layer + live false-positive sweeps across all 5k+ sources |

## 5. What "obsolete" means here

Maigret and Sherlock are not obsolete as historical projects or as quick
template lists. They are obsolete as **verification instruments**. If your goal
is to collect as many status-code responses as possible, they still do that.
If your goal is to determine whether a profile actually exists, what identity it
exposes, how confident you should be, and what to investigate next, the
brute-force model fails the standard.

Ominis-OSINT exists because the field moved past "did the server return 200?"
and toward "what does the page prove?".

## 6. The Ominis verification pipeline in one pass

1. **Catalog sweep** - 5,110 sources with optional reliable-only, platform and
   category filters, concurrency 32 by default.
2. **Live search** - DuckDuckGo and Bing concurrently, normalized and
   deduplicated in-run, top result pages inspected.
3. **Validation** - blocked/CAPTCHA, soft-404 and embedded missing state,
   platform placeholders, parked domains, login/search walls, app shells,
   generic landing pages, utility redirects, raw JSON echoes, metadata-only
   echo pages, generic route/JSON echoes.
4. **Evidence confirmation** - handle-bound evidence in title/og, structured
   identity keys, JSON-LD Person/ProfilePage, or visible profile context, with
   rendered profile support; canonical alone never confirms.
5. **Enrichment** - extract the identity fields an investigator actually uses.
6. **Forensics** - record fetch time and content SHA-256.
7. **Correlation** - cluster confirmed profiles by shared identity evidence and
   suggest pivots only from verified metadata.
8. **Reporting** - every row carries a signal and explanation; reports include
   clusters, pivots and provenance in every format.

That is the new standard. Not more noise. Verified leads.

## 7. Proof, not promises

The standard is not a slogan. The current engine backs it with live and
reproducible checks:

- **5,110 sources merged into 5,087 unique URL templates** were stress-swept
  live with synthetic handles. The baseline sweep exposed six confirmed
  false-positive classes and several validation gaps; every one was fixed in
  the shared validation layer with regression tests. The final post-fix
  full-catalog sweeps produced **0 confirmed false positives**.
- **611 offline regression tests pass** across validation, live pipeline, PFP,
  email intelligence, SDK integration, reporting, cases, bundles and CLI.
- **0 open GitHub code-scanning alerts**, CodeQL tests passing, and repository
  security hardening enabled (secret scanning, push protection, private
  vulnerability reporting, security policy active).
- **PFP validation** classifies missing, placeholder/default/generated, unknown
  and verified present images with image-dimension checks; placeholder URLs can
  never be upgraded by remote bytes.
- **Portable case evidence bundles** package the original imported reports and
  case metadata with SHA-256/size manifests, atomic publication and offline
  verification of missing, changed and unexpected files.
- **Email intelligence** reports explicit `registered`, `not_registered`,
  `rate_limited` and `unknown` states for read-only public probes instead of
  forcing a false binary.
- **Embeddable SDK** (`ominis_engine`) with stable `ominis.verification/1`
  payloads, custom sources, events, plugins, local HTML inspection and email
  APIs.

Breadth is a feature. **Verification is the standard.**
