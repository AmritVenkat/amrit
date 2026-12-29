"""One switch, three characters: Touge, Akshaya and Thor. Everything that shows or hears a name
follows it, on the laptop and from the phone."""

import asyncio
import json
import re
from pathlib import Path

import pytest

from amrit import callname, chat_actions, live, naming, wake
from amrit.remote import REMOTE_ALLOWED, remote_params

ROOT = Path(__file__).resolve().parents[1]


def test_the_choice_is_kept_and_nonsense_falls_back(amrit_home):
    assert naming.character().id == "touge"
    assert naming.set_character(" Thor ").name == "Thor" == naming.bot_name()
    with pytest.raises(ValueError):
        naming.set_character("../../x")
    assert naming.bot_name() == "Thor"
    (amrit_home / "character").write_text("loki", encoding="utf-8")
    assert naming.bot_name() == "Touge"
    (amrit_home / "character").write_bytes(b"\xff\xfe\x00")
    assert naming.bot_name() == "Touge"


@pytest.mark.parametrize("text,who", [
    ("switch to Thor", "thor"), ("Touge, switch to akshaya please", "akshaya"),
    ("Hey Thor, change back to Touge.", "touge"), ("be Akshaya again", "akshaya"),
    ("change your character to thor", "thor"), ("become thor", "thor"), ("use thor mode", "thor"),
    ("send this to Akshaya", None), ("who is Thor", None), ("switch to dark mode", None),
    ("change to Thor movies on Spotify", None), ("don't switch to thor", None), ("", None),
])
def test_asking_for_it_in_chat(text, who):
    assert chat_actions.wants_character(text) == who


def test_every_character_is_drawn_everywhere():
    from amrit.robot.helmet import LOOKS

    ids = list(naming.CHARACTERS)
    assert list(LOOKS) == ids
    rust = (ROOT / "desktop/src/robot/helmet.rs").read_text(encoding="utf-8")
    assert re.findall(r'\bid: "(\w+)"', rust) == ids
    for ui in ("amrit/robot/ui", "android/app/src/main/assets/www"):
        for who in ids:
            assert (ROOT / ui / f"logo-{who}.svg").is_file() and (ROOT / ui / f"backdrop-{who}.svg").is_file()


def test_every_page_has_the_colours_of_every_character():
    """Each theme sets the same variables as the first one, and nothing is left in one character's colours."""
    for css, more in (("amrit/robot/ui/panel.css", "amrit/robot/ui/skills.css"), ("android/app/src/main/assets/www/app.css",) * 2):
        text = re.sub(r"url\(.*?\)", "url()", (ROOT / css).read_text(encoding="utf-8"))
        root = set(re.findall(r"(--[\w-]+):", re.search(r"^:root \{(.*?)^\}", text, re.S | re.M)[1]))
        root |= set(re.findall(r"(--h\d):", (ROOT / more).read_text(encoding="utf-8")))
        for who in ("akshaya", "thor"):
            block = re.search(rf'^:root\[data-character="{who}"\] \{{(.*?)^\}}', text, re.S | re.M)[1]
            theme = set(re.findall(r"(--[\w-]+):", block))
            assert theme <= root and {"--bg", "--teal", "--text", "--backdrop"} <= theme, css
    for page in ("panel.css", "skills.css", "music.css", "core.js"):
        text = (ROOT / "amrit/robot/ui" / page).read_text(encoding="utf-8")
        assert not re.search(r"rgba\((55, ?213, ?227|255, ?176, ?46)|backdrop\.svg", text), page


@pytest.mark.parametrize("who,raw,rest,there", [
    ("akshaya", "Akshaya, what time is it?", "what time is it?", True),
    ("akshaya", "Xia, what time is it?", "what time is it?", True),
    ("akshaya", "Ok Shaya, stop.", "stop.", True), ("akshaya", "Actually, stop.", "stop.", True),
    ("akshaya", "Ask Asha about it", "Ask Asha about it", False),
    ("akshaya", "Touge, stop", "Touge, stop", False),
    ("thor", "Hey Thor, play a song", "play a song", True), ("thor", "Hey, Thor.", "", True),
    ("thor", "Pay Thor what is on", "what is on", True), ("thor", "Thor, stop.", "stop.", True),
    ("thor", "Hey there, open it", "Hey there, open it", False),
    ("thor", "Though I like it", "Though I like it", False),
    ("thor", "Hey Touge play", "Hey Touge play", False),
])
def test_the_name_is_taken_off(amrit_home, who, raw, rest, there):
    naming.set_character(who)
    assert wake.strip_name(raw) == (rest, there)


@pytest.mark.parametrize("who,text,called", [
    ("akshaya", "Oxha place a song", True), ("akshaya", "A chia what time", True),
    ("akshaya", "Ashier what time is it", True), ("akshaya", "Can I have it", False),
    ("akshaya", "So permit me", False),
    ("thor", "hey threwer play a song", True), ("thor", "pay thoropen my", False),
    ("thor", "payork plays on", True), ("thor", "hey door open my", True),
    ("thor", "hey there you are", False), ("thor", "what is the door for", False),
    ("thor", "paying for it", False),
])
def test_rough_words(amrit_home, who, text, called):
    naming.set_character(who)
    assert wake.sounds_called(text) is called


def test_live_words_show_the_chosen_name(amrit_home):
    naming.set_character("akshaya")
    assert live.tidy("AND OXIA PLAY A SONG", called=True) == "Akshaya, play a song"
    assert live.tidy("ACTUALLY I MEAN IT") == "Actually I mean it"
    assert wake.strip_name("What is it, actually?", anywhere=True)[1] is False
    naming.set_character("thor")
    assert live.tidy("AND HEY THREW WHAT IS THE TIME", called=True) == "Thor, what is the time"
    assert live.tidy("PAY THOR", called=True) == "Thor"
    assert wake.enroll_lines()[0] == "Hey Thor" and wake.enroll_lines()[4] == "Hey Thor, what is on today?"


def test_own_spellings_belong_to_the_chosen_name(amrit_home):
    heard = ["▁AND ▁TO E ▁GA Y", "▁AND ▁O X IA ▁AND", "▁A U CTION", "▁AND ▁HE Y ▁TH OR", "▁HE Y ▁THERE"]
    want = {"touge": ["▁TO E ▁GA Y"], "akshaya": ["▁O X IA"], "thor": ["▁HE Y ▁TH OR"]}
    for who, kept in want.items():
        naming.set_character(who)
        assert wake.own_spellings(heard) == kept and callname.now().spellings


def test_phone_may_switch_but_send_nothing_else():
    assert "character" in REMOTE_ALLOWED
    assert remote_params("character", {"set": "thor", "path": "x"}) == {"by": "app", "set": "thor"}
    assert remote_params("character", {"set": 5}) == {"by": "app"}


def test_what_it_says_about_itself(amrit_home):
    from amrit.agent import SYSTEM_PROMPT, about_bot

    naming.set_character("thor")
    text = about_bot()
    assert text.startswith("What Thor can do") and 'say "Hey Thor" and talk' in text
    assert "Name: Thor, built by Amrit" in text and "Akshaya (" in text and "`touge wake on`" in text
    assert "Touge" not in SYSTEM_PROMPT


def test_the_switch_in_the_daemon(amrit_home):
    from amrit import config
    from amrit.daemon import Daemon

    async def go():
        d, sent, again = Daemon(config.load()), [], []

        async def send(m):
            sent.append(json.loads(json.dumps(m)))

        async def renamed():
            again.append(naming.bot_name())

        d.wake.renamed = renamed
        await d._m_character({}, send, None)
        assert sent[-1]["now"] == "touge" and [c["id"] for c in sent[-1]["all"]] == ["touge", "akshaya", "thor"]
        await d._m_character({"set": "thor", "by": "app"}, send, None)
        await d._m_character({"set": "thor"}, send, None)       # the same again: nothing to do
        assert sent[-1]["now"] == "thor" and again == ["Thor"]
        await d._m_character({"set": "loki"}, send, None)
        assert sent[-1]["type"] == "error" and naming.bot_name() == "Thor"
        await d._m_robot_state({}, send, None)
        assert sent[-1]["character"] == "thor" and sent[-1]["name"] == "Thor"
        r = await d.chat_action("character", {"who": "akshaya"}, "phone")
        assert r["ok"] and r["text"].startswith("I'm Akshaya now.")

    asyncio.run(go())
