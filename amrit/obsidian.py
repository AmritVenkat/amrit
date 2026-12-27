"""Amrit's memory as notes in an Obsidian vault, kept in step both ways.

SQLite stays the copy every chat reads. The vault folder holds:

  Memory.md      facts, one bullet each under a heading per kind. Edit, add, move or delete.
  Chat notes.md  short notes of past chats. Edit or delete. Private ones never go in.
  Projects.md    written by Amrit only, rebuilt when a project changes.

Each bullet ends in an Obsidian block id (`^f12` = fact 12, `^s3` = chat note 3). The last
synced text of each one is kept in ~/.amrit/obsidian.json, which tells an edit in the note
from an edit in Amrit. When both changed, the note wins. Text that is not a bullet under a
known heading is yours and is never touched.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path

from amrit import config, safety
from amrit.memory import Memory
from amrit.naming import bot_name
from amrit.redact import redact

KIND = "obsidian_connect"
MEMORY, CHATS, PROJECTS = "Memory.md", "Chat notes.md", "Projects.md"
SETTLE_S = 10        # leave a note alone this long after its last save: you may be typing
HEADINGS = {"profile": "Profile", "goal": "Goals", "skill": "Skills", "routine": "Routines",
            "preference": "Preferences", "note": "Notes"}
_BY_HEADING = {h.lower(): k for k, h in HEADINGS.items()} | {k: k for k in HEADINGS}
_HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")
_IDS = re.compile(r"\^([fs]\d+)[ \t]*\r?$", re.M)
_BULLET = re.compile(r"^([-*+] (?:\[.\] )?)(.*?)(?:(?:^|\s+)\^([fs]\d+))?\s*$")
_STAMP = re.compile(r"^\*\*[^*]*\*\*\s*")
_lock = threading.Lock()


# ---- the connection --------------------------------------------------------

def state_path() -> Path:
    return config.home() / "obsidian.json"


def load() -> dict:
    """{"path": folder or None, "base": {id: [section, text]}}"""
    try:
        s = json.loads(state_path().read_text(encoding="utf-8"))
        return {"path": s.get("path"), "base": dict(s.get("base") or {})}
    except FileNotFoundError:
        return {"path": None, "base": {}}
    except (ValueError, AttributeError) as e:
        raise ValueError(f"{state_path()} is damaged: {e}") from None


def _save(state: dict) -> None:
    _write(state_path(), json.dumps(state, ensure_ascii=False, indent=1))


def _write(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.amrit-tmp")
    tmp.write_bytes(text.encode("utf-8"))
    try:
        os.replace(tmp, path)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise


def check_folder(raw: str) -> Path:
    """The folder to use, or ValueError. Runs for the card and again after the Yes."""
    raw = str(raw or "").strip().strip('"')
    if not raw:
        raise ValueError("which folder? e.g. ~/Documents/Amrit")
    p = Path(os.path.expandvars(os.path.expanduser(raw)))
    if not p.is_absolute():
        raise ValueError("give the full path of the folder")
    p = p.resolve()
    data = config.home().resolve()
    if p == Path.home().resolve() or p == Path(p.anchor):
        raise ValueError("pick a folder of its own, not your home folder or a whole drive")
    if p == data or data in p.parents or p in data.parents:
        raise ValueError(f"pick a folder outside {data}")
    if any(safety.is_denied_dir(d) for d in (p, *p.parents)):
        raise ValueError("that folder is on the never-touch list")
    if p.exists() and not p.is_dir():
        raise ValueError("that is a file, not a folder")
    return p


def plan(payload: dict) -> list[str]:
    folder = payload["path"]
    steps = [f"Use the folder {folder} (created if missing)",
             f"Write {MEMORY}, {CHATS} and {PROJECTS} there and keep them up to date",
             f"Bullets you add, edit or delete in {MEMORY} and {CHATS} change "
             f"{bot_name()}'s memory too",
             "Chat notes made from your mail or files stay out"]
    if "onedrive" in folder.lower():
        steps.append("This folder is in OneDrive, so the notes are uploaded to your OneDrive")
    return steps


def connect(raw: str) -> Path:
    """Only actions.execute calls this, after a Yes."""
    folder = check_folder(raw)
    folder.mkdir(parents=True, exist_ok=True)
    with _lock:
        state = load()
        if state["path"] != str(folder):
            state = {"path": str(folder), "base": {}}
        _save(state)
    return folder


def disconnect() -> bool:
    """Stop syncing. The notes and Amrit's memory both stay as they are."""
    with _lock:
        state = load()
        if not state["path"]:
            return False
        _save({"path": None, "base": {}})
        return True


# ---- one note --------------------------------------------------------------

def _line(text: str) -> str:
    """One line that Obsidian shows as plain text: no remote images, HTML or inline scripts
    (repo and chat text is not always yours). Running it twice changes nothing."""
    text = " ".join(str(text).split())
    text = re.sub(r"(?<!\\)!\[", r"\\![", text)
    text = re.sub(r"(?<!\\)<(?=[A-Za-z/!%])", r"\\<", text)
    return text.replace("`$=", "` $=")


def _read(path: Path) -> str | None:
    try:
        return path.read_bytes().decode("utf-8-sig")
    except FileNotFoundError:
        return None


def _settling(path: Path) -> bool:
    try:
        return 0 <= time.time() - path.stat().st_mtime < SETTLE_S
    except FileNotFoundError:
        return False


def _merge(text: str | None, base: dict, store, intro: str) -> tuple[str, dict, dict]:
    """Bring one note and its table into step. Returns (new text, new base, counts)."""
    n = {"added": 0, "edited": 0, "removed": 0}
    blank = not (text or "").strip()      # missing or emptied file: rebuild, delete nothing
    nl = "\r\n" if text and "\r\n" in text else "\n"
    lines = intro.splitlines() if blank else text.splitlines()
    now = store.items()                   # {id: (section, text)}

    rows, section = [], None              # rows: [line index, prefix, section, text, id]
    heads = dict(_headings(lines, store))
    for i, line in enumerate(lines):
        if i in heads:
            section = heads[i]
        elif (m := _BULLET.match(line)) and (section or m[3] in now):
            # under a heading of your own, a known bullet keeps its kind
            rows.append([i, m[1], section or now[m[3]][0], m[2].strip(), m[3]])
    # ids in places we don't edit (a code block, a nested bullet): still there, not deleted
    hidden = set(_IDS.findall(text or "")) - {r[4] for r in rows}

    # tie every bullet to a stored item: by id, else by the same words (a lost id)
    seen: set[str] = set()
    for r in rows:
        if r[4] in seen or r[4] not in now and r[4] not in base:
            r[4] = None
        if r[4]:
            seen.add(r[4])
    for r in rows:
        if r[4] is None and r[3]:
            r[4] = next((k for k, v in now.items()
                         if k not in seen and v == (r[2], _line(r[3]))), None)
            if r[4]:
                seen.add(r[4])

    drop: set[int] = set()
    placed: set[str] = set()
    for i, prefix, sec, words, key in rows:
        if key is None:
            if not words:
                continue                  # an empty bullet you just started
            key = store.add(sec, words)
            if key is None:
                continue                  # this note takes no new bullets: leave it be
            n["added"] += 1
        elif key not in now or not words:
            drop.add(i)                   # gone in Amrit, or its text was cleared here
            if key in now:
                store.remove(key)
                n["removed"] += 1
            continue
        elif (sec, words) != tuple(base.get(key, now[key])) and (sec, _line(words)) != now[key]:
            store.edit(key, sec, words)
            n["edited"] += 1
        elif now[key][0] != sec:          # moved to another kind in Amrit
            drop.add(i)
            continue
        placed.add(key)
        lines[i] = f"{prefix}\0{key}"     # the text is filled in below, as stored
    if not blank:
        for key in base:
            if key in now and key not in seen and key not in hidden:
                store.remove(key)
                n["removed"] += 1

    now = store.items()
    for i, line in enumerate(lines):
        prefix, mark, key = line.partition("\0")
        if mark:
            lines[i] = f"{prefix}{now[key][1]} ^{key}" if key in now else ""
    lines = [x for i, x in enumerate(lines) if i not in drop]
    for sec in store.sections:
        new = [f"- {t} ^{k}" for k, (s, t) in now.items()
               if s == sec and k not in placed and k not in hidden]
        if new or blank:
            _insert(lines, store, sec, new)
    return nl.join(lines).rstrip() + nl, {k: list(v) for k, v in now.items()}, n


def _headings(lines: list[str], store) -> list[tuple[int, str | None]]:
    """[(line index, section or None)], skipping code blocks."""
    out, fenced = [], False
    for i, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif not fenced and (m := _HEADING.match(line)):
            out.append((i, store.section(m[1])))
    return out


def _insert(lines: list[str], store, section: str, new: list[str]) -> None:
    """Add bullets at the end of a section, making its heading if it is missing."""
    heads = _headings(lines, store)
    at = next((i for i, s in heads if s == section), None)
    if at is None:
        lines += ["", f"## {store.sections[section]}", ""]
        lines += new
        return
    end = next((i for i, _ in heads if i > at), len(lines))
    while end > at + 1 and not lines[end - 1].strip():
        end -= 1
    lines[end:end] = ([""] if end == at + 1 else []) + new


class _Facts:
    file, prefix, sections = MEMORY, "f", HEADINGS

    def __init__(self, memory: Memory):
        self.m = memory

    def section(self, heading: str) -> str | None:
        return _BY_HEADING.get(heading.lower())

    def items(self) -> dict:
        return {f"f{f['id']}": (f["kind"], _line(f["text"])) for f in self.m.facts()}

    def add(self, section: str, text: str) -> str:
        return f"f{self.m.add_fact(section, text, source='obsidian')}"

    def edit(self, key: str, section: str, text: str) -> None:
        self.m.edit_fact(int(key[1:]), text, section)

    def remove(self, key: str) -> None:
        self.m.remove_fact(int(key[1:]))


class _Chats:
    file, prefix, sections = CHATS, "s", {"chat": "Past chats"}

    def __init__(self, memory: Memory):
        self.m = memory

    def section(self, heading: str) -> str | None:
        return "chat" if heading.lower() == "past chats" else None

    def items(self) -> dict:
        return {f"s{s['id']}": ("chat", f"**{datetime.fromtimestamp(s['t']):%d %b %Y %H:%M}** "
                                        + _line(s["text"]))
                for s in self.m.summaries(1_000_000, include_private=False)}

    def add(self, section: str, text: str) -> None:
        return None

    def edit(self, key: str, section: str, text: str) -> None:
        text = _STAMP.sub("", text)
        if text:
            self.m.edit_summary(int(key[1:]), text)

    def remove(self, key: str) -> None:
        self.m.remove_summary(int(key[1:]))


def _intro(store) -> str:
    if store.file == MEMORY:
        return (f"# What {bot_name()} knows about me\n\n"
                f"Add, edit, move or delete bullets under the headings below. {bot_name()} picks "
                "up changes within a minute. Leave the `^f1` codes at the end of the lines.\n")
    return (f"# Chat notes\n\nShort notes {bot_name()} keeps of past chats. Edit or delete them "
            "here. Notes made from your mail or files are left out.\n")


def _projects_text(projects: list[dict]) -> str:
    out = ["# Projects", "", f"{bot_name()} rebuilds this note from your git repos. "
           "Changes made here are lost.", ""]
    for p in projects:
        out += [f"## {_line(p['name'])}", "", f"- Folder: `{p['path']}`"]
        if p["stack"]:
            out.append("- Stack: " + _line(", ".join(p["stack"])))
        if p["last_commit_t"]:
            day = f"{datetime.fromtimestamp(p['last_commit_t']):%d %b %Y}"
            out.append(f"- Last commit: {day}, {_line(redact(p['last_commit_msg'][:200]))}")
        out += [f"- Uncommitted files: {p['dirty']}", f"- TODOs: {p['todos']}", ""]
    return "\n".join(out).rstrip() + "\n"


# ---- the sync --------------------------------------------------------------

def sync(memory: Memory, force: bool = False) -> dict | None:
    """One pass. None when not connected. `force` skips the wait after a save.

    Returns {"added", "edited", "removed", "written": [files], "waiting": [files]}."""
    with _lock:
        state = load()
        if not state["path"]:
            return None
        folder = Path(state["path"])
        if not folder.is_dir():
            raise ValueError(f"the Obsidian folder is missing: {folder}")
        out: dict = {"added": 0, "edited": 0, "removed": 0, "written": [], "waiting": []}
        for store in (_Facts(memory), _Chats(memory)):
            path = folder / store.file
            if not force and _settling(path):
                out["waiting"].append(store.file)
                continue
            text = _read(path)
            mine = {k: v for k, v in state["base"].items() if k.startswith(store.prefix)}
            new, base, n = _merge(text, mine, store, _intro(store))
            for k, v in n.items():
                out[k] += v
            if new != text:
                if _read(path) != text:   # saved while we worked: take it next time
                    out["waiting"].append(store.file)
                    continue
                _write(path, new)
                out["written"].append(store.file)
            if base != mine:
                state["base"] = {k: v for k, v in state["base"].items() if k not in mine} | base
                _save(state)
        path, text = folder / PROJECTS, _projects_text(memory.projects())
        if _read(path) != text:
            _write(path, text)
            out["written"].append(PROJECTS)
        return out
