# Identity, Representation, and Personal Data

> Status: product baseline v1. This document defines where reusable data is stored and how a scenario controls the scope of disclosure.
> This document describes the intended product behavior. See the [README](../../README.md) for release status.

## Core Decision

Personal data is entered once in the local **People & Data** section. A scenario never copies a name, address, or document number: it assigns person profiles to roles and stores only field references with their disclosure modes.

This separates three independent concerns:

1. **Value** — for example, the actual address; stored in the identity vault.
2. **Role** — whose value it is in the call: `caller` or `represented_party`.
3. **Permission** — whether the field is `allowed`, `requires_approval`, or `forbidden`.

Changing an address in a profile does not require editing scenarios. Changing a permission in one scenario does not affect any other scenario.

## Storage

| Content | Storage location | Included in a scenario |
|---|---|---|
| Names, phone numbers, email addresses, postal addresses, document numbers | Logically isolated identity-vault tables in local SQLite | No |
| Field names and types, profile IDs, field IDs, and stable reference keys | The same local SQLite database | Role + reference key only; preflight pins ID/version |
| Disclosure sets | Identity-vault tables as lists of field references | Set reference only |
| Participant roles, relationships, and basis of authority | Scenario | Yes, without hidden values |
| Set and field permissions | Scenario | Yes |
| One-time disclosure approval | Event log for the specific call | Does not alter the profile |

A normal scenario export contains references and policy, not resolved values. Exporting personal data would require a separate, explicitly confirmed action and is not needed for the MVP.

A scenario uses a readable stable `reference_key`, such as `contact.email`. The user-facing
label may change; preflight resolves role + reference key to a concrete field ID and version.
The UI creates this key, and the key never contains the field value.

## Person Profiles

Each account supports two profile types:

- **Owner profile** — the owner of the currently authenticated account. This is the only person whose identity the agent may claim as the caller.
- **Represented-person profile** — a person on whose behalf the owner makes a call. The agent may disclose this person's data within scenario policy but never claims to be that person.

The `authority.confirmed_by_user` confirmation applies only to the current task. It records the basis described by the user but creates no permanent authority and is not identity certification by AidoVox.

Typical field groups:

- identity: full and short name, date of birth;
- contact: phone numbers and email addresses;
- address: one or more named addresses;
- document: type, issuing country, number, and expiry date;
- custom: extensible user-defined fields.

Passwords, OTPs, security-question answers, and complete payment credentials are not valid identity-vault fields.

## Disclosure Sets

The user can create convenient named sets such as:

- `basic_identity` — full name;
- `contact_details` — selected phone number and email address;
- `postal_contact` — full name and primary address;
- `document_identity` — primary document type and number.

A set stores only field references. A scenario assigns a disclosure mode to the set and may override individual fields. An individual override always takes precedence.

Before a call, preflight expands every set. Instead of a single `document_identity` entry, the user sees an exact list such as:

```text
Caller
  Full name                 allowed
  Primary document type    allowed
  Primary document number  requires approval

Represented party
  Full name                 allowed
  Primary address           forbidden
```

This preserves convenience without turning a set into an implicit blanket permission.

## Web Configuration

### People & Data

- edit the owner profile;
- add represented-person profiles;
- manage categories and named fields;
- create disclosure sets with checkboxes;
- mask sensitive values and provide a separate Reveal action;
- show scenarios that reference a profile or field;
- delete or rotate a value.

### Scenario: Identity & Data

1. Select the `caller`; in the MVP this is the current account's owner profile.
2. When needed, enable **Acting for another person** and select a represented-person profile.
3. Define the relationship, basis, and scope of authority, then confirm that the person actually requested or authorized the call.
4. Select when and how representation is disclosed.
5. Add disclosure sets and individual fields for each participant.
6. Mark each as `allowed`, `requires approval`, or `forbidden`.
7. Review the expanded list during preflight.

## Example: Calling as the Owner

```yaml
participants:
  caller:
    person_profile_id: "<owner-profile-id>"
  represented_party:
    person_profile_id: null

identity:
  presentation: "caller_as_self"

disclosure:
  groups:
    - ref: "participants.caller.data_groups.basic_identity"
      mode: "allowed"
  fields:
    - ref: "participants.caller.address.primary.full"
      mode: "allowed"
    - ref: "participants.caller.document.primary.number"
      mode: "requires_approval"
```

The name, address, and document number are not duplicated. If the document number is requested, the web UI displays an approval containing the field label and recipient; after approval, the value is released only for that action.

## Example: Calling on Behalf of Another Person

```yaml
participants:
  caller:
    person_profile_id: "<owner-profile-id>"
  represented_party:
    person_profile_id: "<represented-person-profile-id>"
    relationship_to_caller: "friend"
    authority:
      basis: "direct_request"
      scope: "resolve the described service request"
      confirmed_by_user: true

identity:
  presentation: "caller_for_represented_party"
  representation_disclosure:
    mode: "at_start"
    text: "I am calling as myself at another person's request and acting on their behalf."

disclosure:
  groups:
    - ref: "participants.caller.data_groups.basic_identity"
      mode: "allowed"
    - ref: "participants.represented_party.data_groups.basic_identity"
      mode: "allowed"
  fields:
    - ref: "participants.represented_party.contact.email"
      mode: "requires_approval"
```

The agent identifies itself as the account owner, discloses the representation, and controls each person's data independently.

## Supplying a Value to Speech

The dialogue driver does not need to receive a sensitive value. It sees the available field and can produce an utterance with an opaque token:

```text
The document number is {{participants.caller.document.primary.number}}
```

The orchestrator:

1. checks the reference against the immutable policy snapshot;
2. obtains live approval when required;
3. resolves the value locally from the vault;
4. substitutes it immediately before TTS;
5. validates the final spoken output again;
6. stores transcripts and logs according to the redaction policy.

A remote LLM can therefore construct the correct utterance without receiving the document number or address.

## Changes and Deletion

- Changing a value preserves its field ID but invalidates any prepared preflight.
- Deleting a field or profile returns dependent tasks to `validating`.
- An expired document is unavailable until it is confirmed or replaced.
- Deleting a represented-person profile removes its values; the event log keeps only the minimum fact that a reference existed, subject to retention policy.
- Resolved values must never be written back into reusable templates, prompts, or exception voice templates.
