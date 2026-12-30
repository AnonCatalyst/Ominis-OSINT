# About Ominis-OSINT

**Ominis-OSINT is an evidence-first OSINT toolkit for public web search,
username/profile checks, page-evidence inspection and local investigation
cases. It is designed to reduce reliance on raw HTTP status codes by recording
what was observed and explaining uncertainty.**

This is the version-independent description of the project. It can be reused
in repository descriptions, package metadata, release introductions and
documentation, with the caveat that third-party sites change and results are
observations rather than guarantees.

## In one sentence

Ominis-OSINT checks public profiles and pages, explains the observed evidence
behind each result, extracts publicly available identity fields when present,
and helps organise related findings in a local case workspace.

## What Ominis-OSINT is

Ominis-OSINT is a free, MIT-licensed OSINT suite focused on **public-source
checks with visible evidence** rather than raw link collection. It began as
"Web Hunter", a helper for finding online mentions of a query, and now includes
username/profile checking, page-evidence inspection, public profile metadata
extraction, provenance fields, local investigation cases and optional StyxNet
integration. Web search remains one lane of the suite.

Ominis-OSINT also powers a companion native Windows desktop application,
**InsightHub** (formerly Ominis Investigation Workstation), which wraps the
engine in a Qt investigation desk with local case management, a visual entity
graph and built-in updates.

## Why it exists

Many username tools treat an HTTP 200 response as sufficient evidence that an
account exists. Modern sites do not always behave that way: missing profiles
can return 200, apps can render shells that echo the handle in a URL or JSON
route, login/search pages can mention the handle, parked domains and templates
can answer every request, and bot challenges can masquerade as successful
responses.

Ominis-OSINT is designed to reduce the resulting manual triage by applying
shared page checks and reporting a state and reason for each checked row. A
state describes the observed response at fetch time; it is not a guarantee
about an account or a person.

## What it does

- **Searches the public web** through local engines, with optional StyxNet
  routing when a user has access.
- **Checks usernames and public profiles** against a large platform catalog
  with optional reliable-only, platform and category filters.
- **Inspects result pages as evidence** instead of relying only on snippets,
  titles or status codes.
- **Applies false-positive checks** through a shared validation layer: soft-404
  wording, multilingual missing-account text, embedded SPA missing state, login
  and search walls, CAPTCHA/rate-limit pages, app shells, template placeholders,
  parked domains, raw JSON/API echoes, metadata-only echo pages and utility
  redirects.
- **Classifies every checked row** with a state: `profile_match`,
  `weak_mention`, `not_found`, `blocked` or `error`, plus a plain-language
  reason.
- **Extracts publicly available identity fields** when present: display name,
  bio, avatar, user ID, verification flag, followers/following, join date,
  location, external links, public emails, social handles and structured data.
  Missing fields are left empty rather than inferred.
- **Records provenance fields** such as inspection timestamps and content
  hashes so an observation can be reviewed later.
- **Groups matched profiles** into candidate identity clusters based on shared
  evidence, with reasons and a confidence value, and suggests next-step pivots
  from extracted metadata. Clusters and pivots are leads, not conclusions.
- **Reports in multiple formats** including JSON, JSONL, CSV, Markdown, text
  and self-contained HTML, plus a raw/no-file option.
- **Supports investigation cases** for organising findings, profiles, entities
  and pivots across a case.
- **Checks profile pictures (PFPs)** for matched profiles: flags common
  placeholder/default/generated avatars, distinguishes missing images and reads
  available image bytes/dimensions; ambiguous cases remain unclassified.
- **Checks email addresses**: syntax and type classification, typo suggestions,
  MX/mail-provider lookup, public Gravatar links, optional HIBP breach checks
  and read-only public registration probes where available.
- **Leaves proxies off by default** and treats public-source collection as a
  responsibility.

## How it works

Ominis-OSINT uses a shared validation layer for both the platform-template
checker and the live search page inspector:

1. **Capture** the page from the public source and record when it was fetched
   and a hash of the inspected content where available.
2. **Check** for pages that do not show a profile: blocks and challenges,
   soft-404s, embedded missing state, login/search/utility walls, placeholders,
   parked domains, app shells and API echoes.
3. **Extract** candidate identity evidence: title and metadata, structured
   identity keys, JSON-LD, handles, visible content, profile links, public
   emails and other available fields.
4. **Classify** results using handle-bound profile evidence where present.
   Metadata or URL echoes alone are treated as weak evidence.
5. **Enrich** matched profiles with public identity fields when available.
6. **Group** matched profiles into candidate clusters and derive pivots from
   extracted metadata for further review.
7. **Report** the state, reason, confidence, metadata and provenance in the
   supported output formats.

The rules are covered by an offline regression test suite and discussed in
the methodology notes. When a new false-positive case is identified, it can be
added to the shared validation layer and a test. Tests and earlier sweeps are
point-in-time checks; they do not guarantee future results on third-party
sites.

## Principles

Ominis-OSINT follows the project's **Evidence-First OSINT** methodology:

- Evidence first; explain uncertainty.
- HTTP 200 is a claim to check, not proof.
- Honest uncertainty: `blocked`, `error`, `weak_mention` and `not_found` are
  valid results, not failures to hide.
- Reproducible deterministic rules and tests where possible.
- Provenance fields for inspected findings where available.
- Public, lawful sources only; no credential abuse, no private-account access,
  no harassment or doxxing.
- Proxies off by default.
- Tooling assists the analyst; it does not manufacture certainty.

See [Evidence-First OSINT](../evidence-first-osint/README.md) and
[Evidence-First Approach](../approach/README.md) for the full project
position.

## Ecosystem

- **Command line suite** (`ominis`): scriptable search, profile checks,
  case workspace, reports and diagnostics.
- **Embeddable Verification Engine SDK** (`ominis_engine`): modular Python
  API for integrating username checks, local page-evidence inspection,
  correlation, events, plugins and result reports into other tools.
- **InsightHub** (formerly Ominis Investigation Workstation): a native Windows
  desktop application wrapping the engine for interactive investigations,
  local case workspaces and visual entity graphs.
- **StyxNet (optional)**: WinterGate Intelligence Collective's OSINT platform
  and engine pool; Ominis works standalone without it.
- **Documentation**: project README, security and legal policies, changelog,
  workstation guide, Evidence-First Approach and Evidence-First OSINT documents.

## Who it is for

Security researchers, OSINT analysts, threat-intelligence teams, investigators,
journalists, due-diligence professionals, developers and anyone who needs
username and profile checks they can review and explain - used lawfully, on
their own presence or with authorization.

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
- Evidence-First Approach: [docs/Evidence-First Approach/README.md](../approach/README.md)
- Evidence-First OSINT: [docs/Evidence-First OSINT/README.md](../evidence-first-osint/README.md)
- Signal identification: [docs/Evidence-First OSINT/SIGNAL-IDENTIFICATION.md](../evidence-first-osint/SIGNAL-IDENTIFICATION.md)

## Reusable short descriptions

**One sentence**

> Ominis-OSINT is an evidence-first OSINT toolkit that checks public profiles,
> explains observed evidence, extracts public identity fields when present and
> helps organise related findings in local cases.

**Short paragraph**

> Ominis-OSINT is a free, MIT-licensed OSINT suite. It searches the public web
> and checks usernames across a large platform catalog by inspecting response
> pages rather than treating HTTP 200 as sufficient evidence. Checked rows are
> labelled and explained; matched profiles can include public identity fields,
> provenance fields and candidate identity clusters with next-step pivots. It
> follows the project's Evidence-First OSINT methodology, with results presented as
> observations and uncertainty rather than guarantees.

**Repository About blurb**

> Evidence-first OSINT toolkit: public web search, username and profile checks,
> page-evidence inspection, public profile metadata, provenance fields,
> candidate identity clusters and pivots, and the Evidence-First OSINT methodology.
