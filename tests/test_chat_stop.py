"""Stop in the chat, answers that go round in circles, and the inbox's hackathons."""

import asyncio
import json

import pytest

from amrit import client, config, hackathons
from amrit.daemon import Daemon
from amrit.keys import KeyStore
from amrit.llm import MAX_LOCAL_TOKENS, CallStats, OllamaChat
from amrit.remote import REMOTE_ALLOWED, remote_params
from amrit.stopping import LOOPED, STOP, TOO_LONG, Stop, Stopped, loop_start, or_stop, unlooped
from tests.fakes import DictBackend


class Endless:
    """A model that never finishes, and notes when its connection is closed."""
    provider = "ollama"
    model = "endless"

    def __init__(self, line=None):
        self.line, self.n, self.closed = line, 0, asyncio.Event()
        self.last_stats = CallStats("ollama", "endless")

    async def stream(self, messages):
        try:
            while True:
                self.n += 1
                yield self.line or f"Fresh sentence number {self.n} about topic {self.n * 7}. "
                await asyncio.sleep(0.001)
        finally:
            self.closed.set()


def with_daemon(model, fn):
    async def main():
        config.ensure_home()
        d = Daemon(config.load(), clients={"ollama": model},
                   keys=KeyStore(config.db_path(), DictBackend()))
        await d.start()
        try:
            return await asyncio.wait_for(fn(d), 20)
        finally:
            await d.close()

    return asyncio.run(main())


def ask(text, **kw):
    return {"messages": [{"role": "user", "content": text}], **kw}


def test_stop_ends_the_answer_and_the_model():
    model = Endless()

    async def go(d):
        got = []
        async for m in client.stream("chat", ask("tell me a story", stop_id="abc")):
            got.append(m)
            if m["type"] == "chunk" and sum(x["type"] == "chunk" for x in got) == 5:
                assert (await client.call("chat_stop", {"stop_id": "abc"}))["found"]
        await asyncio.wait_for(model.closed.wait(), 2)
        n = model.n
        await asyncio.sleep(0.05)
        assert model.n == n and d._stops == {}
        return got

    got = with_daemon(model, go)
    done = got[-1]
    assert done["type"] == "done" and done["stopped"] and done["run_id"]
    assert done["text"].startswith("Fresh sentence number 1 ")


def test_stopping_nothing_is_harmless():
    async def go(d):
        return await client.call("chat_stop", {"stop_id": "gone"})

    assert with_daemon(Endless(), go)["found"] is False


def test_stop_only_ends_the_chat_it_names():
    async def go(d):
        one, two = Stop(), Stop()
        d._stops.update(one=one, two=two)
        await client.call("chat_stop", {"stop_id": "one"})
        return one.asked, two.asked

    assert with_daemon(Endless(), go) == (True, False)


def test_an_action_is_never_cut_and_is_reported():
    model = Endless()

    async def go(d):
        async def act(action, args, trigger):
            assert STOP.get() is None        # nothing in here can be stopped
            await client.call("chat_stop", {"stop_id": "x"})
            return {"ok": True, "text": "The timer is running."}

        async def found(text, emit):
            return "timer", {}

        d.agent.act, d.agent._detect_action = act, found
        return [m async for m in client.stream("chat", ask("start a timer for 5 minutes", stop_id="x"))]

    done = with_daemon(model, go)[-1]
    assert done["text"] == "The timer is running." and not done.get("stopped")


def test_a_search_can_be_stopped():
    async def go():
        stop = Stop()
        STOP.set(stop)
        asyncio.get_running_loop().call_later(0.01, stop.stop)
        with pytest.raises(Stopped):
            await asyncio.wait_for(or_stop(asyncio.sleep(5)), 1)
        with pytest.raises(Stopped):        # and everything after it
            await or_stop(asyncio.sleep(0))

    asyncio.run(go())


def test_a_looping_answer_ends_itself():
    model = Endless("- HackGround India 2.0 (deadline 2027-01-15)\n")

    async def go(d):
        out = [m async for m in client.stream("chat", ask("tell me a story"))]
        await asyncio.wait_for(model.closed.wait(), 2)
        return out

    done = with_daemon(model, go)[-1]
    assert done["type"] == "done" and done["text"].count("HackGround") == 1
    assert done["text"].endswith(LOOPED) and model.n < 12


CARDS = "".join(f"- #{i} Some Hackathon Number {chr(65 + i)} (online)\n" for i in range(12))


@pytest.mark.parametrize("text,kept", [
    ("Here:\n" + "".join(f"{i}. Ryze Hacks 2026\n" for i in range(1, 6)), "Here:\n1. Ryze Hacks 2026\n"),
    ("Here:\n" + CARDS + CARDS, "Here:\n" + CARDS),
    ("Join HackIndia, " * 1 + "Ryze Hacks, " * 6, "Join HackIndia, Ryze Hacks, ")])
def test_loop_start_finds_the_repeats(text, kept):
    assert text[:loop_start(text)] == kept


@pytest.mark.parametrize("text", [
    CARDS,
    "| a | b |\n|---|---|\n" + "| 1 | 0 |\n" * 9,
    "".join(f"- **Event {c}**\n  - Deadline: not given\n  - Mode: online\n" for c in "ABCDEFGH"),
    "=" * 200, "- - - - - - - - - - - - - - - - - - - - - - - -\n",
    "for i in x:\n    print(i)\n\nfor i in x:\n    print(i)\n",
    "no no no no no no", ""])
def test_ordinary_answers_are_not_loops(text):
    assert loop_start(text) is None


def test_unlooped_passes_a_normal_answer_through():
    async def go():
        async def pieces():
            for p in ("one ", "two ", "three"):
                yield p
        cut = {}
        return [p async for p in unlooped(pieces(), cut)], cut

    assert asyncio.run(go()) == (["one ", "two ", "three"], {})


def test_the_local_model_has_a_length_limit(monkeypatch):
    import httpx

    sent = {}

    def handler(req):
        sent.update(json.loads(req.content))
        return httpx.Response(200, text=json.dumps(
            {"message": {"content": "long"}, "done": True, "done_reason": "length", "eval_count": 9}))

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient",
                        lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    done = with_daemon(OllamaChat("http://x", "m"), lambda d: last("tell me a story"))
    assert sent["options"]["num_predict"] == MAX_LOCAL_TOKENS
    assert done["text"] == f"long\n\n{TOO_LONG}"


async def last(text):
    return [m async for m in client.stream("chat", ask(text))][-1]


# ---- the inbox's hackathons ----------------------------------------------------------

@pytest.mark.parametrize("text", [
    "all hack form the inbox", "which hackathon cards are in my inbox", "list pending hackathons",
    "show me all the hackathons in the inbox"])
def test_asks_inbox(text):
    assert hackathons.asks_inbox(text)


@pytest.mark.parametrize("text", [
    "add these hackathons to my inbox", "approve hackathon card 31", "any hackathon mails in my inbox",
    "which is the best hackathon in my inbox", "find me good hackathons", "what's in my inbox"])
def test_does_not_ask_inbox(text):
    assert not hackathons.asks_inbox(text)


def test_bare_hack_is_a_list_only_when_it_reads_like_one():
    assert hackathons.asks("gimme list of all hack")
    assert not hackathons.asks("give me a good life hack")


def card(i, title, deadline=None, **p):
    return {"id": i, "kind": "hackathon", "title": title, "payload": {"deadline": deadline, **p}}


def test_inbox_answer_lists_each_event_once_soonest_first():
    out = hackathons.inbox_answer([
        card(3, "No Date Jam"), card(36, "HackGround India 2.0", "2027-01-15"),
        card(83, "Crackle [x](evil) Hacks", "2026-12-30", url="https://a.b/c", mode="online"),
        card(96, "HackGround India 2.0: National Student Hackathon 2027", "2027-01-15")])
    lines = out.splitlines()
    assert lines[0].startswith("**3 hackathons are waiting in your inbox.**") and "4 cards" in lines[0]
    rows = [ln for ln in lines if ln.startswith("- ")]
    assert rows[0] == "- [Crackle x (evil) Hacks](https://a.b/c): closes **Wed 30 Dec** · online · card #83"
    assert "card #36, #96" in rows[1] and "no date given" in rows[2]


def test_different_events_are_not_folded():
    out = hackathons.inbox_answer([card(1, "InnovaHack Chapter 2", "2027-01-01"),
                                   card(2, "InnovaHack 2027", "2027-02-01")])
    assert out.startswith("**2 hackathons")


def test_the_inbox_list_needs_no_model():
    model = Endless()

    async def go(d):
        for i in range(54):
            d.approvals.add("hackathon", f"Event {chr(65 + i % 26)}{i} Cup", {"deadline": "2027-02-01"})
        return await last("all hack form the inbox")

    done = with_daemon(model, go)
    assert model.n == 0 and done["text"].count("\n- ") == 54


def test_the_phone_can_only_stop_phone_chats():
    assert "chat_stop" in REMOTE_ALLOWED
    sid = "12345678-abcd"
    assert remote_params("chat_stop", {"stop_id": sid}) == {"stop_id": "app:" + sid}
    assert remote_params("chat", ask("hi", stop_id=sid))["stop_id"] == "app:" + sid
    for bad in (None, 5, "", "short", "a" * 65, "robot chat id"):
        with pytest.raises(ValueError):
            remote_params("chat_stop", {"stop_id": bad})
