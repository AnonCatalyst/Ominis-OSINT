# StyxNet integration

StyxNet is the WinterGate Intelligence Collective's passive multi-surface OSINT platform and the upstream search/auth API used by Ominis' optional `--styxnet` mode. StyxNet uses Ominis page-inspection primitives as a downstream validation layer for profile-like search results.

## Authentication (upstream v3.9.0)

StyxNet accepts two key forms:

- a StyxNet access key beginning with `sgn_`;
- a WIC Account API key / login token (64 hexadecimal characters) for an active WIC Account with the `styxnet` service grant.

Clients may send either key as `Authorization: Bearer <key>`, `X-API-Key: <key>` or `X-WIC-Token: <key>` (the browser cookie `styxnet_token` still works for the web UI). Ominis 1.6.4 accepts both forms through `--styxnet-key`, `STYXNET_ACCESS_KEY`, `OMINIS_STYXNET_KEY` or the saved key file. StyxNet `/api/health` and `/api/status` advertise the auth methods and documentation URL.

## What StyxNet uses

- Page metadata and canonical URL
- Redirect confirmation
- Structured data and embedded JSON
- JSON-LD and microdata
- Author metadata and author links
- JavaScript state
- Entity/user activity linked to the handle

StyxNet exposes Ominis two-handle precision verification through `/api/precision/verify`.

## Result states

- **Confirmed** — strong page-level linkage
- **Linkage-confirmed** — strong trace with limited corroboration
- **Unverified** — weak, missing, or rejected evidence

Confirmed results are prioritised in StyxNet. Weak profile-like results are demoted. Ordinary articles are not falsely labelled.

## Bounded validation

StyxNet validates a small number of profile-like candidates per search with bounded concurrency and timeouts. This keeps validation useful without making search latency unbounded.

## Optional and standalone

Ominis is free and standalone. StyxNet is an optional downstream consumer; using Ominis does not require StyxNet, a StyxNet key, or a WinterGate account. Local search and username checks continue to work without `--styxnet`.

## Scope

This is a documentation note for a downstream integration. It does not change Ominis' standalone CLI or workstation behaviour.

## Links

- StyxNet: https://github.com/WinterGate-IC/StyxNet
- StyxNet platform: https://wintergate.org/styxnet/
- Ominis-OSINT: https://github.com/AnonCatalyst/Ominis-OSINT
