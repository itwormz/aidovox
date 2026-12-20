# Value Verification and Written Follow-Up

> Status: product baseline v1. This document defines how AidoVox distinguishes a captured value from a verified one and records a promise to send information in writing.
> This document describes the intended product behavior. See the [README](../../README.md) for release status.

## Why It Is Needed

STT or an LLM may mishear a digit, letter, or date. A plain string in a summary does not show whether the other party confirmed it. A critical value is therefore stored with provenance and a verification status.

The rule is symmetric:

- the agent provides a known value, and the other party repeats or confirms it;
- the other party provides a new value, the agent reads it back, and the other party confirms it.

## Verification Record

```yaml
field_ref: "output.case_number"
value_storage: "redacted_or_reference"
source:
  participant: "target"
  event_id: "<event-id>"
  timestamp: "<timestamp>"
  stt_confidence: "<confidence>"
verification:
  method: "read_back_and_confirm"
  status: "confirmed"
  repeat_event_id: "<event-id>"
  confirmation_event_id: "<event-id>"
```

For a vault value, the record stores a field reference rather than a copy of the raw value. Storage of a new value obtained during the conversation follows retention and redaction policy.

## Statuses

- `captured` — the value was heard or provided but not checked;
- `repeated` — one side repeated the value;
- `confirmed` — the other side explicitly confirmed the repeated value;
- `conflicting` — incompatible variants exist;
- `unavailable` — the value could not be obtained or verified.

`confirmed` requires at least a source event and a separate confirmation event from the other side. The agent cannot create confirmation by repeating its own value twice.

The dialogue driver returns a typed verification claim containing event references. The orchestrator validates that the events exist, are ordered correctly, and belong to different participants. The result retains evidence references so the user can inspect why the value received its status.

## Scenario Policy

```yaml
verification:
  fields:
    - ref: "context.facts.order_number"
      method: "read_back_and_confirm"
    - ref: "participants.caller.contact.email"
      method: "read_back_and_confirm"
    - ref: "output.case_number"
      method: "read_back_and_confirm"
```

If a required field remains `captured`, `conflicting`, or `unavailable`, the task may end, but its success criteria are not considered fully satisfied. The result states the reason explicitly.

## Written Follow-Up

A scenario may ask the other party to send complex instructions or confirmation by email so the agent does not need to process a large volume of detail reliably over the phone.

```yaml
written_followup:
  mode: "preferred"
  channels:
    - type: "email"
      recipient_ref: "participants.caller.contact.email"
      verify_recipient: "read_back_and_confirm"
  request:
    - "Written instructions"
    - "Outcome confirmation and case identifier"
  capture_promised_timeframe: true
```

Modes:

- `disabled` — written follow-up is not requested;
- `preferred` — the agent proposes email but may complete the task without it;
- `required` — refusal to send the message is recorded as an unmet success criterion.

The email address is disclosed only under disclosure policy and is itself verified. The result records:

- whether the other party agreed to send a message;
- the recipient field reference;
- the promised content;
- the stated timeframe;
- any related case/reference number;
- verification status of the address.

The MVP does not connect to the mailbox and never claims that the message actually arrived. An email connector, receipt verification, and automatic linkage to a task remain in the backlog.
