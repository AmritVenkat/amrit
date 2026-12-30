"""Tasks across the laptop's apps, asked for in one sentence: "open file explorer, copy my OS
notes and send them to Manohar on WhatsApp", "play Believer on Spotify", "give Claude this
prompt: ...".

How a request runs:
  1. `looks_like_task` (rules) picks out messages that may be one. It is loose on purpose: any
     wording, typos, and corrections of the last request ("no, on youtube"). One quick-model
     call then decides, and turns the user's own words into steps from the fixed list `STEPS`;
     `validate` drops anything the user did not say. The model never sees file names, contacts
     or file content.
  2. `Tasks._resolve` finds the real file and person in code. Two possible files, two people
     with that name, or no number: it asks, and the next message is the answer.
  3. Opening, copying to the clipboard and playing music happen at once. From the first step
     that sends, types, presses a button or writes a file, the rest becomes one Yes/No card
     (kind "laptop_task"), and only `run_card` does it, after the Yes.

Everything that touches Windows is in `Machine`; tests replace it.
"""

from __future__ import annotations

import asyncio
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import quote, quote_plus

from amrit import chats, contacts, desktop_ctl, pilot, screen
from amrit.connectors import google as gg
from amrit.redact import redact_obj
from amrit.safety import expand, is_denied_file, is_denied_name, walk

KIND = "laptop_task"             # plain "task" is a Google Task
ASK_TTL_S = 600                 # a question or card can be answered by a short reply this long
CARD_TTL_S = 24 * 3600          # an older card is stale: the file or the plan may have changed
MAX_STEPS = 8
SPARE_S = 120                   # a worker started ahead of time waits this long
MAX_FILE = 25 * 1024 * 1024     # Gmail's limit, before encoding
MAX_WHATSAPP = 100 * 1024 * 1024
MAX_PROMPT = 12000              # Claude's link cuts prompts off at about 14,000 characters
CREATE_NO_WINDOW = 0x08000000

STEPS = ("open_app", "open_folder", "open_file", "open_site", "copy_file", "send", "play",
         "ask_claude", "type", "click")
SPOTIFY_USED = "spotify_used"        # setting: a song has played in the Music tab, so it is signed in
OUTBOUND = {"send", "play", "ask_claude", "open_site"}      # not in local-only mode

SITES = {
    "youtube": ("https://www.youtube.com", "https://www.youtube.com/results?search_query={q}"),
    "google": ("https://www.google.com", "https://www.google.com/search?q={q}"),
    "gmail": ("https://mail.google.com", "https://mail.google.com/mail/u/0/#search/{q}"),
    "github": ("https://github.com", "https://github.com/search?q={q}"),
    "spotify": ("https://open.spotify.com", "https://open.spotify.com/search/{q}"),
    "amazon": ("https://www.amazon.in", "https://www.amazon.in/s?k={q}"),
    "flipkart": ("https://www.flipkart.com", "https://www.flipkart.com/search?q={q}"),
    "wikipedia": ("https://en.wikipedia.org", "https://en.wikipedia.org/w/index.php?search={q}"),
    "linkedin": ("https://www.linkedin.com", "https://www.linkedin.com/search/results/all/?keywords={q}"),
    "netflix": ("https://www.netflix.com", "https://www.netflix.com/search?q={q}"),
    "chatgpt": ("https://chatgpt.com", "https://chatgpt.com/?q={q}"),
    "leetcode": ("https://leetcode.com", "https://leetcode.com/problemset/?search={q}"),
    "maps": ("https://www.google.com/maps", "https://www.google.com/maps/search/{q}"),
    "whatsapp": ("https://web.whatsapp.com", ""),
    "instagram": ("https://www.instagram.com", ""),
}

PROMPT = """The user wants things done on their Windows laptop. Turn the message into steps, in
order. Return ONLY JSON: {{"steps": [{{"do": str, ...}}]}}. Allowed steps:
- {{"do": "open_app", "app": str}} any installed program (File Explorer, Notepad, Spotify...)
- {{"do": "open_folder", "folder": str}} such as downloads, desktop, documents
- {{"do": "open_site", "site": str, "search": str}} a website, "search" only if they want to look something up there
- {{"do": "open_file", "file": str}}
- {{"do": "copy_file", "file": str, "to": str}} "to" is a folder, or "" when no folder is named
- {{"do": "send", "to": person, "via": "whatsapp" | "gmail" | "any", "file": str, "text": str}}
- {{"do": "play", "query": song, artist or playlist, "on": "spotify" | "youtube" | ""}} "on" is "" when they name neither; query "" only for "some songs" with no name
- {{"do": "ask_claude", "prompt": str}} give a prompt to Claude
- {{"do": "type", "app": str, "text": str}}
- {{"do": "click", "app": str, "button": str}}
"file" is the user's own words for the file ("os notes pdf"); use "it" when they only say
"the file", "this" or "it"; use "latest" plus the folder for "my last download". "file" is ""
when no file is sent. "text" is the message to send, "" if they gave none. Copy names, messages
and prompts from the user's words. People type fast: read through typos ("youtueb", "spoity",
"dowloads", "whatsap") and give the real app, site, folder or service name. The wording does not
matter ("in youtube", "on youtube", "i asked you to ..."), only what they want done now. Never
add a step they did not ask for. Use {{"steps": []}} for questions about how something works,
reminders, calendar, tasks, drafts, timers, volume, pause or next song, and anything not on the
list.{before}"""
# WhatsApp requests are read by the small local model on this laptop's CPU: short, with examples
LOCAL_PROMPT = """Turn the message into steps, in order. Return ONLY JSON, nothing else. Allowed steps:
{{"do":"send","to":person,"via":"whatsapp" or "gmail" or "any","file":"","text":message}}
{{"do":"open_app","app":name}}  {{"do":"copy_file","file":words,"to":""}}  {{"do":"open_file","file":words}}
Copy the person, message and file words exactly from the user. "file" only when they send a file,
"it" when they say "this" or "it". Opening WhatsApp to send is not a step. A question: {{"steps":[]}}
User: can u drop kavish a line on whatsapp that im running late
{{"steps":[{{"do":"send","to":"kavish","via":"whatsapp","file":"","text":"im running late"}}]}}
User: open explorer copy the lab record and send it to mom on whatsapp
{{"steps":[{{"do":"open_app","app":"File Explorer"}},{{"do":"copy_file","file":"lab record","to":""}},{{"do":"send","to":"mom","via":"whatsapp","file":"it","text":""}}]}}{before}"""
BEFORE = """

Just before this, the user asked: {asked}
What was done: {did}
If the new message corrects, repeats or completes that request ("no, on youtube", "i said gmail",
"the other song", "again"), return the full corrected steps, taking the missing parts from the
earlier words. If it is about something else, ignore the earlier request."""

# ---- does it look like one? ---------------------------------------------------

_POLITE = (r"(?:(?:hey|hi|ok(?:ay)?|touge|akshaya|thor|askhaya|amrit|please|pls|plz|now|just|can you|could you|"
           r"will you|i want (?:you|u) to|i need (?:you|u) to)\W+)*")
_START = r"(?:^\W*" + _POLITE + r"|(?:,|;|\.|&|\band\b|\bthen\b)\s*(?:and |then |also )*" + _POLITE + ")"
_CLAUDE = r"(?:claude|clade|cluade)(?: ?(?:ai|app|desktop))?"
TASK_LIKE = re.compile(
    _START + r"(?:"
    r"(?:open|launch)(?: up)?\s+(?!issues?\b|prs?\b|pull\b|hackathons?\b|tasks?\b|cards?\b|ended\b|"
    r"source\b|the (?:inbox|today|skills?|vault|touge|akshaya)\b|(?:my )?(?:inbox|vault)\b)\w"
    r"|play\s+(?!pause\b|/|(?:the |my )?(?:(?:next|previous|last) )?(?:music|song|track|it|this|that|next|previous)\W*$)\w"
    r"|(?:copy|duplicate)\s+\w"
    r"|(?:send|share|forward|whatsapp|mail|e-?mail|message|text)\s+(?!me\b).{0,400}?"
    r"(?:\b(?:to|on|in|via|through|by|saying|that)\b|[:\"])"
    r"|(?:whatsapp|text|message)\s+\w+\s+\w"
    r"|(?:give|send|paste|put|type|write|enter|gimme)\b.{0,60}\b(?:to|in|into|for)\s+" + _CLAUDE + r"\b"
    r"|(?:ask|tell|give|prompt)\s+" + _CLAUDE + r"\b"
    r"|(?:type|write|paste)\s+.{1,400}\b(?:in|into|on)\s+\w"
    r"|(?:click|press)\s+(?:on\s+)?(?:the\s+)?\S"
    r")", re.I | re.S)
_NOT_TASK = re.compile(
    r"^\W*" + _POLITE + r"(?:how|what|why|when|where|which|who|is|are|does|do|did|should|would|"
    r"explain|remind me|draft|schedule|add|create|summari[sz]e)\b"
    r"|\b(?:to|in|into) (?:my |the )?(?:inbox|calendar|to-?do(?: list)?|google tasks|vault|phone|telegram)\b"
    r"|\b(?:don'?t|do not|never|not yet)\s+(?:open|play|copy|send|share|type|click|press|mail|"
    r"message|whatsapp|give|ask)\b", re.I)
# the whole message is one prompt for Claude: taken as typed, no model in between
CLAUDE_PROMPT = re.compile(
    r"^\W*" + _POLITE + r"(?:open\s+" + _CLAUDE + r"\s*(?:,|and|then)*\s*)?(?:and\s+)?"
    r"(?:(?:ask|tell|prompt)\s+(?:" + _CLAUDE + r"|it)\s*(?:to\b(?=\s)|:|,)?"
    r"|(?:give|send|paste|type|put|enter)\s+(?:" + _CLAUDE + r"|it)?\s*(?:this|the|a|my|following)*\s*"
    r"prompt\s*(?:(?:to|in|into|on)\s+" + _CLAUDE + r")?\s*[:,-]?)\s*(?P<p>\S.*)$", re.I | re.S)
_TOKEN = re.compile(r"\w+")
_ANOTHER = {"another", "other", "different", "new", "else", "next"}
_ANY_SONG = {"some", "song", "songs", "music", "any", "a", "few", "my", "liked", "good", "of"}


_VERBS = ("open", "opn", "snd", "ply", "launch", "play", "send", "share", "forward", "copy", "type", "write", "paste",
          "click", "press", "search", "give", "message", "start", "show", "put", "msg", "text",
          "tell", "ping", "shoot", "drop")
_SERVICES = {"youtube": ("youtube", "yt"), "spotify": ("spotify",),
             "whatsapp": ("whatsapp", "wa", "watsapp"), "gmail": ("gmail", "mail", "email"),
             "claude": ("claude",)}
_PLACES = ("explorer", "notepad", "chrome", "browser", "downloads", "desktop", "folder")
_FIX = re.compile(r"\b(?:no|not|wrong|worng|instead|again|other|another|i (?:asked|said|meant|told|want)|"
                  r"you (?:opened|played|sent)|should(?:'ve| have)?|same)\b", re.I)
# whatever else they say, these belong to other parts of Touge or mean "don't"
_ELSEWHERE = re.compile(
    r"^\W*" + _POLITE + r"(?:remind me|draft|schedule|summari[sz]e)\b"
    r"|\b(?:to|in|into) (?:my |the )?(?:inbox|calendar|to-?do(?: list)?|google tasks|vault|telegram)\b"
    r"|\b(?:don'?t|do not|never|not yet)\s+(?:open|play|copy|send|share|type|click|press|mail|"
    r"message|whatsapp|give|ask)\b", re.I)


def _near(word: str, names, cutoff: float = 0.8) -> bool:
    return word in names or (len(word) > 3 and bool(
        difflib.get_close_matches(word, [n for n in names if len(n) > 3], 1, cutoff)))


def services_in(text: str) -> list[str]:
    """Which services the words name, typos included ("youtueb", "spoity", "whatsap")."""
    toks = _TOKEN.findall(re.sub(r"\b(you|what'?s|g) (tube|app|mail)\b", r"\1\2", text.lower())
                          .replace("'", "").replace("e-mail", "email"))
    return [s for s, names in _SERVICES.items() if any(_near(t, names, 0.75) for t in toks)]


def looks_like_task(text: str, recent: bool = False) -> bool:
    """`recent`: a task ran a moment ago, so this may be a correction of it."""
    if len(text) > MAX_PROMPT:
        return False
    if claude_prompt(text):
        return True
    if len(text) > 1500 or _ELSEWHERE.search(text):
        return False
    if not _NOT_TASK.search(text) and TASK_LIKE.search(text):
        return True
    m = re.match(r"^\W*" + _POLITE + r"(\w+)\s+\w+\s+\S", text, re.I)
    if m and _near(m.group(1).lower(), ("whatsapp",), 0.85):      # "whatsap mano the notes"
        return True
    toks = _tokens(text)
    verb = any(_near(t, _VERBS) for t in toks)
    named = bool(services_in(text)) or any(_near(t, _PLACES) for t in toks)
    return (verb and named) or (recent and len(text) <= 300
                                and (verb or named or bool(_FIX.search(text))))


def claude_prompt(text: str) -> str | None:
    if not re.search(_CLAUDE, text[:200], re.I) or re.search(
            r"\b(?:whatsapp|gmail|spotify)\b", text[:60], re.I):
        return None
    m = CLAUDE_PROMPT.match(text)
    p = m.group("p").strip().strip("\"“”").strip() if m else ""
    p = re.sub(r"^to\s+(?=\w)", "", p)
    return p if len(_TOKEN.findall(p)) >= 2 else None


# "open whatsapp and send hi to kavish": read by rules alone, so no model call is waited for.
# Only wordings with one possible reading; everything else goes to the model.
_VIA = r"(?:\s+(?:on|in|via|through|by|using)\s+(?P<via>[\w']+(?: ?app)?))?"
_WHO = r"(?P<to>[^\W\d_][\w.'-]*(?:\s+[^\W\d_][\w.'-]*){0,2}?)"
_SAYING = r"\s*(?:\b(?:saying|that says|that)\b|:|,)\s*"
_OPEN = r"^\W*" + _POLITE + r"(?:open(?: up)?\s+(?P<app>[\w']+(?: ?app)?)\s*(?:,|\band\b|\bthen\b|\s)\s*(?:and |then )*)?"
_DIRECT = [re.compile(_OPEN + body + r"\W*$", re.I) for body in (
    r"(?:send|text|message)\s+(?P<q>[\"“])?(?P<text>.+?)(?(q)[\"”])\s+to\s+" + _WHO + _VIA,
    r"(?:send|drop|shoot)\s+(?:a |an )?(?:message|msg|text)\s+to\s+" + _WHO + _VIA + _SAYING + r"(?P<said>.+?)",
    r"(?:message|msg|text|(?P<verb>whatsapp))\s+" + _WHO + _VIA + _SAYING + r"(?P<said>.+?)")]
# "send notes to X" could be a file: without quotes the message must start like one
_TALK = re.compile(r"^(?:hi+|hello+|hey+|hai|yo|good (?:morning|afternoon|evening|night)|gm|gn|ok(?:ay)?|"
                   r"thanks?|thank you|sorry|bye|happy|congrats|congratulations|i|i'?m|i'?ll|we|we'?re|where|"
                   r"when|what'?s|how|are you|can you|call me|come)\b", re.I)
_NOT_NAME = {"and", "or", "the", "a", "my", "me", "it", "him", "her", "them", "all", "everyone",
             "then", "to", "on", "in", "whatsapp", "gmail", "mail", "claude", "saying", "that",
             "message", "file", "group", "with", "from", "about", "for", "is", "not"}
_MORE = re.compile(r"\b(?:and|then|also)\s+(?:then\s+)?(?:open|play|send|copy|type|click|message|"
                   r"mail|text|call|remind|give|ask|tell|share|forward|attach)\b|\b(?:file|pdf|photo|"
                   r"screenshot|attach\w*|document|instead)\b", re.I)


def direct(text: str) -> list[dict] | None:
    """The one step of a plain "send <message> to <person>", or None: let the model read it."""
    if len(text) > 400 or "\n" in text.strip():
        return None
    for i, rx in enumerate(_DIRECT):
        m = rx.match(text)
        if not m:
            continue
        g = m.groupdict()
        words = (g.get("text") or g.get("said") or "").strip().strip("\"“”").strip()
        named = [services_in(g[k]) for k in ("app", "via", "verb") if g.get(k)]
        if (not words or any(n not in (["whatsapp"], ["gmail"]) for n in named)
                or len({n[0] for n in named}) > 1
                or any(w in _NOT_NAME for w in _tokens(g["to"])) or _MORE.search(words)
                or (i == 0 and not g.get("q") and not _TALK.match(words))
                or (i == 0 and re.search(r"\bto\b", words, re.I) and not g.get("q"))):
            return None
        return [{"do": "send", "to": g["to"], "via": named[0][0] if named else "any",
                 "file": "", "text": words}]
    return None


def _tokens(s) -> list[str]:
    return _TOKEN.findall(str(s).lower())


def _said(value: str, text: str, share: float = 1.0) -> bool:
    """Are (at least this share of) these words the user's own? Close spellings count."""
    have = _tokens(text)
    want = _tokens(value)
    if not want:
        return False
    hits = sum(w in have or (len(w) > 3 and bool(difflib.get_close_matches(w, have, 1, 0.75)))
               for w in want)
    return hits >= share * len(want)


def _service(text: str, before: str, choices: tuple[str, ...]) -> str | None:
    """The one service the user named, newest words first; "" when they named several, None
    when they named none."""
    for words in (text, before):
        said = [s for s in services_in(words) if s in choices]
        if said:
            return said[0] if len(said) == 1 else ""
    return None


# "send mano the dbms notes": a file, unless they say it is the message
_FILE_WORD = re.compile(r"\b(?:notes?|pdf|files?|photos?|pics?|images?|docs?|documents?|ppt|slides|"
                        r"screenshots?|resume|cv|report|record|assignment|zip|video|folder)\b", re.I)
_QUOTED = re.compile(r"[\"“:]|\b(?:saying|says|that|asking|tell|message|msg)\b", re.I)


def tidy_local(obj: dict, text: str) -> dict:
    """The small model's usual slips, put right by rules. A file always waits for a Yes, so
    reading a message as a file is the safe way to be wrong."""
    steps = [dict(s) for s in obj.get("steps") or [] if isinstance(s, dict)] \
        if isinstance(obj.get("steps"), list) else []
    steps = [s for s in steps if not (s.get("do") in ("open_file", "copy_file") and not s.get("file"))]
    copied = False
    for s in steps:
        copied = copied or s.get("do") == "copy_file"
        if s.get("do") != "send" or s.get("file"):
            continue
        said = str(s.get("text") or "")
        if copied and (not said or _is_this(said)):
            s.update(file="it", text="")
        elif said and _FILE_WORD.search(said) and not _QUOTED.search(text):
            words = [w for w in said.split() if not chats.names_whatsapp(w)]
            s.update(file=" ".join(words), text="")
    return {"steps": steps}


def validate(obj, text: str, before: str = "") -> list[dict]:
    """Clean steps from the model's JSON. One odd step makes the whole list empty: half of
    what was asked is worse than asking again. `before` is the request being corrected."""
    now, text = text, f"{before}\n{text}" if before else text
    steps = obj.get("steps") if isinstance(obj, dict) else None
    if not isinstance(steps, list) or not 0 < len(steps) <= MAX_STEPS:
        return []
    out = []
    for s in steps:
        if not isinstance(s, dict) or s.get("do") not in STEPS:
            return []
        f = {k: " ".join(v.split()) if k not in ("text", "prompt") else v.strip()
             for k, v in s.items() if isinstance(v, str)}
        do = f["do"]
        need = {"open_app": ("app",), "open_folder": ("folder",), "open_file": ("file",),
                "open_site": ("site",), "copy_file": ("file",), "send": ("to",), "play": (),
                "ask_claude": ("prompt",), "type": ("app", "text"), "click": ("app", "button")}[do]
        if any(not f.get(k) for k in need):
            return []
        if f.get("file"):                 # models like to add "pdf": keep only what was said
            f["file"] = " ".join(w for w in f["file"].split() if _said(w, text)) or (
                "it" if _is_this(f["file"]) else "")
            if not f["file"]:
                return []
        step = {"do": do, **{k: f.get(k, "") for k in need}}
        if do in ("open_app", "open_folder", "open_site") and not _said(step[need[0]], text, 0.5):
            return []
        if do == "open_site":
            step["search"] = f.get("search", "")
            if step["search"] and not _said(step["search"], text, 0.6):
                return []
        if do == "copy_file":
            step["to"] = f.get("to", "")
            if step["to"] and not _said(step["to"], text, 0.5):
                return []
        if do == "send":
            if not _said(step["to"], text):
                return []
            step["via"] = _service(now, before, ("whatsapp", "gmail")) or "any"
            step["file"], step["text"] = f.get("file", ""), f.get("text", "")
            if step["text"] and not _said(step["text"], text, 0.7):
                return []
            if not step["file"] and not step["text"]:
                return []
        if do == "play":
            step["query"] = f.get("query", "")
            named = _service(now, before, ("spotify", "youtube"))
            model = f.get("on", "").lower()
            # "not spotify, youtube" names both: there the model's reading decides
            step["on"] = named or (model if named == "" and model in ("spotify", "youtube") else "")
            words = [w for w in _tokens(step["query"]) if not _near(w, ("spotify", "youtube"), 0.75)]
            step["query"] = "" if all(w in _ANY_SONG for w in words) else " ".join(
                w for w in step["query"].split() if not _near(w.lower(), ("spotify", "youtube"), 0.75))
            if step["query"] and not _said(step["query"], text, 0.5):
                return []
            # "another song", "a different one", "something else"
            step["again"] = bool(re.search(r"\b(?:another|different|other|something else|next)\b",
                                           now, re.I))
            # no name found: only "play some songs" means any song, the rest is asked about
            step["any"] = not step["query"] and bool(re.search(
                r"\b(?:some|any|my|liked|few)\b[^,.]{0,20}\b(?:so\w{0,2}gs?|gsams?|music|playlists?|tracks?|"
                r"\w*ong\w*|gsam)\b", text, re.I))
        if do in ("ask_claude", "type") and not _said(step["prompt" if do == "ask_claude" else "text"],
                                                      text, 0.7):
            return []
        if do in ("type", "click") and not _said(step["app"], text, 0.5):
            return []
        if do == "click" and not _said(step["button"], text):
            return []
        out.append(step)
    # "open spotify and play X": the later step opens the app itself
    own = {s.get("on") or s.get("via") or ("claude" if s["do"] == "ask_claude" else "") for s in out
           if s["do"] in ("play", "send", "ask_claude")}
    return [s for s in out if s["do"] not in ("open_app", "open_site")
            or re.sub(r"\.(com|ai)$", "", (s.get("app") or s.get("site") or "").lower()) not in own]


# ---- the machine ---------------------------------------------------------------

class TaskError(Exception):
    """A plain-English reason a step could not be done."""


class PilotLink:
    """One line of JSON out, one back. A step that hangs ends the worker."""

    def __init__(self, p: subprocess.Popen):
        self.p = p

    def call(self, step: dict, timeout: float = 30) -> dict:
        late = threading.Timer(timeout, self.p.kill)
        late.start()
        try:
            self.p.stdin.write(json.dumps(step).encode("utf-8") + b"\n")
            self.p.stdin.flush()
            out = json.loads(self.p.stdout.readline().decode("utf-8"))
        except (OSError, ValueError) as e:
            raise TaskError("the app did not answer in time. Check what it shows") from e
        finally:
            late.cancel()
        if not out.get("ok"):
            raise TaskError(out.get("error") or "it did not work")
        return out

    def close(self) -> None:
        self.p.kill()
        self.p.communicate()


class Machine:
    """The only code here that touches the laptop."""

    def __init__(self):
        self._apps: list[tuple[str, str]] = []
        self._apps_at = 0.0
        self.see = lambda: False               # set by Tasks: may screen text be read?
        self._spare: subprocess.Popen | None = None
        self._lock = threading.Lock()

    def _start(self, *args: str) -> subprocess.Popen:
        return subprocess.Popen([sys.executable, "-m", "amrit.ui_worker", *args], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                creationflags=CREATE_NO_WINDOW,
                                cwd=str(Path(__file__).resolve().parent.parent))

    def warm(self) -> None:
        """Start the next worker before it is needed (starting takes about a second). It ends
        by itself after SPARE_S, so nothing stays in memory between tasks."""
        with self._lock:
            if self._spare and self._spare.poll() is None:
                return
            try:
                self._spare = p = self._start("warm")
            except OSError:
                return
        t = threading.Timer(SPARE_S, self._drop, (p,))
        t.daemon = True
        t.start()

    def _take(self) -> subprocess.Popen | None:
        with self._lock:
            p, self._spare = self._spare, None
        return p if p and p.poll() is None else None

    def _drop(self, p: subprocess.Popen) -> None:
        with self._lock:
            if self._spare is not p:
                return                         # in use, or already gone
            self._spare = None
        p.kill()
        p.communicate()

    def ui(self, job: str, timeout: float = 90, **fields) -> dict:
        """One job in a short-lived `amrit.ui_worker` process."""
        p = None
        try:
            p = self._take() or self._start()
            raw, _ = p.communicate(json.dumps({"job": job, **fields}).encode("utf-8"), timeout)
            out = json.loads(raw.decode("utf-8"))
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()
            raise TaskError("the app did not answer in time. Check what it shows") from None
        except (OSError, ValueError) as e:
            raise TaskError("the part of me that uses apps did not start") from e
        if not out.get("ok"):
            raise TaskError(out.get("error") or "it did not work")
        return out

    def pilot(self) -> PilotLink:
        """A worker that stays for one request and does many steps (amrit/pilot.py)."""
        try:
            return PilotLink(self._start("pilot"))
        except OSError as e:
            raise TaskError("the part of me that uses apps did not start") from e

    def apps(self) -> list[tuple[str, str]]:
        """(name, id) of everything in the Start menu; kept for 10 minutes."""
        if not self._apps or time.monotonic() - self._apps_at > 600:
            try:
                r = subprocess.run(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                     "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
                     "ConvertTo-Json -Compress @(Get-StartApps | Select-Object Name,AppID)"],
                    capture_output=True, timeout=30, creationflags=CREATE_NO_WINDOW)
                rows = json.loads(r.stdout.decode("utf-8", "ignore"))
                self._apps = [(a["Name"], a["AppID"]) for a in rows if a.get("Name")]
                self._apps_at = time.monotonic()
            except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as e:
                raise TaskError("I could not read the list of installed apps") from e
        return self._apps

    # each of these also brings what it opened to the front, over Touge's own window
    def launch(self, app_id: str, name: str = "") -> None:
        self.ui("open", 30, kind="app", target=app_id, name=name)

    def show(self, path: Path) -> None:
        """A folder, or the folder of a file with the file picked."""
        folder = path if path.is_dir() else path.parent
        self.ui("open", 30, kind="path" if path.is_dir() else "select", target=str(path),
                name=folder.name)

    def open(self, target: str, name: str = "") -> None:
        self.ui("open", 30, kind="path", target=target, name=name)

    def find_video(self, query: str, skip: list[str] = ()) -> tuple[str, str] | None:
        """(id, title) of YouTube's first video for these words, skipping ads, shorts and `skip`."""
        import httpx

        r = httpx.get("https://www.youtube.com/results", params={"search_query": query},
                      headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/140",
                               "Accept-Language": "en"}, cookies={"SOCS": "CAI"},
                      timeout=12, follow_redirects=True)
        return first_video(r.text, skip)

    def has_link(self, scheme: str) -> bool:
        import winreg

        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, scheme))
            return True
        except OSError:
            return False

    def has_player(self) -> bool:
        """Can Spotify play inside Touge's own window (the desktop app's Music tab)?"""
        return desktop_ctl.find_exe() is not None

    def selected(self) -> list[str]:
        return self.ui("selected", 20)["paths"]


_VIDEO = re.compile(r'"videoRenderer":\{"videoId":"([\w-]{11})".{0,6000}?"title":\{"runs":\[\{"text":'
                    r'("(?:[^"\\]|\\.)*")', re.S)


def first_video(page: str, skip=()) -> tuple[str, str] | None:
    m = next((m for m in _VIDEO.finditer(page) if m.group(1) not in skip), None)
    return (m.group(1), " ".join(json.loads(m.group(2)).split())) if m else None


# ---- finding things ---------------------------------------------------------

_FOLDERS = {"downloads": "Downloads", "download": "Downloads", "desktop": "Desktop",
            "documents": "Documents", "docs": "Documents", "pictures": "Pictures",
            "photos": "Pictures", "videos": "Videos", "music": "Music", "home": ""}
_THIS = {"it", "this", "that", "them", "these", "file", "files", "the", "selected", "one", "a",
         "my", "current", ""}
_LATEST = {"latest", "last", "newest", "recent", "recently"}
_KINDS = {"pdf": {".pdf"}, "ppt": {".ppt", ".pptx"}, "pptx": {".pptx"}, "slides": {".ppt", ".pptx"},
          "presentation": {".ppt", ".pptx"}, "word": {".doc", ".docx"}, "docx": {".docx"},
          "doc": {".doc", ".docx"}, "excel": {".xls", ".xlsx"}, "sheet": {".xls", ".xlsx", ".csv"},
          "zip": {".zip", ".rar", ".7z"}, "video": {".mp4", ".mkv", ".mov", ".avi"},
          "photo": {".jpg", ".jpeg", ".png", ".heic", ".webp"},
          "image": {".jpg", ".jpeg", ".png", ".heic", ".webp"},
          "picture": {".jpg", ".jpeg", ".png", ".heic", ".webp"},
          "screenshot": {".png", ".jpg"}, "apk": {".apk"}, "txt": {".txt"}}
_NOISE = _THIS | {"named", "called", "from", "in", "of", "and", "folder", "document", "download",
                  "downloaded", "downloads", "desktop", "documents", "for", "on", "to"}
SKIP_EXT = {".lnk", ".tmp", ".crdownload", ".part", ".ini"}


def folder_named(where: str, roots: list[Path]) -> Path | None:
    words = [w for w in _tokens(where) if w not in ("my", "the", "folder", "a", "in")]
    home = Path.home()
    name = " ".join(words)
    if name in _FOLDERS:
        for base in (home, home / "OneDrive"):
            p = base / _FOLDERS[name]
            if p.is_dir():
                return p
        return None
    hits = []
    for root in roots:
        if root.is_dir():
            for d, dirs, _ in walk(root, 4):
                hits += [d / n for n in dirs if _tokens(n) == words]
    if not hits and len(name) > 3:                         # "dowloads"
        close = difflib.get_close_matches(name, [k for k in _FOLDERS if len(k) > 4], 1, 0.8)
        return folder_named(close[0], roots) if close else None
    return min(hits, key=lambda p: len(p.parts)) if hits else None


def find_files(query: str, roots: list[Path], limit: int = 6) -> tuple[list[Path], bool]:
    """`_find_files`, and when nothing has those words, the same again for close spellings."""
    found, sure = _find_files(query, roots, limit, False)
    return (found, sure) if found else _find_files(query, roots, limit, True)


def _find_files(query: str, roots: list[Path], limit: int, loose: bool) -> tuple[list[Path], bool]:
    """(files, sure) for the user's words, best first. Names only; nothing is opened.
    `sure` means one file is clearly the one meant."""
    words = _tokens(query)
    kinds: set[str] = set()
    for w in words:
        kinds |= _KINDS.get(w, _KINDS.get(w.rstrip("s"), set()))
    latest = any(w in _LATEST for w in words)
    key = [w for w in words if w not in _NOISE and w not in _LATEST
           and w not in _KINDS and w.rstrip("s") not in _KINDS]
    kind_words = [w for w in words if w in _KINDS or w.rstrip("s") in _KINDS]
    places = [_FOLDERS[w] for w in words if w in _FOLDERS]
    if places:
        # "my last download" means Downloads, wherever else the roots point
        named = [p for p in (folder_named(places[0] or "home", roots),) if p]
        roots = named or roots
    if not key and not latest and not kinds:
        return [], False
    exact = re.sub(r"\s+", " ", query.strip().lower())
    found: list[tuple[float, float, Path]] = []
    seen: set[str] = set()
    for root in roots:
        if not root.is_dir():
            continue
        for d, _, names in walk(root, 12 if key else 1):
            for n in names:
                p = d / n
                low = n.lower()
                if (p.suffix.lower() in SKIP_EXT or n.startswith("~$") or is_denied_name(p)
                        or (kinds and p.suffix.lower() not in kinds)):
                    continue
                toks = _tokens(re.sub(r"([a-z])([A-Z])", r"\1 \2", p.stem).replace("_", " "))
                whole = [w for w in key if w in toks]
                part = [w for w in key if w not in toks and len(w) >= 3
                        and (any(t.startswith(w) for t in toks) or (
                            loose and len(w) > 3 and difflib.get_close_matches(w, toks, 1, 0.75)))]
                if len(whole) + len(part) < len(key) and low not in (exact, exact + p.suffix.lower()):
                    continue
                rp = str(p.resolve()).lower()
                if rp in seen:
                    continue
                seen.add(rp)
                try:
                    st = p.stat()
                except OSError:
                    continue
                # fewer extra words in the name = closer to what was said
                score = (100 if low == exact or p.stem.lower() == exact else 0) \
                    + 2 * len(whole) + len(part) - 0.2 * max(0, len(toks) - len(key) - len(kind_words))
                found.append((score, max(st.st_mtime, st.st_ctime) if latest else st.st_mtime, p))
    if latest:
        found.sort(key=lambda f: -f[1])
        return [f[2] for f in found[:limit]], bool(found)
    found.sort(key=lambda f: (-f[0], -f[1]))
    sure = len(found) == 1 or (len(found) > 1 and found[0][0] >= 100 > found[1][0])
    return [f[2] for f in found[:limit]], sure


def _short(p) -> str:
    p = Path(p)
    try:
        return "~/" + p.relative_to(Path.home()).as_posix()
    except ValueError:
        return str(p)


def _stamp(p: Path) -> list:
    st = p.stat()
    return [st.st_size, int(st.st_mtime)]


def _size(n: int) -> str:
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, n // 1024)} KB"


# ---- what a card says and does -----------------------------------------------

def describe(step: dict) -> str:
    """One line for the card: the exact file, person, address and words."""
    do = step["do"]
    if do == "send":
        where = (f"Gmail {step['email']}" if step["via"] == "gmail" else
                 f"WhatsApp {contacts.show_phone(step['phone'])}" if step.get("phone") else
                 f"the first name WhatsApp's search shows for \"{step['search']}\"")
        what = []
        if step.get("path"):
            what.append(f"the file {_short(step['path'])} ({_size(step['stamp'][0])})")
        if step.get("text"):
            what.append(f'the message "{step["text"]}"')
        return f"Send {step['name']} ({where}) " + " with ".join(what)
    if do == "ask_claude":
        return f'Give Claude this prompt and press Enter: "{step["prompt"]}"'
    if do == "copy_file":
        return (f"Copy {_short(step['path'])} into {_short(step['folder'])} (nothing is overwritten)"
                if step.get("folder") else f"Copy {Path(step['path']).name} to the clipboard")
    if do == "type":
        return f'Type into {step["app"]} (without pressing Enter): "{step["text"]}"'
    if do == "click":
        text = "; ".join(f'"{t}"' for t in step.get("typed") or ())
        return (f'Press "{step["button"]}" in {step["app"]}'
                + (f' on the page "{step["page"][:80]}"' if step.get("page") else "")
                + (f", with {text} typed in" if text else ""))
    if do == "play":
        return f"Play {step['query'] or 'your liked songs'} on {_NAMES.get(step['on'], 'Spotify')}"
    if do == "open_site":
        return f"Open {step['site']}" + (f" and search \"{step['search']}\"" if step.get("search") else "")
    if do == "open_file":
        return f"Open {_short(step['path'])}"
    if do == "open_folder":
        return f"Open the folder {_short(step['path'])}"
    return f"Open {step['app']}"


_NAMES = {"youtube": "YouTube", "spotify": "Spotify"}


def card_plan(payload: dict) -> list[str]:
    return [describe(s) for s in payload["steps"]]


def needs_yes(step: dict) -> bool:
    return step["do"] in ("send", "ask_claude", "type", "click") or (
        step["do"] == "copy_file" and bool(step.get("folder")))


def is_outbound(payload: dict) -> bool:
    return any(s["do"] in OUTBOUND for s in payload.get("steps", []))


def _card_title(steps: list[dict]) -> str:
    """Goes to Telegram and ntfy too, so no file names, numbers or message text."""
    out = []
    for s in steps:
        if s["do"] == "send":
            out.append(f"Send {'a file' if s.get('path') else 'a message'} to {s['name']} on "
                       + ("WhatsApp" if s["via"] == "whatsapp" else "Gmail"))
        elif needs_yes(s):
            out.append({"ask_claude": "Give Claude a prompt", "copy_file": "Copy a file to a folder",
                        "type": f"Type into {s.get('app')}",
                        "click": f"Press a button in {s.get('app')}"}[s["do"]])
    return ", then ".join(dict.fromkeys(out))[:180]


def _free_name(folder: Path, name: str) -> Path:
    p, n = folder / name, 2
    while p.exists():
        p = folder / f"{Path(name).stem} ({n}){Path(name).suffix}"
        n += 1
    return p


def perform(step: dict, m: Machine) -> str:
    """Do one resolved step (blocking). Returns what happened; raises TaskError with why not."""
    do = step["do"]
    path = Path(step["path"]) if step.get("path") else None
    if step.get("stamp"):                 # the card named this exact file
        try:
            same = _stamp(path) == step["stamp"]
        except OSError:
            same = False
        if not same:
            raise TaskError(f"{path.name} changed or moved since you asked. Ask me again")
    try:
        if do == "open_app":
            if step.get("path"):          # File Explorer, on the file the rest is about
                m.show(path)
            else:
                m.launch(step["id"], step["app"])
            return f"Opened {step['app']}"
        if do == "open_folder":
            m.show(path)
            return f"Opened {path.name}"
        if do == "open_file":
            m.open(str(path), path.stem)
            return f"Opened {path.name}"
        if do == "open_site":
            if step["url"].startswith("https://open.spotify.com") and m.has_player():
                m.ui("player", 45, url=step["url"])
            else:
                m.open(step["url"], step["site"])
            return f"Opened {step['site']}" + (f" and searched {step['search']}"
                                               if step.get("search") else "")
        if do == "copy_file":
            if not step.get("folder"):
                m.ui("clip_file", 20, path=str(path))
                return f"Copied {path.name} (paste it anywhere with Ctrl+V)"
            to = _free_name(Path(step["folder"]), path.name)
            shutil.copy2(path, to)
            return f"Copied {path.name} to {_short(to)}"
        if do == "play":
            return _play(step, m)
        if do == "ask_claude":
            m.ui("claude", prompt=step["prompt"])
            return "Gave Claude your prompt"
        if do == "type":
            got = m.ui("type", 60, app=step["app"], text=step["text"], see=m.see())
            return f"Typed it into {step['app']}" + (
                ", but I can't see it there, so check it" if got.get("seen") is False else "")
        if do == "click":
            got = m.ui("click", 60, app=step["app"], button=step["button"], see=m.see(),
                       **({"page": step["page"]} if step.get("page") else {}))
            return f"Pressed {step['button']} in {step['app']}" + (
                ", but nothing changed on the screen" if got.get("seen") is False else "")
        if step["via"] == "gmail":
            gg.send_mail(step["email"], step["subject"], step["text"], path)
            return f"Sent it to {step['name']} from your Gmail"
        # the text is also how the worker proves the right chat opened, so it is never empty
        got = m.ui("whatsapp", 110, text=step["text"], **({"path": str(path)} if path else {}),
                   **({"phone": step["phone"]} if step.get("phone") else {"find": step["search"]}))
        return f"Sent it to {got.get('to') or step['name']} on WhatsApp"
    except gg.NeedsLogin as e:
        raise TaskError(str(e)) from e
    except OSError as e:
        raise TaskError(f"Windows refused: {e.strerror or type(e).__name__}") from e


def _play(step: dict, m: Machine) -> str:
    q = step["query"]
    if step["on"] == "youtube":
        try:
            video = m.find_video(q, step.get("skip_ids", []))
        except Exception:                  # offline, or YouTube changed its page
            video = None
        if not video:
            m.open("https://www.youtube.com/results?search_query=" + quote_plus(q), "youtube")
            return f"Opened YouTube's results for {q}, but I could not pick the video myself"
        step["video"], step["title"] = video
        got = m.ui("youtube", 60, url=f"https://www.youtube.com/watch?v={video[0]}",
                   **({"last": step["last"]} if step.get("last") else {}))
        return f"Playing {video[1]} on YouTube" if got["playing"] else \
            f"Opened {video[1]} on YouTube, but I could not confirm it started. Press play if it is quiet"
    inside = m.has_player()                # Touge's own Music tab, not one more browser tab
    app = not inside and m.has_link("spotify")
    if q:
        uri = "spotify:search:" + quote(q) if app else \
            f"https://open.spotify.com/search/{quote(q, safe='')}/tracks"
    else:
        uri = "spotify:collection:tracks" if app else "https://open.spotify.com/collection/tracks"
    got = m.ui("play", 70, uri=uri, query=q, **({"inside": True} if inside else {}),
               **({"last": step["last"]} if step.get("last") else {}))
    if got["playing"]:
        return f"Playing {got['playing']} on Spotify"
    if q and got.get("why") == "missing":
        return (f"I could not find {q} on Spotify, so I played nothing. The search is open there. "
                "Say \"on YouTube\" to play it there")
    if got.get("why") == "pressed":
        return ("Pressed play on Spotify, but it did not start. Check that you are signed in to "
                "Spotify there")
    return "Opened Spotify, but I found no Play button. Check that you are signed in, then press play"


async def run_card(payload: dict, emit, m: Machine) -> tuple[list[str], list[str]]:
    """After the Yes: every step in order. A failed step stops the ones after it."""
    done: list[str] = []
    steps = payload["steps"]
    if time.time() - payload.get("made", 0) > CARD_TTL_S:
        return [], ["this card is more than a day old. Ask me again"]
    for i, s in enumerate(steps):
        name = f"task.{s['do']}"
        await emit("tool_call", name, tool=name)
        try:
            done.append(await asyncio.to_thread(perform, s, m))
        except Exception as e:
            why = str(e) if isinstance(e, TaskError) else f"{type(e).__name__}: {str(e)[:120]}"
            await emit("tool_result", f"{name} failed: {why}", ok=False, tool=name)
            left = len(steps) - i - 1
            return done, [why + (f" ({left} later step(s) not done)" if left else "")]
        await emit("tool_result", f"{name} ok", tool=name)
    return done, []


# ---- one conversation ------------------------------------------------------

class Ask(Exception):
    """A question for the user. `take(answer)` fills the gap and returns True, or False."""

    def __init__(self, text: str, take, options: list[str] | None = None, private: bool = False):
        super().__init__(text)
        self.text, self.take, self.options, self.private = text, take, options or [], private


_ON_PHONE = re.compile(r"\b(?:in|on) (?:my |the )?(?:mobile|phone|cell(?:phone)?|android)\b", re.I)
_NO = re.compile(r"^\W*(no|nope|cancel|stop|never ?mind|leave it|don'?t(?: send)?(?: it)?)\W*$", re.I)
_YES = re.compile(r"^\W*(yes|yep|yeah|yes please|go ahead|do it|send it|yes,? send(?: it)?)\W*$", re.I)


DIRECT = "whatsapp_direct"
_ASK_FIRST = re.compile(r"\bask (?:me )?(?:first )?before (?:you )?(?:send|sending|message|messaging)\b", re.I)
_JUST_SEND = re.compile(r"\b(?:send|message)\b.{0,30}\bwithout (?:asking|a yes|my yes|confirm\w*)\W*$", re.I)


class Tasks:
    def __init__(self, daemon):
        self.d = daemon
        self.m = Machine()
        self.m.see = self.screen_on
        self.roots = [expand(r) for r in daemon.cfg.file_roots]
        self._open: dict[str, dict] = {}       # trigger -> the question or card it may answer
        self._last: dict[str, dict] = {}       # trigger -> the last request, for corrections
        self._music: dict = {}                 # what YouTube played last, for "another song"
        self._player = ""                      # where music last played, for "play X" alone
        self.pilot = pilot.Pilot(self)         # uses the window in front, step by step

    def play(self, query: str) -> str:
        """The phone's song search: always Spotify. Blocking; raises TaskError."""
        self._player = "spotify"
        return perform({"do": "play", "query": query, "on": "spotify"}, self.m)

    # ---- plain messages go without a card ---------------------------------------

    def direct_on(self) -> bool:
        return self.d.router.settings.get(DIRECT, True) is not False

    def direct_switch(self, text: str, trigger: str) -> str | None:
        """The reply when the message says whether plain WhatsApp messages need a Yes."""
        if len(text) > 80:
            return None
        if _ASK_FIRST.search(text):
            self.d.router.settings.set(DIRECT, False)
            return "Okay, I'll ask for your Yes before every WhatsApp message."
        if _JUST_SEND.search(text):
            if trigger in ("phone", "app"):
                return "That can only be changed at the laptop."
            self.d.router.settings.set(DIRECT, True)
            return ("Okay, plain WhatsApp messages go at once. Files, emails and everything else "
                    "still wait for your Yes.")
        return None

    def _goes_now(self, rest: list[dict]) -> bool:
        """One WhatsApp text in the user's own words, and nothing else: no Yes card."""
        return (len(rest) == 1 and rest[0]["do"] == "send" and rest[0]["via"] == "whatsapp"
                and not rest[0].get("path") and rest[0].get("typed") is True
                and self.direct_on() and redact_obj(rest) == rest)

    # ---- looking at the screen ------------------------------------------------

    def screen_on(self) -> bool:
        return self.d.router.settings.get(screen.SETTING, False) is True

    def set_screen(self, on: bool, by: str) -> None:
        self.d.router.settings.set(screen.SETTING, bool(on))
        self.d.log.emit("system", f"screen reading {'on' if on else 'off'}", trigger=by)

    def screen_switch(self, text: str, trigger: str) -> str | None:
        """The reply when the message turns screen reading on or off, or answers the offer to."""
        on = screen.switch(text)
        p = self._pending(trigger)
        if on is None and p and p.get("screen"):
            if _YES.match(text):
                on = True
            elif _NO.match(text):
                self._open.pop(self._who(trigger), None)
                return "Okay, screen reading stays off."
        if on is None:
            return None
        if on and trigger in ("phone", "app"):
            return "Screen reading can only be turned on at the laptop."
        if p and p.get("screen"):
            self._open.pop(self._who(trigger), None)
        self.set_screen(on, trigger)
        return ("Screen reading is on. I look only when you ask or to check a step, the text stays "
                "on this laptop, and I skip password and private windows. Ask me what's on your "
                "screen; say \"turn off screen reading\" to stop.") if on else "Screen reading is off."

    def offer_screen(self, trigger: str) -> str:
        if trigger in ("phone", "app"):
            return "Screen reading is off. Turn it on at the laptop: say \"turn on screen reading\"."
        self._open[self._who(trigger)] = {"screen": True, "at": time.monotonic()}
        return ("Screen reading is off. Turn it on? The text I read stays on this laptop and is "
                "not saved. Reply \"yes\".")

    # one laptop conversation, one for each kind of phone
    @staticmethod
    def _who(trigger: str) -> str:
        return trigger if trigger in ("phone", "app") else "laptop"

    def _pending(self, trigger: str) -> dict | None:
        p = self._open.get(self._who(trigger))
        if p and time.monotonic() - p["at"] > ASK_TTL_S:
            self._open.pop(self._who(trigger), None)
            return None
        return p

    def wants(self, text: str, trigger: str) -> bool:
        """Should this message come here? Answers to an open question do too."""
        p = self._pending(trigger)
        if p and "card" in p:
            if _YES.match(text) or _NO.match(text):
                return True
        elif p and "ask" in p and (_NO.match(text) or len(text) <= 120):
            return True
        return contacts.parse(text) is not None or looks_like_task(
            text, self._before(trigger) is not None)

    def _before(self, trigger: str) -> dict | None:
        """The request a correction would be about, while it is fresh."""
        last = self._last.get(self._who(trigger))
        return last if last and time.monotonic() - last["at"] <= ASK_TTL_S else None

    def _note(self, trigger: str, asked: str, steps: list[dict]) -> None:
        """Kept in memory only, and later shown to the model: the user's own words and which
        kinds of step ran. Never a file name, number, address or reply."""
        did = ", ".join(s["do"] + (f" on {s.get('on') or s.get('via')}"
                                   if s.get("on") or s.get("via") else "") for s in steps)
        self._last[self._who(trigger)] = {"asked": asked[-600:], "did": did or "nothing",
                                          "at": time.monotonic()}

    async def handle(self, text: str, trigger: str, plan, emit) -> dict | None:
        """{"text", "private"} or None when the message is not a task after all.
        `plan(text, before)` is the model call: it returns the parsed JSON or None."""
        who = self._who(trigger)
        p = self._pending(trigger)
        if p:
            self._open.pop(who, None)
            if "card" in p:
                got = await self._answer_card(p, text, trigger)
                if got:
                    return got
            elif "ask" not in p:
                pass
            elif _NO.match(text):
                return _say("Okay, I left it.")
            elif not looks_like_task(text) and contacts.parse(text) is None:
                try:
                    ok = p["ask"].take(text)
                except contacts.ContactError as e:
                    self._open[who] = {**p, "at": time.monotonic()}
                    return _say(str(e))
                if ok:
                    return await self._go(p["steps"], trigger, emit)
                if re.fullmatch(r"\W*#?\d+\W*", text):
                    self._open[who] = {**p, "at": time.monotonic()}
                    return _say("That number isn't on the list. " + p["ask"].text, p["ask"].private)
                return None                    # they moved on to something else
        saved = contacts.parse(text)
        if saved:
            try:
                row = contacts.save(*saved)
            except contacts.ContactError as e:
                return _say(str(e))
            bits = [contacts.show_phone(row["phone"])] if row["phone"] else []
            bits += [row["email"]] if row["email"] else []
            return _say(f"Saved {row['name']}: {', '.join(bits)}.", True)
        last = self._before(trigger)
        if not looks_like_task(text, last is not None):
            return None
        self.m.warm()                          # gets ready while the words are being read
        prompt = claude_prompt(text)
        quick = None if prompt else direct(text)
        if prompt:
            steps = [{"do": "ask_claude", "prompt": prompt}]
        elif quick:
            steps = quick
            for s in steps:
                s["typed"] = _word_for_word(s, text)
            self._note(trigger, text, steps)
        else:
            if (last and chats.about_messages(last["asked"]) and not chats.about_messages(text)
                    and looks_like_task(text) and not _FIX.search(text)):
                last = None                # its own request: a cloud model may read it, alone
            got = await plan(text, last)
            asked = last["asked"] if last else ""
            steps = validate(got, text) or (validate(got, text, asked) if last else [])
            if not steps:
                return None
            for s in steps:
                s["typed"] = _word_for_word(s, text)
            if last and validate(got, text) != steps:       # it leaned on the earlier words
                self._note(trigger, f"{asked} / {text}", steps)
            else:
                self._note(trigger, text, steps)
            if _ON_PHONE.search(text):
                return _say("I can only open and play things on the laptop, not on your phone.")
        if last and p and "card" in p:                      # the new request replaces that card
            card = self.d.approvals.get(p["card"])
            if card and card["status"] == "pending" and _FIX.search(text):
                self.d.approvals.finish(p["card"], "expired", "replaced by a corrected request")
        return await self._go(steps, trigger, emit)

    async def _answer_card(self, p: dict, text: str, trigger: str) -> dict | None:
        yes = bool(_YES.match(text))
        if not yes and not _NO.match(text):
            return None
        card = self.d.approvals.get(p["card"])
        if not card or card["status"] != "pending":
            return None
        if yes and trigger == "voice":
            self._open[self._who(trigger)] = p
            return _say("I don't take a Yes by voice, in case I misheard. Press Yes on the card, "
                        "or type it.")
        try:
            res = await self.d.decide(p["card"], yes, trigger)
        except ValueError as e:
            return _say(f"Not done: {e}.")
        if not yes:
            return _say("Okay, I won't do it.")
        return _say(res.get("result", "").replace("; ", ". ").rstrip(".") + ".", True)

    async def _go(self, steps: list[dict], trigger: str, emit) -> dict | None:
        """Resolve everything first, so nothing starts if a later step has a question."""
        if self.d.router.privacy and any(s["do"] in OUTBOUND for s in steps):
            return _say("Local-only mode is on, so I can't use the internet, WhatsApp, Gmail, "
                        "Spotify or Claude. Turn it off first.")
        try:
            await asyncio.to_thread(self._resolve, steps)
        except Ask as a:
            self._open[self._who(trigger)] = {"ask": a, "steps": steps, "at": time.monotonic()}
            text = a.text + "".join(f"\n{i}. {o}" for i, o in enumerate(a.options, 1))
            return _say(text, a.private)
        except TaskError as e:
            return _say(_cap(str(e)) + ".", True)
        except gg.NeedsLogin as e:
            return _say(str(e))
        if any(s.get("skip") for s in steps):
            return None

        cut = next((i for i, s in enumerate(steps) if needs_yes(s)), len(steps))
        if self._goes_now(steps[cut:]):
            cut = len(steps)
        said: list[str] = []
        for s in steps[:cut]:
            name = f"task.{s['do']}"
            await emit("tool_call", name, tool=name)
            try:
                said.append(await asyncio.to_thread(perform, s, self.m))
            except TaskError as e:
                await emit("tool_result", f"{name} failed: {e}", ok=False, tool=name)
                said.append(f"That step didn't work: {e}")
                rest = len(steps) - len(said)
                if rest:
                    said.append(f"I did not do the other {rest} step(s)")
                return _say(". ".join(said) + ".", _has_path(steps) or cut > 0 and steps[cut - 1]["do"] == "send")
            await emit("tool_result", f"{name} ok", tool=name)
            if s.get("video"):
                self._music = {"query": s["query"], "ids": [*s["skip_ids"], s["video"]][-30:],
                               "title": s["title"]}
        rest = steps[cut:]
        if not rest:
            return _say(". ".join(said) + ".", _has_path(steps) or cut > 0 and steps[cut - 1]["do"] == "send")
        payload = {"steps": rest, "made": time.time()}
        if redact_obj(payload) != payload:
            return _say("That looks like it holds a password or key, so I won't send it.", True)
        title = _card_title(rest)
        cid = self.d.approvals.add(KIND, title, payload)
        await emit("approval_requested", f'"{title}"', card_id=cid)
        self._open[self._who(trigger)] = {"card": cid, "at": time.monotonic()}
        self.m.warm()                          # so the Yes acts at once
        lines = [". ".join(said) + "."] if said else []
        lines.append(f"Waiting for your Yes (card #{cid}):")
        lines += [f"- {x}" for x in card_plan(payload)]
        lines.append("Press Yes on the card in the Inbox." if trigger == "voice"
                     else 'Reply "yes" or press Yes in the Inbox.')
        return _say("\n".join(lines), True)

    # ---- filling the gaps ----------------------------------------------------

    def _resolve(self, steps: list[dict]) -> None:
        """Turn words into real files, people, apps and links. Raises Ask or TaskError."""
        last: str | None = None                # the file the chain is about
        for s in steps:
            do = s["do"]
            if do in ("open_file", "copy_file", "send") and s.get("file") and not s.get("path"):
                s["path"] = last if last and _is_this(s["file"]) else self._file(s)
            if s.get("path") and do != "open_folder" and do != "open_app":
                last = s["path"]
            if do in ("copy_file", "send") and s.get("path"):
                s["stamp"] = _stamp(Path(s["path"]))
            if do == "open_folder" and not s.get("path"):
                p = folder_named(s["folder"], self.roots)
                if not p:
                    raise TaskError(f"I can't find a folder called {s['folder']}")
                s["path"] = str(p)
            if do == "copy_file" and s.get("to") and not s.get("folder"):
                p = folder_named(s["to"], self.roots)
                if not p:
                    raise TaskError(f"I can't find a folder called {s['to']}")
                s["folder"] = str(p)
            if do == "play":
                self._song(s)
            if do == "open_site":
                self._site(s)
            if do == "open_app" and not s.get("id"):
                self._app(s, alone=len(steps) == 1)
            if do == "send":
                self._person(s)
        if last:                               # "open file explorer" shows the file itself
            for s in steps:
                if s["do"] == "open_app" and s.get("id") == "Microsoft.Windows.Explorer":
                    s["path"] = last

    def _song(self, s: dict) -> None:
        bare = all(w in _ANOTHER | _ANY_SONG | {"one"} for w in _tokens(s["query"]))
        if s.get("again") and (bare or _said(s["query"], self._music.get("query", ""))):
            # the next video for the same words, else ask
            s["again"] = False
            if self._music and s["on"] in ("", "youtube"):
                s.update(on="youtube", query=self._music["query"], skip_ids=self._music["ids"])
            elif bare:
                s["query"], s["any"] = "", False
        if not s["query"] and not s.get("any"):
            def name(answer: str) -> bool:
                if len(_tokens(answer)) > 12:
                    return False
                s["query"] = answer.strip()
                return True

            raise Ask("Which song or artist should I play?", name)
        if not s["on"]:
            s["on"] = self._player or ("spotify" if self.d.router.settings.get(SPOTIFY_USED, False)
                                       or self.m.has_link("spotify") else "youtube")
        if s["on"] == "youtube" and not s["query"]:
            s["query"] = "popular songs mix"
        self._player = s["on"]
        s["last"] = self._music.get("title", "")
        if s["on"] == "youtube" and not s.get("skip_ids"):
            s["skip_ids"] = []

    def _file(self, step: dict) -> str:
        query = step["file"]

        def choose(paths: list[str], why: str):
            def take(answer: str) -> bool:
                i = _choice(answer, [Path(p).name for p in paths])
                if i is None:
                    return False
                step["path"] = paths[i]
                return True

            raise Ask(why, take, [f"{Path(p).name}  ({_short(Path(p).parent)})" for p in paths],
                      private=True)

        if _is_this(query):
            picked = [p for p in self.m.selected() if Path(p).is_file()]
            for p in picked:
                if is_denied_file(Path(p)):
                    raise TaskError(f"{Path(p).name} is on my never-share list")
            if len(picked) == 1:
                return picked[0]
            if picked:
                choose(picked[:9], "You have several files selected. Which one?")

            def rename(answer: str) -> bool:
                if len(_tokens(answer)) > 12:
                    return False
                step["file"] = answer
                return True

            raise Ask("Which file? Tell me its name, or click it in File Explorer and say "
                      '"the file" again.', rename)
        paths, sure = find_files(query, self.roots)
        if not paths:
            raise TaskError(f"I can't find a file matching \"{query}\" in your folders")
        if sure:
            return str(paths[0])
        choose([str(p) for p in paths], "Several files match. Which one?")

    def _app(self, s: dict, alone: bool) -> None:
        want = " ".join(_tokens(s["app"])).removesuffix(" app")
        want = {"explorer": "file explorer", "files": "file explorer", "chrome": "google chrome",
                "edge": "microsoft edge", "vs code": "visual studio code", "vscode":
                "visual studio code", "powerpoint": "powerpoint", "calc": "calculator"}.get(want, want)
        apps = self.m.apps()
        by = {" ".join(_tokens(n)): (n, i) for n, i in reversed(apps)}
        hit = by.get(want)
        if want == "spotify" and self.m.has_player():
            hit = None                         # it lives in Touge's Music tab
        if not hit and want in SITES:
            s.update(do="open_site", site=want, search="")
            return self._site(s)
        if not hit:
            near = [k for k in by if set(want.split()) <= set(k.split())
                    and not re.search(r"\b(uninstall|help|readme|documentation|website)\b", k)]
            near = near or difflib.get_close_matches(want, list(by), 1, 0.75)
            site = difflib.get_close_matches(want, list(SITES), 1, 0.75)
            if not near and site:
                s.update(do="open_site", site=site[0], search="")
                return self._site(s)
            if len(near) > 1:
                opts = sorted(near, key=len)[:9]

                def take(answer: str) -> bool:
                    i = _choice(answer, opts)
                    if i is None:
                        return False
                    s["app"], s["id"] = by[opts[i]]
                    return True

                raise Ask("Which app?", take, [by[k][0] for k in opts])
            hit = by[near[0]] if near else None
        if not hit:
            if alone:                          # "open problems in graph theory": a normal chat
                s["skip"] = True
                return
            raise TaskError(f"I can't find an app called {s['app']}")
        s["app"], s["id"] = hit

    @staticmethod
    def _site(s: dict) -> None:
        name = s["site"].lower().strip()
        key = re.sub(r"^(www\.)?|\.(com|org|in)$", "", name).replace("google maps", "maps")
        key = next(iter(difflib.get_close_matches(key, list(SITES), 1, 0.8)), key)
        known = SITES.get(key)
        q = s.get("search", "")
        if known:
            s["url"] = known[1].format(q=quote_plus(q)) if q and known[1] else known[0]
        elif re.fullmatch(r"(https?://)?[a-z0-9-]+(\.[a-z0-9-]+)+(/[\w./?=&%#-]*)?", name):
            s["url"] = s["site"] if name.startswith("http") else "https://" + s["site"]
        else:
            raise TaskError(f"I don't know the web address of {s['site']}. Tell me the address")

    def _person(self, s: dict) -> None:
        path = Path(s["path"]) if s.get("path") else None
        if not s.get("name"):
            typed = contacts.EMAIL.fullmatch(s["to"].strip())
            rows = contacts.find(s["to"])
            if typed:
                s["name"], s["email"], s["via"] = s["to"], s["to"].strip(), "gmail"
            elif len(rows) > 1:
                def take(answer: str) -> bool:
                    i = _choice(answer, [r["name"] for r in rows])
                    if i is None:
                        return False
                    s.update(name=rows[i]["name"], phone=rows[i]["phone"], email=rows[i]["email"])
                    return True

                raise Ask(f"Which {s['to']}?", take, [r["name"] for r in rows[:9]], private=True)
            elif rows:
                s.update(name=rows[0]["name"], phone=rows[0]["phone"], email=rows[0]["email"])
            else:
                s.update(name=s["to"].title() if s["to"].islower() else s["to"], phone="", email="")
        if s["via"] == "any":
            s["via"] = "whatsapp" if s.get("phone") or not s.get("email") else "gmail"
        if s["via"] == "whatsapp" and not s.get("phone"):
            s["search"] = s["to"]              # no saved number: WhatsApp's own search finds them
        if s["via"] == "gmail" and not s.get("email"):
            self._email(s)
        if path:
            size = s["stamp"][0]
            limit = MAX_FILE if s["via"] == "gmail" else MAX_WHATSAPP
            if size > limit:
                raise TaskError(f"{path.name} is {_size(size)}, over the {limit // 1048576} MB I can send")
            if is_denied_file(path):
                raise TaskError(f"{path.name} is on my never-share list")
        if s["via"] == "gmail":
            s["subject"] = path.name if path else " ".join(s["text"].split())[:60]
            s["text"] = s["text"] or f"Hi {s['name']},\n\nThe file is attached."
        else:
            s["text"] = s["text"] or f"Hi {s['name']}, here is the file."

    def _email(self, s: dict) -> None:
        """No saved address: look at who the user has mailed before. The address goes on the
        card, so the user sees it before anything is sent."""
        try:
            people = gg.find_people(s["to"])
        except gg.NeedsLogin:
            raise
        except Exception:
            people = []

        def take(answer: str) -> bool:
            mail = contacts.EMAIL.search(answer)
            i = None if mail else _choice(answer, [f"{n} {e}" for n, e in people])
            if not mail and i is None:
                return False
            s["email"] = mail.group(0) if mail else people[i][1]
            contacts.save(s["name"], "", s["email"])
            return True

        if len(people) == 1:
            s["email"] = people[0][1]
            return
        if people:
            raise Ask(f"Which address is {s['name']}'s?", take, [f"{n} <{e}>" for n, e in people],
                      private=True)
        raise Ask(f"What is {s['name']}'s email address? I'll remember it.", take)


def _word_for_word(step: dict, text: str) -> bool:
    """Is this message exactly what the user typed or said, in a short request? Long or pasted
    text may hold someone else's words, so it keeps the card."""
    words = " ".join(step.get("text", "").lower().split())
    return (step["do"] == "send" and not step.get("file") and bool(words)
            and len(text) <= 400 and "\n" not in text.strip()
            and words in " ".join(text.lower().split()))


def _is_this(query: str) -> bool:
    return all(w in _THIS for w in _tokens(query))


def _choice(answer: str, names: list[str]) -> int | None:
    """Which option the reply means: its number, "the first one", or words only it has."""
    words = _tokens(answer)
    order = {"first": 0, "second": 1, "third": 2, "fourth": 3, "last": len(names) - 1}
    m = re.fullmatch(r"\W*(?:number |no\.? |#|option )?(\d+)\W*", answer, re.I)
    if m:
        i = int(m.group(1)) - 1
        return i if 0 <= i < len(names) else None
    if len(words) <= 4:
        for w in words:
            if w in order and order[w] < len(names):
                return order[w]
    key = [w for w in words if w not in _NOISE]
    hits = [i for i, n in enumerate(names) if key and set(key) <= set(_tokens(n.replace("_", " ")))]
    return hits[0] if len(hits) == 1 else None


def _has_path(steps: list[dict]) -> bool:
    return any(s.get("path") for s in steps)


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _say(text: str, private: bool = False) -> dict:
    """`private`: names a file, a person's details or mail. Stays off Telegram and cloud models."""
    return {"text": text, "private": private}
