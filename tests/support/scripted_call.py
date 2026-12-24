"""The call runtime driven step by step from a plain test.

A live call runs on the server's event loop. Here every step (``push``, ``_take_turn``…)
runs to its end on a loop of its own, and the models may be plain functions. Inside a
running loop the same methods are awaited as usual.
"""

import asyncio
import functools
import inspect
from unittest.mock import patch

from aidovox.calls import voice_runtime
from aidovox.telephony import runtime as call_runtime

LOOP = asyncio.new_event_loop()


def drive(coroutine):
    """Run it to the end, or hand it to the caller that already runs in a loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return LOOP.run_until_complete(coroutine)
    return coroutine


def now(work):
    """Finish work that has nothing to wait for, from a plain function inside a call."""
    if not inspect.iscoroutine(work):
        return work
    try:
        work.send(None)
    except StopIteration as done:
        return done.value
    raise AssertionError("it had to wait")


async def until(condition, timeout: float = 2.0) -> None:
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.01)


def wait_for(condition, timeout: float = 2.0) -> None:
    drive(until(condition, timeout))


def answering(function):
    """A model that answers at once, for code that awaits it."""

    async def ask(*args, **options):
        answer = function(*args, **options)
        return await answer if inspect.isawaitable(answer) else answer

    return functools.wraps(function)(lambda *args, **options: drive(ask(*args, **options)))


def streaming(function):
    async def pieces(*args, **options):
        answer = function(*args, **options)
        if hasattr(answer, "__aiter__"):
            async for piece in answer:
                yield piece
        else:
            for piece in answer:
                yield piece

    return functools.wraps(function)(lambda *args, **options: pieces(*args, **options))


def collected(stream):
    """An asynchronous stream as a plain one."""

    async def following():
        return await anext(stream)

    try:
        while True:
            try:
                yield drive(following())
            except StopAsyncIteration:
                return
    finally:
        drive(stream.aclose())


class Plain:
    """An asynchronous object used from a plain test: methods answer, streams are listed."""

    def __init__(self, target):
        vars(self)["_target"] = target

    def __getattr__(self, name):
        value = getattr(self._target, name)
        if inspect.iscoroutinefunction(value):
            return lambda *args, **options: drive(value(*args, **options))
        if inspect.isasyncgenfunction(value):
            return lambda *args, **options: collected(value(*args, **options))
        if name == "for_calls":
            return lambda *args: Plain(value(*args))
        return value

    def __setattr__(self, name, value):
        setattr(self._target, name, value)


ASKED = {"reply", "transcribe", "synthesize", "translate", "_report", "_judge"}


class CallRuntime(call_runtime.CallRuntime):
    def __setattr__(self, name, value):
        if callable(value) and name in ASKED:
            value = answering(value)
        elif callable(value) and name == "synthesize_stream":
            value = streaming(value)
        super().__setattr__(name, value)

    def spawn(self, work):
        async def start():
            return super(CallRuntime, self).spawn(work)

        return now(start()) if asyncio._get_running_loop() else drive(start())


def _stepped(method):
    @functools.wraps(method)
    def step(self, *args, **options):
        return drive(method(self, *args, **options))

    return step


BACKGROUND = {"_translate_lines", "_note_operator"}  # started by plain methods
for _name, _method in vars(call_runtime.CallRuntime).items():
    if inspect.iscoroutinefunction(_method) and _name not in BACKGROUND:
        setattr(CallRuntime, _name, _stepped(_method))


class RuntimeRegistry(call_runtime.RuntimeRegistry):
    control = _stepped(call_runtime.RuntimeRegistry.control)


class Voice:
    """A plain test voice behind the interface of the voice service."""

    def __init__(self, voice):
        self._voice = voice

    def __getattr__(self, name):
        value = getattr(self._voice, name)
        if name in {"transcribe", "chat", "synthesize", "decide"}:
            return answering(value)
        return streaming(value) if name in {"chat_stream", "synthesize_stream"} else value


class VoiceCallRuntime(voice_runtime.VoiceCallRuntime):
    def __init__(self, voice, *args, **options):
        super().__init__(Voice(voice), *args, **options)

    def factory(self, session, **call):
        with patch.object(voice_runtime, "CallRuntime", CallRuntime):
            return super().factory(session, **call)
