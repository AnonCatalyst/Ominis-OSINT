# Signal Identification in OSINT

**How evidence becomes a signal, and how Ominis-OSINT turns signals into
defensible findings.**

> In this document, **signal** means an evidence signal in an OSINT
> investigation - a classified, explained observation about a fetched page or
> search result. It does not refer to the Signal messaging application.

## 1. What signal identification means

Raw data is not a signal. A 200 status code, a page title, a search snippet, a
link in a footer - none of these is, by itself, a finding. In OSINT a signal is
an observation that has been:

1. **captured** from a specific public source at a specific time;
2. **interpreted** against explicit rules;
3. **classified** into a meaningful outcome;
4. **explained** with human-readable reasoning; and
5. **scored** for strength and confidence.

Signal identification is the discipline of doing that consistently. It is where
simple checkers can stop at capture and mistake a raw observation
is already a conclusion.

Ominis-OSINT makes signal identification a first-class layer shared by both
username lanes - the 12,500-source platform catalog check and the live
dual-engine search pipeline with page-evidence inspection.

## 2. The two signal layers in Ominis-OSINT

Ominis separates two questions that are often blurred together:

- **How did this result resolve?** - the *verification signal* (`profile_match`,
  `weak_mention`, `not_found`, `blocked`, `error`).
- **What evidence carried the match?** - the *detection signal* or match method
  (`metadata`, `structured`, `redirect`, `body`, `canonical`, `url`,
  `registry`, `styxnet`, ...).

A result row can therefore say both **"this looks like a profile match"** and
**"it was confirmed by handle-bound metadata plus rendered profile content"**.
That is a signal chain, not a boolean.

### 2.1 Verification signals

Each checked row receives one of five labels:

| Signal | Meaning | What an analyst should do |
| --- | --- | --- |
| `profile_match` | The page passed the configured false-positive checks and carries handle-bound profile evidence. | Treat as a lead to review; inspect extracted identity fields and evidence detail. |
| `weak_mention` | The handle appears on the page, but there is not enough profile evidence to confirm an account. | Treat as a lead only; do not report as an existing profile without independent confirmation. |
| `not_found` | The page was fetched and rejected by validation, or no profile evidence for the handle exists. | Record as a negative/rejected observation together with its reason. |
| `blocked` | Access was blocked by a bot challenge, login/auth wall, CAPTCHA, rate limit or server denial. | Do not interpret as a profile or as proof of absence; retry later or through another source. |
| `error` | Network/HTTP failure or timeout prevented evaluation. | Do not interpret as absence; retry or note the failure. |

The distinction between `not_found`, `blocked` and `error` is essential. Many
some tools collapse these into "not found", which can hide important uncertainty.

### 2.2 Detection signals and strength

When a profile is confirmed, Ominis records the evidence class that carried the
match. Strength is bucketed for triage:

| Detection signal | Typical meaning | Strength |
| --- | --- | --- |
| `redirect` | Redirect landed on a profile URL and the destination page carried content evidence for the handle. | strong |
| `canonical` | Canonical URL supports the handle (supporting evidence only; does not confirm alone). | strong |
| `structured` | Explicit structured identity data names the handle (e.g. profile identity keys in page data or JSON-LD). | strong |
| `metadata` | Handle appears in page title/OG title or metadata, supported by rendered profile content. | strong |
| `body` | Handle appears in visible profile-like content with profile context. | medium |
| `url` | URL pattern only. | medium |
| `registry` | Curated platform registry match. | medium |
| `styxnet` | StyxNet candidate. | candidate |
| `error` | Request error. | error |
| `checked` | Checked, no match. | none |

The engine also assigns a numeric `confidence` (0-100) used for ordering, and a
plain-language `detail` that explains the decision. Confidence does not replace
the signal label; it ranks leads within a signal class.

## 3. The Ominis signal-identification pipeline

The same validation brain (`validation.py` + `page_inspector.py`) runs in both
the template checker and the live-search inspector. Signal identification
happens in this order.

### Step 1 - Capture and normalize

- The URL template or search result is normalized (`url_normalizer`) and
  deduplicated for the run.
- Redirects are followed and both the requested and final URLs are recorded.
- The page body is fetched over HTTPS with a browser-like request.
- Proxy use stays off by default.

### Step 2 - Record forensic provenance

When a response body is received, the evidence row records:

- `fetched_at` - UTC timestamp of inspection;
- `content_sha256` - SHA-256 of the inspected body.

This associates the signal with the captured content where available.

### Step 3 - Hard rejection gates

Before any positive evidence is considered, Ominis rejects non-profile pages:

1. **HTTP and access blocks** - 401/403/407/429/999, 503 errors, CAPTCHA,
   Cloudflare, DDoS-Guard, Vercel, Incapsula and other bot-challenge markers.
   Result: `blocked` or `error`.
2. **Soft 404s** - missing-account wording in the title or visible text across
   many languages; short "404" error pages; embedded missing state used by
   SPAs (`httpStatus: 404`, `notFound: true`, `errorPage: true`, error objects);
   error wording in cleaned page head text (scripts excluded so inline JS
   strings do not trigger false rejections). Result: `not_found`.
3. **Platform and template placeholders** - unrendered template tokens, parked
   or for-sale domains, JavaScript/unsupported-browser app shells, generic
   "User - handle" placeholders, Telegram/GETTR/LiveTrack24-style empty shells.
   Result: `not_found`.
4. **Raw JSON/API responses** - API availability, search or status endpoints
   that echo the requested URL/handle but contain no explicit profile identity
   fields. Result: `not_found`.
5. **Generic non-profile pages** - login forms, search-results pages (by form
   input or title), rate-limit/maintenance/JS-challenge pages, error pages,
   generic landing pages, generic titles. Severe reasons reject immediately;
   softer reasons are rejected unless there is a genuine structural profile
   override (for example, a real profile page that also contains a login form
   in its navigation).
6. **Known false-positive hosts** - hosted/template domains (for example
   `ucoz`-style hosts and generic app-hosting subdomains) require structural
   profile evidence such as a real avatar, follower count or bio markup.
7. **Utility redirects** - final URLs landing on login, search, signup,
   settings, error, tag or similar reserved utility paths are rejected.

### Step 4 - Extract candidate evidence

For pages that survive the gates, Ominis parses the document and extracts:

- title, meta description, OG/Twitter title and description, canonical URL;
- JSON-LD blocks;
- explicit structured identity keys (`uniqueId`, `login`, `screen_name`,
  `vanityChannelUrl`, `alternateName`, ...);
- rendered visible text (without scripts, styles, SVG, iframes or title);
- profile metadata: display name, bio, avatar, user ID, verified status,
  followers/following, join date, location, external links, emails, social
  handles;
- platform-specific structured fields (Maigret/SOCID-style data) when present.

### Step 5 - Test handle-bound evidence

The searched handle is matched with boundary-aware rules, not raw substrings.
Ominis then asks whether the page provides profile evidence tied to that handle:

- **Rendered profile context** - handle appears near profile-like words
  (profile, bio, followers, joined, repositories, ...), or repeated standalone
  mentions; substrings inside words such as "announcements" for handle "ann"
  do not count.
- **Structural evidence** - non-placeholder avatar markup, numeric
  follower/following/reputation counts, joined/member-since dates, or explicit
  bio markup. Navigation labels like "Followers Following" without numbers and
  default/placeholder avatars do **not** count.
- **Structured identity** - explicit identity keys are strong; a generic
  `username` key in route/query JSON needs rendered profile content before it
  can confirm.
- **Metadata** - a handle in the title/OG/description is **not** enough by
  itself. Metadata-only echo pages become `weak_mention`. Only metadata backed
  by rendered profile content or structured identity confirms a match.
- **Redirects** - a redirect confirms only when the destination page carries
  structured, body or structural evidence; a redirect to an app shell that
  echoes the handle does not.

### Step 6 - Resolve the signal

The result is resolved in this priority order:

1. `profile_match` via `redirect` when the target page has content evidence.
2. `weak_mention` when only metadata/route echo exists with no rendered
   profile evidence.
3. `profile_match` via `metadata` (title/OG) when profile evidence exists.
4. `profile_match` via `structured` when structured identity evidence exists.
5. `profile_match` via `body` when visible profile-context evidence exists.
6. `weak_mention` for incidental visible mentions or URL-shape-only matches.
7. `not_found` otherwise, with the rejection or absence reason.

In the live-search lane (orchestrator + page inspector) the same logic assigns
`profile_match` / `weak_mention` / `not_found` / `blocked` / `error` and stores
the `signal` plus `detail` for every inspected result page.

### Step 7 - Enrich, correlate and pivot

Matched profiles are enriched with the identity fields above. Then:

- **Identity clusters** are built only from matched profiles sharing strong
  evidence - matching email, non-placeholder avatar path, external link,
  cross-linked social handle, non-generic display name, or long matching bio.
  Each cluster carries `reasons` and a confidence score.
- **Pivots** are extracted from profile metadata where present - emails,
  external domains, URLs and alternate social handles - deduplicated, with the
  searched handle excluded.
- Unrelated accounts, generic names and placeholder avatars are not treated as strong links.

## 4. Worked example: rejecting a 200-only "hit"

Suppose a brute-force sweep requests `https://builtwith.com/acme` and gets
HTTP 200. A status-code tool prints "found".

Ominis-OSINT sees:

1. **Capture** - 200 response, body hash and fetch timestamp recorded.
2. **Hard gates** - the title is `Search results for acme`; title-based search
   detection fires even though the page has no search `<form>`. Reason:
   `search results page`.
3. **Signal** - `not_found`, detail `Rejected non-profile page (search results
   page).`
4. **Report** - the row is preserved with status, reason and provenance so the
   analyst can see why it is not a profile.

Other real classes handled the same way:

- `No player "acme" found` on a game hiscores page -> soft 404 -> `not_found`.
- `acme is not a registered member` -> soft 404 -> `not_found`.
- MediaWiki page `User account "acme" is not registered on this wiki. There is
  currently no text in this page.` -> soft 404 -> `not_found`.
- `archive.org/wayback/available?url=.../profile/acme` returning
  `{"url": "...", "archived_snapshots": {}}` -> raw JSON/API echo ->
  `not_found`.
- SPA title echoing the handle plus `{"username":"acme","followers_count":0}`
  in a script -> metadata-only with no rendered profile evidence ->
  `weak_mention`, not `profile_match`.
- Default avatar image plus navigation labels `Followers Following` -> zero
  structural score; title echo alone cannot confirm.

## 5. Signal identification in reports

Ominis formats carry the signal chain:

- **JSON / JSONL** - per-profile fields include `signal`, `detail`, `match`,
  `confidence`, `fetched_at`, `content_sha256`; top-level `clusters` and
  `pivots` carry correlation results; summary includes signal counts and
  per-count cluster/pivot totals.
- **CSV** - `signal`, `detail`, `match`, `fetched_at`, `content_sha256` and all
  extracted identity fields.
- **Markdown / text / HTML** - signal label per profile, detail explanation,
  identity metadata, identity clusters and suggested pivots.

Typical profile row fields:

```json
{
  "platform": "GitHub",
  "url": "https://github.com/acme",
  "status": 200,
  "matched": true,
  "match": "metadata",
  "signal": "profile_match",
  "detail": "Handle found in page title or og:title.",
  "confidence": 92,
  "handle": "acme",
  "fetched_at": "2026-12-16T00:00:00+00:00",
  "content_sha256": "<64-hex-sha256>",
  "display_name": "Acme Person",
  "bio": "Open source builder"
}
```

Correlation rows explain *why* profiles were linked:

```json
{
  "cluster_id": 1,
  "size": 2,
  "confidence": 84,
  "profiles": [
    {"platform": "GitHub", "profile_url": "https://github.com/acme"},
    {"platform": "GitLab", "profile_url": "https://gitlab.com/acme"}
  ],
  "reasons": [
    {"kind": "email", "value": "acme@example.org", "weight": 4}
  ]
}
```

## 6. How an analyst should use signals

Signal identification is a decision aid, not an oracle.

- **Escalate `profile_match`** only after reading `signal`, `detail`,
  extracted identity metadata and provenance. A strong match is a lead for
  review, not proof of identity or intent.
- **Keep `weak_mention` separate** from `profile_match` rows. It is context or a
  possible lead; it should not be reported as an existing account.
- **Do not turn `blocked` or `error` into "not found".** Record them as
  unknown outcomes and retry when appropriate.
- **Use clusters as hypotheses.** A shared email, avatar, link, cross-linked
  handle or matching name/bio supports a link; review the listed reasons and
  confidence before treating accounts as one identity.
- **Follow pivots with further checks.** Pivots are next-step search inputs,
  not findings. Each new pivot must pass the same signal identification.
- **Timestamp matters.** A profile can disappear, change or be renamed;
  `fetched_at` and `content_sha256` preserve what was observed at the time.
- **Respect scope and law.** Only public pages, no credential abuse, proxies
  off by default, and only investigate where you have authorization or a
  lawful basis.

## 7. Why brute-force tools do not perform signal identification

A template sweeper's output is a raw observation: "the server did not return
404". It has no rejection reason, no evidence class, no distinction between a
missing account, a blocked page, an app shell and a real profile. Calling that
an output of "found" based only on a status code can skip the checks that
help separate observations from useful leads.

Ominis-OSINT treats signal identification as the core of the engine: reject
what is unlikely to be a profile, explain decisions, record provenance where
available, correlate profiles with shared evidence, and report
honestly when the answer is unknown.

These are the project guidelines behind [Evidence-First OSINT](README.md) and
[Evidence-First Approach](../approach/README.md).
