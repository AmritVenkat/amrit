"""Spotify in the Music tab: requests go there, the phone sees what plays, web pages stay out."""

import asyncio
import re
from pathlib import Path

from amrit import desktop_ctl, tasks, ui_worker
from amrit.remote import POLLED, REMOTE_ALLOWED, remote_params
from amrit.robot.panel import ALLOWED
from tests.test_tasks import files, say, setup, text  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]


def with_tab(files, steps):  # noqa: F811
    d, _ = setup(files, steps)
    d.tasks.m.inside = True
    return d


def ask(d, method, **params):
    out = []

    async def send(m):
        out.append(m)

    asyncio.run(getattr(d, f"_m_{method}")(params, send, None))
    return out[-1]


def report(d, **m):
    return ask(d, "music_report", **{"open": True, "playing": True, "title": "Believer",
                                     "artist": "Imagine Dragons", **m})


def test_play_uses_the_music_tab_even_with_the_spotify_app(files):  # noqa: F811
    d = with_tab(files, [{"do": "play", "query": "believer", "on": "spotify"}])
    d.tasks.m.spotify = True
    assert text(say(d, "play believer on spotify")) == "Playing Believer by Imagine Dragons on Spotify."
    job, f = d.tasks.m.did[0]
    assert job == "play" and f["inside"] and f["uri"].startswith("https://open.spotify.com/search/")


def test_open_spotify_opens_the_music_tab(files):  # noqa: F811
    d = with_tab(files, [{"do": "open_app", "app": "Spotify"}])
    d.tasks.m.apps = lambda: [("Spotify", "sp")]
    say(d, "open spotify")
    assert d.tasks.m.did == [("player", {"url": "https://open.spotify.com"})]


def test_plain_play_goes_to_spotify_once_it_has_been_used(files):  # noqa: F811
    d = with_tab(files, [{"do": "play", "query": "believer", "on": ""}])
    say(d, "play believer")
    assert d.tasks.m.did[0][0] == "search"            # never used here: YouTube, as before
    d = with_tab(files, [{"do": "play", "query": "believer", "on": ""}])
    report(d)
    say(d, "play believer")
    assert d.tasks.m.did[0][0] == "play"


def test_phone_sees_what_plays_until_the_app_goes_quiet(files):  # noqa: F811
    d = with_tab(files, [])
    off = {"type": "music", "open": False, "playing": False, "title": "", "artist": ""}
    assert ask(d, "music") == off
    report(d, extra="x", title="T" * 500)
    now = ask(d, "music")
    assert now["playing"] and now["title"] == "T" * 200 and "extra" not in now
    d._music_at -= 60
    assert ask(d, "music") == off
    assert "TTT" not in str(d.log.query(limit=50))    # song names are not logged


def test_phone_plays_a_song(files):  # noqa: F811
    d = with_tab(files, [])
    got = ask(d, "music_play", query="  believer ")
    assert got == {"type": "music_play", "message": "Playing Believer by Imagine Dragons on Spotify."}
    assert ask(d, "music_play", query=" ")["type"] == "error"
    d.tasks.m.fail = "play"
    assert ask(d, "music_play", query="believer")["type"] == "error"
    assert d._music_busy is False


def test_local_only_mode_keeps_spotify_off(files):  # noqa: F811
    d = with_tab(files, [])
    d.router.set_privacy(True)
    assert "Local-only" in ask(d, "music_play", query="believer")["message"]
    assert d.tasks.m.did == []


def test_who_may_call_what():
    assert {"music", "music_play"} <= REMOTE_ALLOWED and "music" in POLLED
    assert "music_report" not in REMOTE_ALLOWED and "music_report" not in ALLOWED
    assert remote_params("music_play", {"query": "x" * 500, "on": "youtube"}) == {"query": "x" * 120}
    assert remote_params("music", {"title": "x"}) == {}


def test_launch_passes_the_page(monkeypatch, tmp_path):
    ran = []
    monkeypatch.setattr(desktop_ctl, "find_exe", lambda: tmp_path / "a.exe")
    monkeypatch.setattr(desktop_ctl.subprocess, "Popen", lambda args, **kw: ran.append(args[1:]))
    desktop_ctl.launch(music="https://open.spotify.com/search/a%20b/tracks")
    assert ran == [["--music=https://open.spotify.com/search/a%20b/tracks"]]


def test_worker_falls_back_to_the_browser(monkeypatch):
    monkeypatch.setattr(ui_worker, "player_window", lambda: 0)
    monkeypatch.setattr(desktop_ctl, "launch", lambda **kw: None)
    opened = []
    monkeypatch.setattr(ui_worker, "open_front", lambda *a: opened.append(a) or 1)
    assert ui_worker.do_player({"url": "https://open.spotify.com"}) == {}
    assert opened == [("path", "https://open.spotify.com", "spotify")]


def test_the_two_sides_agree():
    rs = (ROOT / "desktop/src/music.rs").read_text(encoding="utf-8")
    assert re.search(r'TITLE: &str = "(.+?)"', rs).group(1) == ui_worker.PLAYER_TITLE
    cap = (ROOT / "desktop/capabilities/default.json").read_text(encoding="utf-8")
    assert "music" not in cap and "remote" not in cap     # Spotify's pages get no permissions
