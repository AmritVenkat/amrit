"""Hands-free voice: say "Touge" and talk, no key held. Off until `touge wake on`.

Everything here stays on this laptop:

  * the microphone feeds a small keyword spotter (sherpa-onnx, about 5 MB of model). Until it
    hears the name, sound only passes through a two-second buffer in memory
  * after the name, the request is recorded until the speaker stops, compared with the owner's
    voiceprint, and only then turned into text (same Whisper as push-to-talk)
  * sound is never written to disk, logged or uploaded. The voiceprint is a list of numbers in
    ~/.amrit/voiceprint.json, not a recording

The voice match is a convenience, not a lock: a recording of the owner could pass it. That is
why a wake turn has the trigger "voice", which can never answer a Yes/No card.
"""

from __future__ import annotations

import asyncio
import collections
import concurrent.futures
import hashlib
import json
import os
import queue
import re
import shutil
import tarfile
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Callable

import numpy as np

from amrit import config
from amrit.clap import Claps
from amrit.voice import SAMPLE_RATE, cleanup

BLOCK = SAMPLE_RATE // 10          # 100 ms
PREROLL = 14                       # blocks kept from before the name was recognised
LEAD = 5                           # blocks replayed when sound starts after silence
HANG = 12                          # blocks the spotter keeps listening after sound stops
END_SILENCE = 11                   # blocks of silence that end a request
WAIT_FOR_SPEECH = 45               # blocks to wait after the name for a request to begin
LULL = 3                           # blocks of silence after which the text is already begun
PAUSE = 12                         # blocks of silence after the name before she answers to it
ECHO = 2                           # blocks dropped after she spoke: the room still rings
MAX_BLOCKS = 200                   # a request is at most 20 s
STALL_S = 5.0                      # no sound data for this long: reopen the microphone
RETRY_S = 15.0
HEARTBEAT_S = 20
NEED_PACKAGE = 'Saying my name needs an extra package: pip install -e ".[voice]"'
NEED_MODELS = "The wake word files aren't on this laptop yet. Run: touge wake setup"
NEED_VOICE = "I don't know your voice yet. Click the robot and choose Teach my voice."

# What the spotter's English model writes down when it hears "Touge", said the Japanese way
# ("toh-geh") or as "toh-gay" (found by measuring, see docs/WAKE_WORD.md). The user's own
# spellings from `touge wake enroll` are added. Left out on purpose: "TO O K ING" and "TO GET",
# which ordinary talk is full of.
SPELLINGS = ("▁TO ▁GA Y", "▁TO E ▁GA Y", "▁TO L ▁GA Y", "▁TO O ▁GA Y", "▁TWO ▁GA Y", "▁T I LL ▁GA Y",
             "▁TO G A Y", "▁TO L G A Y", "▁TO K A Y", "▁TO K Y", "▁TO G E", "▁TO G E Y", "▁TO ▁GE",
             "▁TO L GE", "▁TO L GE T", "▁TO O GE T", "▁TO G G ING", "▁JO GE")
KEYWORD_SCORE, KEYWORD_THRESHOLD = 1.5, 0.1
MATCH_DEFAULT, MATCH_MIN, MATCH_MAX = 0.45, 0.40, 0.60
# The name alone is half a second of sound and scores lower. Passing only earns a "Yes?": the
# request that follows must still reach the full threshold.
NAME_SLACK = 0.15

_RELEASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
_KWS = "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
_NET = "epoch-12-avg-2-chunk-16-left-64"
KWS_URL = f"{_RELEASE}/kws-models/{_KWS}.tar.bz2"
KWS_SHA = "f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a"
SPEAKER_URL = f"{_RELEASE}/speaker-recongition-models/wespeaker_en_voxceleb_CAM++_LM.onnx"
SPEAKER_SHA = "0be5daa2973ccf935ff75016ac908e78a2b8bba6b0d92a4d51474a6f4e767704"
# file in ~/.amrit/models/wake -> file in the archive
KWS_FILES = {"encoder.onnx": f"encoder-{_NET}.int8.onnx", "decoder.onnx": f"decoder-{_NET}.onnx",
             "joiner.onnx": f"joiner-{_NET}.int8.onnx", "tokens.txt": "tokens.txt"}


class WakeError(Exception):
    """A message that is safe and useful to show the user."""


# ---- files ---------------------------------------------------------------------

def models_dir() -> Path:
    return config.home() / "models" / "wake"


def voiceprint_path() -> Path:
    return config.home() / "voiceprint.json"


def models_ready() -> bool:
    return all((models_dir() / n).is_file() for n in (*KWS_FILES, "speaker.onnx"))


def _fetch(url: str, sha: str, to: Path) -> None:
    digest = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60) as r, open(to, "wb") as f:
        while chunk := r.read(1 << 16):
            digest.update(chunk)
            f.write(chunk)
    if digest.hexdigest() != sha:
        raise WakeError(f"{url.rsplit('/', 1)[-1]} did not match its checksum, so it was not used.")


def install_models(kws_archive: Path, speaker: Path) -> None:
    """Checked files -> ~/.amrit/models/wake. Only the four named members are read."""
    for path, sha in ((kws_archive, KWS_SHA), (speaker, SPEAKER_SHA)):
        if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise WakeError(f"{path.name} did not match its checksum, so it was not used.")
    out = models_dir()
    out.mkdir(parents=True, exist_ok=True)
    with tarfile.open(kws_archive, "r:bz2") as tar:
        for name, member in KWS_FILES.items():
            src = tar.extractfile(f"{_KWS}/{member}")
            (out / name).write_bytes(src.read())
    shutil.copyfile(speaker, out / "speaker.onnx")


def download_models() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        kws, spk = Path(tmp) / "kws.tar.bz2", Path(tmp) / "speaker.onnx"
        _fetch(KWS_URL, KWS_SHA, kws)
        _fetch(SPEAKER_URL, SPEAKER_SHA, spk)
        install_models(kws, spk)


def load_voiceprint() -> dict | None:
    """{"vector": array, "threshold": float, "spellings": [...]} or None."""
    try:
        d = json.loads(voiceprint_path().read_text(encoding="utf-8"))
        vector = np.asarray(d["vector"], dtype="float32")
        if vector.ndim != 1 or not len(vector) or not np.isfinite(vector).all():
            return None
        return {"vector": vector, "threshold": float(d["threshold"]),
                "spellings": [str(s) for s in d.get("spellings", [])]}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save_voiceprint(vector, threshold: float, spellings: list[str]) -> Path:
    path = voiceprint_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"vector": [round(float(x), 6) for x in vector],
                               "threshold": round(threshold, 3), "spellings": spellings,
                               "made": time.strftime("%Y-%m-%d")}), encoding="utf-8")
    os.replace(tmp, path)
    return path


# ---- the real microphone and models (faked in tests) ----------------------------

_HEADSET = re.compile(r"hands-?free|headset|airpods|buds|bluetooth", re.I)


def pick_mic(devices: list[dict], default: int | None) -> int | None:
    """The default microphone, unless it is a Bluetooth headset: holding that open would drop
    its music to phone-call quality, so the laptop's own microphones are used if they exist."""
    if default is None or not 0 <= default < len(devices):
        return None
    if not _HEADSET.search(devices[default]["name"]):
        return default
    host = devices[default].get("hostapi")
    for i, d in enumerate(devices):
        if (d["max_input_channels"] > 0 and d.get("hostapi") == host
                and re.search(r"microphone array|internal|built-?in", d["name"], re.I)):
            return i
    return default


def open_ear(callback):
    """A started 16 kHz mono stream delivering 100 ms blocks."""
    import sounddevice as sd

    try:
        device = pick_mic(list(sd.query_devices()), sd.default.device[0])
    except Exception:
        device = None
    stream = sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                            blocksize=BLOCK, device=device, callback=callback)
    try:
        stream.start()
    except Exception:
        stream.close()
        raise
    return stream


def refresh_devices() -> None:
    """Make PortAudio look for microphones again. Only while no other stream is open."""
    import sounddevice as sd

    sd._terminate()
    sd._initialize()


def transducer_files() -> dict:
    d = models_dir()
    return {"tokens": str(d / "tokens.txt"), "encoder": str(d / "encoder.onnx"),
            "decoder": str(d / "decoder.onnx"), "joiner": str(d / "joiner.onnx"),
            "num_threads": 1}


def usable_spellings(spellings) -> list[str]:
    """Only spellings made of the model's own pieces: an unknown one would stop it loading."""
    known = {line.split()[0] for line in
             (models_dir() / "tokens.txt").read_text(encoding="utf-8").splitlines() if line.strip()}
    return [s for s in dict.fromkeys(spellings) if s.split() and set(s.split()) <= known]


class Spotter:
    """Hears the name in a stream of blocks."""

    def __init__(self, extra: list[str]):
        import sherpa_onnx

        # again through the filter: early recordings saved things like "can I"
        words = usable_spellings([*SPELLINGS, *own_spellings(extra)])
        fd, name = tempfile.mkstemp(suffix=".txt")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write("\n".join(f"{w} @touge" for w in words) + "\n")
            self._kws = sherpa_onnx.KeywordSpotter(
                keywords_file=name, keywords_score=KEYWORD_SCORE,
                keywords_threshold=KEYWORD_THRESHOLD, **transducer_files())
        finally:
            os.unlink(name)
        self.reset()

    def reset(self) -> None:
        self._stream = self._kws.create_stream()

    def feed(self, block) -> bool:
        self._stream.accept_waveform(SAMPLE_RATE, block)
        hit = False
        while self._kws.is_ready(self._stream):
            self._kws.decode_stream(self._stream)
            if self._kws.get_result(self._stream):
                hit = True
                self._kws.reset_stream(self._stream)
        return hit


class SpeakerModel:
    """Sound -> 512 or so numbers that describe the voice, whatever it says."""

    def __init__(self):
        import sherpa_onnx

        self._net = sherpa_onnx.SpeakerEmbeddingExtractor(
            sherpa_onnx.SpeakerEmbeddingExtractorConfig(
                model=str(models_dir() / "speaker.onnx"), num_threads=2))

    def embed(self, audio):
        s = self._net.create_stream()
        s.accept_waveform(SAMPLE_RATE, audio)
        s.input_finished()
        v = np.asarray(self._net.compute(s), dtype="float32")
        return v / (np.linalg.norm(v) or 1.0)


def load_spotter(extra: list[str]):
    return Spotter(extra)


def load_speaker_model():
    return SpeakerModel()


def heard_as(clips: list) -> list[str]:
    """How the spotter's model spells each clip of the name (for enrolment)."""
    import sherpa_onnx

    rec = sherpa_onnx.OnlineRecognizer.from_transducer(
        decoding_method="modified_beam_search", **transducer_files())
    out = []
    for clip in clips:
        s = rec.create_stream()
        s.accept_waveform(SAMPLE_RATE, np.concatenate(
            [np.zeros(BLOCK * 8, "float32"), clip, np.zeros(BLOCK * 16, "float32")]))
        while rec.is_ready(s):
            rec.decode_stream(s)
        out.append(" ".join(t.replace(" ", "▁") for t in rec.tokens(s)))
    return out


# ---- pure logic ------------------------------------------------------------------

def loudness(block) -> float:
    return float(np.sqrt(np.mean(np.square(block)))) if len(block) else 0.0


class Level:
    """Tells sound from background: the floor follows the quietest recent level."""

    def __init__(self):
        self.floor = 0.01

    def speech(self, block) -> bool:
        r = loudness(block)
        self.floor = max(r, 1e-5) if r < self.floor else min(self.floor * 1.01, 0.05)
        return r > max(0.002, self.floor * 2.2)


def voiced(audio):
    """The parts with sound in them, so silence doesn't blur the voice match."""
    blocks = [audio[i:i + BLOCK] for i in range(0, len(audio), BLOCK)]
    if not blocks:
        return audio
    levels = [loudness(b) for b in blocks]
    cut = max(0.002, max(levels) * 0.08)
    kept = [b for b, r in zip(blocks, levels) if r >= cut]
    return np.concatenate(kept) if kept else audio


_PIECE = re.compile(r"[a-z']+")
_CALL = {"hey", "hi", "ok", "okay", "hello", "and"}
# "Touge" the way Whisper and the live words write it: "Toge", "To gay", "Tokay", "Tolgay"
_NAME = re.compile(r"(?:t(?:ou|oo|oe|oh|ow|wo|o|ill?)|jo)l?(?:g(?:ay|eh|ey|ee|e|a)h?|k(?:ay|ey|y))")
_FIRST = {"to", "two", "too", "toe", "toh", "tow", "tol", "til", "till"}
_SECOND = {"gay", "gey", "geh", "ge"}


def _name_at(words: list, i: int) -> int:
    """How many words from here on are the name: 2 ("to gay"), 1 ("touge") or 0."""
    if i + 1 < len(words) and words[i].group() in _FIRST and words[i + 1].group() in _SECOND:
        return 2
    return int(bool(_NAME.fullmatch(words[i].group())))


def strip_name(text: str, anywhere: bool = False) -> tuple[str, bool]:
    """("Touge, play a song", ...) -> ("play a song", True). The flag: was the name there.
    `anywhere`: hands-free sound can start with the end of other talk, which is dropped too."""
    words = list(_PIECE.finditer(text.lower()))
    for i, w in enumerate(words):
        called = all(x.group() in _CALL for x in words[:i])
        if not (called or anywhere):
            break
        n = _name_at(words, i)
        # "To get, play a song": the name again, but only first and set apart from the rest
        if (not n and called and [x.group() for x in words[i:i + 2]] == ["to", "get"]
                and re.match(r"\s*(?:[,.!?;:]|$)", text[words[i + 1].end():])):
            n = 2
        if n:
            return text[words[i + n - 1].end():].lstrip(" ,.!?;:-…"), True
    return text, False


_ROUGH_NAME = re.compile(r"(?:(?:hey|ok|okay|hi|and) )?"
                         r"(?:(?:to[leo]?|two|till?) ?(?:get|gay|gey|geh|ge|ga)|to(?:kay|ky|gging)|joge)\b ?")


def strip_rough(live_text: str) -> tuple[str, bool]:
    """Like strip_name for the rough live words, which begin with something like the name
    ("to get play a song", "tolget"). Only for sound in which the spotter heard the name."""
    rest, named = strip_name(live_text, anywhere=True)
    if not named and (m := _ROUGH_NAME.match(live_text.lower())):
        return live_text[m.end():], True
    return rest, named


def sounds_called(live_text: str) -> bool:
    """Do the rough live words begin with something like the name?"""
    return strip_name(live_text)[1] or bool(_ROUGH_NAME.match(live_text.lower()))


def own_spellings(heard: list[str]) -> list[str]:
    """Spellings from enrolment that are safe to listen for: 2 to 7 pieces that sound like the
    name, and not common words that ordinary talk is full of ("to get", "today")."""
    out = []
    for h in heard:
        pieces = h.split()
        while pieces and pieces[0] in ("▁AND", "▁UH", "▁THE"):   # what silence turns into
            pieces = pieces[1:]
        while pieces and pieces[-1] == "▁AND":
            pieces = pieces[:-1]
        word = "".join(pieces).replace("▁", "").lower()
        if 2 <= len(pieces) <= 7 and (_NAME.fullmatch(word) or word in ("tolget", "tooget")):
            out.append(" ".join(pieces))
    return list(dict.fromkeys(out))


def make_voiceprint(vectors: list) -> tuple:
    """(voiceprint, threshold): the threshold sits under the owner's own worst clip, where each
    clip is compared with the others only."""
    all_ = np.stack(vectors)
    own = []
    for i in range(len(all_)):
        rest = np.delete(all_, i, axis=0).mean(axis=0)
        own.append(float(all_[i] @ (rest / (np.linalg.norm(rest) or 1.0))))
    mean = all_.mean(axis=0)
    mean = mean / (np.linalg.norm(mean) or 1.0)
    return mean, min(MATCH_MAX, max(MATCH_MIN, min(own) - 0.1)), own


# What the user reads out once. The bare names also teach the spotter how they say it.
ENROLL_LINES = ("Touge",) * 4 + ("Touge, what is on today?", "Touge, play some music.",
                                   "Touge, open my downloads.", "Touge, remind me tonight.")
ENROLL_NAMES = 4
ENROLL_WAIT = 100                  # blocks to wait for the user to start a line
ENROLL_MAX = 60                    # a line is at most 6 s
ENROLL_END = 8                     # blocks of silence that end a line
ENROLL_TRIES = 3
SAME_PERSON = 0.3


def record_line(next_block: Callable, level) -> tuple:
    """(clip, "") for one spoken line, or (None, why). `next_block` waits for 100 ms of sound."""
    before: collections.deque = collections.deque(maxlen=LEAD)
    clip: list = []
    silent = loud = 0
    for _ in range(ENROLL_WAIT + ENROLL_MAX):
        block = next_block()
        sound = level.speech(block)
        if not clip:
            before.append(block)
            if sound:
                clip = list(before)
                loud = 1
            elif _ >= ENROLL_WAIT:
                break
            continue
        clip.append(block)
        loud += sound
        silent = 0 if sound else silent + 1
        if silent >= ENROLL_END or len(clip) >= ENROLL_MAX:
            break
    if not clip:
        return None, "I didn't hear anything."
    audio = np.concatenate(clip)
    peak = float(np.abs(audio).max())
    if loud < 3 or peak < 0.02:
        return None, "That was too quiet. Come a bit closer."
    if peak >= 0.99:
        return None, "That was too loud. Move back a little."
    return audio, ""


def learn_voice(tell: Callable[[dict], None]) -> None:
    """Guide the user through ENROLL_LINES and save the voiceprint. Blocks; raises WakeError.
    `tell` shows each step, and raising from it (nobody is watching any more) stops everything."""
    blocks: queue.Queue = queue.Queue()
    try:
        stream = open_ear(lambda data, frames, t, status: blocks.put(data[:, 0].copy()))
    except ImportError:
        raise WakeError(NEED_PACKAGE)
    except Exception:
        raise WakeError("No microphone found. Check it in Windows Settings, then try again.")

    def next_block():
        try:
            return blocks.get(timeout=STALL_S)
        except queue.Empty:
            raise WakeError("The microphone sends no sound. Check it in Windows Settings.")

    clips, level = [], Level()
    try:
        for step, line in enumerate(ENROLL_LINES, 1):
            why = ""
            for _ in range(ENROLL_TRIES):
                while not blocks.empty():       # only what is said after the prompt counts
                    level.speech(blocks.get())
                tell({"type": "enroll", "step": step, "of": len(ENROLL_LINES), "say": line,
                      "again": why})
                clip, why = record_line(next_block, level)
                if clip is not None:
                    clips.append(clip)
                    break
            else:
                raise WakeError(f"{why} Nothing was saved. Try again when you're ready.")
    finally:
        try:
            stream.stop()
            stream.close()
        except Exception:
            pass
    tell({"type": "enroll", "step": len(ENROLL_LINES), "of": len(ENROLL_LINES), "say": "",
          "again": ""})
    try:
        model = load_speaker_model()
        vectors = [model.embed(voiced(c)) for c in clips]
        spellings = own_spellings(heard_as(clips[:ENROLL_NAMES]))
    except ImportError:
        raise WakeError(NEED_PACKAGE)
    vector, threshold, own = make_voiceprint(vectors)
    if min(own) < SAME_PERSON:
        raise WakeError("Those lines didn't sound like one person, so nothing was saved. Try again "
                        "somewhere quieter.")
    save_voiceprint(vector, threshold, spellings)


class Ear:
    """The listening thread: blocks in, `on_wake(blocks so far)` at the name, `on_request(audio)` at the end
    of the sentence. Both run on this thread. A request as short as "stop" can already be over
    when the name is recognised, so the sound is always handed on, even if nothing follows."""

    def __init__(self, spotter, busy: Callable[[], bool], on_wake: Callable[[list], bool],
                 on_request: Callable, log_error: Callable[[str], None],
                 on_block: Callable = lambda block: None,
                 on_pause: Callable[[list], str] = lambda blocks: "",
                 on_name: Callable[[], bool] = lambda: False,
                 talking: Callable[[], bool] = lambda: False,
                 on_listen: Callable[[], None] = lambda: None,
                 on_quiet: Callable[[], None] = lambda: None,
                 on_lull: Callable = lambda audio: None,
                 on_clap: Callable[[], bool] | None = None):
        """`on_pause(blocks)`: silence after the name. "request" = it is already complete, "name"
        = only the name was said, "later" = no idea yet, "" = no answer to it. `on_name()` then answers it aloud, and once
        `talking()` is over she listens again (`on_listen`), or gives up (`on_quiet`).
        `on_lull(audio)`: the request may be over, its text can be begun; `on_lull(None)`: it
        went on after all. `on_clap()`: two claps; True = listen for a request."""
        self._on_lull, self._on_clap = on_lull, on_clap
        self._claps = Claps()
        self._lull = False
        self._spotter, self._busy, self._on_block = spotter, busy, on_block
        self._on_pause, self._on_name, self._talking = on_pause, on_name, talking
        self._on_listen, self._on_quiet = on_listen, on_quiet
        self._hold = self._again = False       # _hold: she answers her name; _again: then listens
        self._tail, self._ask_at = 0, PAUSE
        self._on_wake, self._on_request, self._log_error = on_wake, on_request, log_error
        self._q: queue.Queue = queue.Queue(maxsize=100)
        self._halt = threading.Event()
        self._stream = None
        self.mic_ok = self._told = False       # _told: the lost microphone is already logged
        self._level = Level()
        self._ring: collections.deque = collections.deque(maxlen=PREROLL)
        self._request: list | None = None
        self._spoke, self._silent, self._waited, self._quiet = False, 0, 0, HANG
        self._thread = threading.Thread(target=self._run, name="amrit-ear", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def close(self) -> None:
        self._halt.set()
        try:
            self._q.put_nowait(None)      # wake the thread even if the microphone sends nothing
        except queue.Full:
            pass
        self._thread.join(3)

    def _callback(self, indata, frames, t, status) -> None:    # the audio thread
        try:
            self._q.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass

    def _run(self) -> None:
        try:
            while not self._halt.is_set():
                if self._stream is None and not self._open():
                    self._halt.wait(RETRY_S)
                    continue
                try:
                    block = self._q.get(timeout=STALL_S)
                except queue.Empty:          # sleep, or the microphone was unplugged
                    self._shut()
                    self._told = True
                    continue
                if block is None or self._halt.is_set():
                    break
                self.step(block)
        except Exception as e:
            self._log_error(f"wake word: stopped: {type(e).__name__}: {str(e)[:120]}")
        finally:
            self._shut()

    def _open(self) -> bool:
        try:
            if self._told and not self._busy():
                refresh_devices()       # after sleep or unplugging the old device list is stale
            self._stream = open_ear(self._callback)
            self.mic_ok, self._told = True, False
        except Exception as e:
            if not self._told:
                self._log_error(f"wake word: microphone: {type(e).__name__}")
            self._told, self.mic_ok = True, False
        return self.mic_ok

    def _shut(self) -> None:
        stream, self._stream, self.mic_ok = self._stream, None, False
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass

    def _forget(self) -> None:
        self._ring.clear()
        self._request, self._quiet = None, HANG
        self._hold = self._again = False
        self._spotter.reset()

    def follow_up(self) -> None:
        """Listen for the request without the name, once she has stopped talking. Any thread."""
        self._tail, self._hold = ECHO, True

    def step(self, block) -> None:
        if self._hold and not self._resume():
            return
        if self._busy():        # push-to-talk, an answer under way, or Touge is speaking
            if self._ring or self._request is not None:
                self._forget()
                self._claps.reset()
            return
        sound = self._level.speech(block)
        if self._request is not None:
            self._collect(block, sound)
            return
        if self._on_clap is not None and self._claps.feed(block):
            self._forget()
            if self._on_clap():
                self._tail, self._hold = 0, True
                self._resume()
            return
        was_quiet = self._quiet >= HANG
        self._ring.append(block)
        self._quiet = 0 if sound else self._quiet + 1
        if self._quiet >= HANG:
            return              # silence costs almost nothing
        # sound after silence: also replay the moment just before it
        blocks = list(self._ring)[-LEAD:] if was_quiet else [block]
        if any([self._spotter.feed(b) for b in blocks]):
            if self._on_wake(list(self._ring)):
                self._request = list(self._ring)
                self._spoke, self._silent, self._waited = False, 0, 0
                self._ask_at, self._lull = PAUSE, False
            else:
                self._forget()

    def _resume(self) -> bool:
        """She was answering to her name: True once this block may be listened to."""
        if self._talking():
            self._tail = ECHO
            return False
        if not self._busy():
            if self._tail:
                self._tail -= 1
                return False
            self._request = self._request or []       # the name stays, for the voice check
            self._spoke, self._silent, self._waited = False, 0, 0
            self._hold, self._again, self._lull = False, True, False
            self._on_listen()
        else:
            self._forget()              # the talk key was pressed meanwhile
        return True

    def _collect(self, block, sound: bool) -> None:
        self._request.append(block)
        self._on_block(block)
        self._waited += 1
        self._silent = 0 if sound else self._silent + 1
        # the end of the name itself may still ring in the first two blocks
        self._spoke = self._spoke or (sound and self._waited > 2)
        if self._spoke:
            done = self._silent >= END_SILENCE or len(self._request) >= MAX_BLOCKS
            if self._lull and sound:
                self._lull = False
                self._on_lull(None)
            elif not self._lull and self._silent == LULL and not done:
                self._lull = True
                self._on_lull(np.concatenate(self._request))
        else:
            done = self._waited >= WAIT_FOR_SPEECH
            if done and self._again:
                self._forget()
                self._on_quiet()
                return
            if self._waited == self._ask_at and not self._again:
                said = self._on_pause(self._request)
                done = said == "request"
                # sound piled up meanwhile (a model was loading): hear it before talking over it
                if said == "later" or (said == "name" and self._q.qsize() > 3):
                    self._ask_at += 3
                elif said == "name" and self._on_name():
                    self.follow_up()
                    return
        if done:
            audio = np.concatenate(self._request)
            self._forget()
            self._on_request(audio)


# ---- the service -------------------------------------------------------------------

def laptop_locked() -> bool:
    """True when nobody is signed in at the screen: then the name is ignored."""
    if os.name != "nt":
        return False
    from amrit import ui_worker

    try:
        ui_worker.check_unlocked()
        return False
    except ui_worker.Stop:
        return True


class WakeService:
    """Owned by the daemon. Uses the push-to-talk service for text, answer and voice."""

    def __init__(self, cfg, voice, emit: Callable):
        self.cfg, self.voice, self._emit = cfg, voice, emit
        self.ear = None
        self.print: dict | None = None
        self._speaker_model = None
        self._speaker_lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._turn: asyncio.Task | None = None
        self._empty = self._unnamed = False
        self._guess: concurrent.futures.Future | None = None     # (match, text) begun in a pause
        self._pool = concurrent.futures.ThreadPoolExecutor(1, "amrit-guess")
        self._prompted = False          # she already answered to her name in this turn
        self._pending = False           # the ear handed over a request that has not ended yet
        self._watchers: set[asyncio.Queue] = set()
        self._lock = asyncio.Lock()
        self.protect: Callable[[Path], None] = lambda path: None    # owner-only file access

    @property
    def on(self) -> bool:
        return self.ear is not None

    def state(self) -> dict:
        return {"type": "wake", "on": self.on, "mic": bool(self.ear and self.ear.mic_ok),
                "models": models_ready(), "enrolled": voiceprint_path().is_file(),
                "only_my_voice": self.cfg.wake_only_my_voice}

    async def start(self) -> None:
        """At daemon start: only if the user left it on. A problem is logged, never fatal."""
        self._loop = asyncio.get_running_loop()
        if self.cfg.wake_enabled:
            try:
                await self.set(True, by="system", save=False)
            except WakeError as e:
                self._emit("error", f"wake word: {e}", ok=False, trigger="system")

    async def set(self, on: bool, by: str = "you", save: bool = True) -> dict:
        async with self._lock:
            self._loop = asyncio.get_running_loop()
            was = self.on
            await asyncio.to_thread(self._stop_ear)
            if on:
                if not self.cfg.voice_enabled:
                    raise WakeError("Voice is off ([voice] enabled = false)")
                await asyncio.to_thread(self._start_ear)
            if save:
                config.set_flag("wake", "enabled", on)
                self.cfg.wake_enabled = on
            if was != on:
                self._emit("system", 'listening for "Touge"' if on
                           else 'stopped listening for "Touge"', trigger=by,
                           wake="on" if on else "off")
        self._tell(self.state())
        return self.state()

    async def enroll(self, send) -> None:
        """Learn the owner's voice step by step, then listen for good. Audio stays in memory."""
        if self._lock.locked():
            await send({"type": "error", "message": "I'm already doing that."})
            return
        if not models_ready():
            await send({"type": "error", "message": NEED_MODELS})
            return
        loop = asyncio.get_running_loop()
        gone = threading.Event()

        def tell(msg: dict) -> None:       # on the worker thread
            if gone.is_set():
                raise WakeError("stopped")
            asyncio.run_coroutine_threadsafe(send(msg), loop).result(10)

        async with self._lock:
            was_on = self.on
            await asyncio.to_thread(self._stop_ear)
            work = asyncio.ensure_future(asyncio.to_thread(learn_voice, tell))
            try:
                await asyncio.shield(work)
                problem = ""
            except asyncio.CancelledError:
                gone.set()
                raise
            except WakeError as e:
                problem = str(e)
            except Exception as e:
                problem = f"I couldn't learn your voice: {type(e).__name__}"
        if problem:
            if was_on:
                await self.set(True, by="system", save=False)
            await send({"type": "error", "message": problem})
            return
        await asyncio.to_thread(self.protect, voiceprint_path())
        self._emit("system", "learned the owner's voice for hands-free", trigger="you")
        try:
            await send({**await self.set(True), "type": "enrolled"})
        except WakeError as e:
            await send({"type": "error", "message": str(e)})

    def _start_ear(self) -> None:
        if not models_ready():
            raise WakeError(NEED_MODELS)
        self.print = load_voiceprint()
        if self.cfg.wake_only_my_voice and self.print is None:
            raise WakeError(NEED_VOICE)
        try:
            spotter = load_spotter(self.print["spellings"] if self.print else [])
        except ImportError:
            raise WakeError(NEED_PACKAGE)
        except Exception as e:
            raise WakeError(f"The wake word could not start: {type(e).__name__}")
        self.ear = Ear(spotter, self._busy, self._heard_name, self._heard_request,
                       lambda why: self._emit("error", why, ok=False, trigger="voice"),
                       self.voice.heard, self._paused, self._prompt,
                       lambda: ((self._pending or self.voice.speaking)
                                and not self.voice.listening),
                       self._listen_again, self._nothing, self._maybe_over,
                       self._clapped if self.cfg.wake_clap else None)
        self.ear.start()

    def _stop_ear(self) -> None:
        ear, self.ear = self.ear, None
        if ear is not None:
            ear.close()
        with self._speaker_lock:
            self._speaker_model = None

    # ---- on the ear's thread ------------------------------------------------

    def _busy(self) -> bool:
        return self._pending or self.voice.listening or self.voice.speaking

    def _heard_name(self, blocks: list) -> bool:
        if laptop_locked():
            return False
        self._prompted, self._guess = False, None
        self.voice.live.begin(blocks, called=True)
        self._loop.call_soon_threadsafe(self._tell, {"type": "voice", "state": "listening"})
        threading.Thread(target=self._warm, name="amrit-wake-warm", daemon=True).start()
        return True

    def _clapped(self) -> bool:
        """Two claps: listen at once, without a spoken answer. Anybody can clap, so what is said
        next still has to be in the owner's voice."""
        if laptop_locked():
            return False
        self._prompted, self._guess = True, None
        self._emit("system", "two claps: listening", trigger="voice")
        threading.Thread(target=self._warm, name="amrit-wake-warm", daemon=True).start()
        return True

    def _maybe_over(self, audio) -> None:
        """The user paused: check the voice and begin the text now, so it is there when the
        pause turns out to be the end."""
        self._guess = None if audio is None else self._pool.submit(self._guess_text, audio)

    def _guess_text(self, audio) -> tuple:
        score = self._score(audio) if self.cfg.wake_only_my_voice else 1.0
        if self.cfg.wake_only_my_voice and score < self.print["threshold"]:
            return score, None          # no text is ever made of another voice
        return score, self.voice.text_of_clip(audio, "Touge")

    def _paused(self, blocks: list) -> str:
        """Silence after the name: the live words tell whether more than the name was said."""
        text = self.voice.live.text
        if self._prompted:
            return ""
        if not text:                # the model is still loading, or found no words
            return "later"
        if text != "Touge":
            return "request"
        try:        # a stranger gets no answer; a doubtful short clip just waits for the request
            mine = (not self.cfg.wake_only_my_voice
                    or self._score(np.concatenate(blocks)) >= self.print["threshold"] - NAME_SLACK)
        except Exception:
            mine = False
        return "name" if mine else ""

    def _prompt(self) -> bool:
        self._prompted = True
        return self.voice.prompt()

    def _listen_again(self) -> None:
        if not self.voice.live.running:
            self.voice.live.begin()
        self._loop.call_soon_threadsafe(self._tell, {"type": "voice", "state": "listening"})

    def _nothing(self) -> None:
        self.voice.live.end()
        self._loop.call_soon_threadsafe(self._tell, {"type": "voice", "state": "nothing"})

    def _heard_request(self, audio) -> None:
        self._pending = True
        self.voice.live.end()
        self._loop.call_soon_threadsafe(self._begin, audio)

    def warm(self) -> None:
        """Everything a request needs, loaded before there is one."""
        self.voice.live.load()
        if self.cfg.wake_only_my_voice:
            self._speaker()
        self.voice.warm()

    def _warm(self) -> None:
        """Load both models while the user is still talking."""
        try:
            if self.cfg.wake_only_my_voice:
                self._speaker()
            self.voice.warm()
        except Exception:
            pass        # the turn itself reports it

    def _speaker(self):
        with self._speaker_lock:
            if self._speaker_model is None:
                self._speaker_model = load_speaker_model()
            return self._speaker_model

    def free_speaker_model(self) -> None:
        """Called when Whisper is unloaded after idle minutes."""
        with self._speaker_lock:
            self._speaker_model = None

    # ---- the turn ------------------------------------------------------------

    def _begin(self, audio) -> None:
        self._turn = asyncio.ensure_future(self._run_turn(audio))

    async def _run_turn(self, audio) -> None:
        try:
            await self._answer(audio)
        except Exception as e:
            self._emit("error", f"wake word: {type(e).__name__}: {str(e)[:120]}", ok=False,
                       trigger="voice")
            self._tell({"type": "error", "message": "I couldn't do that by voice. Try again."})
        finally:
            self._pending = False

    async def _answer(self, audio) -> None:
        self._tell({"type": "voice", "state": "thinking"})
        guess, self._guess, score, raw = self._guess, None, None, None
        if guess is not None:
            try:
                score, raw = await asyncio.wrap_future(guess)
            except Exception:           # then it is done again below, and that one reports it
                score = raw = None
        if self.cfg.wake_only_my_voice:
            if score is None:
                score = await asyncio.to_thread(self._score, audio)
            if score < self.print["threshold"]:
                self._emit("system", "heard my name in a voice that isn't yours: ignored",
                           trigger="voice", match=round(score, 2))
                self._tell({"type": "voice", "state": "ignored"})
                return

        def text_of(raw: str) -> str:
            rest, named = strip_name(raw, anywhere=True)
            # the spotter guesses generously. Unless Whisper or the live words heard the name as
            # well, this was other talk, and it goes nowhere
            if not (named or self._prompted or sounds_called(self.voice.live.text)):
                self._unnamed = True
                return ""
            return cleanup(rest)

        self._empty = self._unnamed = False
        await self.voice.answer_clip(audio, self._send, text_of, hotwords="Touge", raw=raw)
        if self._unnamed:
            self._emit("system", "thought I heard my name, but it wasn't: ignored", trigger="voice")
            self._tell({"type": "voice", "state": "idle"})
        elif self._empty:
            ear = self.ear
            if ear is not None and not self._prompted and self._prompt():
                ear.follow_up()
            else:
                self._tell({"type": "voice", "state": "nothing"})

    def _score(self, audio) -> float:
        return float(self.print["vector"] @ self._speaker().embed(voiced(audio)))

    # ---- who shows it (the robot) ----------------------------------------------

    def partial(self, text: str) -> None:
        """Live text, from its own thread; also while the talk key is held."""
        if self._loop and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._tell, {"type": "partial", "text": text})

    def level(self, level: float) -> None:
        """How loud the user is, 0 to 1, about 12 times a second while they talk to her."""
        if self._watchers and self._loop and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._tell, {"type": "level", "level": level})

    def speaking(self, on: bool, text: str) -> None:
        if self._loop and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._tell, {
                "type": "voice", "state": "speaking" if on else "quiet", "text": text})

    def _tell(self, msg: dict) -> None:
        for q in self._watchers:
            q.put_nowait(msg)

    async def _send(self, msg: dict) -> None:
        if msg.get("type") == "transcript" and not msg.get("text"):
            self._empty = True          # only the name was said: _answer() goes on from here
            return
        if self._empty:
            return
        if msg.get("type") in ("voice", "transcript", "done", "error"):
            self._tell(msg)

    async def watch(self, send) -> None:
        self._loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue()
        self._watchers.add(q)
        try:
            await send(self.state())
            while True:
                try:
                    msg = await asyncio.wait_for(q.get(), HEARTBEAT_S)
                except asyncio.TimeoutError:
                    msg = {"type": "heartbeat"}
                await send(msg)
        finally:
            self._watchers.discard(q)

    def close(self) -> None:
        if self._turn:
            self._turn.cancel()
        self._pool.shutdown(wait=False, cancel_futures=True)
        self._stop_ear()
