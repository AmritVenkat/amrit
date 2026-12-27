"""Nothing about WhatsApp messages may reach a cloud model or the web search."""

import json

import pytest

from amrit import agent as agent_mod
from amrit import chats, contacts
from amrit.llm import ModelError
from tests.test_chat_actions import make, say
from tests.test_tasks import Laptop

PLAN = json.dumps({"steps": [{"do": "send", "to": "kavish", "via": "whatsapp", "file": "",
                              "text": "im running late"}]})
LATE = "can u drop kavish a line on whatsapp that im running late"


@pytest.fixture(autouse=True)
def web(monkeypatch):
    calls = []
    monkeypatch.setattr(agent_mod, "web_search", lambda keys, q, n=8: calls.append(q) or [
        {"title": "T", "url": "https://a.example/x", "snippet": "s"}])
    return calls


def setup(answer=PLAN, up=True):
    d, model, local = make()
    d.tasks.m = Laptop()

    async def stream(messages):
        local.prompts.append(messages)
        if not up:
            raise ModelError("Can't reach Ollama")
        yield answer
    local.stream = stream
    seen = []
    old = model.stream

    async def cloud(messages, key):
        seen.append(json.dumps(messages))
        async for p in old(messages, key):
            yield p
    model.stream = cloud
    return d, seen, local


def last(out):
    return out[-1].get("text") or out[-1].get("message")


def hist(d, *asked):
    h = []
    for a in asked:
        out = say(d, a, history=h)
        h += [{"role": "user", "content": a}, {"role": "assistant", "content": last(out)}]
    return h


@pytest.mark.parametrize("said, yes", [
    (LATE, True), ("open what'sapp and send hi to kavish", True), ("opn whatsap", True),
    ("send hi to kavish", True), ("tell kavish im late", True), ("text mom good night", True),
    ("i want to send hi to kavish", True), ("reply to mano ok", True), ("any new messages?", True),
    ("who texted me", True), ("remind me to whatsapp mom", True), ("msg mano on wa", True),
    ("what's the weather", False), ("what's up", False), ("what apps are open", False),
    ("tell me a joke", False), ("tell a story", False), ("send the pdf to mano on gmail", False),
    ("how do i send an array to a function", False), ("explain text encoding", False),
    ("open youtube and play sid sriram", False), ("write a commit message", False),
    ("web: whatsapp new features", False), ("tell claude to fix the build", False),
])
def test_what_counts_as_whatsapp(said, yes):
    assert chats.about_messages(said) is yes


def test_a_saved_name_makes_a_question_private():
    assert not chats.about_messages("what did kavish say about lunch")
    contacts.save("Kavish", "+91 98765 43210", "")
    assert chats.about_messages("what did kavish say about lunch")


def test_a_wording_the_rules_cannot_read_goes_to_the_local_model():
    d, cloud, local = setup()
    out = say(d, LATE)
    assert cloud == [] and len(local.prompts) == 1
    assert any(j == "whatsapp" for j, *_ in d.tasks.m.did) and out[-1]["private"]


@pytest.mark.parametrize("asked", [LATE, "what did kavish say on whatsapp", "who texted me",
                                   "summarize my whatsapp", "remind me to whatsapp mom at 5pm",
                                   "latest whatsapp news from kavish"])
@pytest.mark.parametrize("off", [False, True])
def test_no_local_model_means_no_answer_not_the_cloud(asked, off, web):
    d, cloud, local = setup(up=False)
    if off:
        d.router.set_local(False)
    out = say(d, asked)
    assert cloud == [] and web == [] and "whatsapp" not in [j for j, *_ in d.tasks.m.did]
    assert "local model isn't available" in last(out) or "WhatsApp chats yet" in last(out)


def test_chats_without_the_local_model_are_only_listed(tmp_path):
    f = tmp_path / "WhatsApp Chat with Kavish.txt"
    f.write_text("27/12/26, 9:15 pm - Kavish: the zebra party is on Friday\n", encoding="utf-8")
    chats.add(f)
    d, cloud, _ = setup(up=False)
    out = say(d, "what did kavish say about the zebra party")
    assert "local model isn't available" in last(out) and "zebra" in last(out) and cloud == []


def test_an_unreadable_plan_never_looks_like_a_send():
    d, cloud, _ = setup(answer="Sure, I sent it!")
    assert "nothing was sent" in last(say(d, LATE)) and cloud == [] and d.tasks.m.did == []


@pytest.mark.parametrize("cloud_snippets", [False, True])
@pytest.mark.parametrize("first", [LATE, "send hi to kavish", "who texted me"])
def test_later_questions_never_carry_it_to_the_cloud(first, cloud_snippets):
    d, cloud, _ = setup()
    d.agent.allow_cloud_snippets = cloud_snippets
    h = hist(d, first)
    for q in ("and why?", "explain recursion in python in detail please", "give me a summary"):
        say(d, q, history=h)
    assert cloud == []


def test_history_from_before_a_restart_counts_too():
    d, cloud, _ = setup()
    say(d, "explain recursion", history=[{"role": "user", "content": "send zebra to kavish"},
                                         {"role": "assistant", "content": "Sent."}])
    assert cloud == []


def test_the_next_task_does_not_carry_the_message_along():
    d, cloud, _ = setup()
    say(d, "send hi to kavish")
    say(d, "open spotify and play sid sriram for me")
    assert cloud and "kavish" not in "".join(cloud)            # fast, and alone
    n = len(cloud)
    say(d, "no, i said open notepad instead")                    # may lean on earlier words
    assert "kavish" not in "".join(cloud) and len(cloud) >= n


def test_a_correction_of_a_send_stays_local():
    d, cloud, local = setup()
    say(d, "send hi to kavish")
    say(d, "wrong one, open it again")
    assert cloud == [] and "send hi to kavish" in json.dumps(local.prompts)


def test_a_waiting_message_card_stays_local():
    d, cloud, _ = setup()
    d.tasks.direct_switch("ask before sending messages", "you")
    say(d, 'send "zebra" to kavish')
    say(d, "what cards are pending?")
    say(d, "say no to card 1")
    assert "zebra" not in "".join(cloud) and "athri" not in "".join(cloud)


def test_memory_of_it_stays_out_of_cloud_prompts():
    d, cloud, _ = setup(answer="They wanted to message Kavish zebra on WhatsApp.")
    d.memory.add_fact("note", "kavish sent zebra on whatsapp")
    d.memory.add_summary("The user asked to send zebra to Kavish on WhatsApp.")   # an old one
    import asyncio
    asyncio.run(d.agent.summarize([{"role": "user", "content": "send zebra to kavish"},
                                   {"role": "assistant", "content": "Sent."},
                                   {"role": "user", "content": "thanks"}]))
    say(d, "explain recursion in python in detail please")
    assert cloud and "zebra" not in "".join(cloud)


def test_other_chats_still_use_the_cloud():
    d, cloud, local = setup()
    say(d, "explain recursion in python in detail please")
    assert len(cloud) == 1 and local.prompts == []
    assert not agent_mod.LOCAL_ONLY.get()


def test_recipes_and_jobs_too():
    d, cloud, _ = setup()
    say(d, "write a good morning text for mom on whatsapp", "job")
    assert cloud == []


def test_slips_of_the_small_model_are_put_right():
    from amrit.tasks import looks_like_task, tidy_local, validate

    def fix(text, *steps):
        return validate(tidy_local({"steps": list(steps)}, text), text)

    send = {"do": "send", "to": "mano", "via": "whatsapp", "file": "", "text": ""}
    got = fix("open file explorer copy the os notes and send this to mano in whatsapp",
              {"do": "open_app", "app": "File Explorer"}, {"do": "copy_file", "file": "os notes"}, send)
    assert [s["do"] for s in got] == ["open_app", "copy_file", "send"] and got[2]["file"] == "it"
    got = fix("whatsap mano the dbms notes", {**send, "text": "whatsap dbms notes"})
    assert got[0]["file"] == "dbms notes" and got[0]["text"] == ""      # a file waits for a Yes
    got = fix("tell mano on whatsapp that the notes are ready", {**send, "text": "the notes are ready"})
    assert got[0]["text"] == "the notes are ready" and not got[0]["file"]
    assert looks_like_task("whatsap mano the dbms notes")
    assert not looks_like_task("what's the weather today")
    assert tidy_local({"steps": "x"}, "hi") == {"steps": []}


def test_the_json_mark_stays_out_of_the_request(monkeypatch):
    import asyncio

    import httpx

    from amrit.llm import OllamaChat
    bodies = []

    def reply(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(200, text='{"message": {"content": "{}"}, "done": true}\n')

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **k: real(transport=httpx.MockTransport(reply)))

    async def go(m):
        return [p async for p in OllamaChat("http://x", "m").stream([m])]
    asyncio.run(go({"role": "system", "content": "a", "json": True}))
    asyncio.run(go({"role": "system", "content": "a"}))
    assert bodies[0]["format"] == "json" and bodies[0]["messages"] == [{"role": "system", "content": "a"}]
    assert "format" not in bodies[1]
