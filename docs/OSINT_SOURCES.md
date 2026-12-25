# OSINT upstream sources

Ominis-OSINT tracks these open-source OSINT references for awareness and
inventory maintenance. They are not bundled runtime dependencies, and listing a
project does not imply endorsement or a verified security review.

| Source | Upstream | Licence (observed) | Use in Ominis |
| --- | --- | --- | --- |
| OpenOSINT | <https://github.com/OpenOSINT/OpenOSINT> | MIT | Reference for passive public-source tool coverage and MCP integration ideas; inventory count is refreshed weekly |
| OSINT Framework | <https://github.com/lockfale/OSINT-Framework> | MIT | Reference taxonomy/tool data for keeping the Ominis inventory current |
| awesome-osint | <https://github.com/jivoi/awesome-osint> | CC BY-SA 4.0 (upstream LICENSE; GitHub API reports NOASSERTION) | Curated OSINT tools reference for inventory comparison |

Verification note (2026-12-25): the paths `innovalab/osint-framework` and
`jekky/awesome-osint` returned HTTP 404 from the GitHub API when checked, so
the live repositories above are used for the automated inventory. Re-check
upstream links before relying on them; a missing listing is not proof of safety
and upstream metadata is recorded as observed, not verified.

## Automated inventory

`.github/workflows/osint-inventory.yml` runs weekly and on demand. It calls
`tools/sync_osint_inventory.py`, which reads public GitHub repository metadata
and README counts and updates `docs/osint/UPSTREAM_INVENTORY.json` and
`docs/osint/UPSTREAM_INVENTORY.md` through a pull request. No upstream code is
executed or installed by this workflow.

## Related upstreams

- StyxNet (optional upstream search/auth API): <https://github.com/WinterGate-IC/StyxNet>
- Ominis-OSINT: <https://github.com/AnonCatalyst/Ominis-OSINT>
