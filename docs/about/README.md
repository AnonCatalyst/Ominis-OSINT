# About Ominis-OSINT

**Ominis-OSINT is an evidence-first OSINT Identity Verification Engine. It
replaces brute-force username sweeps with verified, explained, reproducible
identity evidence.**

This is the evergreen description of the project. It is intentionally
version-independent so it can be reused in repository descriptions, package
metadata, release introductions, articles, presentations and future
documentation without going stale.

## In one sentence

Ominis-OSINT verifies whether online identities actually exist, explains the
evidence behind every result, extracts the identity metadata that matters, and
connects confirmed profiles into defensible investigation leads.

## What Ominis-OSINT is

Ominis-OSINT is a free, MIT-licensed OSINT suite focused on **identity
verification** rather than raw link collection. It began as "Web Hunter", a
helper for finding online mentions of a query, and evolved into a full
verification engine for usernames and public profiles.

It performs public web search, live username verification across a large
platform catalog, page-evidence inspection, structured profile metadata
extraction, forensic provenance recording, investigation case management, and
correlation of confirmed profiles. Web search remains one lane of a broader
verification system.

Ominis-OSINT also powers a companion native Windows desktop application,
**Ominis Investigation Workstation**, which wraps the engine in a Qt
investigation desk.

## Why it exists

Traditional username tools treat an HTTP 200 response as proof that an account
exists. The modern web does not work that way: missing profiles return 200,
apps render shells that echo the handle in a URL or JSON route, login walls and
search pages mention the handle, parked domains and templates answer every
request, and bot challenges masquerade as successful responses.

Brute-force enumeration therefore produces a large volume of false positives
and leaves the analyst to manually check every "hit". Ominis-OSINT was built to
solve that problem: an observation is not a finding until it passes
verification.

## What it does

- **Searches the public web** through local engines, with optional StyxNet
  routing when a user has access.
- **Verifies usernames and profiles** against a large platform catalog with
  optional reliable-only, platform and category filters.
- **Inspects result pages as evidence** instead of trusting snippets, titles or
  status codes.
- **Rejects false positives** through a shared validation layer: soft-404s,
  multilingual missing-account wording, embedded SPA missing state, login and
  search walls, CAPTCHA/rate-limit pages, app shells, template placeholders,
  parked domains, raw JSON/API echoes, metadata-only echo pages and utility
  redirects.
- **Classifies every checked row** with a clear signal: `profile_match`,
  `weak_mention`, `not_found`, `blocked` or `error`, plus a plain-language
  reason.
- **Extracts the identity layer** from confirmed profiles: display name, bio,
  avatar, user ID, verified status, followers/following, join date, location,
  external links, emails, social handles and structured data.
- **Records provenance** with inspection timestamps and content hashes so a
  finding can be tied to the exact evidence inspected.
- **Correlates confirmed profiles** into identity clusters based on shared
  strong evidence, with reasons and confidence, and extracts next-step pivots
  from verified metadata.
- **Reports in multiple formats** including JSON, JSONL, CSV, Markdown, text
  and self-contained HTML, while keeping raw output possible when no files are
  wanted.
- **Supports investigation cases**, so findings, profiles, entities and pivots
  can be organised across a case.
- **Validates profile pictures (PFPs)** for confirmed profiles: detects
  placeholder/default/generated avatars, distinguishes missing images and
  verifies real image content/dimensions without treating placeholders as
  real photos.
- **Validates and resolves email addresses**: syntax and type
  classification (disposable, role, free, corporate), typo suggestions,
  MX/mail-provider lookup, public Gravatar profile links, optional HIBP
  breach checks and read-only public registration probes.
- **Keeps proxies off by default** and treats public-source collection as a
  responsibility, not a free-for-all.

## How it works

Ominis-OSINT is built around a shared validation brain used by both the direct
platform-template checker and the live search page inspector:

1. **Capture** the page from the public source and record when it was fetched
   and a hash of the inspected content.
2. **Reject** pages that cannot prove a profile: blocks and challenges, soft
   404s, embedded missing state, login/search/utility walls, placeholders,
   parked domains, app shells and API echoes.
3. **Extract** candidate identity evidence: title and metadata, structured
   identity keys, JSON-LD, handles, rendered visible content, profile links,
   emails and profile metadata.
4. **Confirm** only handle-bound profile evidence supported by rendered profile
   content or explicit structured identity. Metadata or URL echoes alone are
   never enough.
5. **Enrich** confirmed profiles with the identity fields an investigator uses.
6. **Correlate** verified profiles into identity clusters and derive pivots
   only from verified metadata.
7. **Report** the signal, reason, confidence, metadata and provenance in every
   supported output format.

The same rules are covered by an offline regression test suite and live
false-positive sweeps across the platform catalog. When a new false-positive
class is discovered, it becomes a shared validation rule and a permanent test.

## Principles

Ominis-OSINT follows the **TRUE OSINT** standard:

- Evidence first; verification always.
- HTTP 200 is a claim, not proof.
- Honest uncertainty: `blocked`, `error`, `weak_mention` and `not_found` are
  valid results, not failures to hide.
- Reproducible deterministic rules and tests.
- Provenance for findings.
- Public, lawful sources only; no credential abuse, no private-account access,
  no harassment or doxxing.
- Proxies off by default.
- Tooling assists the analyst; it does not manufacture certainty.

See [TRUE OSINT](../TRUE%20OSINT/README.md) and
[The New Standard](../The%20New%20Standard/README.md) for the full position.

## Ecosystem

- **Command line suite** (`ominis`): scriptable search, identity verification,
  case workspace, reports and diagnostics.
- **Embeddable Verification Engine SDK** (`ominis_engine`): modular Python
  API for integrating username verification, local page-evidence inspection,
  correlation, events, plugins and result reports into any tool.
- **Ominis Investigation Workstation**: a native Windows desktop application
  wrapping the engine for interactive investigations.
- **StyxNet (optional)**: WinterGate Intelligence Collective's OSINT platform
  and engine pool; Ominis works fully standalone without it.
- **Documentation**: project README, security and legal policies, changelog,
  workstation guide, The New Standard and TRUE OSINT documents.

## Who it is for

Security researchers, OSINT analysts, threat-intelligence teams, investigators,
journalists, due-diligence professionals, developers and anyone who needs
username and profile verification they can explain and defend - used lawfully,
on their own presence or with authorization.

## Licence and credits

Ominis-OSINT is MIT licensed. It is maintained by **AnonCatalyst** with the
**WinterGate Intelligence Collective** (https://wintergate.org).

The WinterGate names and logos are covered by the project's trademark policy
and are not granted by the MIT licence. Release binaries are unsigned and no
code-signing claim is made.

## Official links

- Repository: https://github.com/AnonCatalyst/Ominis-OSINT
- Releases: https://github.com/AnonCatalyst/Ominis-OSINT/releases
- Package: https://pypi.org/project/ominis-osint-suite/
- Project README: [README.md](../../README.md)
- Security policy: [docs/legal/SECURITY.md](../legal/SECURITY.md)
- The New Standard: [docs/The New Standard/README.md](../The%20New%20Standard/README.md)
- TRUE OSINT: [docs/TRUE OSINT/README.md](../TRUE%20OSINT/README.md)
- Signal identification: [docs/TRUE OSINT/SIGNAL-IDENTIFICATION.md](../TRUE%20OSINT/SIGNAL-IDENTIFICATION.md)

## Reusable short descriptions

**One sentence**

> Ominis-OSINT is an evidence-first OSINT Identity Verification Engine that
> verifies public profiles, explains its evidence, extracts identity metadata
> and correlates confirmed accounts into defensible leads.

**Short paragraph**

> Ominis-OSINT is a free, MIT-licensed OSINT Identity Verification Engine. It
> searches the public web and verifies usernames across a large platform
> catalog by inspecting the pages themselves rather than trusting HTTP 200
> responses. Every checked row is classified and explained; confirmed profiles
> are enriched with identity metadata, recorded with provenance, correlated
> into identity clusters and turned into next-step pivots. It is built on the
> TRUE OSINT principle that evidence - not brute force - is the standard.

**Repository About blurb**

> Evidence-first OSINT Identity Verification Engine: username and profile
> verification across public sources, live page-evidence inspection, profile
> metadata, forensic provenance, identity clustering and pivots, and the TRUE
> OSINT standard.
