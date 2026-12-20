# Threat Model

> Status: product baseline v1. This document defines a practical AidoVox security boundary without attempting to defend against the host owner or a compromised operating system.
> This document describes the intended product behavior. See the [README](../../README.md) for release status.

## Protected Assets

AidoVox stores two different classes of sensitive data:

1. **Personal data** — names, addresses, phone numbers, email addresses, document numbers, scenarios, transcripts, and voice data.
2. **Access secrets** — SIP/API credentials, model-provider keys, web sessions, and MCP/API keys.

Personal data requires controlled disclosure and careful storage. Access secrets must additionally never be displayed, exported, or stored with ordinary application data.

## Threats Within Scope

The MVP protects against these realistic scenarios:

- unauthorized access through the web UI, API, or MCP;
- one account accessing another account's data;
- the agent disclosing fields outside scenario policy;
- a callee attempting to modify task policy or authority through conversation;
- unnecessary disclosure to a remote LLM;
- data or credentials entering Git, logs, public examples, diagnostics, or ordinary exports;
- recordings or transcripts outliving their selected retention policy;
- another unprivileged host user reading application data;
- theft of an API/MCP key, limited through scopes, expiry, and revocation.

## Threats Outside Scope

The MVP does not claim protection from:

- the host owner or anyone with root/administrator access;
- a compromised OS, container runtime, or AidoVox process;
- physical extraction from an unencrypted system disk;
- a malicious administrator of the AidoVox instance;
- a telephony/model provider to which the user knowingly sends data;
- a callee retaining information after it was permissibly disclosed during a call.

When required, protection for a powered-off device is provided by the operating system's full-disk encryption.

## MVP Controls

- mandatory web authentication and scoped API keys;
- `account_id` isolation on every read and change;
- mandatory scenarios, default-deny disclosure, and enforcement outside the LLM;
- local SQLite and artifacts inside a `0700` directory, with data files created as `0600`;
- credentials outside SQLite in a separate `0700`/`0600` directory, with read-only access granted only to required services;
- no secrets in environment variables, CLI arguments, logs, exports, or persistent generated configuration;
- retention workers and managed artifact deletion;
- privacy preflight for remote models and the exact disclosure scope;
- synthetic public templates and repository scanning before release.

## Deliberate Simplification

The identity vault is a logical access boundary inside SQLite, not a separate cryptographic system. It has no master key, unlock state, TPM/KMS dependency, or mandatory manual unlock. After a normal restart, AidoVox is immediately ready for web and MCP use when its services are healthy.

Application-level encryption, hardware-backed keys, and external secret managers may be added later as optional hardened deployment profiles only when backed by demonstrated user demand.
