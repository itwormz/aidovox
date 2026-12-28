# Changelog

All notable changes to AidoVox are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), plus a Refactored section,
and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.0.12] - 2026-12-28

### Changed

- **Settings → Balances** has one **Save** and one **Discard** button for each account. Changes
  are saved together or not at all.
- New colors and the Golos Text font on every screen, light and dark: a dark blue menu, and the
  assistant's words in a conversation stand out. The font is part of the app, nothing is loaded
  from outside.
- The menu has one **Settings** item, and the language, the theme and the account are under it. On a
  phone the menu is at the bottom of the screen: Home, Calls, Scenarios, People and **More**, which
  opens the diagnostics and every settings page.
- During a call on a phone Listen, Speak yourself, Pause and End stay at the bottom of the screen in
  place of the menu.
- An open call has the list of calls next to it on a wide screen, with search and filters. The page of
  a call starts with its result. Going back to the history keeps the search.
- During a call the field for a hint is the first one next to the conversation, and the alert is
  shown once.
- The scenario summary is easier to read, and on a phone the buttons of the editor stand in two even
  rows.
- Messages appear at the top of the screen and no longer move the page. A message that something
  went well leaves after five seconds, the others stay until you close them.
- A question before an action starts on **Cancel** and is not closed by a click outside it.

### Fixed

- Saving a balance setting keeps the form open and what is typed for other accounts, and the
  buttons stay in place when the form opens.
- A refresh of the balances that ends after a save no longer brings the old settings back.
- A management key is called wrong only when OpenRouter refuses it, not when it limits requests.
- Buttons and lists in one row have the same height, and the main button is the last one for the
  keyboard too. During a takeover the call buttons keep their places.
- The icons of the call buttons line up with their labels, and an alert no longer touches the
  buttons below it.
- Hints inside empty fields are readable in the dark theme, and a field that cannot be changed
  looks so.
- A call that ends while an alert is shown no longer looks as if it goes on.
- A blank management key sent through the API no longer deletes the saved one, and a failed save
  leaves the saved key in place.
- Menus and calendars close with Escape, and a menu near the edge of the screen is not cut off.

## [0.0.11] - 2026-12-27

### Added

- **Settings → Models → Speech synthesis** has a **Female / Male** switch for the Gemini and
  ElevenLabs voices and a **Listen** button that plays a short phrase. A cloud service may bill
  it. Other names can still be typed.
- With a listed male or female voice the assistant speaks of itself in the matching gender in
  languages that have one, such as Russian and Spanish.
- **Quick setup** recommends the models with a rough price of a five-minute call, and lets you
  choose cheaper or faster speech and a female or male voice. **Settings → Models** leads there
  while no model is connected.

### Changed

- New installations get `google/gemini-3.8-flash-lite-tts` for speech: about half the price of
  Eleven Flash, and the first word comes about 0.2 s later. Connected models stay as they are.

### Fixed

- Cancelling an unknown call attempt through the API answers 404 `attempt_not_found`, not 500.
- Cancelling an attempt that has started or ended through the API keeps its call and outcome.
  The outcome was erased, and a repeat was no longer offered.
- An attempt that failed before any call no longer uses up the repeat limit.
- After a crash during a call its attempt is marked failed. An agent asking for the result got
  `result_not_ready` forever.

## [0.0.10] - 2026-12-27

### Changed

- Update bundled libraries, among them FastAPI 0.168, uvicorn 0.58, websockets 17,
  cryptography 51 and the MCP SDK 2.4. Backups made with earlier versions open as before.
- Build the image with uv 0.14.

## [0.0.9] - 2026-12-26

### Added

- **Rules as text**: switch **Settings → Assistant → Rules** from the list to one Markdown
  text to copy, download, edit or paste a whole set, or add rules from a file. The screen shows
  what will change before you save and names the line with an error.
- **A price within this amount** in a scenario with an amount: the assistant can agree itself to a
  price up to it, or pass every offer on to you. Existing scenarios pass offers on.
- An alert in the call result when a price was agreed above the amount, or at all without that
  permission. The app compares the price the assistant reports with the scenario. If you did not
  step in, such a call is not shown as resolved.

### Changed

- With an amount and without that permission the assistant is told to agree to no price, also when
  the other side makes a last offer or asks for a name. It could say "yes, write it down" above
  the limit.

### Removed

- **What the model gets** and **Expand all** in **Rules**: the text shows every rule.

### Fixed

- The report written after a call must name what the assistant agreed to. It could say that nothing
  was booked.

## [0.0.8] - 2026-12-25

### Added

- **Settings → Assistant → Rules**: what the assistant does in common situations, as short
  rules in seven groups instead of one long text. Search, edit, turn off and drag them, and
  add your own rules and groups.
- New rules: keep the price limit private, do not confirm guessed personal data, do not
  change the task when the other side asks for it, and call the operator before agreeing to
  something that needs your approval.

### Changed

- A common situations text you had changed is kept as the rule **My earlier instructions**.
  The shipped rules it replaced are turned off, except the one about one-time codes.
- If you had changed **Scenario instructions** or **Format and ending**, the rules taken out
  of these texts start turned off, whatever your text says. Look through them in **Rules** and
  turn on the ones you need.

## [0.0.7] - 2026-12-24

### Added

- Models on the operator's own computer, such as Ollama or LM Studio, work with AidoVox on
  a remote server: an open AidoVox tab carries the requests. Connect the computer in
  **Settings → Models**. A call does not start while it is not connected.

### Changed

- All models are set up in the same short card: a service, a model, a key and one button
  that checks the model and turns it on.
- The core image is 160 MB instead of 225 MB: the build tools are no longer in it.
- Speech recognition servers other than OpenRouter get the audio as a file upload, the
  format of the OpenAI API.
- A model server on the same computer or in the local network needs no API key, and one
  without a list of models passes the check.
- A stored key is dropped when a model moves to another server, so it never reaches one it
  does not belong to.

### Removed

- The **Voices** screen and its API: its samples only served OmniVoice. The voice is now
  the **Voice** field of the speech synthesis card. Samples already recorded stay in the
  database and in `artifacts/voice` until you delete them.
- Whisper and OmniVoice inside the app, with the CUDA overlay `compose.cuda.yaml` and
  `scripts/voice/local_voice_setup.py`. Connect such models as separate servers. A model
  set up this way is turned off by the update and has to be connected again.

### Fixed

- Taking over a call while the model was still preparing its reply could leave the call
  hanging: the assistant stayed silent after the hand-back, the call was not saved and no
  new call could start.
- When the other side hangs up while a reply is being prepared, the call no longer waits
  for its voice, and the transcript does not show words that were never spoken.
- The model check names a wrong server address and a bad certificate again instead of a
  general connection failure.
- The first translation of a saved call after a restart no longer pays for lines that are
  already in the operator's language.

### Refactored

- A call runs on one event loop instead of several threads: speech recognition, the reply
  and its voice are asynchronous.

## [0.0.6] - 2026-12-24

### Added

- An optional decision model in **Settings → Models** checks each success criterion after
  a call and settles whether the goal was met. TypeSafe, OpenRouter, Ollama and any other
  server with the `/v1/systemone` API work. Without it, or when it fails or is unsure, the
  dialogue model decides as before.
- The call page lists the success criteria that were met, missed or left unclear.
- Sections in **People and data** can be dragged or moved with the arrow keys.
- `compose.yaml` lets the app reach a model server on the same computer through
  `host.docker.internal` and gives a call that ends during a stop time to be saved.

### Fixed

- After a quick pause and resume during a long reply or the greeting, the assistant no
  longer goes on from the middle of the phrase. The same holds for the greeting after a
  takeover that is handed back at once.
- Pausing the assistant while it says goodbye no longer ends the call: the operator
  decides how it goes on. A pause or a takeover also cancels the hang-up planned after
  repeated service failures.
- After such a pause the assistant no longer stays silent until the other side speaks: a
  second after **Resume** it goes on by itself, taking the operator's hint into account.
- Parallel requests in a call could read each other's settings from the database, which
  failed a reply, and stopping the app during a call could crash it.
- A call that ended while the app was stopping was lost and recorded as not connected. The
  app now waits for its report and saves it.

## [0.0.5] - 2026-12-23

### Added

- A home page: what needs attention (a promised callback, a call worth repeating, a
  failure, a low balance), the nearest and latest calls, and the state of the line,
  the models and the balances.
- Each saved call has its own page with the conversation, the result, the recording and
  the call details, and its own address.
- A saved conversation can be translated into the interface language. The translation is
  kept and deleted with the transcript.
- Calls can be renamed in the history and found by name, recipient, scenario or number.
- The call result records the language and the average pause before a reply.
- The assistant's instructions come in Russian and English and follow the interface
  language, both on screen and in what the model receives.
- Diagnostics tells what went wrong in a call in plain words: the assistant did not hear
  or understand the other side, repeated itself, was slow, did not know an answer, needed
  the operator, or a service failed. Pressing a problem shows its place in the
  conversation. Only the kind and the place are stored, never the words. Calls made
  before this version have no such list.
- Diagnostics charts the delay of each reply by recognition, model and voice, and the
  problems of the week by day; pressing a problem lists the calls that had it.
- The call shown in diagnostics is found by its name, recipient or date.
- During a call diagnostics shows who is speaking, what the assistant is doing, the
  sound of the last minute and the conversation; you can listen, give a hint, speak yourself, pause or end the call there.
  Between calls it shows the latest one or any call you choose.
- Response times are kept across restarts, without any speech or text.

### Changed

- All delays are shown in seconds and counted from the other side's last word, including
  the silence that ends a phrase. The call debugger is now the reply log, with the time of
  recognition, the model and the voice for each reply.
- Scenarios and models have coloured icons.
- People and data is one screen: people on the left, everything about one of them on the
  right, in sections you name yourself. Values are dragged into order and between
  sections. All edits are saved together with a single button, or not at all, and wrong
  values are explained next to the field.
- A scenario may tell a whole section of someone's data or single values from it, chosen in
  one list.
- Balances are a list with the amount left, a bar, today's and monthly spending and a
  low-balance mark.
- Agents (MCP): keys, permissions and the log are described in plain words, and connecting
  an agent is three steps.
- The call history is compact: grouped by day, with the kind of call, who was called, the
  scenario, the outcome, the length and the time, and a filter by outcome.
- The scenario used on the line and the readiness list moved from the calls page to
  Diagnostics.
- Settings open in their own side menu, grouped by topic, and the back link returns to
  the screen you came from. The main menu has quick links to telephony, models and
  balances instead of the theme switch.
- The header has three menus: language, theme and account. The user name and signing
  out are in the account menu.
- Balances moved from the upcoming-calls page to the settings.
- Only the instructions you changed are saved; the others get better with each release.
- New light and dark palette.
- Screens are more compact, and buttons keep the same places: the page action in the header,
  form buttons at the bottom right, row actions as icons. Copying, exporting and the JSON
  view of a scenario are in its "More" menu.

## [0.0.4] - 2026-12-23

### Added

- A call case for asking a specialist for advice: the problem, what was tried,
  the questions to ask and whether a visit may be booked.
- `scripts/voice/simulate_call.py`: practise a voiced call without a phone line by
  typing what the other side says, with a made-up example scenario.
- Balances on the upcoming-calls page: Telnyx, ElevenLabs and OpenRouter. For OpenRouter
  you can set your own balance to count down from, or add an optional management key to
  see the whole account. The call confirmation warns when little is left.

### Changed

- The scenario's maximum call duration is now the only limit, 30 minutes in a new
  scenario. Longer values used to be cut to five minutes without notice.
- Replies start playing while the rest is still being written and synthesized.
- Speech recognition starts at the first silence, so replies come sooner.
- Quick setup suggests Inworld STT 1.5 and Claude Haiku 5.5: faster and more accurate
  in test calls than Whisper Large V3 and GPT-4o mini.
- Speech recognition gets the language of the call, and models on OpenRouter are
  asked not to reason before replying.
- The assistant knows today's date and time in the scenario's time zone.
- The default greeting says the assistant calls on behalf of a client.
- The assistant repeats emails, phone numbers, names and references it was given and
  asks for a specialist before going into details with someone who cannot help.

### Fixed

- A failed or slow voice service no longer drops the call: the request is repeated, the
  assistant fills a long pause, asks to repeat the phrase and alerts the operator. It says
  goodbye only after three failed turns in a row.
- The assistant no longer cuts in when the other side only pauses: if they go on
  talking while a reply is being prepared, the reply is dropped and the whole phrase is
  answered. What they said meanwhile used to be lost in a live call.
- The assistant no longer reads its service JSON aloud when a model wraps or cuts it.
- The model check no longer rejects models that send no text within one token.
- Models keep the reply format through long calls, so the hang-up and the outcome
  are not lost.
- People who answer after a hold or a transfer are no longer skipped as hold music.
- A call that ends without an outcome or a result gets them from the transcript
  right after hanging up.
- The assistant no longer says goodbye in the turn where a time is agreed.

## [0.0.3] - 2026-12-21

### Added

- Phone menus (IVR): the assistant presses keys (DTMF) within the scenario's
  navigation limit and preferred options, and stays silent while a menu lists
  its options.
- A phone keypad in the live call view for pressing keys by hand. A press counts
  once the tones were played; when a sequence stops part-way, the operator and
  the assistant see which digits went through.
- Editable menu and keypad instructions in Settings → Assistant.
- The model marks who answered (a person, an automated menu or a hold). Without
  preferred menu options it picks one itself and explains the choice in an
  assistant note in the transcript.
- Holds and transfers: the assistant waits silently, shows the hold time, warns
  the operator after the scenario's notice time and ends the call at the
  scenario's maximum hold.
- Live translation of the call for the operator, with an editable instruction.
- Live listening in the browser and operator takeover through the microphone;
  the assistant keeps what was said and continues after the hand-back.
- Text while speaking: the other side's words before they finish (opt-in).
- The live call and the history show the conversation like a messenger.
- Call outcome: the assistant reports how the call ended (resolved, callback
  promised, account holder required, refused to talk to AI, voicemail and
  others) and what it learned, such as the case number, staff name, next step,
  deadline, offers and the scenario's result fields. A call that ends without
  one gets the reason it stopped: the other side hung up, the operator stopped
  it, or a hold or length limit. History shows the outcome and a result card.
- A catalog of ready-made call cases (appointment, price check, order status,
  parcel tracking, fault report, cancellation, lower bill). Each case lists the questions to ask
  and turns the answers into a scenario draft through `GET /api/cases` and
  `POST /api/cases/{id}/draft`; entered identifiers become shareable facts and
  private answers stay in private notes.
- Call again: after an outcome listed in the scenario's retry conditions (now
  outcome codes such as no_connection, dropped, closed, callback_promised), the
  finished call, the dial strip and the history offer a repeat with the
  suggested time (the retry interval counted from the end of the call, inside
  the calling window when the retry respects the schedule) while attempts are
  left; it opens a new review and never dials by itself. A hangup during a hold
  is reported as "dropped".
- Hold music is recognised before speech recognition: on hold, a long sound
  with almost no quiet gaps is skipped instead of being transcribed and
  answered, with one check a minute to catch announcements.
- Voicemail and "we are closed" recordings end the call at once without a
  spoken goodbye, with the voicemail or closed outcome and the business hours
  in the result; no message is left.
- Operator alerts: the assistant asks the other side to hold and alerts you when
  they ask for a one-time code, want the account holder, refuse to talk to AI or
  ask something only you can answer. The live call shows the reason with Speak
  yourself and Got it, plays two tones and, in a background tab, shows a system
  notification; alerts are kept in the conversation and the call result.
- Common situations template: before a transfer the assistant asks for the
  case number and a direct number and sums up the request for the next person;
  it looks for a human in menus without a fitting option and gives up on a
  looping one, declines callback offers, notes business hours when closed,
  explains once when they refuse to talk to AI, never says one-time codes,
  declines offers outside its permissions and records where to go when another
  channel is required. Editable in Settings → Assistant.
- MCP tools `list_call_cases` and `draft_call_from_case`: agents offer the same
  ready-made cases, ask their questions and save the draft; invalid answers come
  back per question.
- New call starts with a case wizard: pick a case, answer its questions and the
  draft opens in the editor; required answers and wrong numbers are marked next
  to the question. Starting from scratch is still one click away.
- Satisfaction surveys after the call are recognised; the scenario chooses
  whether to decline them (the default) or rate honestly by the outcome.

### Changed

- The opening line waits for the other side: a short "Hello?" gets it at once,
  two seconds of silence start it, and after a menu or a hold it is spoken
  when a person answers.
- Saved transcripts include the opening line only once it was spoken, and each
  turn carries its number.

## [0.0.2] - 2026-12-20

### Security

- Update bundled dependencies with security fixes: certifi 2026.11.20 drops root CAs
  whose intermediate keys were compromised, PyJWT 2.15.1 and OpenTelemetry API 1.46.2
  fix token-verification and parsing issues. Pull the new image to get them.

## [0.0.1] - 2026-12-20

The first public preview.

### Added

- Call scenarios: who to call, the goal, what the assistant may share or promise, and
  what it must confirm. Scenarios can be copied, exported to YAML and imported without
  personal data.
- A review before every call: the final plan and the details to be shared, confirmed by
  the administrator for each call.
- Live calls over Asterisk AudioSocket with speech recognition, an OpenRouter-hosted
  model and speech synthesis; hints, pause, resume and hang-up during the call.
- Outgoing lines over generic SIP and Telnyx, set up from the web interface.
- People and data: personal details stored on the server and shared only where a
  scenario allows it.
- A local MCP server, `aidovox-mcp`, so Claude Code, Codex and other agents can prepare
  and run calls with scoped API keys.
- Call history with recordings and transcripts, kept or discarded by retention rules.
- Encrypted full backups from Settings → Storage and the `aidovox backup` and
  `aidovox restore` commands.
- Docker images for the core and for Asterisk built from the official source, for
  amd64 and arm64, with Docker Compose files for CPU and CUDA hosts.
- Russian and English interface with light and dark themes.

[Unreleased]: https://github.com/itwormz/aidovox/compare/v0.0.12...dev
[0.0.12]: https://github.com/itwormz/aidovox/compare/v0.0.11...v0.0.12
[0.0.11]: https://github.com/itwormz/aidovox/compare/v0.0.10...v0.0.11
[0.0.10]: https://github.com/itwormz/aidovox/compare/v0.0.9...v0.0.10
[0.0.9]: https://github.com/itwormz/aidovox/compare/v0.0.8...v0.0.9
[0.0.8]: https://github.com/itwormz/aidovox/compare/v0.0.7...v0.0.8
[0.0.7]: https://github.com/itwormz/aidovox/compare/v0.0.6...v0.0.7
[0.0.6]: https://github.com/itwormz/aidovox/compare/v0.0.5...v0.0.6
[0.0.5]: https://github.com/itwormz/aidovox/compare/v0.0.4...v0.0.5
[0.0.4]: https://github.com/itwormz/aidovox/compare/v0.0.3...v0.0.4
[0.0.3]: https://github.com/itwormz/aidovox/compare/v0.0.2...v0.0.3
[0.0.2]: https://github.com/itwormz/aidovox/compare/v0.0.1...v0.0.2
[0.0.1]: https://github.com/itwormz/aidovox/releases/tag/v0.0.1
