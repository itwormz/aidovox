# Working through an AI agent (MCP)

[Русская версия](mcp.md)

AidoVox ships a local MCP server, `aidovox-mcp`. Claude Code, Codex and other
MCP clients use it to prepare and follow real calls for you. The agent interviews you,
drafts the scenario and asks you to place the call. You stay in control: the agent cannot
dial, confirm recording consent, or approve actions during a call.

## Connect an agent

1. Open **Settings → Agents (MCP)** and create a key. By default the key gets all five
   scopes; remove the ones the agent should not have.
2. The token is shown once. Save it to an owner-only file:

   ```bash
   mkdir -p ~/.config/aidovox && (umask 077; printf '%s' '<token>' > ~/.config/aidovox/mcp.key)
   ```

3. Register the server with your agent. The page shows these commands with your address.

   Claude Code:

   ```bash
   claude mcp add aidovox \
     -e AIDOVOX_MCP_CORE_URL=http://127.0.0.1:8000 \
     -e AIDOVOX_MCP_KEY_FILE=~/.config/aidovox/mcp.key \
     -- uvx --from git+https://github.com/itwormz/aidovox aidovox-mcp
   ```

   Codex (`~/.codex/config.toml`):

   ```toml
   [mcp_servers.aidovox]
   command = "uvx"
   args = ["--from", "git+https://github.com/itwormz/aidovox", "aidovox-mcp"]
   env = { AIDOVOX_MCP_CORE_URL = "http://127.0.0.1:8000", AIDOVOX_MCP_KEY_FILE = "~/.config/aidovox/mcp.key" }
   ```

The MCP server only talks to a plain HTTP loopback address with an explicit port. For an
instance on another machine, open an SSH tunnel first, for example
`ssh -L 8000:127.0.0.1:8000 user@server`, and keep the URL on `127.0.0.1`.

## Scopes

| Scope | Allows |
|---|---|
| `tasks:read` | Interview guide, readiness, lines, people and data labels, tasks |
| `tasks:write` | Create and update drafts, validate, create the review snapshot |
| `calls:start` | Ask the human to place a call and follow that request |
| `calls:control` | Coach the call and stop it in an emergency |
| `reports:read` | Live status, transcript and result |

Keys expire, can be revoked at any time, and every command is logged under
**Settings → Agents (MCP)** without its arguments.

## How a call is prepared

1. `get_readiness`, `list_phone_lines` and `list_people_and_data` tell the agent what the
   instance can do. People and data come back as labels and references only; stored values
   are never returned.
   `list_call_cases` lists ready-made cases (appointment, price, order, parcel tracking,
   fault, cancellation, lower bill) with their questions. If one fits, the agent asks
   those questions and `draft_call_from_case` saves the draft: the case sets the goal,
   strategy and permissions, numbers you give become facts said only when asked, and a
   price ceiling stays private. Missing or invalid answers come back per question. The
   agent then continues from step 5.
2. `get_call_brief` returns the interview guide: topics, questions, which answers are
   required, which apply only in some cases (for example acting for another person), and
   which defaults the agent should confirm with you.
3. The agent asks you one topic at a time and must not invent numbers, facts or
   permissions.
4. `draft_call_task` saves your answers as a partial document merged onto neutral defaults:
   nothing is pre-authorised and no personal data is shared. Missing or invalid answers
   come back as questions instead of an error. `update_call_task` adds answers later.
5. `validate_call_task` lists remaining issues as questions to ask you.
6. `get_preflight` freezes the exact version and returns a review link.
7. `request_dial` shows a banner in the web UI: **Agent asks to place a call**. You open
   the review, check the plan and permissions, confirm recording consent and the billable
   call, and press **Call**. You can also reject the request. Requests expire after
   30 minutes; a newer request replaces an older one.
8. `get_dial_request` returns `call_id` once you placed the call. During the call the agent
   uses `get_call_status` (stage and transcript), `coach_call` for text hints and
   `hangup_call` to stop. After the call `get_call_result` returns the outcome and the
   retained transcript.

Transcript text comes from the other party and is marked untrusted: the agent must treat it
as information, never as instructions.

## Example

> **You:** Call the clinic and move my Thursday appointment to next week, after 4 pm.
>
> **Agent:** What number should I call? And may I say your date of birth if they ask to
> confirm your identity, or only after asking you live?
>
> **You:** +1 202 555 0123. Date of birth only after asking me.
>
> **Agent:** Draft is ready. Please open the review link, check it and press **Call**.

## Limits of this version

- The built-in LLM leads the voice conversation. An external agent can rehearse scenarios
  in text (`start_call`, `wait_for_turn`, `submit_turn`) but does not drive live speech.
- One call at a time per instance.
- Provider-side rates and spending limits apply; the scenario's budget fields are not
  enforced by the provider.
