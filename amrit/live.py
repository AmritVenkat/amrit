"""The words on screen while the user is still speaking (talk key and hands-free).

A small streaming model (the wake word's, already on the laptop) writes a quick, rough version;
Whisper's better text replaces it when the user stops. The rough text is only ever shown: it is
never sent to a model, logged or acted on. Without the wake word files there is simply no live
text.
"""

from __future__ import annotations

import queue
import re
import threading
from typing import Callable

from amrit import wake
from amrit.naming import bot_name

MAX_CHARS = 200


def load_recognizer():
    import sherpa_onnx

    return sherpa_onnx.OnlineRecognizer.from_transducer(
        decoding_method="greedy_search", **wake.transducer_files())


def tidy(raw: str, called: bool = False) -> str:
    """"AND TO GAY PLAY A SONG" -> "Touge, play a song". `called`: hands-free, so anything
    before the name was not meant for the assistant."""
    text = raw.strip().lower()
    if text == "and" or text.startswith("and "):     # what the silence at the start turns into
        text = text[4:]
    rest, named = wake.strip_rough(text) if called else wake.strip_name(text)
    if named and (called or not text.startswith("actually")):    # Akshaya: mostly the real word
        text = bot_name() + (", " + rest if rest else "")
    text = re.sub(r"\bi\b", "I", text)
    return (text[:1].upper() + text[1:])[-MAX_CHARS:]


class LiveText:
    """begin() / feed() / end() never block: a short-lived thread does the work."""

    def __init__(self, tell: Callable[[str], None], log_error: Callable[[str], None]):
        self._tell, self._log_error = tell, log_error
        self._rec = None
        self._lock = threading.Lock()
        self._q: queue.Queue | None = None      # the running session's sound
        self.text = ""                          # what it has made of it so far

    def begin(self, blocks=(), called: bool = False) -> None:
        self.end()
        self.text = ""
        if not wake.models_ready():
            return
        q: queue.Queue = queue.Queue()
        for b in blocks:
            q.put(b)
        self._q = q
        threading.Thread(target=self._run, args=(q, called), name="amrit-live", daemon=True).start()

    @property
    def running(self) -> bool:
        return self._q is not None

    def feed(self, block) -> None:
        q = self._q
        if q is not None:
            q.put(block)

    def load(self) -> None:
        """Ready before the first word."""
        with self._lock:
            if self._rec is None:
                self._rec = load_recognizer()

    def end(self) -> None:
        q, self._q = self._q, None
        if q is not None:
            q.put(None)

    def free(self) -> None:
        with self._lock:
            self._rec = None

    def _run(self, q: queue.Queue, called: bool) -> None:
        try:
            with self._lock:
                if self._rec is None:
                    self._rec = load_recognizer()
                rec = self._rec
                stream, shown = rec.create_stream(), ""
                while q is self._q and (block := q.get()) is not None:
                    stream.accept_waveform(wake.SAMPLE_RATE, block)
                    while rec.is_ready(stream):
                        rec.decode_stream(stream)
                    text = tidy(rec.get_result(stream), called)
                    if text and text != shown and q is self._q:
                        self.text = shown = text
                        self._tell(text)
        except ImportError:
            pass
        except Exception as e:      # live text is an extra: the turn goes on without it
            self._log_error(f"voice: live text: {type(e).__name__}")
