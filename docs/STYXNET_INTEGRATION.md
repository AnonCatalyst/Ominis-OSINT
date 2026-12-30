# StyxNet integration

StyxNet is the WinterGate Intelligence Collective's passive multi-surface OSINT platform and the upstream search/auth API used by Ominis' optional `--styxnet` mode. StyxNet uses Ominis 1.7.3 page-inspection primitives and its two-handle evidence-first validation as a downstream layer for profile-like search results.

## Authentication (upstream v3.9.0)

StyxNet accepts two key forms:

- a StyxNet access key beginning with `sgn_`;
- a WIC Account API key / login token (64 hexadecimal characters) for an active WIC Account with the `styxnet` service grant.

Clients may send either key as `Authorization: Bearer <key>`, `X-API-Key: <key>` or `X-WIC-Token: <key>` (the browser cookie `styxnet_token` still works for the web UI). Ominis 1.7.3 accepts both forms through `--styxnet-key`, `STYXNET_ACCESS_KEY`, `OMINIS_STYXNET_KEY` or the saved key file. StyxNet `/api/health` and `/api/status` advertise the auth methods, documentation URL, version (`3.9.0`) and the Ominis precision version (`1.7.3`).

## What StyxNet uses

- Page metadata and canonical URL
- Redirect confirmation
- Structured data and embedded JSON
- JSON-LD and microdata
- Author metadata and author links
- JavaScript state
- Entity/user activity linked to the handle
- Ominis 1.7.3 visible-text extraction (hidden HTML elements such as `hidden`, `hidden="until-found"`, inline `display:none` and `visibility:hidden` are excluded) and the two-handle precision protocol

## Ominis Precision in StyxNet (v3.9.0)

StyxNet v3.9.0 exposes the Ominis two-handle protocol natively:

- **Acceptance rule:** claimed handle `profile_match` **AND** a fresh guaranteed-nonexistent unclaimed control returning `not_found` on the same template. A control that matches, only mentions weakly, or is blocked/errored is not accepted.
- **Unverified stays unverified:** `blocked_unverified` and `error_unverified` are not accepted, not merged, never counted as rejected, and not proof that a site or account is dead.
- **Outcomes:** `accepted`, `accepted_after_multiuser_rescue` (optional alternate handle + two clean controls), `rejected_claimed_not_found`, `rejected_claimed_weak_mention`, `rejected_unclaimed_profile_match`, `rejected_unclaimed_weak_mention`, `blocked_unverified`, `error_unverified` and `control_not_run`.
- **Receipts:** each result carries `fetched_at`, `content_sha256`, status, final URL, signal and detail for claimed and control checks.
- **Endpoints (authenticated):**
  - `GET /api/precision/info` — protocol, catalog summary, taxonomy and limits
  - `GET /api/precision/platforms?q=github&limit=40` — search the 12,500-entry catalog
  - `POST /api/precision/verify` — `{username, platform|template, control?, alternate_handles?, timeout?, retries?}`
  - `POST /api/precision/verify-batch` — up to 8 catalog platforms
- **Username search integration:** `POST /api/username-search` and `GET /api/username-search/stream` accept `precision=1` (default on; `precision=0` disables). Exact hits carry `precision`, `precision_bucket`, `precision_label`, `precision_accepted` and `precision_verified`; responses, stored/resume results and JSON exports include `precision_summary`. Control checks are capped and bounded per hunt.
- **Validation carry-over (1.6.8/1.6.9):** hidden HTML error templates (for example GitHub's hidden “Something went wrong…” notice) and stray generic error wording no longer reject strong handle-bound profiles, while login walls, search pages, CAPTCHA/bot challenges, rate limits, maintenance and weak pages without structural proof remain strict.

## Ominis 1.7.3 streaming client

Ominis 1.7.3 consumes the StyxNet **`POST /api/search/stream`** SSE endpoint by default
for `--styxnet` searches and Workstation StyxNet runs:

- **Live progress and ETA:** `start`, `phase`, `progress` and `engine_done` events drive the Workstation progress bar, estimated wait time and status line while engines are still running.
- **Live results and profiles:** `results_batch` previews and `username_result` events populate the Results and Profiles tabs as they arrive; the final `complete` payload replaces previews with the ranked, validated set and is written to reports.
- **Profile filtering:** search/filter pages, activity subpages, Telegram preview dumps, search-parameter endpoints and unexpanded `{q}` URL templates are rejected; unknown platform candidates must carry the handle in the final path segment and page title. Known profile shapes are still canonicalised.
- **Compatibility and safety:** requests ask proxies for `Accept-Encoding: identity` so SSE is not buffered; older servers or non-SSE responses fall back to the blocking `/api/search` endpoint. Client-side courtesy limits (one request at a time, cooldown, hourly/daily caps) are unchanged. Cancellation via Workstation Stop aborts the live stream promptly, and the server deduplicates username hits across lanes and caches username hits for cached stream replays.

## Result states

- **Confirmed** — strong page-level linkage
- **Linkage-confirmed** — strong trace with limited corroboration
- **Unverified** — weak, missing, or rejected evidence

Confirmed results are prioritised in StyxNet. Weak profile-like results are demoted. Ordinary articles are not falsely labelled. The Ominis Precision layer adds the two-handle acceptance fields and receipts described above; existing StyxNet confidence fields remain available.

## Bounded validation

StyxNet validates a bounded number of profile-like candidates per search with bounded concurrency and timeouts. Ominis Precision control checks are also capped (up to 25 per hunt, concurrency 6) and per-user throttled. This keeps validation useful without making search latency unbounded.

## Optional and standalone

Ominis is free and standalone. StyxNet is an optional downstream consumer; using Ominis does not require StyxNet, a StyxNet key, or a WinterGate account. Local search and username checks continue to work without `--styxnet`.

## Scope

This is a documentation note for a downstream integration. It does not change Ominis' standalone CLI or workstation behaviour.

## Links

- StyxNet: https://github.com/WinterGate-IC/StyxNet
- StyxNet platform: https://wintergate.org/styxnet/
- Ominis-OSINT: https://github.com/AnonCatalyst/Ominis-OSINT
