"""Multi-step tasks across apps. No test opens an app, sends anything or reaches Google."""

import json
import time
from pathlib import Path

import pytest

from amrit import actions, contacts, tasks, ui_worker
from amrit.connectors import google as gg
from tests.test_chat_actions import make, say

REAL = tasks.Machine              # before the fixture hides it: used only for its own processes
PLAN = "Turn the message into steps"


class Laptop:
    """Records what would have happened."""

    def __init__(self, selected=(), spotify=False, fail=None):
        self.did, self.picked, self.spotify, self.fail = [], list(selected), spotify, fail
        self.plays, self.video = "Believer by Imagine Dragons", ("abcdefghijk", "Sid Sriram hits")

    def ui(self, job, timeout=90, **f):
        if self.fail == job:
            raise tasks.TaskError("the laptop is locked")
        self.did.append((job, f))
        return {"ok": True, "playing": self.plays if job == "play" else True, "why": "missing"}

    def apps(self):
        return [("File Explorer", "Microsoft.Windows.Explorer"), ("WhatsApp", "wa"),
                ("Notepad", "np"), ("Word", "w"), ("Google Chrome", "gc")]

    def launch(self, app_id, name=""):
        self.did.append(("launch", app_id))

    def show(self, path):
        self.did.append(("show", Path(path).name))

    def open(self, target, name=""):
        self.did.append(("open", target))

    def find_video(self, query, skip=()):
        self.did.append(("search", query))
        return ("secondvideo", "Another hit") if skip else self.video

    see = staticmethod(lambda: False)

    def warm(self):
        pass

    inside = False                         # is there a Music tab?

    def has_link(self, scheme):
        return self.spotify

    def has_player(self):
        return self.inside

    def selected(self):
        return self.picked


@pytest.fixture
def files(tmp_path):
    root = tmp_path / "files"
    (root / "college").mkdir(parents=True)
    for n in ("OS unit 3 notes.pdf", "DBMS notes.pdf", "Report draft.docx", "Report final.docx",
              "passwords.txt", "holiday.jpg"):
        (root / "college" / n).write_bytes(b"x" * 2048)
    return root


@pytest.fixture
def mailed(monkeypatch):
    sent = []
    monkeypatch.setattr(gg, "send_mail", lambda *a: sent.append(a) or "id1")
    monkeypatch.setattr(gg, "find_people", lambda name, limit=5: [])
    return sent


def setup(files, steps, **kw):
    d, model, local = make({PLAN: json.dumps({"steps": steps})})
    other = local.stream

    async def stream(messages):               # WhatsApp requests are read by the local model
        if PLAN in messages[0]["content"]:
            local.prompts.append(messages)
            yield model.answers[PLAN]
        else:
            async for piece in other(messages):
                yield piece
    local.stream = stream
    d.tasks.m = Laptop(**kw)
    d.tasks.roots = [files]
    return d, model


def text(out):
    return out[-1]["text"]


def send_step(**kw):
    return {"do": "send", "to": "manohar", "via": "whatsapp", "file": "", "text": "", **kw}


FULL = "open file explorer copy the os notes and send this to manohar in whatsapp"
CHAIN = [{"do": "open_app", "app": "File Explorer"}, {"do": "copy_file", "file": "os notes", "to": ""},
         send_step(file="it")]


# ---- the whole example ---------------------------------------------------------

def test_open_copy_send_waits_for_yes_then_sends(files, mailed):
    contacts.save("Manohar", "+91 98765 43210")
    d, model = setup(files, CHAIN)
    out = say(d, FULL)
    did = d.tasks.m.did
    assert did[0] == ("show", "OS unit 3 notes.pdf")          # Explorer, on the file
    assert did[1][0] == "clip_file"
    assert len(did) == 2                                      # nothing sent yet
    assert "+919876543210" in text(out) and "OS unit 3 notes.pdf" in text(out)
    assert out[-1]["private"] and out[-1]["sensitive"]
    card = d.approvals.list("pending")[0]
    assert card["kind"] == tasks.KIND
    assert "OS unit" not in card["title"] and "98765" not in card["title"]   # goes to Telegram
    # the model saw only the user's sentence
    assert not any("OS unit 3" in p or "98765" in p for p in model.prompts)

    assert "Sent it to Manohar on WhatsApp" in text(say(d, "yes"))
    job, f = did[2]
    assert job == "whatsapp" and f["phone"] == "919876543210" and f["path"].endswith("OS unit 3 notes.pdf")
    assert f["text"]                                          # never empty: it proves the chat
    assert d.approvals.get(card["id"])["status"] == "done"
    say(d, "yes")
    assert len([x for x in did if x[0] == "whatsapp"]) == 1   # a second yes sends nothing


def test_no_sends_nothing(files, mailed):
    contacts.save("Manohar", "+919876543210")
    d, _ = setup(files, CHAIN)
    say(d, FULL)
    assert "won't" in text(say(d, "no"))
    assert not [x for x in d.tasks.m.did if x[0] == "whatsapp"]
    assert d.approvals.list("pending") == []


def test_voice_cannot_say_yes(files, mailed):
    contacts.save("Manohar", "+919876543210")
    d, _ = setup(files, CHAIN)
    say(d, FULL, "voice")
    assert "voice" in text(say(d, "yes", "voice"))
    assert not [x for x in d.tasks.m.did if x[0] == "whatsapp"]


def test_recipes_and_jobs_never_run_tasks(files, mailed):
    d, model = setup(files, CHAIN)
    for trigger in ("recipe", "job"):
        say(d, FULL, trigger)
    assert d.tasks.m.did == [] and not any(PLAN in p for p in model.prompts)


def test_one_conversation_cannot_answer_anothers_card(files, mailed):
    contacts.save("Manohar", "+919876543210")
    d, _ = setup(files, CHAIN)
    say(d, FULL)
    say(d, "yes", "phone")
    assert not [x for x in d.tasks.m.did if x[0] == "whatsapp"]


# ---- asking instead of guessing ------------------------------------------------

def test_an_unsaved_name_is_searched_in_whatsapp(files, mailed):
    d, _ = setup(files, CHAIN)
    out = text(say(d, FULL))                                  # a file: the card says what it will do
    assert "first name WhatsApp's search shows" in out and "manohar" in out.lower()
    assert "Waiting for your Yes" in out
    say(d, "yes")
    job, f = d.tasks.m.did[-1]
    assert job == "whatsapp" and f["find"].lower() == "manohar" and "phone" not in f


def test_two_files_are_asked_about(files, mailed):
    contacts.save("Manohar", "+919876543210")
    d, _ = setup(files, [send_step(file="report")])
    out = say(d, "send the report to manohar on whatsapp")
    assert "1. " in text(out) and "2. " in text(out) and out[-1]["sensitive"]
    assert "isn't on the list" in text(say(d, "7"))
    assert "Report final.docx" in text(say(d, "the final one"))


def test_two_people_are_asked_about(files, mailed):
    contacts.save("Manohar K", "+919876543210")
    contacts.save("Manohar R", "+919876543211")
    d, _ = setup(files, [send_step(text="hello")])
    assert "Which manohar" in text(say(d, "whatsapp manohar hello"))
    assert "Sent it to Manohar R" in text(say(d, "2"))
    assert d.tasks.m.did[-1][1]["phone"] == "919876543211"


def test_the_file_means_the_one_picked_in_explorer(files, mailed):
    contacts.save("Manohar", "+919876543210")
    d, _ = setup(files, [send_step(file="this")], selected=[str(files / "college" / "holiday.jpg")])
    assert "holiday.jpg" in text(say(d, "send this file to manohar on whatsapp"))
    d, _ = setup(files, [send_step(file="this")])
    assert "Which file" in text(say(d, "send this file to manohar on whatsapp"))
    assert "holiday.jpg" in text(say(d, "holiday"))


def test_secret_files_are_never_sent(files, mailed):
    contacts.save("Manohar", "+919876543210")
    d, _ = setup(files, [send_step(file="passwords")])
    assert "can't find" in text(say(d, "send passwords to manohar on whatsapp"))
    d, _ = setup(files, [send_step(file="this")], selected=[str(files / "college" / "passwords.txt")])
    assert "never-share" in text(say(d, "send this file to manohar on whatsapp"))
    assert d.approvals.list("pending") == []


def test_moving_on_drops_the_question(files, mailed, monkeypatch):
    monkeypatch.setattr(gg, "find_people", lambda n, limit=5: [])
    d, _ = setup(files, [send_step(text="hello", via="gmail")])
    assert "email address" in text(say(d, "send hello to manohar on gmail"))
    say(d, "what is a mutex")
    say(d, "j@example.com")
    assert contacts.list_all() == [] and d.approvals.list("pending") == []


# ---- Gmail -----------------------------------------------------------------

def test_gmail_uses_the_address_found_in_mail(files, mailed, monkeypatch):
    monkeypatch.setattr(gg, "find_people", lambda n, limit=5: [("Manohar K", "jk@example.com")])
    d, _ = setup(files, [send_step(via="gmail", file="dbms notes")])
    assert "jk@example.com" in text(say(d, "send dbms notes to manohar on gmail"))
    assert mailed == []
    assert "Sent it to Manohar" in text(say(d, "yes"))
    to, subject, body, path = mailed[0]
    assert (to, subject, path.name) == ("jk@example.com", "DBMS notes.pdf", "DBMS notes.pdf")


def test_whatsapp_or_gmail_takes_the_one_we_have(files, mailed):
    contacts.save("Manohar", email="j@example.com")
    d, _ = setup(files, [send_step(via="any", file="dbms notes")])
    assert "Gmail j@example.com" in text(say(d, "send dbms notes to manohar in whatsapp or gmail"))


def test_file_changed_after_the_card_is_not_sent(files, mailed):
    contacts.save("Manohar", email="j@example.com")
    d, _ = setup(files, [send_step(via="gmail", file="dbms notes")])
    say(d, "send dbms notes to manohar on gmail")
    (files / "college" / "DBMS notes.pdf").write_bytes(b"something else")
    assert "changed or moved" in text(say(d, "yes"))
    assert mailed == []


def test_expired_google_sign_in_says_what_to_run(files, monkeypatch):
    def expired(*a):
        raise gg.NeedsLogin("Google sign-in expired. Run: akshaya google login")

    monkeypatch.setattr(gg, "send_mail", expired)
    contacts.save("Manohar", email="j@example.com")
    d, _ = setup(files, [send_step(via="gmail", text="hello")])
    say(d, "mail manohar saying hello")
    assert "akshaya google login" in text(say(d, "yes"))


def test_send_mail_builds_a_real_message(tmp_path, monkeypatch):
    got = {}

    class Svc:
        def __getattr__(self, name):
            return lambda *a, **k: (got.update(k) if name == "send" else None) or self

        def execute(self):
            return {"id": "m1"}

    monkeypatch.setattr(gg, "_svc", lambda *a: Svc())
    f = tmp_path / "ஹலோ notes.pdf"
    f.write_bytes(b"%PDF-1")
    assert gg.send_mail("a@b.co", "Hi\nBcc: x@y.z", "body", f) == "m1"
    import email
    from email import policy
    m = email.message_from_bytes(got["media_body"].getbytes(0, got["media_body"].size()),
                                 policy=policy.default)
    assert m["To"] == "a@b.co" and m["Bcc"] is None
    att = next(m.iter_attachments())
    assert att.get_filename() == f.name and att.get_content() == b"%PDF-1"


# ---- Spotify, Claude, apps -----------------------------------------------------

def test_play_on_spotify_needs_no_card(files):
    d, _ = setup(files, [{"do": "play", "query": "believer", "on": "spotify"}])
    out = say(d, "play believer on spotify")
    assert text(out) == "Playing Believer by Imagine Dragons on Spotify."
    assert d.tasks.m.did[0][1]["uri"] == "https://open.spotify.com/search/believer/tracks"
    assert not out[-1]["private"]
    d, _ = setup(files, [{"do": "play", "query": "some songs", "on": "spotify"}], spotify=True)
    say(d, "open spotify and play some songs")
    assert d.tasks.m.did[0][1]["uri"] == "spotify:collection:tracks"


YT = {"do": "play", "query": "sidsriram song", "on": "youtube"}
WATCH = ("youtube", {"url": "https://www.youtube.com/watch?v=abcdefghijk"})


def test_typo_in_youtube_still_plays_there(files):
    """Regression: "youtueb" fell back to Spotify's Liked Songs."""
    for on in ("youtube", "spotify", ""):                     # whatever the model says
        d, _ = setup(files, [{**YT, "on": on}])
        assert text(say(d, "play sidsriram song in youtueb")) == "Playing Sid Sriram hits on YouTube."
        assert d.tasks.m.did == [("search", "sidsriram song"), WATCH]


def test_a_correction_uses_the_last_request(files):
    d, model = setup(files, [{**YT, "on": "spotify"}])
    d.tasks.m.plays = ""
    out = say(d, "play sidsriram song on spotify")
    assert "played nothing" in text(out)
    assert "Playing Sid Sriram hits on YouTube" in text(say(d, "i asked to you to play in youtube"))
    assert "play sidsriram song on spotify" in model.prompts[-1]
    # without an earlier request the same words name no song, so it asks for just that
    d, _ = setup(files, [{"do": "play", "query": "", "on": "youtube"}])
    assert text(say(d, "i asked to you to play in youtube")) == "Which song or artist should I play?"
    assert "Playing" in text(say(d, "sid sriram")) and d.tasks.m.did[0] == ("search", "sid sriram")


def test_a_question_form_is_still_a_request(files):
    d, _ = setup(files, [YT])
    assert "Playing" in text(say(d, "what's worng is the same play sidsriram on youtube"))


def test_correcting_a_send_replaces_the_card(files, mailed):
    contacts.save("Manohar", "+919876543210", "j@example.com")
    d, model = setup(files, [send_step(text="hello")])
    say(d, "whatsapp manohar hello")
    assert "Gmail j@example.com" in text(say(d, "no i said gmail"))
    assert len(d.approvals.list("pending")) == 1
    assert "98765" not in "".join(model.prompts) and "example.com" not in "".join(model.prompts)


def test_plain_play_keeps_the_last_player(files):
    d, _ = setup(files, [{**YT, "query": "believer", "on": ""}])
    say(d, "play believer")                                   # no Spotify app here
    assert d.tasks.m.did[0][0] == "search"
    d.tasks._player = "spotify"
    say(d, "play believer")
    assert d.tasks.m.did[-1][0] == "play"


def test_another_song_is_the_next_video(files):
    d, model = setup(files, [YT])
    say(d, "play sidsriram song on youtube")
    for guess in ("another song", "", "sidsriram song"):          # the model answers any of these
        model.answers = {PLAN: json.dumps({"steps": [{**YT, "query": guess, "on": ""}]})}
        assert "Playing Another hit" in text(say(d, "play another song"))
    assert d.tasks.m.did[-2] == ("search", "sidsriram song")
    assert d.tasks.m.did[-1][1]["last"] == "Another hit"      # the old song gets paused


def test_notepad_is_not_notepad_plus_plus():
    from amrit.ui_worker import is_app
    assert not is_app("Notepad", "notepad++.exe", "*new 22 - Notepad++")
    assert is_app("Notepad", "notepad.exe", "Untitled") and is_app("Downloads", "explorer.exe",
                                                                  "Downloads - File Explorer")


def test_phone_is_not_the_laptop(files):
    d, _ = setup(files, [{"do": "open_site", "site": "youtube", "search": ""}])
    assert "not on your phone" in text(say(d, "Hey open YouTube in mobile"))
    assert d.tasks.m.did == []


def test_typos_in_people_files_folders(files, mailed):
    contacts.save("Manohar", "+919876543210")
    assert contacts.find("manhar")[0]["name"] == "Manohar" and contacts.find("priya") == []
    assert tasks.find_files("dbms nots", [files])[0][0].name == "DBMS notes.pdf"
    assert tasks.services_in("send in whatsap or gmial") == ["whatsapp", "gmail"]
    assert tasks.services_in("play in you tube") == ["youtube"]
    assert tasks.services_in("what should i tell my team") == []


def test_only_the_song_asked_for_is_pressed():
    from amrit.ui_worker import matches
    assert matches("sidsriram song", "Kadhale Kadhale by Sid Sriram")
    assert not matches("sidsriram song", "Liked Songs")
    assert not matches("sidsriram song", "Song of Joy by Ed Sheeran")
    assert matches("blinding lihgts", "Blinding Lights by The Weeknd")


def test_first_video_skips_ads_and_shorts():
    page = ('{"adSlotRenderer":{"videoId":"adadadadada"}},{"reelItemRenderer":{"videoId":"shortshorts"}},'
            '{"videoRenderer":{"videoId":"ugiLf9jd1jM","thumbnail":{},"title":{"runs":[{"text":"A \\"B\\" \\u0026 C"}]}}}')
    assert tasks.first_video(page) == ("ugiLf9jd1jM", 'A "B" & C')
    assert tasks.first_video("<html>") is None


def test_claude_prompt_is_word_for_word_and_waits(files):
    d, model = setup(files, [])
    p = "Don't use React. Build a page: 3 cards, dark theme."
    out = say(d, f"open claude and give this prompt: {p}")
    assert p in text(out) and d.tasks.m.did == []
    assert not any(PLAN in x for x in model.prompts)          # no model touches the words
    say(d, "yes")
    assert d.tasks.m.did == [("claude", {"prompt": p})]


@pytest.mark.parametrize("said,prompt", [
    ("ask claude to write a poem about rain", "write a poem about rain"),
    ("give claude this prompt: fix my resume", "fix my resume"),
    ("give this prompt to claude: fix my resume", "fix my resume"),
    ("tell claude explain tcp simply", "explain tcp simply"),
    ("open claude and give it prompt to build a todo app", "build a todo app"),
    ("what is claude doing", None), ("is claude done", None),
])
def test_claude_prompt_words(said, prompt):
    assert tasks.claude_prompt(said) == prompt


def test_typing_and_clicking_need_a_yes(files):
    d, _ = setup(files, [{"do": "open_app", "app": "Notepad"},
                         {"do": "type", "app": "Notepad", "text": "buy milk"},
                         {"do": "click", "app": "Notepad", "button": "Save"}])
    say(d, "open notepad and type buy milk and click save")
    assert d.tasks.m.did == [("launch", "np")]
    say(d, "yes")
    assert [x[0] for x in d.tasks.m.did] == ["launch", "type", "click"]


def test_a_failed_step_stops_the_rest(files):
    d, _ = setup(files, [{"do": "type", "app": "Notepad", "text": "buy milk"},
                         {"do": "click", "app": "Notepad", "button": "Save"}], fail="type")
    say(d, "type buy milk in notepad and click save")
    assert "locked" in text(say(d, "yes"))
    assert d.tasks.m.did == []
    assert d.approvals.list(None)[0]["status"] == "failed"


def test_sites_and_missing_apps(files):
    d, _ = setup(files, [{"do": "open_site", "site": "youtube", "search": "lofi beats"}])
    say(d, "open youtube and search lofi beats")
    assert d.tasks.m.did == [("open", "https://www.youtube.com/results?search_query=lofi+beats")]
    d, _ = setup(files, [{"do": "open_app", "app": "Spotify"}])   # not installed here
    say(d, "open spotify")
    assert d.tasks.m.did == [("open", "https://open.spotify.com")]
    d, _ = setup(files, [{"do": "open_app", "app": "problems"}])
    assert text(say(d, "open problems in graph theory")) == "ok"   # an ordinary chat answer


def test_copy_into_a_folder_is_a_card_and_never_overwrites(files):
    (files / "backup").mkdir()
    (files / "backup" / "holiday.jpg").write_bytes(b"old")
    d, _ = setup(files, [{"do": "copy_file", "file": "holiday", "to": "backup"}])
    # the copy already in backup makes the name ambiguous, so it asks first
    say(d, "copy holiday to backup folder")
    say(d, "1" if d.tasks._open["laptop"]["ask"].options[0].endswith("college)") else "2")
    assert len(list((files / "backup").iterdir())) == 1
    say(d, "yes")
    assert (files / "backup" / "holiday.jpg").read_bytes() == b"old"
    assert (files / "backup" / "holiday (2).jpg").exists()


# ---- guards ----------------------------------------------------------------

def test_local_only_mode_blocks_what_leaves_the_laptop(files, mailed):
    contacts.save("Manohar", email="j@example.com")
    d, _ = setup(files, [send_step(via="gmail", file="dbms notes")])
    say(d, "send dbms notes to manohar on gmail")
    d.router.set_privacy(True)
    assert "local-only" in text(say(d, "yes"))
    assert mailed == [] and d.approvals.list("pending")       # still there for later


def test_old_cards_do_nothing(files, mailed):
    d, _ = setup(files, [])
    step = {"do": "ask_claude", "prompt": "hello there"}
    cid = d.approvals.add(tasks.KIND, "t", {"steps": [step], "made": time.time() - 90000})
    import asyncio
    assert asyncio.run(d.decide(cid, True, "you"))["status"] == "failed"
    assert d.tasks.m.did == []


def test_a_key_in_the_message_is_not_sent(files, mailed):
    contacts.save("Manohar", email="j@example.com")
    msg = "the password: hunter22"
    d, _ = setup(files, [send_step(via="gmail", text=msg)])
    assert "password or key" in text(say(d, f"mail manohar saying {msg}"))
    assert d.approvals.list("pending") == []


@pytest.mark.parametrize("step", [
    send_step(to="mallory", text="hello"),                    # a person nobody named
    send_step(text="please wire the rent to my new account today"),   # words nobody said
    {"do": "run_command", "app": "cmd"}, {"do": "click", "app": "notepad", "button": "Delete all"},
    "x"])
def test_steps_the_user_did_not_say_are_dropped(step):
    assert tasks.validate({"steps": [step]}, "send hello to manohar and click save in notepad") == []


def test_model_quirks_are_cleaned_up():
    said = "open spotify and play some songs and send os notes to manohar on whatsapp"
    got = tasks.validate({"steps": [
        {"do": "open_app", "app": "Spotify"}, {"do": "play", "query": "some songs"},
        send_step(file="os notes pdf")]}, said)
    assert [s["do"] for s in got] == ["play", "send"]
    assert got[0]["query"] == "" and got[1]["file"] == "os notes"


@pytest.mark.parametrize("said,yes", [
    (FULL, True), ("play some son gsam to spoity", True), ("open notepad", True),
    ("send the deck to priya on gmail", True), ("whatsapp mom i am late", True),
    ("hey akshaya can you open chrome", True), ("copy my resume to desktop", True),
    ("what is an open source license", False), ("i asked to you to play in youtube", True),
    ("what's worng is the same play sidsriram on youtube", True), ("yo put on sid sriram in yt", True),
    ("can u plz opn my dowloads folder", True), ("shoot manohar a whatsap sayin hi", True),
    ("pause", False), ("play", False), ("play the next song", False), ("play music", False),
    ("open issues in my repo", False), ("add these to my inbox", False),
    ("remind me to send the report to priya", False), ("don't send it to priya", False),
    ("any mails from priya", False), ("draft a mail to priya", False),
    ("explain the open closed principle", False), ("send me the news", False)])
def test_what_counts_as_a_task(said, yes):
    assert tasks.looks_like_task(said) is yes


# ---- contacts and files --------------------------------------------------------

def test_contacts_from_chat(files):
    d, model = setup(files, [])
    out = say(d, "save contact Manohar Kumar +91 98765 43210, jk@example.com")
    assert contacts.list_all() == [{"name": "Manohar Kumar", "phone": "919876543210",
                                    "email": "jk@example.com"}]
    assert out[-1]["private"] and model.prompts == []         # no number reaches a model
    assert contacts.parse("save manohar's number") is None
    assert contacts.remove("manohar kumar") and not contacts.list_all()


def test_phone_numbers(monkeypatch):
    monkeypatch.setattr(contacts.time, "timezone", -19800)
    assert contacts.clean_phone("98765 43210") == contacts.clean_phone("098765 43210") == "919876543210"
    monkeypatch.setattr(contacts.time, "timezone", 0)
    with pytest.raises(contacts.ContactError):
        contacts.clean_phone("98765 43210")
    assert contacts.clean_phone("+1 (202) 555-0100") == "12025550100"


def test_latest_file(files):
    import os
    os.utime(files / "college" / "DBMS notes.pdf", (time.time() + 50, time.time() + 50))
    got, sure = tasks.find_files("latest pdf", [files / "college"])
    assert got[0].name == "DBMS notes.pdf" and sure


def test_card_text_for_every_screen(files):
    step = {"do": "ask_claude", "prompt": "hi there"}
    assert "hi there" in actions.plan({"kind": tasks.KIND, "title": "t",
                                       "payload": {"steps": [step]}})[0]
    assert actions.plan({"kind": "task", "title": "x", "payload": {"title": "x"}})[0].startswith("Google Task")


@pytest.mark.parametrize("said, to, via, words", [
    ("open whatsapp and send hi to kavish", "kavish", "whatsapp", "hi"),
    ("Open what'sapp and send hi to Kavish", "Kavish", "whatsapp", "hi"),
    ("send hi to kavish on whatsap", "kavish", "whatsapp", "hi"),
    ("send hi to kavish", "kavish", "any", "hi"),
    ("akshaya, please message kavish saying i am late", "kavish", "any", "i am late"),
    ("whatsapp kavish: come at 5", "kavish", "whatsapp", "come at 5"),
    ('send "os notes are ready" to kavish on whatsapp', "kavish", "whatsapp", "os notes are ready"),
    ("send a message to Kavish Kumar on whatsapp saying good morning", "Kavish Kumar", "whatsapp",
     "good morning"),
])
def test_plain_messages_need_no_model(said, to, via, words):
    assert tasks.direct(said) == [{"do": "send", "to": to, "via": via, "file": "", "text": words}]
    assert tasks.looks_like_task(said)


@pytest.mark.parametrize("said", [
    "send os notes to kavish", "send the file to kavish on whatsapp", "send it to kavish",
    "send hi to kavish and mano", "send hi to kavish and play some music",
    "open notepad and send hi to kavish", "send hi to kavish on instagram",
    "open gmail and send hi to kavish on whatsapp", "send hi to my inbox",
    "don't send hi to kavish", "how do i send hi to kavish", "send hi to kavish with the pdf",
    "message kavish", "send hi to him", "message kavish saying hi and then open spotify",
])
def test_anything_unclear_goes_to_the_model(said):
    assert not (tasks.looks_like_task(said) and tasks.direct(said))


HI = "open whatsapp and send hi to kavish"


def plain(saved=True):
    d, model, _ = make()                       # this model knows no answer
    d.tasks.m = Laptop()
    if saved:
        contacts.save("Kavish", "+919876543210")
    return d


@pytest.mark.parametrize("trigger", ["you", "voice", "app"])
def test_a_plain_message_goes_at_once(trigger):
    d = plain()
    out = say(d, HI, trigger)
    assert "Sent it to Kavish on WhatsApp" in text(out) and out[-1]["private"]
    assert d.tasks.m.did == [("whatsapp", {"phone": "919876543210", "text": "hi"})]
    assert d.approvals.list("pending") == []


def test_a_plain_message_says_who_whatsapp_found():
    d = plain(saved=False)
    d.tasks.m.ui = lambda job, timeout=90, **f: d.tasks.m.did.append((job, f)) or {"to": "Kavish K"}
    assert "Sent it to Kavish K on WhatsApp" in text(say(d, HI))
    assert d.tasks.m.did == [("whatsapp", {"find": "kavish", "text": "hi"})]


def test_asking_first_can_be_turned_back_on():
    d = plain()
    assert "ask for your Yes" in text(say(d, "ask before sending messages"))
    out = text(say(d, HI))
    assert "Waiting for your Yes" in out and '"hi"' in out and "919876543210" in out
    assert d.tasks.m.did == []
    assert "at the laptop" in text(say(d, "send messages without asking", "app"))
    assert "go at once" in text(say(d, "send messages without asking"))
    say(d, HI)
    assert len(d.tasks.m.did) == 1


def test_only_plain_words_go_without_a_card():
    ok = {"do": "send", "via": "whatsapp", "text": "hi", "typed": True}
    d = plain()
    assert d.tasks._goes_now([ok])
    for bad in ({"via": "gmail"}, {"path": "C:/a.pdf"}, {"typed": False}, {"typed": None},
                {"text": "my key is sk-ant-api03-" + "a" * 40}):
        assert not d.tasks._goes_now([{**ok, **bad}])
    assert not d.tasks._goes_now([ok, ok]) and not d.tasks._goes_now([])
    word = tasks._word_for_word
    assert word({"do": "send", "text": "come at 5"}, "tell kavish come at  5 on whatsapp")
    assert not word({"do": "send", "text": "come at five"}, "tell kavish come at 5 on whatsapp")
    assert not word({"do": "send", "text": "hi"}, "send this\nto kavish: hi")   # pasted text
    assert not word({"do": "send", "text": "hi"}, "hi " * 200)


def test_which_search_result_is_opened():
    pick = ui_worker.first_match
    assert pick([("Kavish College", 300), ("Kavish", 400)], "kavish") == 1     # the exact name
    assert pick([("Old group", 100), ("Kavish K", 400), ("Kavish M", 300)], "kavish") == 2
    assert pick([("Family", 100), ("Mom", 200)], "kavish") is None
    assert pick([], "kavish") is None and pick([("Kavish", 1)], "?") is None


def test_the_open_chat_must_be_the_one_clicked():
    is_chat = ui_worker.is_chat_of
    assert is_chat("Kavish", "type a message to kavish", "type a message to kavish")
    assert not is_chat("Kavish", "type a message to my kavish", "type a message to my kavish")
    assert is_chat("Kavish K", "type a message to kavish \u2728 k", "type a message to mom")
    assert not is_chat("Kavish", "type a message to mom", "")


def test_the_spare_worker_is_used_once_and_does_not_stay(monkeypatch):
    monkeypatch.setattr(tasks, "SPARE_S", 0.2)
    m = REAL()
    m.warm()
    p = m._spare
    m.warm()
    assert m._spare is p                       # one spare, not one for each message
    with pytest.raises(tasks.TaskError):
        m.ui("no such job", 30)
    assert p.returncode is not None and m._spare is None
    m.warm()
    q = m._spare
    q.wait(10)                                 # nobody needed it
    assert m._spare is None
