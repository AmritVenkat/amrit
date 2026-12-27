"""Hands-free voice. The microphone, the spotter and the voice model are always faked."""

import asyncio
import hashlib
import io
import re
import tarfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from amrit import chat_actions, cli_robot, client, config, live, wake
from amrit.daemon import Daemon
from amrit.remote import REMOTE_ALLOWED
from tests.test_voice_service import fakes, run  # noqa: F401  (fixture)

LOUD = np.full(wake.BLOCK, 0.2, "float32")
SOFT = np.full(wake.BLOCK, 0.0005, "float32")
NAME = np.full(wake.BLOCK, 0.3, "float32")      # the fake spotter hears the name in this
ME, OTHER = np.array([1.0, 0.0], "float32"), np.array([0.0, 1.0], "float32")


class FakeSpotter:
    def __init__(self):
        self.fed = self.resets = 0

    def feed(self, block):
        self.fed += 1
        return bool(abs(block[0] - 0.3) < 1e-6)

    def reset(self):
        self.resets += 1


def ear(**kw):
    got = SimpleNamespace(wakes=0, requests=[], errors=[], busy=False, allow=True)

    def on_wake(blocks):
        assert blocks
        got.wakes += 1
        return got.allow

    e = wake.Ear(FakeSpotter(), lambda: got.busy, on_wake, got.requests.append, got.errors.append)
    return e, got


def feed(e, *blocks):
    for b, n in blocks:
        for _ in range(n):
            e.step(b)


# ---- the ear -----------------------------------------------------------------

def test_name_then_request_ends_after_a_pause():
    e, got = ear()
    feed(e, (SOFT, 30), (NAME, 1), (LOUD, 10), (SOFT, wake.END_SILENCE - 1))
    assert got.wakes == 1 and got.requests == []
    feed(e, (SOFT, 1))
    assert len(got.requests) == 1
    audio = got.requests[0]
    assert wake.loudness(audio) > 0.05 and np.isclose(audio, 0.3).sum() == wake.BLOCK
    feed(e, (SOFT, 20), (NAME, 1))      # ready again
    assert got.wakes == 2


def test_a_command_already_over_when_the_name_is_recognised_is_kept():
    e, got = ear()
    feed(e, (SOFT, 30), (NAME, 1), (SOFT, wake.WAIT_FOR_SPEECH))
    assert len(got.requests) == 1


def test_a_request_is_cut_at_the_limit():
    e, got = ear()
    feed(e, (SOFT, 30), (NAME, 1), (LOUD, wake.MAX_BLOCKS + 5))
    assert len(got.requests) == 1 and len(got.requests[0]) == wake.MAX_BLOCKS * wake.BLOCK


def test_silence_is_not_searched_and_no_sound_is_kept():
    e, got = ear()
    feed(e, (SOFT, 500))
    assert e._spotter.fed == 0 and len(e._ring) == wake.PREROLL


def test_busy_drops_everything_even_mid_request():
    e, got = ear()
    feed(e, (SOFT, 30), (NAME, 1), (LOUD, 3))
    got.busy = True
    feed(e, (NAME, 3))
    assert not e._ring and e._request is None
    got.busy = False
    feed(e, (SOFT, 50))
    assert got.requests == [] and got.wakes == 1


def test_a_locked_laptop_ignores_the_name():
    e, got = ear()
    got.allow = False
    feed(e, (SOFT, 30), (NAME, 1), (LOUD, 5), (SOFT, 40))
    assert got.requests == []


def test_microphone_is_reopened_when_it_goes_quiet(monkeypatch):
    opened, closed = [], []

    def open_ear(cb):
        opened.append(cb)
        return SimpleNamespace(stop=lambda: None, close=lambda: closed.append(1))

    monkeypatch.setattr(wake, "open_ear", open_ear)
    monkeypatch.setattr(wake, "STALL_S", 0.03)
    e, got = ear()
    e.start()
    deadline = time.time() + 5
    while len(opened) < 3 and time.time() < deadline:
        time.sleep(0.01)
    e.close()
    assert len(opened) >= 3 and len(closed) == len(opened) and not e.mic_ok
    assert not e._thread.is_alive()


def test_bluetooth_headset_is_not_held_open():
    devs = [{"name": "Headset (Buds Hands-Free)", "max_input_channels": 1, "hostapi": 0},
            {"name": "Speakers", "max_input_channels": 0, "hostapi": 0},
            {"name": "Microphone Array (Intel)", "max_input_channels": 2, "hostapi": 0}]
    assert wake.pick_mic(devs, 0) == 2 and wake.pick_mic(devs, 2) == 2
    assert wake.pick_mic(devs[:2], 0) == 0 and wake.pick_mic(devs, -1) is None


# ---- words and voices -----------------------------------------------------------

@pytest.mark.parametrize("raw,rest,there", [
    ("Akshaya, what time is it?", "what time is it?", True),
    ("Hey Akshaya play a song", "play a song", True),
    ("Xia, what time is it?", "what time is it?", True),
    ("Ok Shaya, stop.", "stop.", True),
    ("Akshaya.", "", True),
    ("What time is it?", "What time is it?", False),
    ("Open my downloads", "Open my downloads", False),
    ("Ask Asha about it", "Ask Asha about it", False),
    ("", "", False),
])
def test_strip_name(raw, rest, there):
    assert wake.strip_name(raw) == (rest, there)


def test_talk_from_just_before_the_name_is_dropped():
    said = "The arithmetic mean. Akshaya, play some music."
    assert wake.strip_name(said, anywhere=True) == ("play some music.", True)
    assert wake.strip_name(said) == (said, False)       # talk key: every word is meant
    assert live.tidy("MEAN ORTH OXIA PLAY A", called=True) == "Akshaya, play a"
    assert wake.strip_name("Actually, stop.", anywhere=True) == ("stop.", True)
    assert wake.strip_name("What is it, actually?", anywhere=True)[1] is False


def test_own_spellings_leave_out_common_words():
    heard = ["▁AND ▁ACTUALLY ▁A H", "▁AND ▁O X IA ▁AND", "▁A U X IA", "▁THE", "", "▁O X IA"]
    assert wake.own_spellings(heard) == ["▁O X IA", "▁A U X IA"]


def test_voiceprint_threshold_and_file():
    vecs = [np.array(v, "float32") / np.linalg.norm(v) for v in ([1, .1, 0], [1, 0, .1], [1, .1, .1])]
    mean, thr, own = wake.make_voiceprint(vecs)
    assert min(own) > 0.9 and thr == wake.MATCH_MAX and np.isclose(np.linalg.norm(mean), 1)
    config.ensure_home()
    assert wake.load_voiceprint() is None
    wake.save_voiceprint(mean, thr, ["▁O X IA"])
    got = wake.load_voiceprint()
    assert np.allclose(got["vector"], mean, atol=1e-5) and got["spellings"] == ["▁O X IA"]
    wake.voiceprint_path().write_text('{"vector": "x"}', encoding="utf-8")
    assert wake.load_voiceprint() is None


# ---- in the daemon ---------------------------------------------------------------

class Voice:
    def __init__(self):
        self.who = ME

    def embed(self, audio):
        return self.who


class Recognizer:
    """Hears one more word with every block of sound."""

    WORDS = "AND OXIA WHAT IS THE PLAN".split()

    def __init__(self):
        self.loads, self.error = 0, None

    def load(self):
        self.loads += 1
        if self.error:
            raise self.error
        return self

    def create_stream(self):
        s = SimpleNamespace(n=0)
        s.accept_waveform = lambda rate, block: setattr(s, "n", s.n + (wake.loudness(block) > 0.01))
        return s

    def is_ready(self, s):
        return False

    def get_result(self, s):
        return " ".join(self.WORDS[:s.n])


@pytest.fixture
def hands(fakes, monkeypatch):  # noqa: F811
    config.ensure_home()
    wake.save_voiceprint(ME, 0.5, [])
    fakes.whisper.words = []
    real = fakes.whisper.transcribe

    def transcribe(audio, **kw):
        fakes.whisper.words.append(kw.pop("hotwords", None))
        return real(audio, **kw)

    fakes.whisper.transcribe = transcribe
    fakes.whisper.text = "Akshaya, what is the plan?"
    f = SimpleNamespace(voice=Voice(), cb=None, opened=0, closed=0, spotter=FakeSpotter(),
                        extra=None, fakes=fakes)

    def open_ear(cb):
        f.cb, f.opened = cb, f.opened + 1
        return SimpleNamespace(stop=lambda: None, close=lambda: setattr(f, "closed", f.closed + 1))

    def spotter(extra):
        f.extra = extra
        return f.spotter

    monkeypatch.setattr(wake, "open_ear", open_ear)
    monkeypatch.setattr(wake, "load_spotter", spotter)
    f.rec = Recognizer()
    monkeypatch.setattr(live, "load_recognizer", f.rec.load)
    monkeypatch.setattr(wake, "load_speaker_model", lambda: f.voice)
    monkeypatch.setattr(wake, "models_ready", lambda: True)
    return f


async def say(f, *blocks):
    for _ in range(200):
        if f.cb:
            break
        await asyncio.sleep(0.01)
    for b, n in blocks:
        for _ in range(n):
            f.cb(b.reshape(-1, 1), len(b), None, None)
            await asyncio.sleep(0)


ASK = ((SOFT, 20), (NAME, 1), (LOUD, 8), (SOFT, 15))


async def follow(until, seen):
    async for m in client.stream("wake_watch"):
        seen.append(m)
        if m.get("state") in until or m["type"] in until:
            return


async def one_turn(f, *blocks, until=("done",)):
    seen = []
    task = asyncio.create_task(follow(until, seen))
    while not seen:
        await asyncio.sleep(0.01)
    await say(f, *blocks)
    await asyncio.wait_for(task, 10)
    return seen


def test_off_by_default_and_the_microphone_stays_closed(hands):
    async def fn(d):
        assert (await client.call("wake_state"))["on"] is False
        assert hands.opened == 0 and "Hands-free: off" in d.about_state()

    run(hands.fakes, fn)


def test_my_voice_gets_an_answer(hands):
    async def fn(d):
        assert (await client.call("wake_set", {"on": True}))["on"] is True
        assert config.load().wake_enabled
        seen = await one_turn(hands, *ASK)
        states = [m.get("state") or m["type"] for m in seen if m["type"] != "partial"]
        assert states[0] == "wake" and states[1:3] == ["listening", "thinking"]
        assert next(m for m in seen if m["type"] == "transcript")["text"] == "What is the plan?"
        assert "chunk" not in states and states[-1] == "done"
        assert hands.fakes.whisper.words == ["Akshaya"]
        assert hands.fakes.speaker.said
        inputs = d.log.query(limit=50)
        assert [e["trigger"] for e in inputs if e["type"] == "user_input"] == ["voice"]
        assert not list(config.home().rglob("*.wav"))

    run(hands.fakes, fn)


def test_words_show_while_speaking_then_the_better_text(hands):
    async def fn(d):
        await client.call("wake_set", {"on": True})
        seen = await one_turn(hands, *ASK)
        kinds = [m["type"] for m in seen]
        shown = [m["text"] for m in seen if m["type"] == "partial"]
        assert shown[0] == "Akshaya" and "Akshaya, what is the" in shown
        assert max(i for i, k in enumerate(kinds) if k == "partial") < kinds.index("transcript")
        logged = " ".join(e["summary"] for e in d.log.query(limit=100))
        assert "Akshaya, what is the" not in logged     # rough text is only shown

    run(hands.fakes, fn)


def test_words_show_while_the_key_is_held(hands, monkeypatch):
    def open_mic(cb):
        for _ in range(6):
            cb(LOUD.reshape(-1, 1), len(LOUD), None, None)
        return SimpleNamespace(stop=lambda: None, close=lambda: None)

    monkeypatch.setattr("amrit.voice_service.open_mic", open_mic)

    async def fn(d):
        seen = []
        task = asyncio.create_task(follow(("partial",), seen))
        while not seen:
            await asyncio.sleep(0.01)
        await client.call("voice_start")
        await asyncio.wait_for(task, 5)
        assert seen[-1]["text"].startswith("Akshaya")
        await client.call("voice_cancel")
        assert d.voice.live._q is None

    run(hands.fakes, fn)


def test_a_turn_works_without_live_text(hands):
    hands.rec.error = RuntimeError("broken")

    async def fn(d):
        await client.call("wake_set", {"on": True})
        seen = await one_turn(hands, *ASK)
        assert seen[-1]["type"] == "done" and not any(m["type"] == "partial" for m in seen)

    run(hands.fakes, fn)


@pytest.mark.parametrize("raw,shown", [
    ("AND OXIA PLAY A SONG", "Akshaya, play a song"), ("AND", ""), ("", ""),
    ("OXIA", "Akshaya"), ("ACTUALLY I MEAN IT", "Actually I mean it"),
    ("ANDROID IS OPEN", "Android is open"),
])
def test_tidy(raw, shown):
    assert live.tidy(raw) == shown


def test_another_voice_is_ignored_before_any_text_is_made(hands):
    hands.voice.who = OTHER

    async def fn(d):
        await client.call("wake_set", {"on": True})
        seen = await one_turn(hands, *ASK, until=("ignored",))
        assert not any(m["type"] == "transcript" for m in seen)
        assert not hands.fakes.whisper.samples and not hands.fakes.model.seen
        assert any("isn't yours" in e["summary"] for e in d.log.query(limit=20))

    run(hands.fakes, fn)


def test_only_the_name_asks_nothing(hands):
    hands.fakes.whisper.text = "Akshaya."

    async def fn(d):
        await client.call("wake_set", {"on": True})
        await one_turn(hands, *ASK, until=("nothing",))
        assert not hands.fakes.model.seen

    run(hands.fakes, fn)


def test_ignored_while_akshaya_speaks_or_the_key_is_held(hands):
    async def fn(d):
        await client.call("wake_set", {"on": True})
        assert not d.wake._busy()
        d.voice._speaker = SimpleNamespace(speaking=True, stop=lambda: None, close=lambda: None)
        assert d.wake._busy()
        d.voice._speaker = None
        await client.call("voice_start")
        assert d.wake._busy()
        await client.call("voice_cancel")
        assert not d.wake._busy()

    run(hands.fakes, fn)


def test_switching_off_closes_the_microphone_and_is_remembered(hands):
    async def fn(d):
        await client.call("wake_set", {"on": True})
        while not hands.cb:
            await asyncio.sleep(0.01)
        hands.cb(SOFT.reshape(-1, 1), len(SOFT), None, None)
        assert (await client.call("wake_set", {"on": False}))["on"] is False
        assert hands.closed == hands.opened == 1 and not config.load().wake_enabled
        assert not any(t.name == "amrit-ear" for t in threading.enumerate())

    run(hands.fakes, fn)


def test_left_on_it_starts_with_the_daemon(hands):
    async def fn(d):
        for _ in range(200):
            if d.wake.on:
                break
            await asyncio.sleep(0.01)
        assert d.wake.on

    run(hands.fakes, fn, wake_enabled=True)


@pytest.mark.parametrize("ready,enrolled,says", [(False, True, "wake setup"), (True, False, "wake enroll")])
def test_says_what_is_missing(hands, monkeypatch, ready, enrolled, says):
    monkeypatch.setattr(wake, "models_ready", lambda: ready)
    if not enrolled:
        wake.voiceprint_path().unlink()

    async def fn(d):
        r = await client.call("wake_set", {"on": True})
        assert r["type"] == "error" and says in r["message"] and not d.wake.on
        assert not config.load().wake_enabled and hands.opened == 0

    run(hands.fakes, fn)


def test_local_protocol_only():
    methods = {"wake_state", "wake_set", "wake_watch"}
    assert all(hasattr(Daemon, f"_m_{m}") for m in methods) and not methods & REMOTE_ALLOWED
    for path in ("amrit/robot/panel.py", "desktop/src/main.rs"):
        assert "wake_" not in (Path(__file__).parents[1] / path).read_text(encoding="utf-8")


def test_chat_switch_phone_can_only_turn_it_off(hands):
    said = chat_actions.validate({"action": "wake_listen", "args": {}}, "stop listening for your name")
    assert said == ("wake_listen", {"on": False}) and chat_actions.looks_like_action("stop listening")
    assert chat_actions.validate({"action": "wake_listen"}, "turn on the lights") is None

    async def fn(d):
        r = await d.chat_action("wake_listen", {"on": True}, "phone")
        assert not r["ok"] and not d.wake.on
        assert (await d.chat_action("wake_listen", {"on": True}, "you"))["ok"] and d.wake.on
        assert (await d.chat_action("wake_listen", {"on": False}, "phone"))["ok"] and not d.wake.on

    run(hands.fakes, fn)


# ---- files and the enrolment command ------------------------------------------------

def test_a_download_that_does_not_match_is_refused(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_bytes(b"x")
    b.write_bytes(b"y")
    with pytest.raises(wake.WakeError):
        wake.install_models(a, b)
    assert not wake.models_ready()


def test_install_reads_only_the_named_files(tmp_path, monkeypatch):
    kws, spk = tmp_path / "k.tar.bz2", tmp_path / "s.onnx"
    with tarfile.open(kws, "w:bz2") as tar:
        for n in [f"{wake._KWS}/{m}" for m in wake.KWS_FILES.values()] + ["../evil.txt"]:
            info = tarfile.TarInfo(n)
            info.size = 1
            tar.addfile(info, io.BytesIO(b"z"))
    spk.write_bytes(b"s")
    monkeypatch.setattr(wake, "KWS_SHA", hashlib.sha256(kws.read_bytes()).hexdigest())
    monkeypatch.setattr(wake, "SPEAKER_SHA", hashlib.sha256(b"s").hexdigest())
    wake.install_models(kws, spk)
    assert wake.models_ready() and not list(config.home().rglob("evil*"))


@pytest.mark.parametrize("level,vectors,ok", [(0.2, [ME], True), (0.001, [ME], False),
                                             (0.2, [ME, -ME], False)])
def test_enroll(monkeypatch, level, vectors, ok):
    config.ensure_home()
    turn = iter(vectors * 8)
    monkeypatch.setattr(wake, "models_ready", lambda: True)
    monkeypatch.setattr(wake, "load_speaker_model",
                        lambda: SimpleNamespace(embed=lambda a: next(turn)))
    monkeypatch.setattr(wake, "heard_as", lambda clips: ["▁O X IA"] * len(clips))
    monkeypatch.setattr(cli_robot, "_record", lambda s: np.full(int(16000 * s), level, "float32"))
    monkeypatch.setattr(cli_robot.console, "input", lambda *_: "")
    monkeypatch.setattr("amrit.daemon._owner_only", lambda p: None)
    assert cli_robot.wake_cmd("enroll") == (0 if ok else 1)
    got = wake.load_voiceprint()
    assert (got["spellings"] == ["▁O X IA"]) if ok else got is None
