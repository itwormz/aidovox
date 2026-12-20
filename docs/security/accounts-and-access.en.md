# Accounts and Access

> Status: product baseline v1. This document defines secure bootstrap, user registration, data ownership, and API access.
> This document describes the intended product behavior. See the [README](../../README.md) for release status.

## First Run

An instance cannot be used until an administrator account exists. Until then:

- web setup listens only on the loopback interface;
- the service prints a one-time setup token to the local console;
- administrator creation requires that token;
- after successful creation, the token is destroyed and the bootstrap endpoint is disabled.

This prevents a new instance from being claimed by whoever first opens its public address.

Setup asks whether other users may register. The default is **no**. When registration is enabled, a new account receives `pending` status and cannot sign in until the administrator approves it.

## Roles

### Administrator

- changes instance settings and hard ceilings;
- enables or disables registration;
- approves, disables, and deletes users;
- configures available instance-level connectors;
- creates and revokes API keys for access as the administrator account;
- sees instance audit metadata.

The MVP has one administrator account. It cannot be disabled or deleted through ordinary user management; ownership transfer and emergency recovery require a separate instance-reset/recovery flow.

### User

- owns their tasks, results, person profiles, voice profiles, and user defaults;
- uses only administrator-permitted connectors within instance ceilings;
- cannot create API keys in the MVP;
- cannot see another user's data or scenarios.

Host/root access sits above the application's security boundary. AidoVox isolates data through its UI and API but does not claim to protect a user from an operating-system administrator who controls its files and process.

## Data Ownership

Every object has a mandatory `account_id`. Every read, change, field-reference resolution, or task launch checks account ownership before business logic. Guessing another user's UUID grants no access.

The admin UI can manage account state but does not reveal identity-vault values. Deleting a user requires explicit confirmation and starts deletion of owned data according to retention policy.

Shared person profiles, collaborative tasks, and ownership transfer are outside the MVP. Instance-level telephony/model connectors may be available to multiple users while their credentials remain hidden.

## Web Sessions

- local username/password authentication;
- a modern password hash and rate limiting;
- `HttpOnly`, `Secure` under HTTPS, and an appropriate `SameSite` session cookie;
- CSRF protection for state-changing requests;
- session rotation after login and privilege changes;
- viewing and revoking active sessions;
- immediate session invalidation for disabled or pending accounts.

Concrete cryptographic parameters are selected during implementation and may be updated without changing the product model.

## API Keys

Only the administrator creates an API key under **Users & Access → API keys**. A key acts as the administrator account but only within its selected scopes.

Creation requires:

- a clear client name;
- scopes such as task read/write, call start/control, or reports read;
- an expiry or an explicit warning-backed choice of a non-expiring key;
- display of the complete secret exactly once.

The database stores only the key hash, a recognition prefix, created/last-used timestamps, and audit metadata. A key can be revoked immediately. It grants no direct access to SIP/API credentials or local secret storage and cannot bypass preflight, approval, or task policy.

In the MVP, API/MCP exposes no endpoint for reading raw identity-vault values. A client sees labels and field references, while disclosure occurs only inside a validated call through field tokens.

Local MCP uses the same account and scopes context. Running over stdio does not automatically make a client a trusted administrator.

## Administrator Recovery

The host owner may run a local recovery command. It creates a short-lived one-time token available only through loopback and allows a new administrator password to be set.

Successful recovery terminates every web session and revokes every API key. Tasks, profiles, and the identity vault remain intact. Restoring credentials and data from backup is a separate operation and is not performed by a password reset.

## Registration Modes

Two modes are sufficient for the MVP:

- `closed` — no registration form;
- `admin_approval` — registration is available, but sign-in and operation remain blocked until approval.

Automatically activated open registration, OAuth/SSO, email password recovery, organizations, and group roles are deferred.
