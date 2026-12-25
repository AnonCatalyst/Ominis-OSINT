---
mode: agent
description: Review an Ominis-OSINT pull request for evidence, security and tests
---

Review the pull request without weakening project guardrails.

- Verify the change has offline tests for new behavior and that existing tests
  still pass.
- Check for secrets, tokens, proxy credentials or personal data. API keys must
  be read at runtime only through env/config/CLI/file.
- For validation changes confirm HTTP 200 alone is never treated as a positive
  profile match and soft-404/login-wall checks remain strict.
- Confirm StyxNet compatibility with both `sgn_...` keys and 64-hex WIC Account
  API keys, and that upstream endpoints/defaults remain optional by default.
- Check packaging pins stay aligned and SPR/Software Passport caveats are not
  overstated.
- Report findings by severity with file and line references; say explicitly
  what could not be verified.
