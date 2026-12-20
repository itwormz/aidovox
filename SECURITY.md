# Security policy

## Reporting a vulnerability

Use [GitHub private vulnerability reporting](https://github.com/itwormz/aidovox/security/advisories/new)
to send a report to the maintainers. If private reporting is unavailable, open an
issue titled **Private contact request** with only a request for a confidential
channel. Keep vulnerability details and evidence private.

Include the affected AidoVox version, the installation type, the platform, the
impact and reproduction steps with synthetic data. Remove API keys, SIP passwords,
session cookies, phone numbers, names, recordings and transcripts before sharing
logs or attachments. Test only against an installation you control, and never place
calls to numbers you have no permission to call.

Ordinary bugs belong in the [issue forms](https://github.com/itwormz/aidovox/issues/new/choose).

## Supported versions

Security fixes target the latest [release](https://github.com/itwormz/aidovox/releases).
Reports about older versions are welcome; update to the latest release to receive
fixes.

## Scope

Report vulnerabilities in authentication, sessions and agent API keys; the storage of
provider keys, SIP credentials and personal data; what the assistant may disclose
during a call; the confirmation required before a call; backups and restore; scenario
import; the MCP server; the published images and the release workflow. Report
vulnerabilities in Asterisk itself, in the speech or model providers, or in the
telephony provider to their maintainers.

Maintainers review private reports and coordinate disclosure where possible.
