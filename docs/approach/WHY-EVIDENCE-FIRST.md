# Why Ominis-OSINT uses an evidence-first approach

**Project notes on template sweeps, false positives and public-profile checks.**

This is the Ominis project's technical position. Other tools have different
goals and implementations; this comparison is a general description of the
status-code/template-sweep pattern, not a claim that every other tool behaves
identically or is obsolete. Third-party sites change often, and no scanner can
guarantee complete or error-free results.

## 1. The typical template-sweep model

Many username checkers share a simple design:

1. Ship a list of URL templates (`https://site.example/{username}`).
2. Request one URL per template.
3. Decide membership from a status code, redirect or small text match.
4. Report each non-404 response as a possible account.

That works reasonably when a missing profile returns a clean `404` and pages
are server-rendered HTML. It is less reliable on modern sites, which may return
`200` for missing users, redirect unknown handles to login or search pages,
render empty SPA shells, show consent interstitials, serve "not found" text in
many languages, or place a generic avatar and navigation labels in a template.
A status-code-only checker has little visibility into those differences.

The practical risk is a list of candidates that still needs manual checking.
Ominis-OSINT is designed to reduce that manual triage by inspecting the page and
explaining what it observed.

## 2. Limits of status-code/template sweeps for verification

These tools can be useful starting points. The limitations below describe what
a status-code-only or light-filter approach does not establish on its own:

### 2.1 Requests over context

A large template list can mean many requests, not necessarily higher
confidence. A single handle can produce thousands of requests and a long list
of unverified candidates.

### 2.2 Limited page-evidence checks

A more reliable check reads the response and looks for:

- soft-404 wording in multiple languages;
- embedded page state that marks the account missing (`notFound`,
  `httpStatus: 404`, error objects, empty props);
- login walls, sign-up walls, search-results pages and auth redirects;
- CAPTCHAs, rate limits and bot challenges that may still arrive with HTTP 200;
- parked/for-sale domains and unrendered template placeholders;
- JavaScript app shells that echo the handle in the URL or a JSON route field
  but render no profile;
- generic landing pages and "create an account" pages;
- pages that repeat the handle only in a title or meta description.

Ominis-OSINT applies shared rules for these cases before calling a result a
`profile_match`.

### 2.3 Result states and rejection reasons

Ominis-OSINT assigns a state to each checked row:
`profile_match`, `weak_mention`, `not_found`, `blocked` or `error`. It also
returns a human-readable `detail` explaining the known reason. This helps
separate a matched profile from an ambiguous mention, a blocked page, an error
or a page that only echoed the handle. A state is an observation about the
response at fetch time, not a guarantee that an account exists or belongs to a
particular person.

### 2.4 Identity fields

A username check can be the start of an investigation, so Ominis-OSINT extracts
whatever public fields the page exposes when available:

- display name, bio and avatar;
- user ID and verified-account status where published;
- followers, following, join date and location where published;
- external links, public emails and cross-linked social handles;
- JSON-LD / structured profile fields;
- the signal and evidence detail behind the classification.

Fields are optional; missing or hidden fields are left empty rather than
inferred.

### 2.5 Correlation and pivots

Ominis-OSINT 1.6.x can group matched profiles when they share identity
evidence - a matching public email, non-placeholder avatar, external link,
cross-linked social handle, display name or longer bio - and attach reasons and
a confidence value. It can also suggest next-step pivots from extracted
metadata, excluding the originally searched handle from username pivots. These
are leads for verification, not conclusions.

### 2.6 Reproducible checks

The validation rules are shared by the direct platform checker and the live
search page inspector. Regression tests cover false-positive cases found
during development. When a new case is identified, it can be added to the
shared validation layer and covered by a test, so both lanes behave
consistently. Tests are point-in-time checks; they do not guarantee that a
third-party site will keep the same markup or access behaviour.

## 3. Coverage and verification

Ominis-OSINT ships a catalog of **12,500 platform entries** and can run live
search across DuckDuckGo/Bing plus up to 10 deduplicated result pages by
default. Coverage is only useful when results come with observable evidence.
The project's aim is to explain what happened after a response arrived rather
than treating every HTTP 200 as a hit.

## 4. Comparison summary

| Capability | Typical template sweep | Ominis-OSINT 1.6.x |
| --- | --- | --- |
| Primary method | URL template requests | Optional local web search + platform catalog + page checks |
| HTTP 200 handling | Often treated as a hit | Checked by shared validation rules first |
| Soft-404 detection | Varies; often limited | Multilingual wording, embedded state and short-text handling |
| SPA / app-shell handling | Varies; often limited | App-shell markers, empty-state/route-echo rejection, generic JSON echo handling |
| Login/search/utility wall handling | Varies | Explicit rejection rules plus utility-URL path checks |
| Parked/template placeholder handling | Varies | Shared rules for parked domains, template tokens and common placeholder shells |
| Raw JSON/API echoes | Varies | Raw JSON without explicit profile identity fields is rejected |
| Metadata-only echo pages | Varies | Treated as `weak_mention` when rendered/structured profile evidence is absent |
| Placeholder avatars and nav labels | Can inflate confidence in weaker checks | Excluded from structural scoring |
| Identity fields | Usually URL/status at most | Display name, bio, avatar, user ID, verified flag, counts, joined, location, links, public emails, social handles where available |
| Result states | Often binary | `profile_match`, `weak_mention`, `not_found`, `blocked`, `error` + detail |
| Provenance | Usually none | Optional `fetched_at`, `content_sha256` for inspected pages |
| Cross-profile correlation | Not typical | Evidence-based identity clusters with reasons/confidence |
| Pivot suggestions | Not typical | Extracted public emails, domains, URLs, alternate handles |
| Outputs | Usually text/CSV/JSON list | JSON/JSONL/CSV/Markdown/text/HTML |
| Proxies default | Varies | Off by default |
| Testing | Varies | Shared validation layer + offline regression tests |

## 5. Scope of this comparison

Maigret, Sherlock and similar projects can still be useful for their own
purposes, including as template collections or status-code checkers. This
document compares methodology for evidence-bound verification; it is not a
claim that those projects have no value or are obsolete. Ominis-OSINT is one
implementation of an evidence-first approach, with its own limitations.

## 6. The Ominis check pipeline in one pass

1. **Catalog sweep** - optional checks against the 12,500-entry catalog with
   reliable-only, platform and category filters and configurable concurrency.
2. **Live search** - optional DuckDuckGo and Bing queries, normalized and
   deduplicated per run, with top result pages inspected.
3. **Validation** - checks for blocked/CAPTCHA pages, soft-404 and embedded
   missing state, placeholders, parked domains, login/search walls, app shells,
   generic landing pages, utility redirects, raw JSON echoes, metadata-only
   echoes and generic route/JSON echoes.
4. **Evidence check** - handle-bound evidence in title/og, structured identity
   keys, JSON-LD Person/ProfilePage or visible profile context with rendered
   support; canonical links alone do not qualify.
5. **Enrichment** - extract public identity fields where present.
6. **Provenance** - record fetch time and content SHA-256 for inspected pages.
7. **Correlation** - group matched profiles by shared evidence and suggest
   pivots from extracted metadata.
8. **Reporting** - each row carries a state and explanation; reports can include
   clusters, pivots and provenance in the supported formats.

## 7. Checks and limitations

The project documents its checks and their limits:

- The catalog contains 12,500 entries and 12,322 unique URL templates; with the
  legacy `urls.txt` templates loaded alongside it, the platform loader sweeps
  12,477 unique templates. Development sweeps with synthetic handles surfaced
  false-positive classes that were added to validation and regression tests.
  Results vary by site and date; earlier sweeps are not a guarantee of zero
  false positives on future responses.
- The offline test suite runs in GitHub Actions; release notes record the test
  count at the time of a release. Current CI status is on the Actions tab.
- Code scanning, secret scanning, push protection and a security policy are
  configured. Current code-scanning status is on the Security tab.
- Profile-picture checks classify missing, placeholder/default/generated,
  unknown and present-looking images using available bytes and dimensions;
  ambiguous results stay unclassified.
- Case evidence bundles package imported reports and case metadata with
  SHA-256/size manifests and offline verification. An unsigned manifest checks
  consistency and does not authenticate the sender.
- Email checks report explicit `registered`, `not_registered`, `rate_limited`
  and `unknown` states where probes are available; probes can be disabled.
- The embeddable SDK (`ominis_engine`) provides custom sources, events,
  plugins, local HTML inspection and email APIs with an
  `ominis.verification/1` payload schema.

Breadth is a feature; the project's focus is making each result explainable
and its uncertainty visible.
