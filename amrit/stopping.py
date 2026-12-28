"""Ending an answer early: the user's Stop, and an answer that has started to repeat itself.

A stop only ever lands while Akshaya is waiting for a model or a web search, never in the middle
of something it is doing (sending, filing, adding a card): those finish and are reported.
"""

from __future__ import annotations

import asyncio
import re
from contextlib import aclosing
from contextvars import ContextVar
from typing import AsyncIterator, Awaitable, Callable


class Stopped(BaseException):
    """Not an Exception, so no "try the next model" or "never break the chat" handler eats it."""


class Stop:
    """One running chat. `stop()` ends its model call or search and every later one."""

    def __init__(self):
        self.asked = False
        self.private = False        # an answer was being made on the local model only
        self._calls: set[Callable[[], None]] = set()

    def stop(self) -> None:
        self.asked = True
        for wake in list(self._calls):
            wake()


STOP: ContextVar[Stop | None] = ContextVar("stop", default=None)


async def or_stop(work: Awaitable):
    """`work`'s result, or Stopped as soon as the user stops. Only for reading: work in a
    thread runs on unseen."""
    stop = STOP.get()
    if stop is None:
        return await work
    job = asyncio.ensure_future(work)
    if stop.asked:
        job.cancel()
    stop._calls.add(job.cancel)
    try:
        return await job
    except asyncio.CancelledError:
        if stop.asked:
            raise Stopped from None
        raise
    finally:
        stop._calls.discard(job.cancel)
        job.cancel()


async def stoppable(pieces: AsyncIterator[str]) -> AsyncIterator[str]:
    """The same pieces, until the user stops. The model's connection is closed at once, which
    is what makes Ollama and the cloud stop writing."""
    stop = STOP.get()
    if stop is None:
        async with aclosing(pieces):
            async for piece in pieces:
                yield piece
        return
    if stop.asked:
        await pieces.aclose()
        raise Stopped
    queue: asyncio.Queue = asyncio.Queue()

    async def pump() -> None:      # one task for the whole stream: only it touches the socket
        try:
            async with aclosing(pieces):
                async for piece in pieces:
                    queue.put_nowait((piece, None))
            queue.put_nowait((None, None))
        except Exception as e:
            queue.put_nowait((None, e))

    def wake() -> None:
        queue.put_nowait((None, Stopped()))

    job = asyncio.create_task(pump())
    stop._calls.add(wake)
    try:
        while True:
            piece, end = await queue.get()
            if end is not None:
                raise end
            if piece is None:
                return
            yield piece
    finally:
        stop._calls.discard(wake)
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)


# ---- an answer that goes round in circles -------------------------------------------------

_MARK = re.compile(r"^\s*(?:[-*•]|\d+[.)])?\s*(?:#?\d+[.):]?\s+)?")
_WORD = re.compile(r"[^\W\d_]{3}")
CHECK_EVERY = 40        # characters between two looks


def _same(line: str) -> str:
    """A list line without its number, so "4. X" and "5. X" are the same line."""
    return " ".join(_MARK.sub("", line, count=1).split()).lower()


def loop_start(text: str) -> int | None:
    """Where the repeats begin when the end of `text` is one thing over and over (the first
    copy is before that point), else None."""
    # whole lines: 4 copies of one to four lines, or 2 of a longer block
    lines, at = [], 0
    for raw in text.splitlines(keepends=True):
        if raw.endswith("\n") and _same(raw):
            lines.append((_same(raw), at))
        at += len(raw)
    keys = [k for k, _ in lines]
    for size in range(1, len(keys) // 2 + 1):
        copies = 4 if size < 5 else 2
        block = keys[-size:]
        chars = sum(map(len, block))
        if (len(keys) < size * copies or chars < (12 if size < 5 else 160)
                or not _WORD.search(" ".join(block))):
            continue
        if all(keys[len(keys) - size * (n + 1):len(keys) - size * n] == block
               for n in range(1, copies)):
            first = len(keys) - size * copies
            while first >= size and keys[first - size:first] == block:
                first -= size
            return lines[first + size][1]
    # inside one line: the same words at least 5 times in a row
    tail = text[-1500:]
    for size in range(6, len(tail) // 5 + 1):
        unit = tail[-size:]
        if _WORD.search(unit) and tail.endswith(unit * 5):
            first = len(text) - size * 5
            while first >= size and text[first - size:first] == unit:
                first -= size
            return first + size
    return None


LOOPED = "I stopped here because my answer had started repeating itself."
TOO_LONG = "I stopped here because the answer was getting too long for the model on this laptop."


async def unlooped(pieces: AsyncIterator[str], cut: dict) -> AsyncIterator[str]:
    """The same pieces, ended when they start to repeat. `cut["text"]` is then the answer
    without the repeats."""
    text, looked = "", 0
    async with aclosing(pieces):
        async for piece in pieces:
            text += piece
            yield piece
            if len(text) - looked >= CHECK_EVERY:
                looked = len(text)
                at = loop_start(text)
                if at is not None:
                    cut["text"] = f"{text[:at].rstrip()}\n\n{LOOPED}"
                    return
