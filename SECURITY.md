# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| 0.1.x | Yes |

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Report security issues privately through [GitHub Security Advisories](https://github.com/jian-hong/evidor/security/advisories/new) for this repository. Include:

1. A description of the issue and potential impact.
2. Steps to reproduce or a proof of concept.
3. Affected versions and suggested mitigations if known.

You should receive an acknowledgment within 5 business days. We will coordinate disclosure timing with you after a fix or mitigation is available.

## Scope Notes

`evidor` is a local verification library. It does not transmit user documents to third-party services unless you explicitly configure an optional LLM client (`EVIDOR_API_KEY` / `OPENAI_API_KEY`). Default CI and the README quickstart run fully offline with no network calls.