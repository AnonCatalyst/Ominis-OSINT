# Evidence-First Approach (project position)

Ominis-OSINT adds an evidence-first approach to username and public-profile
checking. It is built on a simple premise: an HTTP 200 response is a claim to
inspect, not evidence of an account.

This folder explains the project's position and how it differs from simple
status-code/template sweeps. It is a project methodology note, not an industry
standard or a guarantee about third-party sites, which change frequently.

## Read this first

- [Why Ominis-OSINT uses this approach](WHY-EVIDENCE-FIRST.md) -
  comparison notes on template sweeps, false-positive handling and the
  evidence checks Ominis applies.

## The short version

| Typical template sweep | Ominis-OSINT |
| --- | --- |
| Requests a URL template and treats "not 404" as a hit | Fetches the page and checks the evidence before classifying it |
| Breadth measured mainly in site count | Stage catalog of 5,110 entries plus optional live page checks |
| Soft-404s, login walls, SPAs, parked domains and JS shells can look like matches | Shared rules reject or downgrade common soft-404, embedded-404, login/search, app-shell, placeholder, parked-domain and CAPTCHA/rate-limit pages |
| A snippet or title match may be enough | Positive states require handle-bound evidence in rendered profile content, structured identity data, JSON-LD or metadata with rendered support |
| No provenance for a finding | Inspected pages can carry `fetched_at` and `content_sha256` fields |
| One URL is one isolated result | Matched profiles can be grouped into identity clusters with reasons and next-step pivots |
| Output is a list of maybe-accounts | Output separates `profile_match`, `weak_mention`, `not_found`, `blocked` and `error` |

Implementations vary: this table contrasts Ominis with common template-sweep
behaviour, not with every feature of every other project. Results depend on
the site's response at fetch time, and a signal is an observation rather than
a claim about a person or account.

## Where this leads

The companion folder [Evidence-First OSINT](../evidence-first-osint/README.md) records the
practice principles behind the engine: evidence-first, uncertainty-aware and
reproducible checks.

- [Signal Identification in OSINT](../evidence-first-osint/SIGNAL-IDENTIFICATION.md) -
  how Ominis classifies and explains observed signals.

Ominis-OSINT 1.6.5 follows these project guidelines. They are not an external
certification.
