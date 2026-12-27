"""Memory as Obsidian notes: both directions, conflicts, and what must never be lost."""

import asyncio
import os
import sqlite3
import threading
import time

import pytest

from amrit import cli, client, config, obsidian
from amrit.memory import Memory
from amrit.remote import REMOTE_ALLOWED
from tests.test_recipes import with_daemon


@pytest.fixture
def mem():
    config.ensure_home()
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.row_factory = sqlite3.Row
    return Memory(db, threading.Lock())


@pytest.fixture
def vault(tmp_path):
    return obsidian.connect(str(tmp_path / "vault"))


def read(vault, name="Memory.md"):
    return (vault / name).read_text(encoding="utf-8")


def change(vault, old, new, name="Memory.md"):
    text = read(vault, name)
    assert old in text
    (vault / name).write_text(text.replace(old, new), encoding="utf-8")


def texts(mem):
    return {(f["kind"], f["text"]) for f in mem.facts()}


def test_moves_existing_memory_and_settles(mem, vault):
    mem.add_fact("goal", "Win a hackathon")
    mem.add_fact("skill", "Python")
    mem.add_summary("Talked about the robot")
    mem.add_summary("From your mail: the bank wrote", private=True)
    res = obsidian.sync(mem, force=True)
    assert set(res["written"]) == {"Memory.md", "Chat notes.md", "Projects.md"}
    text = read(vault)
    assert text.index("## Goals") < text.index("- Win a hackathon ^f1") < text.index("## Skills")
    chats = read(vault, "Chat notes.md")
    assert "Talked about the robot ^s1" in chats and "bank" not in chats
    again = obsidian.sync(mem, force=True)
    assert again == {"added": 0, "edited": 0, "removed": 0, "written": [], "waiting": []}


def test_changes_in_the_note_reach_memory(mem, vault):
    for kind, text in (("goal", "Win a hackathon"), ("goal", "Old goal"), ("skill", "Python")):
        mem.add_fact(kind, text)
    obsidian.sync(mem, force=True)
    change(vault, "Win a hackathon", "Win two hackathons")
    change(vault, "- Old goal ^f2\n", "")
    change(vault, "## Routines\n", "## Routines\n\n- Gym at 6\n")
    res = obsidian.sync(mem, force=True)
    assert (res["added"], res["edited"], res["removed"]) == (1, 1, 1)
    assert texts(mem) == {("goal", "Win two hackathons"), ("skill", "Python"),
                          ("routine", "Gym at 6")}
    assert "- Gym at 6 ^f4" in read(vault)
    # moved under another heading = another kind
    change(vault, "- Python ^f3\n", "")
    change(vault, "- Gym at 6 ^f4", "- Gym at 6 ^f4\n- Python ^f3")
    obsidian.sync(mem, force=True)
    assert ("routine", "Python") in texts(mem) and len(mem.facts()) == 3


def test_changes_in_amrit_reach_the_note(mem, vault):
    a, b = mem.add_fact("goal", "One"), mem.add_fact("goal", "Two")
    obsidian.sync(mem, force=True)
    mem.edit_fact(a, "One more")
    mem.remove_fact(b)
    mem.add_fact("goal", "Three")
    res = obsidian.sync(mem, force=True)
    text = read(vault)
    assert "- One more ^f1\n- Three ^f3" in text and "Two" not in text
    assert (res["added"], res["edited"], res["removed"]) == (0, 0, 0)
    mem.edit_fact(a, "One more", "skill")
    obsidian.sync(mem, force=True)
    assert read(vault).index("## Skills") < read(vault).index("One more")
    assert texts(mem) == {("skill", "One more"), ("goal", "Three")}


def test_note_wins_when_both_changed(mem, vault):
    a = mem.add_fact("goal", "One")
    obsidian.sync(mem, force=True)
    mem.edit_fact(a, "From chat")
    change(vault, "- One ", "- From Obsidian ")
    obsidian.sync(mem, force=True)
    assert texts(mem) == {("goal", "From Obsidian")}


@pytest.mark.parametrize("content", [None, "", "  \n\n"])
def test_missing_or_empty_note_never_deletes_memory(mem, vault, content):
    mem.add_fact("goal", "One")
    obsidian.sync(mem, force=True)
    if content is None:
        (vault / "Memory.md").unlink()
    else:
        (vault / "Memory.md").write_text(content, encoding="utf-8")
    assert obsidian.sync(mem, force=True)["removed"] == 0
    assert "- One ^f1" in read(vault) and len(mem.facts()) == 1


def test_missing_folder_is_an_error_not_a_delete(mem, vault):
    mem.add_fact("goal", "One")
    obsidian.sync(mem, force=True)
    vault.rename(vault.with_name("moved"))
    with pytest.raises(ValueError, match="missing"):
        obsidian.sync(mem, force=True)
    assert len(mem.facts()) == 1 and not vault.exists()


def test_your_own_text_stays(mem, vault):
    mem.add_fact("goal", "One")
    obsidian.sync(mem, force=True)
    mine = ("\nSome thoughts about [[Travel]].\n\n## Ideas\n\n- not a fact\n\n"
            "```\n# Goals\n- code, not a fact\n```\n")
    with open(vault / "Memory.md", "a", encoding="utf-8") as f:
        f.write(mine)
    mem.add_fact("goal", "Two")
    obsidian.sync(mem, force=True)
    assert read(vault).endswith(mine) and "- One ^f1\n- Two ^f2" in read(vault)
    assert texts(mem) == {("goal", "One"), ("goal", "Two")}


def test_renamed_heading_or_code_block_does_not_delete(mem, vault):
    mem.add_fact("goal", "One")
    mem.add_fact("skill", "Python")
    obsidian.sync(mem, force=True)
    change(vault, "## Goals", "## My big plans")
    change(vault, "- Python ^f2", "```\n- Python ^f2\n```")
    assert obsidian.sync(mem, force=True)["removed"] == 0
    assert texts(mem) == {("goal", "One"), ("skill", "Python")}
    assert read(vault).count("One") == 1 and read(vault).count("Python") == 1


def test_lost_id_and_copied_bullet(mem, vault):
    mem.add_fact("goal", "One")
    obsidian.sync(mem, force=True)
    change(vault, "- One ^f1", "- One")
    obsidian.sync(mem, force=True)
    assert "- One ^f1" in read(vault) and len(mem.facts()) == 1
    change(vault, "- One ^f1", "- One ^f1\n- Another ^f1")
    obsidian.sync(mem, force=True)
    assert texts(mem) == {("goal", "One"), ("goal", "Another")}


def test_waits_while_you_type(mem, vault):
    mem.add_fact("goal", "One")
    obsidian.sync(mem, force=True)
    change(vault, "- One ^f1", "- One ^f1\n- Lear")
    assert "Memory.md" in obsidian.sync(mem)["waiting"] and len(mem.facts()) == 1
    old = time.time() - 60
    os.utime(vault / "Memory.md", (old, old))
    assert obsidian.sync(mem)["added"] == 1


def test_secrets_and_active_content(mem, vault):
    mem.add_fact("note", "see ![x](http://evil.example/p.png) and <img src=x> and `$= 1`")
    obsidian.sync(mem, force=True)
    text = read(vault)
    assert r"\![x](" in text and r"\<img" in text and "`$=" not in text
    assert obsidian.sync(mem, force=True)["written"] == []
    key = "gsk_" + "a" * 30
    change(vault, "## Notes\n", f"## Notes\n\n- my key {key}\n")
    obsidian.sync(mem, force=True)
    assert key not in read(vault) and not any(key in f["text"] for f in mem.facts())
    assert key not in obsidian.state_path().read_text(encoding="utf-8")


def test_chat_notes_edit_and_delete(mem, vault):
    mem.add_summary("First")
    mem.add_summary("Second")
    obsidian.sync(mem, force=True)
    change(vault, "First", "Better", "Chat notes.md")
    lines = [x for x in read(vault, "Chat notes.md").splitlines() if "Second" not in x]
    (vault / "Chat notes.md").write_text("\n".join(lines + ["- my own line"]), encoding="utf-8")
    obsidian.sync(mem, force=True)
    assert [s["text"] for s in mem.summaries()] == ["Better"]
    assert "- my own line" in read(vault, "Chat notes.md")


def test_folder_rules(tmp_path):
    config.ensure_home()
    (tmp_path / "file").write_text("x")
    for bad in ("", "relative/x", "~", str(config.home()), str(config.home() / "v"),
                str(tmp_path), str(tmp_path / ".ssh" / "v"), str(tmp_path / "file"),
                tmp_path.anchor):
        with pytest.raises(ValueError):
            obsidian.check_folder(bad)


def test_daemon_needs_a_yes_then_syncs(tmp_path, capsys):
    folder = tmp_path / "Notes vault"

    async def fn(d):
        async def run(*argv):
            code = await asyncio.to_thread(cli.main, ["obsidian", *argv])
            return code, capsys.readouterr().out

        d.memory.add_fact("goal", "Win")
        code, out = await run("connect", str(folder))
        assert code == 0 and "inbox yes" in out and not folder.exists()
        card = d.approvals.list()[0]
        await run("connect", str(folder))
        assert d.approvals.pending_count() == 1       # asked twice, one card
        res = await client.call("decide", {"id": card["id"], "yes": True})
        assert res["status"] == "done" and "- Win ^f1" in read(folder)
        change(folder, "- Win ^f1", "- Win big ^f1")
        code, out = await run("sync")
        assert code == 0 and "1 edited" in out
        assert d.memory.facts()[0]["text"] == "Win big"
        assert (await run("disconnect"))[0] == 0
        assert (folder / "Memory.md").exists() and obsidian.load()["path"] is None

    with_daemon(fn)


def test_not_reachable_from_phone_or_window():
    from amrit.robot.panel import ALLOWED

    assert "obsidian" not in REMOTE_ALLOWED and "obsidian" not in ALLOWED
