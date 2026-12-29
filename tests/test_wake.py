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

from amrit import callname, chat_actions, cli_robot, client, config, live, wake
from amrit.daemon import Daemon
from amrit.remote import REMOTE_ALLOWED
from amrit.voice_service import PROMPTS
from tests.test_voice_service import fakes, run  # noqa: F401  (fixture)

LOUD = np.full(wake.BLOCK, 0.2, "float32")
SOFT = np.full(wake.BLOCK, 0.0005, "float32")
CLAP = np.full(wake.BLOCK, 0.9, "float32")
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


def name_only(said="name", answers=True):
    """An ear whose owner says only the name; `talk` is Touge's own voice."""
    got = SimpleNamespace(requests=[], asked=0, talk=False, key=False, listens=0, quiet=0, paused=0)

    def on_pause(blocks):
        got.paused += 1
        return said

    def on_name():
        got.asked += 1
        got.talk = answers
        return answers

    e = wake.Ear(FakeSpotter(), lambda: got.talk or got.key, lambda b: True, got.requests.append,
                 lambda why: None, on_pause=on_pause, on_name=on_name,
                 talking=lambda: got.talk and not got.key,
                 on_listen=lambda: setattr(got, "listens", got.listens + 1),
                 on_quiet=lambda: setattr(got, "quiet", got.quiet + 1))
    feed(e, (SOFT, 30), (NAME, 1), (SOFT, wake.PAUSE))
    return e, got


def test_only_the_name_is_answered_and_then_she_listens():
    e, got = name_only()
    assert got.asked == 1 and not got.requests
    feed(e, (LOUD, 9))              # her own "Yes?" in the microphone is never kept
    got.talk = False
    feed(e, (LOUD, wake.ECHO), (SOFT, 3), (LOUD, 10), (SOFT, wake.END_SILENCE))
    assert got.listens == 1 and got.asked == 1 and len(got.requests) == 1
    audio = got.requests[0]
    assert np.isclose(audio, 0.2).sum() == 10 * wake.BLOCK and np.isclose(audio, 0.3).any()


def test_after_yes_nothing_more_is_said():
    e, got = name_only()
    got.talk = False
    feed(e, (SOFT, wake.ECHO + wake.WAIT_FOR_SPEECH))
    assert got.quiet == 1 and not got.requests and got.asked == 1
    feed(e, (NAME, 1))              # and she can be called again
    assert e._request is not None


def test_the_talk_key_wins_over_her_yes():
    e, got = name_only()
    got.key = True
    feed(e, (LOUD, 5))
    got.key = got.talk = False
    feed(e, (SOFT, 60))
    assert not got.requests and not got.listens and not got.quiet


def test_a_short_command_is_handed_on_without_the_long_wait():
    e, got = name_only(said="request")
    assert len(got.requests) == 1 and not got.asked


def test_unsure_what_was_said_waits_as_before():
    e, got = name_only(said="")
    assert not got.requests and got.paused == 1
    feed(e, (SOFT, wake.WAIT_FOR_SPEECH - wake.PAUSE))
    assert len(got.requests) == 1 and got.paused == 1


def test_her_yes_waits_until_the_words_are_known():
    e, got = name_only(said="later")
    feed(e, (SOFT, 6))
    assert got.paused == 3 and not got.asked and not got.requests
    e._on_pause = lambda blocks: "name"
    feed(e, (SOFT, 3))
    assert got.asked == 1


def test_the_text_is_begun_in_the_pause_and_dropped_if_the_user_goes_on():
    lulls = []
    e, got = ear()
    e._on_lull = lulls.append
    feed(e, (SOFT, 30), (NAME, 1), (LOUD, 10), (SOFT, wake.LULL))
    assert len(lulls) == 1 and np.isclose(lulls[0], 0.2).sum() == 10 * wake.BLOCK
    feed(e, (LOUD, 2), (SOFT, wake.END_SILENCE))
    assert lulls[1] is None and len(lulls) == 3 and len(got.requests) == 1
    assert np.isclose(lulls[2], 0.2).sum() == 12 * wake.BLOCK


def test_two_claps_open_the_ear_for_a_request():
    calls = []
    e, got = ear()
    e._on_clap = lambda: calls.append(1) or True
    e._claps = SimpleNamespace(feed=lambda b: b is CLAP, reset=lambda: None)
    feed(e, (SOFT, 30), (CLAP, 1), (LOUD, 10), (SOFT, wake.END_SILENCE))
    assert calls == [1] and got.wakes == 0 and len(got.requests) == 1
    got.busy = True                 # she speaks, or the key is held
    feed(e, (CLAP, 1))
    assert calls == [1]


@pytest.mark.parametrize("text,called", [
    ("Touge, play", True), ("Tolget place a song", True), ("To gay what time", True),
    ("Hey tokay what time is it", True), ("To get play a song", True), ("Togging", True),
    ("Can I have it", False), ("What time is it", False), ("Today is good", False),
    ("Together we can", False), ("To go home", False), ("Two games", False), ("Toggle it", False),
    ("So permit me", False), ("", False),
])
def test_rough_words_that_can_be_the_name(text, called):
    assert wake.sounds_called(text) is called


def test_bad_spellings_from_an_early_recording_are_not_listened_for(monkeypatch):
    seen = []
    monkeypatch.setattr(wake, "usable_spellings", lambda s: seen.extend(s) or (_ for _ in ()).throw(OSError()))
    with pytest.raises(OSError):
        wake.Spotter(["▁CAN ▁I", "▁CHA N CE", "▁TO ▁GET", "▁O X IA", "▁TO K E Y"])
    assert seen == [*callname.NAMES["touge"].spellings, "▁TO K E Y"]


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
    ("Touge, what time is it?", "what time is it?", True),
    ("Hey Touge play a song", "play a song", True),
    ("Toge, what time is it?", "what time is it?", True),
    ("Ok to gay, stop.", "stop.", True),
    ("To get, play a song.", "play a song.", True), ("To get.", "", True),
    ("Hey tokay what is on", "what is on", True),
    ("Touge.", "", True),
    ("What time is it?", "What time is it?", False),
    ("Open my downloads", "Open my downloads", False),
    ("To get marks I need notes", "To get marks I need notes", False),
    ("Together, we can", "Together, we can", False), ("Today, please", "Today, please", False),
    ("Add tokens", "Add tokens", False), ("Ask Asha about it", "Ask Asha about it", False),
    ("", "", False),
])
def test_strip_name(raw, rest, there):
    assert wake.strip_name(raw) == (rest, there)


def test_talk_from_just_before_the_name_is_dropped():
    said = "The arithmetic mean. Touge, play some music."
    assert wake.strip_name(said, anywhere=True) == ("play some music.", True)
    assert wake.strip_name(said) == (said, False)       # talk key: every word is meant
    assert live.tidy("MEAN ORTH TO GAY PLAY A", called=True) == "Touge, play a"
    assert wake.strip_name("I have to get, um, milk", anywhere=True)[1] is False


def test_own_spellings_leave_out_common_words():
    heard = ["▁AND ▁TO ▁GET", "▁AND ▁TO E ▁GA Y ▁AND", "▁TO L GE T", "▁THE", "", "▁TO E ▁GA Y",
             "▁TO DAY", "▁TO GE THER", "▁O X IA"]
    assert wake.own_spellings(heard) == ["▁TO E ▁GA Y", "▁TO L GE T"]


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

    WORDS = "AND TOGAY WHAT IS THE PLAN".split()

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
    fakes.whisper.text = "Touge, what is the plan?"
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
            await asyncio.sleep(0.01)     # real sound is 100 ms a block: the threads keep up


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
        states = [m.get("state") or m["type"] for m in seen if m["type"] not in ("partial", "level")]
        assert states[0] == "wake" and states[1:3] == ["listening", "thinking"]
        assert next(m for m in seen if m["type"] == "transcript")["text"] == "What is the plan?"
        assert "chunk" not in states and states[-1] == "done"
        assert hands.fakes.whisper.words == ["Touge"]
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
        assert shown[0] == "Touge" and "Touge, what is the" in shown
        assert max(i for i, k in enumerate(kinds) if k == "partial") < kinds.index("transcript")
        logged = " ".join(e["summary"] for e in d.log.query(limit=100))
        assert "Touge, what is the" not in logged     # rough text is only shown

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
        assert seen[-1]["text"].startswith("Touge")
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
    ("AND TO GAY PLAY A SONG", "Touge, play a song"), ("AND", ""), ("", ""),
    ("TOKAY", "Touge"), ("TODAY I MEAN IT", "Today I mean it"),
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
    hands.fakes.whisper.text = "Touge."

    async def fn(d):
        await client.call("wake_set", {"on": True})
        seen = await one_turn(hands, *ASK, (SOFT, wake.WAIT_FOR_SPEECH + 30), until=("nothing",))
        states = [m["state"] for m in seen if m["type"] == "voice"]
        assert states == ["listening", "thinking", "listening", "nothing"]
        assert len(hands.fakes.speaker.said) == 1 and hands.fakes.speaker.said[0] in PROMPTS
        assert not hands.fakes.model.seen

    run(hands.fakes, fn)


CALL = ((SOFT, 20), (NAME, 2), (SOFT, 40))       # "Touge." and then she is waited for


def test_calling_her_gets_a_yes_and_then_the_request_is_answered(hands):
    hands.fakes.whisper.text = "What is the plan?"

    async def fn(d):
        await client.call("wake_set", {"on": True})
        seen = await one_turn(hands, *CALL, (LOUD, 10), (SOFT, 15))
        assert hands.fakes.speaker.said[0] in PROMPTS and len(hands.fakes.speaker.said) == 2
        assert len(hands.fakes.whisper.samples) == 1        # the name itself never needed Whisper
        assert [m["text"] for m in seen if m["type"] == "transcript"] == ["What is the plan?"]

    run(hands.fakes, fn)


def test_talk_without_the_name_goes_nowhere(hands):
    hands.fakes.whisper.text = "Can I have the plan?"
    hands.rec.WORDS = "AND CAN I HAVE THE PLAN".split()

    async def fn(d):
        await client.call("wake_set", {"on": True})
        await one_turn(hands, *ASK, until=("idle",))
        assert not hands.fakes.model.seen and not hands.fakes.speaker.said
        logged = [e["summary"] for e in d.log.query(limit=30)]
        assert any("it wasn't" in s for s in logged) and not any("plan" in s for s in logged)

    run(hands.fakes, fn)


def test_the_text_made_in_the_pause_is_used_once(hands):
    async def fn(d):
        await client.call("wake_set", {"on": True})
        await one_turn(hands, *ASK)
        assert len(hands.fakes.whisper.samples) == 1 and len(hands.fakes.model.seen) == 1
        # it was begun before the end: the last blocks of silence are not in it
        assert hands.fakes.whisper.samples[0] < (wake.PREROLL + 8 + wake.END_SILENCE) * wake.BLOCK

    run(hands.fakes, fn)


def test_two_claps_then_only_my_voice_is_answered(hands):
    hands.fakes.whisper.text = "What is the plan?"

    async def fn(d):
        await client.call("wake_set", {"on": True})
        d.wake.ear._claps = SimpleNamespace(feed=lambda b: b[0] > 0.8, reset=lambda: None)
        await one_turn(hands, (SOFT, 20), (CLAP, 1), (LOUD, 8), (SOFT, 15))
        assert len(hands.fakes.model.seen) == 1 and hands.fakes.speaker.said[0] not in PROMPTS
        hands.voice.who = OTHER
        d.voice._speaker.speaking = False
        await one_turn(hands, (SOFT, 20), (CLAP, 1), (LOUD, 8), (SOFT, 15), until=("ignored",))
        assert len(hands.fakes.model.seen) == 1 and len(hands.fakes.whisper.samples) == 1

    run(hands.fakes, fn)


def test_models_stay_ready_only_with_memory_to_spare(hands, monkeypatch):
    free = [8.0]
    monkeypatch.setattr("amrit.voice_service.free_gb", lambda: free[0])

    async def fn(d):
        await d.voice.look_after_model()
        assert d.voice._model is None               # hands-free is off
        await client.call("wake_set", {"on": True})
        free[0] = 2.0
        await d.voice.look_after_model()
        assert d.voice._model is None               # too tight to load
        free[0] = 8.0
        await d.voice.look_after_model()
        assert d.voice._model is not None and hands.rec.loads == 1
        d.voice.clock = lambda: time.monotonic() + 99999
        free[0] = 2.0
        await d.voice.look_after_model()
        assert d.voice._model is not None           # staying needs less room than loading
        free[0] = 1.0
        await d.voice.look_after_model()
        assert d.voice._model is None               # other programs need it

    run(hands.fakes, fn)


def test_a_stranger_calling_her_hears_nothing(hands):
    hands.voice.who = OTHER

    async def fn(d):
        await client.call("wake_set", {"on": True})
        await one_turn(hands, *CALL, (SOFT, 20), until=("ignored",))
        assert not hands.fakes.speaker.said and not hands.fakes.whisper.samples

    run(hands.fakes, fn)


def test_a_yes_does_not_let_a_doubtful_voice_ask(hands):
    """0.4 is enough for "Yes?" to the bare name (limit 0.5), never for the request."""
    hands.voice.who = np.array([0.4, 0.9165], "float32")

    async def fn(d):
        await client.call("wake_set", {"on": True})
        await one_turn(hands, *CALL, (LOUD, 10), (SOFT, 15), until=("ignored",))
        for _ in range(200):                          # "Yes?" is said beside the turn, not in it
            if hands.fakes.speaker.said:
                break
            await asyncio.sleep(0.01)
        assert len(hands.fakes.speaker.said) == 1
        assert not hands.fakes.whisper.samples and not hands.fakes.model.seen

    run(hands.fakes, fn)


def test_no_spoken_yes_when_speaking_is_off(hands):
    async def fn(d):
        d.cfg.voice_speak = False
        await client.call("wake_set", {"on": True})
        seen = await one_turn(hands, *CALL, (LOUD, 8), (SOFT, 15))
        assert not hands.fakes.speaker.said and seen[-1]["type"] == "done"

    run(hands.fakes, fn)


def test_the_animation_hears_how_loud_i_am_and_when_she_speaks(hands):
    async def fn(d):
        await client.call("wake_set", {"on": True})
        seen = await one_turn(hands, *ASK)
        levels = [m["level"] for m in seen if m["type"] == "level"]
        assert levels and all(0 <= v <= 1 for v in levels) and max(levels) > 0.8 and min(levels) < 0.2
        seen.clear()
        task = asyncio.create_task(follow(("quiet",), seen))
        while not seen:
            await asyncio.sleep(0.01)
        d.voice._speaker.on_change(True, "Hello.")
        d.voice._speaker.on_change(False, "")
        await asyncio.wait_for(task, 5)
        assert {"type": "voice", "state": "speaking", "text": "Hello."} in seen

    run(hands.fakes, fn)


def test_ignored_while_touge_speaks_or_the_key_is_held(hands):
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


@pytest.mark.parametrize("ready,enrolled,says", [(False, True, "wake setup"), (True, False, "Teach my voice")])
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
    methods = {"wake_state", "wake_set", "wake_watch", "wake_enroll"}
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


# ---- learning the owner's voice -----------------------------------------------------

def blocks_of(*parts):
    seq = [b for b, n in parts for _ in range(n)]
    return lambda: seq.pop(0) if seq else SOFT


def test_record_line():
    level = wake.Level()
    clip, why = wake.record_line(blocks_of((SOFT, 10), (LOUD, 6), (SOFT, 9)), level)
    assert why == "" and len(clip) == (wake.LEAD + 5 + wake.ENROLL_END) * wake.BLOCK
    assert wake.record_line(blocks_of(), wake.Level()) == (None, "I didn't hear anything.")
    faint = np.full(wake.BLOCK, 0.01, "float32")
    assert "quiet" in wake.record_line(blocks_of((SOFT, 10), (faint, 6), (SOFT, 9)), wake.Level())[1]
    assert "loud" in wake.record_line(
        blocks_of((SOFT, 10), (np.ones(wake.BLOCK, "float32"), 6), (SOFT, 9)), wake.Level())[1]


@pytest.fixture
def teach(hands, monkeypatch):
    """A microphone that hears the user say each line when it is asked for."""
    wake.voiceprint_path().unlink()
    hands.vectors, hands.level, hands.live_mic = [ME], 0.2, False
    turn = iter(range(1000))
    monkeypatch.setattr(wake, "load_speaker_model", lambda: SimpleNamespace(
        embed=lambda a: hands.vectors[next(turn) % len(hands.vectors)]))
    monkeypatch.setattr(wake, "heard_as", lambda clips: ["▁AND ▁TO E ▁GA Y"] * len(clips))
    real_open = wake.open_ear

    def open_ear(cb):
        if hands.live_mic:
            return real_open(cb)
        halt = threading.Event()

        def talk():
            loud = np.full((wake.BLOCK, 1), hands.level, "float32")
            while not halt.is_set():
                for b, n in ((SOFT.reshape(-1, 1), 10), (loud, 5)):
                    for _ in range(n):
                        cb(b, wake.BLOCK, None, None)
                halt.wait(0.01)

        threading.Thread(target=talk, daemon=True).start()
        return SimpleNamespace(stop=halt.set, close=lambda: setattr(hands, "closed", hands.closed + 1))

    monkeypatch.setattr(wake, "open_ear", open_ear)
    monkeypatch.setattr("amrit.daemon._owner_only", lambda p: None)
    return hands


async def lessons():
    return [m async for m in client.stream("wake_enroll")]


def test_teaching_the_voice_switches_hands_free_on_for_good(teach):
    async def fn(d):
        said = await lessons()
        assert said[-1]["type"] == "enrolled" and said[-1]["on"] and d.wake.on
        # by step: the fake microphone can be caught mid-word, and then a line is asked for again
        asked = {m["step"]: m["say"] for m in said if m["type"] == "enroll" and m["say"]}
        assert list(asked.values()) == list(wake.enroll_lines())
        assert wake.load_voiceprint()["spellings"] == ["▁TO E ▁GA Y"]
        assert config.load().wake_enabled           # so it is on again after a restart
        assert teach.closed >= 1 and not list(config.home().rglob("*.wav"))
        out = []

        async def send(m):
            out.append(m)

        await d._m_robot_state({}, send, None)
        assert out[0]["wake"] is True and out[0]["wake_voice"] is True

    run(teach.fakes, fn)


@pytest.mark.parametrize("level,vectors,why", [(0.01, [ME], "quiet"), (0.2, [ME, -ME], "one person")])
def test_a_bad_recording_saves_nothing(teach, level, vectors, why):
    teach.level, teach.vectors = level, vectors

    async def fn(d):
        said = await lessons()
        assert said[-1]["type"] == "error" and why in said[-1]["message"]
        assert not d.wake.on and wake.load_voiceprint() is None and not config.load().wake_enabled

    run(teach.fakes, fn)


def test_the_stop_switch_stays_off_after_teaching(teach):
    async def fn(d):
        await lessons()
        await client.call("wake_set", {"on": False})
        assert not d.wake.on and not config.load().wake_enabled

    run(teach.fakes, fn)


def test_command_line_teaching(teach, monkeypatch, capsys):
    async def fake(method, params=None):
        assert method == "wake_enroll"
        yield {"type": "enroll", "step": 1, "of": 8, "say": "Touge", "again": "Too quiet."}
        yield {"type": "enrolled", "on": True}

    monkeypatch.setattr(client, "stream", fake)
    assert cli_robot.wake_cmd("enroll") == 0
