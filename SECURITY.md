<!-- Keep this document in sync with SECURITY.pt-BR.md. -->

# Security Policy

**English** | [Português (pt-BR)](SECURITY.pt-BR.md)

## Supported versions

JobScouter is still under active development (pre-1.0). The `main` branch is the only version supported with security fixes. There are no stable releases at this time.

## Reporting a vulnerability

**Do not open a public issue to report security problems.**

Use GitHub's private reporting channel:

1. Go to [Security → Report a vulnerability](https://github.com/mhenrique94/jobscouter/security/advisories/new).
2. Describe the issue with as much detail as possible:
   - what is vulnerable (endpoint, scraper, dashboard, container, etc.);
   - impact and exploitation scenario;
   - steps to reproduce or proof of concept;
   - affected commit, branch, or version;
   - suggested fix, if you have one.
3. Do not disclose the issue publicly until we align on the fix and disclosure timeline.

If the report is about **conduct** rather than technical security, use the same private channel with "Conduct" in the title, as described in the [Code of Conduct](./CODE_OF_CONDUCT.md).

## What to expect

- We do not have a formal SLA, but we aim to acknowledge receipt within 7 business days.
- We will investigate, reproduce, and coordinate the fix with you.
- If you wish, you will be credited in the advisory when the fix is disclosed.
- Coordinated disclosures are welcome; please wait for the fix before publishing details.

## Scope

In scope:

- FastAPI API and endpoint contracts;
- scrapers and HTTP integrations;
- Next.js dashboard;
- Docker/NGINX configuration and CI;
- project dependencies and secrets;
- flaws enabling data leaks, remote code execution, SSRF, injection, XSS, or denial of service.

Out of scope:

- vulnerabilities on third-party sites used as job sources;
- rate limits or blocks enforced by third parties;
- social engineering;
- denial-of-service testing against third-party services.

## Good-faith research

We welcome good-faith security research. When testing:

- use test data and test accounts;
- do not access, modify, or exfiltrate other people's data;
- do not degrade service availability;
- stop as soon as you confirm the issue and report it through the private channel.

## For contributors

- Never commit `.env`, real keys, tokens, or passwords.
- Use only placeholders in `.env.example`.
- When sharing logs in issues or PRs, strip credentials, DSNs, and authorization headers.
- If a secret is exposed, notify maintainers immediately so it can be rotated.
