# Security Policy

## Supported versions

Security fixes go into the latest release on npm (`researchbook`) and GHCR (`ghcr.io/researchbook-team/researchbook`). Please update to the newest version before reporting.

| Version | Supported |
|---|---|
| Latest 1.9.x | Yes |
| Older versions | No |

## Reporting a vulnerability

Please **do not** open a public issue for security problems.

Report privately through GitHub: **[Report a vulnerability](https://github.com/researchbook-team/ResearchBook/security/advisories/new)** (Security tab → *Report a vulnerability*).

Include, if you can:

- the affected version and how you run it (npm, container, from source)
- steps to reproduce or a proof of concept
- what an attacker could do

We aim to acknowledge reports within 7 days and will keep you updated until a fix is released. We are happy to credit you in the release notes.

## Scope

ResearchBook runs on the user's own machine. Reports we care most about:

- access to the app or its data from another website or another device (Host/Origin checks, CSRF, DNS rebinding)
- server-side request forgery when adding web sources
- leaking API keys, notebook passwords or documents
- the MCP server (`rsbook mcp`) reading files or reaching hosts outside its limits
- path traversal or unsafe file handling in import, backup and uninstall

Issues that require an attacker to already control the user's account or machine are usually out of scope.
