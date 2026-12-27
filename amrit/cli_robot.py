"""CLI for Phase 6: the floating robot, voice, timers and autostart."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path

from rich.console import Console

from amrit.naming import bot_name
from amrit import client, config

console = Console(highlight=False)
err = Console(stderr=True, highlight=False)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "AmritAgent"
LEGACY_RUN_NAMES = ("AkshayaAgent", "BuddyAgent")


def _pythonw() -> str:
    w = Path(sys.executable).with_name("pythonw.exe")
    return str(w) if os.name == "nt" and w.exists() else sys.executable


# ---- robot ------------------------------------------------------------------

def robot_pid_path() -> Path:
    return config.home() / "robot.pid"


def robot_stop() -> bool:
    """Close the robot started by `akshaya robot` (and its window). True if one was running."""
    p = robot_pid_path()
    try:
        pid = int(p.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return False
    p.unlink(missing_ok=True)
    if os.name != "nt":
        return False
    r = subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    return r.returncode == 0


def robot_cmd(foreground: bool, no_voice: bool) -> int:
    try:
        import PySide6  # noqa: F401
    except ImportError:
        err.print('[red]The robot needs Qt.[/] Install it: pip install -e ".[robot]"')
        return 1
    if not asyncio.run(client.is_running()):
        from amrit.cli import daemon_start

        daemon_start()
    if foreground:
        from amrit.robot.app import main

        return main(with_voice=not no_voice)
    args = [_pythonw(), "-m", "amrit", "robot", "--foreground"] + (["--no-voice"] if no_voice else [])
    log = open(config.home() / "robot.log", "a", encoding="utf-8")
    kw: dict = {"stdout": log, "stderr": log, "stdin": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW
    proc = subprocess.Popen(args, **kw)
    robot_pid_path().write_text(str(proc.pid), encoding="utf-8")
    console.print(f"[green]🤖 {bot_name()} is on your screen[/] (bottom right). Click him for the menu, "
                  "drag him anywhere.")
    if not no_voice:
        cfg = config.load()
        console.print(f"   🎙 hold [bold]{cfg.ask_hotkey}[/] to talk, "
                      f"[bold]{cfg.dictate_hotkey}[/] to dictate into any app")
    return 0


# ---- timer ------------------------------------------------------------------

def timer_cmd(action: str, minutes: float | None, label: str, no_focus: bool) -> int:
    params: dict = {"action": action}
    if action == "start":
        params.update(minutes=minutes or 25, label=label, focus=not no_focus, by="you")
    try:
        res = asyncio.run(client.call("timer", params))
    except client.DaemonNotRunning as e:
        err.print(f"[red]{e}[/]")
        return 1
    if res.get("type") == "error":
        err.print(f"[red]✖ {res['message']}[/]")
        return 1
    t = res["timer"]
    if t:
        r = t["remaining_s"]
        kind = "🎯 Focus" if t["focus"] else "⏱ Timer"
        console.print(f"{kind}: [bold]{t['label']}[/]  {r // 60:02d}:{r % 60:02d} left"
                      + ("  [dim](Akshaya's notifications muted)[/]" if t["focus"] else ""))
    else:
        console.print("[dim]No timer running.[/]" if action != "stop" else "⏹ Timer stopped.")
    console.print(f"[dim]Focus today: {res['focus_today_min']:.0f} min[/]")
    return 0


# ---- voice ------------------------------------------------------------------

def voice_test(seconds: int) -> int:
    from amrit import voice_service as vs
    from amrit.voice import SAMPLE_RATE, cleanup

    cfg = config.load()
    chunks: list = []

    def callback(indata, frames, t, status):
        chunks.append(indata[:, 0].copy())

    try:
        import numpy as np

        with console.status(f"Loading speech model {cfg.whisper_model} "
                            "(first time downloads it)…"):
            model = vs.load_whisper(cfg.whisper_model, not cfg.privacy)
        stream = vs.open_mic(callback)
    except ImportError:
        err.print(vs.NEED_EXTRAS, style="red", markup=False)
        return 1
    except vs.VoiceError as e:
        err.print(f"[red]✖ {e}[/]")
        return 1
    except Exception as e:
        err.print(f"[red]✖ {vs.NO_MIC}[/] ({type(e).__name__})")
        return 1
    try:
        console.print(f"🎙 Speak for {seconds} seconds…")
        time.sleep(seconds)
    finally:
        stream.stop()
        stream.close()
    if not chunks:
        err.print(f"[red]✖ {vs.NO_MIC}[/]")
        return 1
    audio = np.concatenate(chunks)
    if float(np.abs(audio).max()) < 0.01:
        console.print("[yellow]! Very quiet: check the mic isn't muted (Windows Settings → "
                      "Privacy → Microphone).[/]")
    t0 = time.time()
    with console.status("Transcribing on this laptop…"):
        raw = vs.transcribe(model, audio) if len(audio) >= SAMPLE_RATE // 4 else ""
    console.print(f"[dim]heard:[/]   {raw or '(nothing)'}", highlight=False)
    console.print(f"[dim]cleaned:[/] [bold]{cleanup(raw) or '(nothing)'}[/]  "
                  f"[dim]{time.time() - t0:.1f}s, audio not saved[/]")
    return 0


def voice_cmd(action: str, words: list[str], seconds: int) -> int:
    if action == "test":
        return voice_test(seconds)
    from amrit import voice_service as vs

    cfg = config.load()
    try:
        if action == "voices":
            for name in vs.list_voices():
                console.print(name, markup=False)
            return 0
        text = " ".join(words).strip()
        if not text:
            err.print('[red]Usage:[/] akshaya voice say "text"')
            return 1
        vs.say_now(text, cfg.voice_rate, cfg.voice_name)
        return 0
    except ImportError:
        err.print(vs.NEED_EXTRAS, markup=False)
    except Exception as e:
        err.print(f"✖ Windows voice failed: {type(e).__name__}", markup=False)
    return 1


# ---- hands-free: say "Akshaya" ----------------------------------------------------

ENROLL_NAME = ["Akshaya"] * 4
ENROLL_TALK = ["Akshaya, what is on my calendar today?", "Akshaya, play some music on YouTube.",
               "Akshaya, open my downloads folder.", "Akshaya, remind me to call home tonight."]


def _record(seconds: float):
    """One clip from the microphone the wake word uses. Kept in memory only."""
    import numpy as np

    from amrit import wake

    chunks: list = []
    stream = wake.open_ear(lambda data, frames, t, status: chunks.append(data[:, 0].copy()))
    try:
        time.sleep(seconds)
    finally:
        stream.stop()
        stream.close()
    return np.concatenate(chunks) if chunks else np.zeros(0, "float32")


def wake_enroll() -> int:
    """Eight short clips -> ~/.amrit/voiceprint.json (numbers only, no recording is kept)."""
    import numpy as np

    from amrit import wake
    from amrit.daemon import _owner_only

    if not wake.models_ready():
        err.print(wake.NEED_MODELS, style="red", markup=False)
        return 1
    console.print("I'll learn your voice: 8 short lines, about a minute. Sit where you normally do, "
                  "in a quiet room.\nThe sound stays in memory and is thrown away afterwards.\n")
    clips = []
    lines = [(t, 2.5) for t in ENROLL_NAME] + [(t, 4.5) for t in ENROLL_TALK]
    for i, (line, seconds) in enumerate(lines, 1):
        for _ in range(3):
            console.input(f"[dim]{i}/8[/] Press Enter, then say: [bold]{line}[/] ")
            try:
                clip = _record(seconds)
            except ImportError:
                err.print(wake.NEED_PACKAGE, style="red", markup=False)
                return 1
            except Exception as e:
                err.print(f"✖ No microphone found ({type(e).__name__})", style="red", markup=False)
                return 1
            peak = float(np.abs(clip).max()) if len(clip) else 0.0
            if 0.02 <= peak < 0.99:
                clips.append(clip)
                break
            console.print("[yellow]! Too quiet.[/] Come closer and try that line again." if peak < 0.02
                          else "[yellow]! Too loud.[/] Move back a little and try that line again.")
        else:
            err.print("Your voice was not saved. Check the microphone in Windows Settings, then run "
                      "this again.")
            return 1
    with console.status("Learning your voice on this laptop…"):
        try:
            model = wake.load_speaker_model()
            vectors = [model.embed(wake.voiced(c)) for c in clips]
            spellings = wake.own_spellings(wake.heard_as(clips[:len(ENROLL_NAME)]))
        except ImportError:
            err.print(wake.NEED_PACKAGE, style="red", markup=False)
            return 1
    vector, threshold, own = wake.make_voiceprint(vectors)
    if min(own) < 0.3:
        err.print("Those clips didn't sound like one person, so nothing was saved. Try again "
                  "somewhere quieter.")
        return 1
    _owner_only(wake.save_voiceprint(vector, threshold, spellings))
    console.print(f"[green]✔ Saved.[/] Your clips match each other {min(own):.2f} to {max(own):.2f}; "
                  f"I'll answer from {threshold:.2f} up.", highlight=False)
    state = _wake_call("wake_state")
    if state and state.get("on"):
        _wake_call("wake_set", {"on": True})      # use the new voice at once
    else:
        console.print("Now turn it on: akshaya wake on")
    return 0


def _wake_call(method: str, params: dict | None = None) -> dict | None:
    from amrit import client

    try:
        return asyncio.run(client.call(method, params))
    except (client.DaemonNotRunning, OSError):
        return None


def wake_cmd(action: str) -> int:
    from amrit import wake

    if action == "setup":
        if wake.models_ready():
            console.print("✔ The wake word files are already here.")
            return 0
        if config.load().privacy:
            err.print("Local-only mode is on, so nothing is downloaded. Turn it off for this step.")
            return 1
        try:
            with console.status("Downloading the wake word files (47 MB, once)…"):
                wake.download_models()
        except (wake.WakeError, OSError) as e:
            err.print(f"✖ {e}", style="red", markup=False)
            return 1
        console.print("[green]✔ Ready.[/] Next: akshaya wake enroll")
        return 0
    if action == "enroll":
        return wake_enroll()
    if action == "forget":
        _wake_call("wake_set", {"on": False})
        wake.voiceprint_path().unlink(missing_ok=True)
        console.print("✔ Your voiceprint is deleted and hands-free listening is off.")
        return 0
    res = _wake_call("wake_state") if action == "status" else \
        _wake_call("wake_set", {"on": action == "on"})
    if res is None:
        err.print("Akshaya isn't running. Start it: akshaya start")
        return 1
    if res["type"] == "error":
        err.print(f"✖ {res['message']}", style="red", markup=False)
        return 1
    if res["on"]:
        who = "only your voice" if res["only_my_voice"] else "anyone's voice"
        console.print(f'[green]Listening for "Akshaya"[/], answering {who}. Off: akshaya wake off',
                      highlight=False)
        return 0
    console.print("Hands-free is off: the microphone is closed.")
    if action == "status":
        console.print("Next: akshaya wake " + ("setup" if not res["models"] else
                      "enroll" if not res["enrolled"] else "on"), highlight=False)
    return 0


# ---- autostart ------------------------------------------------------------------

def autostart_cmd(action: str) -> int:
    if os.name != "nt":
        err.print("Autostart is Windows-only for now.")
        return 1
    import winreg

    cmd = f'"{_pythonw()}" -m amrit start --tray --intro'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                        winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
        if action == "on":
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, cmd)
            for old in LEGACY_RUN_NAMES:
                try:
                    winreg.DeleteValue(k, old)
                except FileNotFoundError:
                    pass
            console.print("[green]✔ Akshaya starts when you sign in[/] (service + tray app).")
        elif action == "off":
            for name in (RUN_NAME, *LEGACY_RUN_NAMES):
                try:
                    winreg.DeleteValue(k, name)
                except FileNotFoundError:
                    pass
            console.print("✔ Autostart off.")
        else:
            try:
                val, _ = winreg.QueryValueEx(k, RUN_NAME)
                console.print(f"Autostart [green]on[/]: {val}")
            except FileNotFoundError:
                console.print("Autostart [dim]off[/]. Turn on: akshaya autostart on")
    return 0


# ---- wiring ----------------------------------------------------------------------

def add_parsers(sub) -> None:
    rb = sub.add_parser("robot", help="show the floating robot")
    rb.add_argument("--foreground", action="store_true", help=argparse_hidden())
    rb.add_argument("--no-voice", action="store_true", help="no push-to-talk hotkeys")
    tm = sub.add_parser("timer", help="focus timer: akshaya timer 25 \"essay\"")
    tm.add_argument("minutes", nargs="?", help="minutes, or 'stop' / 'status'")
    tm.add_argument("label", nargs="*")
    tm.add_argument("--no-focus", action="store_true", help="don't mute notifications")
    vo = sub.add_parser("voice", help="voice: test the mic, say something, list voices")
    vo.add_argument("action", choices=["test", "say", "voices"], nargs="?", default="test")
    vo.add_argument("text", nargs="*", help="what to say (akshaya voice say)")
    vo.add_argument("--seconds", type=int, default=4)
    wk = sub.add_parser("wake", help='hands-free: say "Akshaya" and talk')
    wk.add_argument("action", choices=["on", "off", "status", "setup", "enroll", "forget"],
                    nargs="?", default="status")
    sub.add_parser("doctor", help="check setup: what works, what's missing, how to fix")
    au = sub.add_parser("autostart", help="start Akshaya when you sign in")
    au.add_argument("action", choices=["on", "off", "status"], nargs="?", default="status")


def argparse_hidden():
    import argparse

    return argparse.SUPPRESS


def dispatch(args) -> int | None:
    if args.cmd == "robot":
        return robot_cmd(args.foreground, args.no_voice)
    if args.cmd == "timer":
        m = args.minutes
        if m in (None, "status"):
            return timer_cmd("status", None, "", False)
        if m == "stop":
            return timer_cmd("stop", None, "", False)
        try:
            minutes = float(m)
        except ValueError:
            err.print("[red]Usage:[/] akshaya timer 25 \"what you're doing\" | stop | status")
            return 1
        return timer_cmd("start", minutes, " ".join(args.label), args.no_focus)
    if args.cmd == "voice":
        return voice_cmd(args.action, args.text, args.seconds)
    if args.cmd == "wake":
        return wake_cmd(args.action)
    if args.cmd == "doctor":
        from amrit.doctor import run

        return run()
    if args.cmd == "autostart":
        return autostart_cmd(args.action)
    return None
