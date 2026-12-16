# PyPI Authentication Issues & Support Backlog — Public Notice

**Notice date:** 2026-12-16  
**Scope:** PyPI account login / 2FA verification / account recovery

## Notice

The login errors and massive support backlog you are experiencing are directly
connected to a sustained surge in malicious activity targeting PyPI. The
platform is caught in a cycle where an explosion of bad actors is overwhelming
a critically underfunded security and support team, and the security measures
put in place to stop those bad actors are, in turn, creating the exact errors
users are hitting.

## 🎯 The Root Cause: A Surge of Malicious Activity

PyPI is not experiencing random technical failures; it is under a sustained,
organized assault from malicious actors looking to poison the Python supply
chain.

### Explosive Growth in Malicious Packages

Between January and June 2026 alone, security researchers flagged **1,148
packages on PyPI** that were confirmed or suspected typosquats of popular
libraries — averaging roughly **190 malicious uploads per month**. The scale is
staggering: the first half of 2026 saw **497 cataloged malicious packages**
across npm and PyPI, a **4.5x increase in volume** compared to the entirety of
the previous period.

### Sophisticated Attack Vectors

The attackers have evolved. Early, noisy campaigns have been replaced by
coordinated multi-vector operations targeting npm and PyPI simultaneously.
Modern malicious packages are designed to be quiet, delaying execution,
fetching second-stage payloads, and specifically fingerprinting CI/CD
environments to steal credentials and tokens.

### The Goal: Credential Harvesting

The dominant payload is info-stealer malware aimed at harvesting AWS
credentials, npm tokens, browser-stored passwords, SSH keys, and environment
variables. This directly explains the "messy auth crackdown" users have
referenced.

## 🛡️ The Security Response (And the New Login Errors)

In response to this surge, PyPI implemented a mandatory security feature that
is the direct source of the login problem.

### Email Verification for TOTP Logins

In **November 2025**, PyPI introduced a new security layer. When you log in
using a TOTP authenticator from a new or unrecognized device, PyPI now sends a
verification email to confirm the login attempt.

### Why This Causes Your Error

This feature is designed to stop phishing attacks. Even if an attacker steals
your password and your TOTP code, they cannot access your account without also
controlling your email. The problem is that the verification email may not
arrive, leaving users stuck at the prompt. This is a known issue, and it is
happening because the system designed to protect users is either failing to
deliver the email or the device is repeatedly not being recognized, locking
users in a loop.

### The Recommended Fix

PyPI explicitly recommends migrating to **WebAuthn (security keys)** or
**passkeys**. These methods are inherently phishing-resistant and do not
trigger the email verification prompt when logging in from a new device.

## 📉 The Support Backlog: Why It's So Slow

The malicious package surge is consuming the time of a support team that is
already running on fumes.

### Critically Understaffed

PyPI's day-to-day maintenance and security are carried by **"one and a half
full-time employees"** and **"one full-time employee on PyPI support
requests"**. The PSF's director of engineering has stated that PyPI should be
considered a **"supply chain risk"** until more staff can be hired.

### The Queue is Real

The message users receive is standard. As of mid-2026, open account-recovery
issues were commonly in the hundreds (e.g., **508 or 665 ahead** of a given
request). The team has acknowledged that account recovery is "labor
intensive" and requires PSF staff to perform multi-step verification.

### The Feedback Loop

The time staff must spend investigating and removing the 190+ malicious
packages uploaded each month directly reduces the time available to clear the
account-recovery queue created by the security measures themselves.

## 💎 The Bottom Line

The errors users are seeing are not a sign of incompetence or a random glitch.
They are the visible symptom of a critical infrastructure project fighting a
losing battle against a surge of malicious actors on a starvation budget. The
experience is the direct result of a small team being forced to prioritize
malware takedowns over user support, while the security controls they deploy
to protect the platform are, in specific cases, failing and locking users out.

## Practical Workarounds for Locked-Out Users

1. **Use the same device, browser and network/IP** for the login attempt and
   for opening the confirmation email link. Open webmail in the same browser
   rather than clicking from a phone mail app.
2. **Disable VPN/proxy or mobile-data switching** between entering the TOTP
   code and confirming the login email so the IP address stays consistent.
3. **Check spam/other inboxes** for the email from `noreply@pypi.org` with the
   subject "Unrecognized login to your PyPI account".
4. If the confirmation link expires or loops, wait before retrying to avoid
   rate limits, then try one fresh login on the original trusted device.
5. **After regaining access:** generate a new recovery-code set and add a
   **passkey or WebAuthn security key** so future logins do not depend on the
   TOTP email-verification flow.
6. If still locked out: follow PyPI's official account-recovery route at
   <https://pypi.org/help/#account-recovery> (or the `pypi/support` issue
   tracker) and expect queue delays given the backlog described above.

---

*This notice documents a third-party platform issue affecting PyPI users. It
is informational only and is not affiliated with or endorsed by the Python
Software Foundation or the PyPI team.*
