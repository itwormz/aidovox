# AidoVox

[Русский](README.ru.md)

<img src="src/aidovox/web/static/aidovox.svg" alt="AidoVox logo" width="96">

[![Tests](https://github.com/itwormz/aidovox/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/itwormz/aidovox/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/itwormz/aidovox)](https://github.com/itwormz/aidovox/releases)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-2ea44f)](LICENSE)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Docker image](https://img.shields.io/badge/docker-ghcr.io%2Fitwormz%2Faidovox-2496ED?logo=docker&logoColor=white)](https://github.com/itwormz/aidovox/pkgs/container/aidovox)

AidoVox is a voice assistant for outgoing calls that you run on your own
computer or server. Set a goal, review the call plan and the details the
assistant may share, then start the call. During the conversation you can
send a hint, pause the call, resume it or end it.

> 🚧 **Preview release.** Text simulation and the voice loop over Asterisk
> AudioSocket work. An outgoing call through Telnyx has been verified.
> Scheduled attempts are not yet linked to real call results. A clean install
> on macOS and WSL2 still needs verification.

**💜 Support development**

If AidoVox helped you, I would appreciate a donation to support its development.

[![Support on GitHub](https://img.shields.io/badge/Support%20on%20GitHub-ea4aaa?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/itwormz)
[![Donate with crypto](https://img.shields.io/badge/Donate%20with%20crypto-5b5bd6)](https://nowpayments.io/donation/itworm)

## ✨ Features

- 📝 **Call scenario**: whom to call, what to achieve, what may be shared and promised.
- 🧭 **Ready-made cases**: pick why you are calling, answer a few questions and get a draft.
- ✅ **Review before calling**: you see the final plan and confirm every call.
- 🎙️ **Live conversation**: speech recognition, model reply and speech synthesis in real time.
- 🕹️ **Control during the call**: hint, pause, resume, press phone keys and end the call.
- 🔢 **Phone menus and holds**: the assistant recognises a menu, presses keys (DTMF) and waits through holds and transfers.
- 🌐 **Live translation**: read every line of the call in your language.
- 🎧 **Live listening and takeover**: hear the call in the browser and speak into it yourself.
- 🎯 **Goal check**: after the call you see which success criteria were met, if you connect an optional decision model.
- 🔒 **Your data stays with you**: accounts, keys and recordings remain on your server.
- 🤖 **AI agent workflow**: Claude Code, Codex and other MCP clients prepare the call for you.

## 🚀 Quick start: Docker Compose

Download [`compose.yaml`](compose.yaml) and start it:

```sh
curl -fsSLO https://raw.githubusercontent.com/itwormz/aidovox/main/compose.yaml
docker compose up -d
docker compose logs core
```

<details>
<summary>What is in <code>compose.yaml</code></summary>

```yaml
services:
  core:
    image: ghcr.io/itwormz/aidovox:${AIDOVOX_TAG:-latest}
    environment:
      AIDOVOX_DATA_DIR: /data
      AIDOVOX_WEB_BIND: 0.0.0.0
      AIDOVOX_WEB_PORT: 8000
      AIDOVOX_DEPLOYMENT_PROFILE: cpu-compose
      AIDOVOX_RUNTIME_ENABLED: "true"
      AIDOVOX_AMI_HOST: asterisk
      AIDOVOX_ASTERISK_CONFIG_DIR: /asterisk-config
      AIDOVOX_TRUST_LOOPBACK_PUBLISH: "true"
    ports:
      - "127.0.0.1:${AIDOVOX_HOST_PORT:-8000}:8000"
    volumes:
      - aidovox-data:/data
      - aidovox-asterisk-config:/asterisk-config
    extra_hosts:
      - "host.docker.internal:host-gateway"
    stop_grace_period: 45s
    restart: unless-stopped
  asterisk:
    image: ghcr.io/itwormz/aidovox-asterisk:${AIDOVOX_TAG:-latest}
    command: ["/usr/local/bin/managed-asterisk"]
    depends_on: [core]
    volumes:
      - aidovox-asterisk-config:/asterisk-config:ro
    restart: unless-stopped

volumes:
  aidovox-data:
    name: aidovox-data
  aidovox-asterisk-config:
    name: aidovox-asterisk-config
```

</details>

Open <http://127.0.0.1:8000> and create the first administrator with a user
name, a password and the one-time token from `docker compose logs core`. Keep
the port bound to loopback as in the example. Reach a remote server through
an SSH tunnel to this port. [Network exposure](docs/architecture/network-exposure.en.md)

### 🏷️ Image tags

| Tag | Meaning |
| --- | --- |
| `latest` | The latest stable release from `main` |
| `0.0.1` | A specific release (tag `v0.0.1`) |
| `latest-dev` | The latest build of the `dev` branch |
| `dev-<commit>` | A specific build of the `dev` branch |

The core and Asterisk images share tags and are built for amd64 and arm64.
Release notes are in [CHANGELOG.md](CHANGELOG.md). To pin a version, set
`AIDOVOX_TAG=0.0.1` in the environment or in a `.env` file next to `compose.yaml`.

### 🔄 Updating

1. **Make a backup.** On its first start a new version upgrades the database schema,
   and going back to the previous version is only possible with a backup made
   before the update:

   ```sh
   read -rs AIDOVOX_BACKUP_PASSWORD && export AIDOVOX_BACKUP_PASSWORD
   docker compose exec -T -e AIDOVOX_BACKUP_PASSWORD core aidovox backup > before-update.avbk
   ```

   The UI can do the same. [Backups](#-data-and-backups)

2. **Refresh `compose.yaml`** unless you edited it yourself: the file may change
   between releases. Keep your own settings in `.env` next to it.

   ```sh
   curl -fsSLO https://raw.githubusercontent.com/itwormz/aidovox/main/compose.yaml
   ```

3. **Pull and start the new version:**

   ```sh
   docker compose pull
   docker compose up -d
   docker compose exec core aidovox --version
   ```

   The version is also shown in "Settings → About". Old images can be removed with
   `docker image prune`.

Data lives in the `aidovox-data` volume and survives updates and container
re-creation. Update between calls: a restart cuts off a conversation in progress.

<details>
<summary>↩️ Rolling back to the previous version</summary>

The previous version refuses to start on a database a newer one has upgraded;
`docker compose logs core` says so. Pin the previous tag and restore the backup made
before the update:

```sh
echo AIDOVOX_TAG=0.0.1 >> .env
docker compose pull
docker compose stop core
docker compose run --rm -T -e AIDOVOX_BACKUP_PASSWORD core aidovox restore < before-update.avbk
docker compose up -d
```

The backup is applied at startup; the data from before the restore stays in
`/data/restore-previous`.

</details>

## 🧭 First setup

After you create the administrator, **Settings → Quick setup** opens.
You can skip any step and come back later.

1. 🧠 Enter one OpenRouter key for model requests. Choose cheaper or faster speech
   and a female or male voice, then confirm three potentially billable tests. After successful
   replies, the app replaces and activates all three profiles. The built-in
   voice needs no speech sample.
2. ☎️ Enter a Telnyx key and choose an active Telnyx number or a verified
   Caller ID, and an enabled outbound profile. If you have none, prepare the
   provider account first. Check access to the destinations you need and the
   spending limits. Refresh the plan after changing the selection and press
   **Apply**. Each installation and number gets its own SIP connection.
   Applying again to the same number rotates that connection's password.
   [Telnyx setup](docs/integrations/telnyx.md)
3. 💬 Set the language of new calls, the opening line and the base prompt.
4. 🩺 Check the models, the voice, SIP registration and AudioSocket. In Compose,
   switching the line can take a few seconds. Refresh the status if needed.

### 🎛️ Recommended models

AidoVox recognises the other party's speech (STT), writes a reply (LLM) and
speaks it (TTS). Quick setup connects all three profiles through OpenRouter.
You can configure each profile separately in **Settings → Models**.

| Profile | Model ID | Voice (TTS) |
| --- | --- | --- |
| STT · Inworld STT 1.5 | `inworld/inworld-stt-1.5` | Leave empty |
| LLM · Claude Haiku 5.5 | `anthropic/claude-haiku-5.5` | Leave empty |
| TTS · Gemini 3.8 Flash-Lite, cheaper | `google/gemini-3.8-flash-lite-tts` | `Charon` or `Kore` |
| TTS · Eleven Flash v2.5, faster | `elevenlabs/eleven-flash-v2.5` | `george` or `sarah` |

To configure a model by hand, open its card, choose the service **OpenRouter**, enter the
model ID and the key and press **Check and turn on**. OpenRouter may bill the check.

For Gemini and ElevenLabs choose a female or male voice; **Listen** plays a short phrase. The
assistant speaks of itself in the same gender.

**Settings → Balances** shows what is left on Telnyx, ElevenLabs and
OpenRouter. An ordinary OpenRouter key reports only its spending, so either enter your
balance to count down from or add an optional management key.

An optional **decision model** in **Settings → Models** checks after a call whether its
goal was met. Use Jev from TypeSafe or OpenRouter, a local model in Ollama, or any other server
with the `/v1/systemone` API. An external service receives the goal and the conversation,
with protected details removed. Without it the dialogue model decides.

### Local models

Any server with the OpenAI API works: Ollama or LM Studio for the dialogue, and separate
servers for speech recognition and synthesis.

**On your computer, while AidoVox runs elsewhere.** Your open AidoVox tab carries the
requests, so nothing needs to be exposed to the internet:

1. Open AidoVox over HTTPS or through an SSH tunnel to `localhost`, preferably in Chrome.
2. Let the page reach the model server. For Ollama, set `OLLAMA_ORIGINS` to the address
   of your AidoVox, such as `https://aidovox.example.com`, and restart it. In LM Studio,
   turn on CORS in the server settings.
3. In **Settings → Models**, press **Connect** and allow access to local devices if the
   browser asks.
4. In a model's card choose the service on this computer, **through the tab**, and the
   model, then press **Check and turn on**.

Keep the tab open and the computer awake during a call: without them the assistant cannot
hear, think or speak. A call does not start while the computer is not connected.

**Next to AidoVox.** With Docker Compose, choose **Another server** and reach Ollama on
the same computer at `http://host.docker.internal:11434/v1`. Start it with
`OLLAMA_HOST=0.0.0.0` and keep that port closed to other networks.

[OpenRouter setup and checks](docs/integrations/openrouter.md)

## 📞 Calls

**Home** gathers what needs attention, the nearest and latest calls and the state of
the line, models and balances. **Calls** shows the history, upcoming tasks and
drafts. **New call** starts with
ready-made cases: an appointment, price and availability, an order, a parcel by
tracking number, a fault, cancelling a service and lowering a bill. Pick one and
answer its questions; the draft opens in the editor with the goal, strategy,
permissions and result fields filled in. Numbers you enter (order, account,
tracking) become facts the assistant names only when asked; a price ceiling
stays in private notes. You can also start from scratch or from a saved
scenario: set the recipient, the goal, an E.164 number and the outbound line. Save the scenario and run the review. On the review
screen, mark the version as reviewed, press **Call** and confirm the recipient
and the cost at the provider's rates. You can cancel dialing; after the answer
you can pause, send hints and end the call. A repeat needs a new review.
Text simulation never dials.

- 🗣️ **Assistant.** **Settings → Assistant** holds the base prompt, greetings,
  rules and service texts. An empty scenario greeting falls back to the
  shared one; a custom greeting is spoken word for word. The model sees both
  notes in "Scenario memory", so keep secrets out of them: the exact-match
  filter does not prevent paraphrasing. The instructions follow the interface
  language, English or Russian; texts you changed stay as you wrote them.
- 📏 **Rules.** **Settings → Assistant → Rules** lists what the assistant does in common
  situations: when it applies and what to do. The groups are safety, money and consent, way
  of speaking, accurate details, menus and waiting, obstacles, and ending the call. Search,
  edit, turn off or drag rules, and add your own rules and groups. The model gets them in the
  same order. **Text** shows the same rules as Markdown to copy, download, edit or paste, and
  adds rules from a file. Three rules cannot be turned off. A model may still break a rule, so
  data you never want spoken should not be allowed in the scenario at all.
- 💶 **Prices.** Set the highest amount under **What may be promised** in the scenario and choose
  what happens with **A price within this amount**: the assistant passes the offer on to you, or
  agrees itself. It is told to refuse a price above the amount. If it still agrees and reports
  the price, the call result shows an alert. This is an instruction to the model, not a payment
  block, so check the call result.
- 🗂️ **People and data.** Names, contacts and numbers live in sections you name
  yourself. A scenario may share a whole section or single values. Drag values and
  sections by the handle or move them with the arrow keys.
- 🔁 **Instruction changes.** Changing the shared instructions requires a new
  scenario review. A running conversation keeps its instructions. Until the
  selected scenario passes a new review, the voice server rejects new connections.
- ☎️ **Lines.** **Settings → Telephony** can store several SIP lines, including
  ones set up through Telnyx, and pick the default. Asterisk uses one active
  line. Check registration after switching. [SIP setup](docs/integrations/generic-sip.md)
- 👂 **Who answered.** AidoVox listens first. A short "Hello?" gets the opening
  line at once; if nobody speaks for two seconds, it opens anyway. A longer first
  message goes to the model, which marks each line as a person, an automated menu
  or a hold. The opening line is spoken when a person answers.
- 🔢 **Phone menus (IVR).** In a menu the model presses keys (DTMF) and stays
  silent while the options are read. The scenario's **Preferred IVR departments**
  guide its choice; without them it picks the closest option and explains the
  choice in an assistant note in the transcript. **Maximum IVR navigation
  attempts** limits key presses per call (0 turns menu navigation off). Key
  sequences that contain protected data are blocked. You can also press keys
  yourself on the keypad next to the hint field.
- ⏳ **Holds and transfers.** On hold music, "please hold" or a transfer the model
  waits silently and, when a person picks up, greets them and restates the request.
  The call header shows the hold time. After the scenario's **Notify human about
  hold after** you get a warning; **Maximum hold** ends the call. Hold music is
  recognised by its sound and skipped before speech recognition, so a long wait
  costs little; once a minute it is still checked for announcements.
- 🌐 **Translation for you.** Pick a language under **Translation for you** during
  a call, and each line appears translated under the original. Only you see it.
  Lines already in that language are not sent; every other line is a separate
  model request. The choice is remembered for the next calls.
- 💬 **Conversation view.** The live call and the history show the conversation
  like a messenger: the other side on the left, AidoVox and you on the right,
  key presses and assistant notes in the middle. **Text while speaking**
  shows what the other side is saying before they finish; it sends extra speech
  recognition requests, so it is off by default.
- 🎧 **Listen and speak yourself.** **Listen** plays the call in the browser: the
  other side slightly to the left, AidoVox to the right. **Speak yourself** pauses
  the assistant and sends your microphone into the call. What you and the other
  side say is transcribed. **Hand back to the assistant** lets AidoVox continue
  from there. The browser allows the microphone only over HTTPS or on
  `localhost`, for example through an SSH tunnel. Listening stores nothing; the
  recording rules stay the same.
- ⏸️ **Pause.** A pause stops the assistant at once, even during its goodbye, and the
  call goes on. After **Resume** it waits a second and continues by itself if a person is
  on the line and the pause cut its words or hid theirs, following your hint if you gave
  one. If the other side speaks first, it answers them.
- 🏁 **Outcome.** The assistant reports how the call ended: resolved, partly
  resolved, callback promised, another channel or the account holder required,
  refused to talk to AI, voicemail, closed, wrong number and so on. It also
  records what it learned: case number, staff name, next step, deadline, offers
  and the scenario's **Expected output** fields. If the call ends without an outcome, the
  reason it stopped is used instead. The live call header and **Calls → History**
  show the outcome; the result follows the scenario's result retention or, by
  default, the transcript rule. It is filtered by the disclosure rules, but case
  and phone numbers stay readable. With a decision model the
  call page also lists the success criteria: met, missed or unclear.
- ⭐ **Satisfaction surveys.** A request to rate the call is recognised. The
  scenario setting **Request to rate the call** declines it and hangs up (the
  default) or rates honestly by the outcome, with a few key presses of its own.
- 🧩 **Common situations.** The assistant asks for the case number and a direct
  number before a transfer and sums up the request for the next person. It finds
  a way to a human in a menu and gives up on a looping one. It declines a callback
  offer and notes the business hours when the office is closed. It explains once
  that it calls for a person when they refuse to talk to AI. It never says a
  one-time code or PIN, declines offers it may not accept and notes where to go
  when the matter needs another channel. Each case ends with a matching outcome.
- 📼 **Voicemail and closed offices.** On an answering machine the assistant
  leaves no message and hangs up at once with the **Voicemail or answering machine** outcome. On a
  "we are closed" recording it notes the business hours in the result and hangs
  up with **Closed now**, without speaking to the recording.
- ↻ **Call again.** When a call ends with a reason listed in the scenario's
  **When to offer a repeat** (no connection, the line dropped on hold, closed,
  callback promised and others), the finished call, the dial strip and the
  history offer **Call again** with the suggested time: after the retry interval
  (counted from the end of the call) and, when the retry respects the schedule,
  inside the scenario's calling window, while attempts are left. The button
  opens a new review; AidoVox never dials a repeat by itself.
- 🔔 **Alerts.** When they ask for a one-time code or PIN, want the account
  holder, refuse to talk to AI or ask something only you can answer, the
  assistant asks them to hold and alerts you. The live call shows the reason with
  **Speak yourself** and **Got it**, the browser plays two short tones, and a
  background tab shows a system notification if you allowed notifications when
  opening the call. Alerts appear in the conversation and in the call result.
- 📝 **Service texts.** The reply format and the texts for menus, holds, the outcome, surveys
  and translation are in **Settings → Assistant → Service texts**.
- ⏱️ **Limits.** Each scenario sets its own **Maximum call duration** in the editor,
  30 minutes in a new one, waiting on hold included. Scenario money limits do not
  stop billing, so set limits with your providers.
- 🎧 **Recordings.** **Settings → Storage** sets separate rules for audio and
  transcripts; both are kept for seven days by default. Audio is recorded only
  if you confirmed the other party's consent when applying the scenario.
  Transcripts hide recognised phone numbers and e-mail addresses by default.
  Open a call in **Calls → History** to play its recording, download it as stereo WAV or
  delete it. **Translate** adds your language under each line of a saved conversation:
  one billable model request per line, once. The pencil renames a call.
- 🔬 **Diagnostics.** What went wrong in a call, in plain words: the assistant did not hear
  the other side, repeated itself, was slow, did not know an answer. Press a problem to see
  its place in the conversation. Charts show the delay of each reply and the week's
  problems. Any call can be found by name, recipient or date. During a call you see who is speaking and can listen, give a hint or speak
  yourself. **Reply log** shows the time of recognition, the model and the voice for each
  reply, and the latest model request.

In Compose, Asterisk reaches AudioSocket at `core:9092` by default. For a
separate PBX, set a host it can reach in `AIDOVOX_AUDIOSOCKET_HOST` and
apply the generated PJSIP settings on that PBX.

## 💾 Data and backups

All AidoVox state lives in one `/data` directory. In Compose this is the
`aidovox-data` volume; when running from source it is `.local/instance/`.

| Path | Contents |
| --- | --- |
| `aidovox.sqlite3` | Accounts, scenarios, people and data, settings, call history, agent keys |
| `secrets/` | Provider keys, SIP passwords and Asterisk access |
| `artifacts/` | Call recordings and transcripts, voice files |

There is no need to keep the `aidovox-asterisk-config` volume: the app regenerates it.

**📤 Backup from the UI.** Open "Settings → Storage → Backup", set a password and
download one `.avbk` file with all data. It is encrypted (AES-256-GCM with a
scrypt-derived key); without the password it cannot be opened, and the password is
stored nowhere. The app keeps running meanwhile.

**📥 Restore** is in the same place: pick the file and enter the password. AidoVox
checks the backup and prepares it; "Restart and restore" restarts the core, which
swaps the data at startup. The previous data stays in `/data/restore-previous`
until the next restore. Restoring is unavailable during a call.

**⌨️ From the command line**, for schedules and scripts:

```sh
read -rs AIDOVOX_BACKUP_PASSWORD && export AIDOVOX_BACKUP_PASSWORD
docker compose exec -T -e AIDOVOX_BACKUP_PASSWORD core aidovox backup > aidovox.avbk

docker compose exec -T -e AIDOVOX_BACKUP_PASSWORD core aidovox restore < aidovox.avbk
docker compose restart core   # the backup is applied at startup
```

Without `AIDOVOX_BACKUP_PASSWORD` the command asks for the password in the terminal.

<details>
<summary>🕒 Scheduled backups</summary>

The password sits in a file only you can read; backups older than two weeks are
removed. A `crontab -e` line; replace `/opt/aidovox` with your directory:

```sh
0 3 * * * cd /opt/aidovox && mkdir -p backups && umask 077 && AIDOVOX_BACKUP_PASSWORD="$(cat ~/.aidovox-backup-password)" docker compose exec -T -e AIDOVOX_BACKUP_PASSWORD core aidovox backup > backups/aidovox-$(date +\%F).avbk && find backups -name '*.avbk' -mtime +14 -delete
```

</details>

**🧬 Versions.** A backup from an older version restores into a newer one: the
database schema is upgraded at startup. An older version does not accept a backup
from a newer one.

**🚚 Moving to another server.** Start AidoVox on the new server
(`docker compose up -d`) and restore the backup either way above.

**📄 Single scenarios** move without the rest of the data: "Export as YAML" in the
scenario editor and "Import scenario" on the calls page. The file holds nothing from
"People and data", no keys and no line numbers; on import the owner becomes the
caller and the default line is used.

> ⚠️ A full backup contains provider keys and SIP passwords. Keep the file and the
> password apart. [Threat model](docs/security/threat-model.en.md)

<details>
<summary>Copying the volume without the app</summary>

```sh
docker compose stop core
docker run --rm -v aidovox-data:/data:ro -v "$PWD":/backup alpine \
  tar czf /backup/aidovox-data.tgz -C /data .
chmod 600 aidovox-data.tgz
docker compose start core
```

The archive is not encrypted and keeps file owners and permissions. To restore:

```sh
docker compose stop core
docker run --rm -v aidovox-data:/data -v "$PWD":/backup:ro alpine \
  sh -c 'find /data -mindepth 1 -delete && tar xzpf /backup/aidovox-data.tgz -C /data'
docker compose start core
```

</details>

If you need direct access to the files from the host, keep the data in a host
directory. [Installation and data](docs/operations/install.md)

## 🤖 AI agent workflow (MCP)

AidoVox can be a tool for Claude Code, Codex or another MCP client. The agent
asks you about the call: whom to call, what to achieve, on whose behalf, which
facts and personal details may be shared, what may be promised and when to
call. For common calls it starts from the same ready-made cases as **New call**
and asks only their questions. Then it drafts the scenario and asks for the call. A banner in the web
interface opens the review; you confirm the billable call and recording
consent and press **Call**. The agent then follows the call, can send a text
hint or stop it, and reads the outcome. It cannot dial, approve an action or
read stored personal data by itself.

Create a key in **Settings → Agents (MCP)**, which also shows ready commands
for Claude Code and Codex. Tools, permissions and the workflow are described
in the [MCP guide](docs/integrations/mcp.en.md).

## ☎️ Asterisk

We build Asterisk ourselves and use no third-party images.
[`packaging/asterisk/Dockerfile`](packaging/asterisk/Dockerfile) downloads the
official Asterisk 22.11.0 archive from `downloads.asterisk.org`, checks its
SHA-256 and builds a minimal module set without sound packages. The image adds
our configuration and a script that applies the SIP line chosen in the app.
CI publishes it as `ghcr.io/itwormz/aidovox-asterisk` with the same tags as the core.

## 🧑‍💻 Running from source

Install [uv](https://docs.astral.sh/uv/) and run from the repository root:

```sh
uv sync --frozen --python 3.13
uv run python -m aidovox
```

Open <http://127.0.0.1:8000> and create an account with the one-time token
from the terminal. Create a task with fictional data, review the plan and run
a text simulation. You need no phone provider, model downloads or microphone.

To build both images from source and run them:

```sh
docker compose -f compose.yaml -f compose.build.yaml up -d --build
```

- 🧩 **Models.** AidoVox runs no models itself: it connects to servers with the
  OpenAI API, in the cloud or [your own](#local-models).
  [Checking the voice loop without a call](docs/operations/local-run.md)
- 🖥️ **Platforms.** Linux, macOS and WSL2 are covered in the
  [installation guide](docs/operations/install.md).
- 📄 **Scenario format.** See the [call task template](templates/call-task.yaml).

## 🛠️ Development

The interface tests need Node.js.

```sh
uv run pytest
node --test tests/web/*.mjs
uv run ruff check .
uv run ruff format --check .
uv run python scripts/privacy_scan.py
uv run python scripts/release.py check
```

Changes go to the `dev` branch; a push to `dev` publishes the `latest-dev` and
`dev-<commit>` images. `main` is protected and receives releases through
`release/vX.Y.Z` pull requests. A release tag publishes `X.Y.Z` and `latest` for
amd64 and arm64 and creates the GitHub release from [CHANGELOG.md](CHANGELOG.md).
Branch names, pull request titles and the release steps are in
[CONTRIBUTING.md](CONTRIBUTING.md).

## 📄 License

AidoVox is released under the [Apache License 2.0](LICENSE).

- Asterisk is distributed under GPLv2 or a commercial license from its vendor.
  When you distribute the Asterisk image, follow the applicable license.
  [Asterisk licensing](https://docs.asterisk.org/About-the-Project/License-Information/)
- The interface font, Golos Text, is under the
  [SIL Open Font License](src/aidovox/web/static/fonts/OFL.txt).
- Models have licenses of their own. For commercial use, choose ones whose terms
  allow it.
