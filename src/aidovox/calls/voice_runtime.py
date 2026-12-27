"""Wires the real STT/LLM/TTS stack into the AudioSocket call runtime."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
import uuid
from array import array
from collections.abc import AsyncGenerator
from contextlib import aclosing
from datetime import datetime
from functools import partial
from zoneinfo import ZoneInfo

from langdetect import DetectorFactory, LangDetectException, detect_langs

from aidovox.results.artifacts import ArtifactManager
from aidovox.tasks.schema import ISO_DURATION
from aidovox.tasks.store import (
    TaskConflictError,
    TaskNotFoundError,
    TaskValidationError,
)
from aidovox.telephony.audiosocket import MediaSession, resample_pcm16
from aidovox.telephony.runtime import (
    ALERTS,
    DEFAULT_TTS_RATE,
    DTMF_KEYS,
    LINE_KINDS,
    MODEL_RATE,
    OUTCOMES,
    SAMPLE_RATE,
    CallRuntime,
    Recording,
    SpokenReply,
    pcm16_to_wav,
)
from aidovox.voice.service import VoiceService
from aidovox.voice.voices import Gender

from .dialogue import (
    DisclosureGuard,
    TaskDialogue,
    forbidden_values,
    price_choice,
    price_not_allowed,
)
from .goal import GOAL_OUTCOMES, goal_outcome, goal_questions, goal_state, judged
from .prompts import Prompts, load_prompts

# Calls without a scenario; a scenario sets its own limit.
MAX_CALL_SECONDS = 1800.0
LANGUAGE_NAMES = {
    "ru": "Russian",
    "en": "English",
    "uk": "Ukrainian",
    "es": "Spanish",
}
# Spoken without the model: for a slow or failed voice service.
STOCK_PHRASES = {
    "wait": {
        "ru": "Одну секунду, пожалуйста.",
        "en": "One moment, please.",
        "uk": "Одну секунду, будь ласка.",
        "es": "Un momento, por favor.",
    },
    "repeat": {
        "ru": "Извините, связь прервалась. Повторите, пожалуйста.",
        "en": "Sorry, the connection broke up. Could you say that again?",
        "uk": "Вибачте, зв'язок перервався. Повторіть, будь ласка.",
        "es": "Perdone, se ha cortado un momento. ¿Me lo puede repetir?",
    },
    "failure": {
        "ru": "Извините, у меня технические неполадки, придётся закончить разговор. До свидания.",
        "en": "I'm sorry, I have a technical problem and have to end the call. Goodbye.",
        "uk": "Вибачте, у мене технічні неполадки, мушу завершити розмову. До побачення.",
        "es": "Lo siento, tengo un problema técnico y debo terminar la llamada. Adiós.",
    },
}
SWITCH_LANGUAGE = re.compile(
    r"(?:"
    r"(?:please )?(?:(?:can|could|would) (?:we|you) )?"
    r"(?:switch to|(?:speak|continue|reply|answer) in) "
    r"|(?:можно |можете |давайте |давай )?(?:перейд[её]м на |перейдите на |перейти на |"
    r"(?:говорите|говорить|ответьте|ответить|отвечайте) )"
    r"|(?:давайте )?(?:перейдімо на |перейдемо на |перейдіть на |"
    r"(?:говоріть|говорити|відповідайте) )"
    r"|(?:por favor,? )?(?:podemos |puede |puedes )?"
    r"(?:cambiar a|cambiemos a|(?:hablar|hable|hablemos|responda|continuar) en) "
    r")"
    r"(?P<language>english|russian|ukrainian|spanish|"
    r"(?:по[- ]|на )?(?:русск(?:и|ий|ом)|английск(?:и|ий|ом)|"
    r"украинск(?:и|ий|ом)|испанск(?:и|ий|ом))|"
    r"українськ(?:ою|у)|англійськ(?:ою|у)|російськ(?:ою|у)|іспанськ(?:ою|у)|"
    r"ingl[eé]s|ruso|ucraniano|espa[nñ]ol)"
    r"(?:,? (?:please|пожалуйста|будь ласка|por favor))?[.!?]*",
    re.IGNORECASE,
)
SWITCH_TARGETS = {
    "Russian": ("russian", "русск", "російськ", "ruso"),
    "English": ("english", "английск", "англійськ", "ingl"),
    "Ukrainian": ("ukrainian", "украинск", "українськ", "ucraniano"),
    "Spanish": ("spanish", "испанск", "іспанськ", "espa"),
}
# Key presses allowed per call when no scenario sets its own IVR limit.
KEYPAD_LIMIT = 3
# Rating surveys may take a few presses on top of the menu limit.
SURVEY_PRESSES = 5
# Recordings nobody listens to: the call may end without a spoken goodbye.
SILENT_OUTCOMES = {"voicemail", "closed"}
RESULT_KEY = re.compile(r"[a-z][a-z0-9_]{0,39}")
# A first answer this short is a person ("Hello?"), not a menu or a hold message.
SHORT_ANSWER_MS = 1800
# Words a live person answers the phone with; a short "Please hold" is not one of them.
GREETING_WORDS = {
    "hello", "hallo", "hi", "hey", "yes", "yeah", "yep", "speaking", "good", "morning",
    "afternoon", "evening", "алло", "алле", "аллё", "ало", "алё", "да", "слушаю",
    "привет", "здравствуйте", "добрый", "доброе", "день", "вечер", "утро",
}  # fmt: skip


def is_greeting(text: str) -> bool:
    """A short "Hello?" or "Yes, speaking" from a person picking up the phone."""
    words = re.findall(r"\w+", text.lower())
    return 0 < len(words) <= 4 and all(word in GREETING_WORDS for word in words)


CONTACT_PATTERN = re.compile(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}|(?<!\w)\+?\d(?:[ ().-]*\d){6,}(?!\w)")
DetectorFactory.seed = 0
_detecting = threading.Lock()  # the first detection fails in others while it loads its data
logger = logging.getLogger("uvicorn.error")


def transcript_language(text: str) -> str | None:
    try:
        with _detecting:
            best = detect_langs(text)[0]
    except LangDetectException:
        return None
    return LANGUAGE_NAMES.get(best.lang) if best.prob >= 0.9 else None


def requested_language(text: str) -> str | None:
    text = re.sub(r"^(?:пожалуйста|будь ласка),?\s+", "", text.strip().lower().lstrip("¿¡"))
    match = SWITCH_LANGUAGE.fullmatch(text)
    if match is None:
        return None
    target = re.sub(r"^(?:по[- ]|на )", "", match["language"])
    return next(
        language for language, prefixes in SWITCH_TARGETS.items() if target.startswith(prefixes)
    )


def _pick(value: object, known: set[str]) -> str:
    """A known code from the model's reply; anything else, lists included, is ignored."""
    return value if isinstance(value, str) and value in known else ""


FINAL_REPORT = (
    "The call below is over; nothing you write is spoken. Return one JSON object with "
    'an empty "text", "outcome" and the complete "result" with every scenario field the '
    "other side answered. Report what was really said: if we agreed to a price, a booking or "
    "anything else, name it with the price and never write that nothing was agreed.\n\n"
)


def own_reply(text: str, keys: str = "") -> str:
    """Our side's line for the model's history, in the format its replies must have.

    Models copy their earlier turns: plain text there makes them drop the format, and
    with it the hang-up, the outcome and what answers the line.
    """
    reply: dict[str, object] = {"dtmf": keys} if keys else {}  # keys go before words
    return json.dumps({**reply, "text": text, "end_call": False}, ensure_ascii=False)


def parse_decision(answer: str) -> dict | None:
    """The reply object, also when the model wraps it in a code fence or remarks.

    ``None`` for plain speech. A broken object gives its words only: never read JSON aloud.
    """
    decoder = json.JSONDecoder()
    start = answer.find("{")
    while start >= 0:
        try:
            value, _ = decoder.raw_decode(answer, start)
        except ValueError:
            value = None
        if isinstance(value, dict) and ({"text", "dtmf", "line"} & value.keys()):
            return value
        start = answer.find("{", start + 1)
    if re.search(r'\{\s*"|```', answer):
        logger.warning("The model sent a malformed reply object")
        spoken = re.search(r'"text"\s*:\s*"((?:[^"\\]|\\.)*)', answer)
        try:
            # A cut-off object still has its words: silence would confuse the other side.
            return {"text": json.loads(f'"{spoken[1]}"') if spoken else ""}
        except ValueError:
            return {"text": ""}
    return None


SPOKEN_TEXT = re.compile(r'"text"\s*:\s*"((?:[^"\\]|\\.)*)("?)')
SENTENCE_END = re.compile(r"""[.!?…]["»”)]*\s+(?=\S)""")
# The reply may start with a part of its first sentence, up to a comma.
FIRST_CLAUSE = re.compile(r"""^.{25,}?[,;:.!?…]["»”)]*\s+(?=\S)""", re.DOTALL)
# A shorter sentence waits for the next one: tiny pieces sound chopped.
MIN_SPOKEN_PIECE = 20


def ready_speech(raw: str) -> tuple[str, bool]:
    """What can be spoken of the reply object so far; True once its text is complete.

    Whole sentences, or the first clause while there is no whole sentence yet.
    """
    found = SPOKEN_TEXT.search(raw)
    if not found or '"dtmf"' in raw[: found.start()]:  # keys go before words
        return "", False
    try:
        text = json.loads(f'"{found[1]}"').lstrip()
    except ValueError:
        return "", False
    if found[2]:
        return text.rstrip(), True
    ends = [match.end() for match in SENTENCE_END.finditer(text)]
    clause = FIRST_CLAUSE.match(text)
    return text[: max(ends[-1] if ends else 0, clause.end() if clause else 0)], False


def clean_result(value, redact=lambda text: text) -> dict[str, object]:
    """Keep the short named values a model reports about the call; drop anything else."""
    if not isinstance(value, dict):
        return {}
    result: dict[str, object] = {}
    for key, item in list(value.items())[:20]:
        if not isinstance(key, str) or not RESULT_KEY.fullmatch(key) or item is None:
            continue
        if isinstance(item, bool):
            result[key] = item
        elif isinstance(item, int | float | str):
            # Redact whole values first: a cut-off secret no longer matches the guard.
            text = redact(str(item).strip())[:300]
            if text:
                result[key] = text
        elif isinstance(item, list):
            items = [
                redact(str(entry).strip())[:200]
                for entry in item[:10]
                if isinstance(entry, int | float | str)
                and not isinstance(entry, bool)
                and str(entry).strip()
            ]
            if items:
                result[key] = items
    return result


def samples_from_pcm(payload: bytes) -> array:
    samples = array("h")
    samples.frombytes(payload[: len(payload) - (len(payload) % 2)])
    return samples


def speech_wav(samples: array) -> bytes:
    """A phrase from the line in the format speech recognition takes."""
    return pcm16_to_wav(resample_pcm16(samples, SAMPLE_RATE, MODEL_RATE), MODEL_RATE)


async def translate_line(voice, account_id: str, prompts: Prompts, text: str, code: str) -> str:
    """One line of a call in the operator's language."""
    language = LANGUAGE_NAMES[code]
    # The first detection loads its data for longer than a frame of call audio.
    if await asyncio.to_thread(transcript_language, text) == language:
        return text  # already readable: no billable request
    messages = [
        {
            "role": "system",
            "content": prompts.translate.replace("{language}", prompts.named(language)),
        },
        {"role": "user", "content": text},
    ]
    return await voice.chat(account_id, messages)


class VoiceCallRuntime:
    """Builds a ``CallRuntime`` per AudioSocket session backed by ``VoiceService``."""

    def __init__(
        self,
        voice: VoiceService,
        account_id: str,
        *,
        greeting: str | None = None,
        system_prompt: str | None = None,
        max_seconds: float = MAX_CALL_SECONDS,
        history_limit: int = 80,
        on_turn=None,
        dialogue: TaskDialogue | None = None,
        guard=None,
    ):
        self.language_policy = dialogue.task.conversation.language if dialogue else None
        self._runtime: CallRuntime | None = None
        self.voice = voice.for_calls(self._note_repeat) if hasattr(voice, "for_calls") else voice
        self.account_id = account_id
        self.gender: Gender | None = voice.gender(account_id) if hasattr(voice, "gender") else None
        if dialogue is not None:
            greeting = dialogue.greeting
            system_prompt = dialogue.system_prompt
        self.greeting = greeting
        self.prompts = (
            dialogue.prompts if dialogue else load_prompts(getattr(voice, "db", None), account_id)
        )
        self.keypad_limit = dialogue.keypad_limit if dialogue else KEYPAD_LIMIT
        self.system_prompt = system_prompt or self.prompts.fallback
        if dialogue is None:
            keypad = self.prompts.keypad(self.keypad_limit, [])
            report = self.prompts.report({})
            self.system_prompt = "\n".join(p for p in (self.system_prompt, keypad, report) if p)
        self.objective = dialogue.task.objective if dialogue else None
        self.price_not_allowed = None
        if dialogue and price_choice(dialogue.task):
            self.price_not_allowed = partial(price_not_allowed, dialogue.task)
        self.hold = dialogue.task.conversation.hold if dialogue else None
        self.timezone = ZoneInfo(dialogue.task.schedule.timezone) if dialogue else None
        self.max_seconds = max_seconds
        self.history_limit = history_limit
        self.on_turn = on_turn
        self.guard = guard

    def _note_repeat(self) -> None:
        if self._runtime is not None:
            self._runtime.note_issue("retry")

    def _instructions(self, language: str) -> str:
        prompt = self.prompts.compose(self.system_prompt, language, self.gender)
        return f"{prompt}\n{self.prompts.today(datetime.now(self.timezone))}"

    def factory(self, _session: MediaSession, **call) -> CallRuntime:
        """Build the call loop; ``call`` carries extra ``CallRuntime`` options."""
        history: list[dict[str, str]] = []
        presses = survey_presses = 0
        policy = self.language_policy
        mode = policy.when_other_language if policy else "ask_and_switch"
        initial = (
            LANGUAGE_NAMES.get(policy.primary_locale.lower().split("-")[0]) if policy else None
        )
        initial = initial or transcript_language(self.greeting or "") or "English"
        allowed = {initial}
        if mode in {"ask_and_switch", "manual"}:
            if policy:
                for locale in policy.allowed_fallback_locales:
                    code = locale.lower().split("-")[0]
                    if code in LANGUAGE_NAMES:
                        allowed.add(LANGUAGE_NAMES[code])
            else:
                allowed.update(LANGUAGE_NAMES.values())

        async def transcribe(samples: array) -> str:
            # A long phrase takes longer to convert than a frame of call audio lasts.
            wav = await asyncio.to_thread(speech_wav, samples)
            code = next((k for k, v in LANGUAGE_NAMES.items() if v == runtime.language), "")
            return await self.voice.transcribe(self.account_id, wav, code)

        chat_stream = getattr(self.voice, "chat_stream", None)

        async def generate(messages: list[dict[str, str]], stream) -> str | None:
            """The model's answer, spoken sentence by sentence while it is written.

            ``None`` when the other side went on talking before the first word.
            """
            raw = said = ""
            try:
                async with aclosing(stream(self.account_id, messages)) as pieces:
                    async for piece in pieces:
                        raw += piece
                        ready, complete = ready_speech(raw)
                        fresh = ready[len(said) :]
                        if not fresh or (len(fresh) < MIN_SPOKEN_PIECE and not complete):
                            continue
                        if self.guard is not None:
                            if not complete and self.guard.undecided(ready):
                                continue
                            fresh = self.guard.apply(fresh)
                        if not runtime.say(fresh):
                            return None
                        said = ready
            except Exception as error:
                if not said:
                    raise
                logger.warning("The reply broke off: %s", type(error).__name__)
                raw = json.dumps({"text": said})
            return raw if not said or await runtime.went_ahead() else None

        async def reply(text: str) -> SpokenReply:
            nonlocal presses, survey_presses
            requested = requested_language(text)
            if requested and requested != runtime.language and mode == "end_call":
                code = next(k for k, v in LANGUAGE_NAMES.items() if v == runtime.language)
                return SpokenReply(self.prompts.farewell(code), True)
            if mode == "ask_and_switch" and requested:
                runtime.switch_language(requested)
            reply_language = runtime.language
            said = {"role": "user", "content": text}
            if text:
                history.append(said)
                del history[: -self.history_limit]

            def hold_back() -> SpokenReply:
                history[:] = [line for line in history if line is not said]
                return SpokenReply("", held_back=True)

            opening = runtime.greeting if runtime.greeting_pending else None
            if opening and runtime.last_utterance_ms < SHORT_ANSWER_MS and is_greeting(text):
                # A short "Hello?" is a person: open without asking the model.
                if runtime.continuing():
                    return hold_back()
                history.append({"role": "assistant", "content": own_reply(opening)})
                return SpokenReply(opening, line="person")
            prompt = self._instructions(reply_language)
            messages = [{"role": "system", "content": prompt}, *history]
            for note in runtime.coach_notes:
                messages.append(
                    {"role": "system", "content": self.prompts.coach.replace("{note}", note)}
                )
            if opening:
                messages.append({"role": "system", "content": self.prompts.pending_opening})
            if not text:  # nobody spoke: the assistant goes on after the operator's pause
                messages.append({"role": "user", "content": self.prompts.after_pause})
            runtime.record_request(messages)
            if chat_stream is None or opening:  # the opening is replaced as a whole
                answer = await self.voice.chat(self.account_id, messages)
            else:
                answer = await generate(messages, chat_stream)
                if answer is None:
                    return hold_back()
            end_call = False
            keys = line = note = outcome = alert = ""
            result: dict[str, object] = {}
            decision = parse_decision(answer)
            acts = decision is None or (
                decision.get("text") or decision.get("dtmf") or decision.get("end_call") is True
            )
            if acts and runtime.continuing():
                return hold_back()
            if decision is not None:
                text_value = decision.get("text")
                answer = text_value.strip() if isinstance(text_value, str) else ""
                line = _pick(decision.get("line"), LINE_KINDS)
                outcome = _pick(decision.get("outcome"), OUTCOMES)
                # Only a survey, voicemail or a "we are closed" recording ends without a goodbye.
                end_call = decision.get("end_call") is True and (
                    bool(answer) or line == "survey" or outcome in SILENT_OUTCOMES
                )
                if line == "survey":
                    keys = self._keys(decision.get("dtmf"), survey_presses, SURVEY_PRESSES)
                    survey_presses += bool(keys)
                else:
                    keys = self._keys(decision.get("dtmf"), presses)
                    presses += bool(keys)
                note = decision.get("note") if isinstance(decision.get("note"), str) else ""
                alert = _pick(decision.get("alert"), ALERTS)
                redact = self.guard.apply if self.guard is not None else lambda text: text
                result = clean_result(decision.get("result"), redact)
            if opening and line == "person" and not keys:
                answer, end_call = opening, False  # the configured opening is spoken verbatim
            elif self.guard is not None:
                answer = self.guard.apply(answer)
            if self.guard is not None:
                note = self.guard.apply(note)
            if keys or answer:
                history.append({"role": "assistant", "content": own_reply(answer, keys)})
            return SpokenReply(
                answer, end_call, keys, line, note.strip()[:500], outcome, result, alert
            )

        async def report() -> tuple[str, dict[str, object]]:
            """What the call achieved, when the model ended it without saying so."""
            lines = "\n".join(
                f"{'We' if turn['role'] != 'user' else 'They'}: {turn['text']}"
                for turn in list(runtime.turns)
                if turn["text"]
            )
            prompt = self._instructions(runtime.language)
            messages = [
                {"role": "system", "content": prompt},
                {
                    "role": "user",
                    "content": FINAL_REPORT + lines,
                },
            ]
            answer = await self.voice.chat(self.account_id, messages)
            decision = parse_decision(answer) or {}
            redact = self.guard.apply if self.guard is not None else lambda text: text
            outcome = _pick(decision.get("outcome"), OUTCOMES)
            return outcome, clean_result(decision.get("result"), redact)

        async def judge(outcome: str) -> tuple[str, list[dict[str, object]]]:
            """The outcome by the scenario's success criteria, if a decision model is on."""
            goal = self.objective
            if goal is None or outcome not in GOAL_OUTCOMES:
                return outcome, []
            if not self.voice.is_active(self.account_id, "decision"):
                return outcome, []
            redact = self.guard.apply if self.guard is not None else lambda text: text
            criteria = [redact(text) for text in goal.success_criteria]
            state = goal_state(goal.primary, list(runtime.turns), redact)
            answers = await self.voice.decide(self.account_id, state, goal_questions(criteria))
            checks = judged(criteria, answers)
            return goal_outcome(outcome, checks), checks

        async def synthesize(text: str) -> array:
            return samples_from_pcm(await self.voice.synthesize(self.account_id, text, "pcm"))

        def phrase(kind: str) -> str:
            code = next((k for k, v in LANGUAGE_NAMES.items() if v == runtime.language), "en")
            return STOCK_PHRASES[kind][code]

        def remember(role: str, text: str) -> None:
            # The operator speaks for our side; the assistant continues from there.
            ours = role == "operator"
            history.append(
                {"role": "assistant", "content": own_reply(text)}
                if ours
                else {"role": "user", "content": text}
            )
            del history[: -self.history_limit]

        async def translate(text: str, code: str) -> str:
            return await translate_line(self.voice, self.account_id, self.prompts, text, code)

        stream_method = getattr(self.voice, "synthesize_stream", None)

        async def synthesize_stream(text: str) -> AsyncGenerator[array]:
            assert stream_method is not None
            carry = b""
            async with aclosing(stream_method(self.account_id, text, "pcm")) as chunks:
                async for chunk in chunks:
                    data = carry + chunk
                    if len(data) % 2:
                        carry, data = data[-1:], data[:-1]
                    else:
                        carry = b""
                    if data:
                        yield samples_from_pcm(data)

        runtime = self._runtime = CallRuntime(
            transcribe=transcribe,
            reply=reply,
            synthesize=synthesize,
            synthesize_stream=synthesize_stream if stream_method else None,
            greeting=self.greeting,
            sample_rate=SAMPLE_RATE,
            tts_rate=DEFAULT_TTS_RATE,
            max_seconds=self.max_seconds,
            on_turn=self.on_turn,
            language=initial,
            languages=sorted(allowed),
            prompt=self._instructions,
            translate=translate,
            greet_on_answer=False,
            remember=remember,
            report=report,
            judge=judge if hasattr(self.voice, "decide") else None,
            price_not_allowed=self.price_not_allowed,
            phrases=phrase,
            early_transcription=True,
            max_hold_seconds=self.hold.max_hold_seconds if self.hold else 0,
            hold_alert_seconds=self.hold.announce_to_human_after_seconds if self.hold else 0,
            **call,
        )
        return runtime

    def _keys(self, value, presses: int, limit: int | None = None) -> str:
        """Accept a model's key presses only within the scenario's limits."""
        if not isinstance(value, str) or not value.strip():
            return ""
        keys = value.strip()
        if not DTMF_KEYS.fullmatch(keys):
            logger.warning("Ignored malformed keypad input from the model")
            return ""
        if presses >= (self.keypad_limit if limit is None else limit):
            logger.warning("Ignored key presses beyond the scenario limit")
            return ""
        if self.guard is not None and self.guard.apply(keys) != keys:
            logger.warning("Blocked key presses containing protected data")
            return ""
        return keys


class RuntimeCoordinator:
    """Builds each call's runtime from a chosen or latest confirmed preflight snapshot."""

    def __init__(
        self,
        voice: VoiceService,
        tasks,
        vault,
        account_id: str,
        *,
        greeting: str | None = None,
        max_seconds: float = MAX_CALL_SECONDS,
        on_turn=None,
        artifacts: ArtifactManager | None = None,
    ):
        self.voice = voice
        self.tasks = tasks
        self.vault = vault
        self.account_id = account_id
        self.artifacts = artifacts
        self.greeting = greeting
        self.max_seconds = max_seconds
        self.on_turn = on_turn
        selection = tasks.database.connection.execute(
            "SELECT snapshot_id FROM runtime_selection WHERE account_id=?", (account_id,)
        ).fetchone()
        self.snapshot_id: str | None = selection["snapshot_id"] if selection else None

    def set_snapshot(self, snapshot_id: str | None) -> None:
        self.snapshot_id = snapshot_id

    def _latest_snapshot_id(self) -> str | None:
        row = self.tasks.database.connection.execute(
            "SELECT id FROM preflight_snapshots WHERE account_id = ? AND confirmed_at IS NOT NULL "
            "ORDER BY created_at DESC LIMIT 1",
            (self.account_id,),
        ).fetchone()
        return row["id"] if row else None

    def current(self) -> dict:
        return {
            "snapshot_id": self.snapshot_id or self._latest_snapshot_id(),
            "explicit": self.snapshot_id is not None,
        }

    def _resolve(self) -> tuple[TaskDialogue | None, DisclosureGuard | None]:
        snapshot_id = self.snapshot_id or self._latest_snapshot_id()
        if snapshot_id is None:
            return None, None
        try:
            policy = self.tasks.get_fresh_preflight(self.account_id, snapshot_id)
            row = self.tasks.database.connection.execute(
                "SELECT task_id FROM preflight_snapshots WHERE id = ? AND account_id=? "
                "AND confirmed_at IS NOT NULL",
                (snapshot_id, self.account_id),
            ).fetchone()
            if not row:
                return None, None
            task = self.tasks.get(self.account_id, row["task_id"]).revision.document
        except (TaskNotFoundError, TaskConflictError, TaskValidationError):
            return None, None
        private = [note for note in task.context.private_notes.splitlines() if note.strip()]
        guard = DisclosureGuard([*forbidden_values(self.vault, self.account_id, policy), *private])
        return TaskDialogue(task, load_prompts(self.tasks.database, self.account_id)), guard

    def factory(self, session: MediaSession) -> CallRuntime | None:
        dialogue, guard = self._resolve()
        # A stale or deleted selection must never silently become a generic call.
        if dialogue is None and self.current()["snapshot_id"] is not None:
            return None
        voice_runtime = VoiceCallRuntime(
            self.voice,
            self.account_id,
            greeting=self.greeting,
            dialogue=dialogue,
            guard=guard,
            max_seconds=dialogue.task.safety.max_call_duration_seconds
            if dialogue
            else self.max_seconds,
            on_turn=self.on_turn,
        )
        metric_context = {}
        if isinstance(self.voice, VoiceService):
            metric_context["profiles"] = {
                profile.component: {
                    "model": profile.model_id,
                    "adapter": profile.adapter,
                    "voice": profile.voice,
                    "timeout_s": profile.timeout_seconds,
                }
                for profile in self.voice.list_profiles(self.account_id)
                if profile.active
            }
        # The AudioSocket UUID equals the dial id, so agents can find the call artifacts.
        session_id = getattr(session, "uuid", None) or uuid.uuid4().hex
        task_id = revision_id = None
        consent = False
        description = None
        if dialogue:
            row = self.tasks.database.connection.execute(
                "SELECT task_id, revision_id, recording_consent "
                "FROM preflight_snapshots WHERE id=?",
                (self.current()["snapshot_id"],),
            ).fetchone()
            task_id, revision_id = row["task_id"], row["revision_id"]
            consent = bool(row["recording_consent"])
            description = {
                "title": dialogue.task.metadata.title,
                "target": dialogue.task.target.organization,
            }
        retention = (
            dialogue.task.retention.explicit
            if dialogue and dialogue.task.retention.mode == "explicit"
            else None
        )
        defaults = self.artifacts.preferences(self.account_id) if self.artifacts else None
        transcript = (
            retention.transcript
            if retention
            else defaults.transcript.effective()
            if defaults
            else None
        )
        save_text = None
        if self.artifacts and transcript and transcript.policy != "discard_after_call":
            policy = transcript.policy
            content = transcript.content
            ttl = None
            if policy == "duration":
                ttl = ISO_DURATION.validate_python(transcript.ttl).total_seconds()

            def save_text(turns: list[dict[str, str]]) -> None:
                # The opening line is a turn once spoken; a call that never reached
                # a person has none.
                if content != "full":

                    def redact(value: str) -> str:
                        return CONTACT_PATTERN.sub("[…]", guard.apply(value) if guard else value)

                    # Long key sequences may be account or phone numbers.
                    turns = [
                        {
                            **turn,
                            **{
                                key: redact(turn[key])
                                for key in ("text", "dtmf", "note")
                                if key in turn
                            },
                        }
                        for turn in turns
                    ]
                self.artifacts.store(
                    self.account_id,
                    "call_transcript",
                    json.dumps(turns, ensure_ascii=False).encode(),
                    policy,
                    ttl,
                    content or "redacted",
                    session_id=session_id,
                    task_id=task_id,
                    revision_id=revision_id,
                )

        # The outcome follows the scenario's result rule, otherwise the transcript default.
        outcome_rule = retention.result if retention else transcript
        save_result = None
        if self.artifacts and outcome_rule and outcome_rule.policy != "discard_after_call":

            def save_result(summary: dict) -> None:
                # Result values are already filtered by the disclosure guard; case and
                # phone numbers stay readable because they are what the call was for.
                record = dict(summary)
                if outcome_rule.content == "metadata_only":
                    record.pop("result", None)
                    record.pop("criteria", None)
                self.artifacts.store(
                    self.account_id,
                    "call_result",
                    json.dumps(record, ensure_ascii=False).encode(),
                    outcome_rule.policy,
                    ISO_DURATION.validate_python(outcome_rule.ttl).total_seconds()
                    if outcome_rule.policy == "duration"
                    else None,
                    outcome_rule.content or "redacted",
                    session_id=session_id,
                    task_id=task_id,
                    revision_id=revision_id,
                )

        def finish_call(turns: list[dict[str, str]], summary: dict) -> None:
            try:
                if save_result:
                    save_result(summary)
            finally:
                if save_text and turns:
                    save_text(turns)

        audio = (
            retention.audio if retention else defaults.audio.effective(True) if defaults else None
        )
        if not (
            self.artifacts
            and audio
            and audio.capture
            and audio.policy != "discard_after_call"
            and consent
        ):
            return voice_runtime.factory(
                session,
                description=description,
                metric_context=metric_context,
                on_finish=finish_call,
            )
        recording = Recording(voice_runtime.max_seconds)

        def finish(turns, summary):
            try:
                if recording.incoming or recording.outgoing:
                    seconds = (
                        ISO_DURATION.validate_python(audio.ttl).total_seconds()
                        if audio.policy == "duration"
                        else None
                    )
                    self.artifacts.store(
                        self.account_id,
                        "call_audio",
                        recording.wav(),
                        audio.policy,
                        seconds,
                        session_id=session_id,
                        task_id=task_id,
                        revision_id=revision_id,
                    )
            finally:
                finish_call(turns, summary)

        return voice_runtime.factory(
            session,
            description=description,
            metric_context=metric_context,
            recording=recording,
            on_finish=finish,
        )
