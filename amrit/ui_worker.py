"""One job on the Windows desktop, in its own short-lived process.

`tasks.Machine` starts `python -m amrit.ui_worker`, writes one JSON job to stdin and reads one
JSON answer from stdout. A separate process keeps UI Automation (COM) out of the daemon's
memory and lets a stuck app be given up on. Nothing here decides anything: the caller has
already checked the job against the user's words, and got the Yes where one is needed.

Rule for everything that sends: prove the right box holds the right text before pressing
Enter or Send. If that can't be proved, stop and say so.
"""

from __future__ import annotations

import ctypes
import json
import os
import re
import sys
import time
from ctypes import wintypes
from pathlib import Path
from urllib.parse import quote

VK_RETURN, VK_CONTROL, VK_MENU, VK_END = 0x0D, 0x11, 0x12, 0x23
VK_A, VK_C, VK_V = 0x41, 0x43, 0x56
CF_UNICODETEXT, CF_HDROP = 13, 15
UIA_BUTTON, UIA_EDIT, UIA_DOCUMENT, UIA_HYPERLINK = 50000, 50004, 50030, 50005
UIA_TEXT_TYPE, UIA_IMAGE, UIA_GROUP = 50020, 50006, 50026
UIA_CONTROL_TYPE = 30003
UIA_INVOKE, UIA_VALUE, UIA_TEXT = 10000, 10002, 10014
# typing into these would run commands
SHELLS = {"cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "openconsole.exe",
          "conhost.exe", "mintty.exe", "wsl.exe", "bash.exe", "python.exe", "regedit.exe",
          "mmc.exe", "taskmgr.exe"}
# never press these by name, whatever was asked: money and destruction stay with the person
NEVER_CLICK = re.compile(r"\b(pay|buy|purchase|place order|checkout|check out|transfer|donate|"
                         r"delete|erase|format|uninstall|factory reset)\b", re.I)


class Stop(Exception):
    """A plain-English reason the job could not be done."""


def norm(s: str) -> str:
    return " ".join(re.sub(r"[\u200b-\u200f\u2060\ufeff\u00a0]", " ", s or "").split()).lower()


# ---- Win32 -----------------------------------------------------------------

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_P = ctypes.c_void_p
user32.GetForegroundWindow.restype = wintypes.HWND
user32.OpenInputDesktop.restype = _P
user32.CloseDesktop.argtypes = [_P]
user32.SetClipboardData.argtypes, user32.SetClipboardData.restype = [wintypes.UINT, _P], _P
user32.GetClipboardData.argtypes, user32.GetClipboardData.restype = [wintypes.UINT], _P
kernel32.GlobalAlloc.argtypes, kernel32.GlobalAlloc.restype = [wintypes.UINT, ctypes.c_size_t], _P
kernel32.GlobalLock.argtypes, kernel32.GlobalLock.restype = [_P], _P
kernel32.GlobalUnlock.argtypes = [_P]
kernel32.OpenProcess.restype = _P
kernel32.CloseHandle.argtypes = [_P]
_ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def check_unlocked() -> None:
    """Keys and pasting only reach an unlocked laptop."""
    desk = user32.OpenInputDesktop(0, False, 0x0001)
    if desk:
        user32.CloseDesktop(desk)
    front = user32.GetForegroundWindow()     # the lock picture is an ordinary window at first
    if not desk or (front and exe_of(front) in ("lockapp.exe", "logonui.exe")):
        raise Stop("the laptop is locked, so I can't use that app. Unlock it and ask me again")


def exe_of(hwnd) -> str:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)
    if not h:
        return ""
    try:
        buf, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        ok = kernel32.QueryFullProcessImageNameW(_P(h), 0, buf, ctypes.byref(size))
        return Path(buf.value).name.lower() if ok else ""
    finally:
        kernel32.CloseHandle(h)


def title_of(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buf, 512)
    return buf.value


def windows() -> list[tuple[int, str, str]]:
    """(handle, exe, title) of every visible titled window, front to back."""
    out: list[tuple[int, str, str]] = []

    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd) and title_of(hwnd):
            out.append((hwnd, exe_of(hwnd), title_of(hwnd)))
        return True

    user32.EnumWindows(_ENUM(each), 0)
    return out


def wait_for(fn, seconds: float, every: float = 0.3):
    end = time.monotonic() + seconds
    while True:
        got = fn()
        if got or time.monotonic() >= end:
            return got
        time.sleep(every)


def find_window(match, seconds: float = 12):
    return wait_for(lambda: next((w for w in windows() if match(w[1], w[2])), None), seconds)


def key(vk: int, up: bool = False) -> None:
    user32.keybd_event(vk, user32.MapVirtualKeyW(vk, 0), 2 if up else 0, 0)


def chord(*vks: int) -> None:
    for vk in vks:
        key(vk)
        time.sleep(0.02)
    for vk in reversed(vks):
        key(vk, up=True)


def focus(hwnd) -> None:
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    for _ in range(4):
        if user32.GetForegroundWindow() == hwnd:
            return
        key(VK_MENU)                      # Windows only lets the last-used app take the front
        user32.SetForegroundWindow(hwnd)
        key(VK_MENU, up=True)
        time.sleep(0.25)
    if user32.GetForegroundWindow() != hwnd:
        raise Stop("Windows would not bring that app to the front")


def need_front(hwnd) -> None:
    """Right before a key press: the person may have switched windows meanwhile."""
    if user32.GetForegroundWindow() != hwnd:
        raise Stop("another window came to the front, so I stopped before pressing anything")


# ---- clipboard -------------------------------------------------------------

def _clipboard(fmt: int, data: bytes) -> None:
    if not wait_for(lambda: user32.OpenClipboard(None), 2, 0.05):
        raise Stop("another app is holding the clipboard")
    try:
        user32.EmptyClipboard()
        mem = kernel32.GlobalAlloc(0x0042, len(data))
        ptr = kernel32.GlobalLock(mem)
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(mem)
        if not user32.SetClipboardData(fmt, mem):
            raise Stop("Windows would not take that on the clipboard")
    finally:
        user32.CloseClipboard()


def clip_file(path: str) -> None:
    header = (20).to_bytes(4, "little") + bytes(12) + (1).to_bytes(4, "little")   # DROPFILES
    _clipboard(CF_HDROP, header + (path + "\0\0").encode("utf-16-le"))


def clip_text(text: str) -> None:
    _clipboard(CF_UNICODETEXT, (text.replace("\n", "\r\n") + "\0").encode("utf-16-le"))


def read_clip_text() -> str | None:
    if not user32.OpenClipboard(None):
        return None
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        ptr = kernel32.GlobalLock(h)
        try:
            return ctypes.wstring_at(ptr) if ptr else None
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


# ---- UI Automation ---------------------------------------------------------

class UIA:
    def __init__(self):
        import comtypes.client

        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as api

        self.api = api
        self.root = comtypes.client.CreateObject(
            "{ff48dba4-60ef-4201-aa87-54103eef594e}", interface=api.IUIAutomation)

    def all(self, hwnd, *types: int) -> list:
        """Every element of these control types in the window. In browsers and web-based apps
        it looks inside the page only: WebView2 lists the same page dozens of times, and
        reading it from the window down takes 13 s instead of 0.1 s."""
        try:
            top = self.root.ElementFromHandle(hwnd)
            page = top.FindFirst(4, self.root.CreatePropertyCondition(
                UIA_CONTROL_TYPE, UIA_DOCUMENT))
            if page and page.CurrentFrameworkId == "Chrome":
                top = page
            out, seen = [], set()
            for t in types:
                found = top.FindAll(4, self.root.CreatePropertyCondition(UIA_CONTROL_TYPE, t))
                for i in range(found.Length):
                    el = found.GetElement(i)
                    rid = tuple(el.GetRuntimeId() or ())
                    if rid and rid in seen:
                        continue
                    seen.add(rid)
                    out.append(el)
            return out
        except Exception:                 # the page changed under us: the caller polls again
            return []

    @staticmethod
    def name(el) -> str:
        try:
            return el.CurrentName or ""
        except Exception:
            return ""

    def text(self, el) -> str:
        """What an input holds. Web pages expose it as a value or as a text range."""
        for pattern, iface, read in (
                (UIA_VALUE, self.api.IUIAutomationValuePattern, lambda p: p.CurrentValue),
                (UIA_TEXT, self.api.IUIAutomationTextPattern,
                 lambda p: p.DocumentRange.GetText(20000))):
            try:
                got = read(el.GetCurrentPattern(pattern).QueryInterface(iface))
            except Exception:
                continue
            if got and got.strip():
                return got
        return ""

    def press(self, el) -> None:
        try:
            el.GetCurrentPattern(UIA_INVOKE).QueryInterface(
                self.api.IUIAutomationInvokePattern).Invoke()
        except Exception as e:
            raise Stop("that button could not be pressed") from e

    def box_with(self, hwnd, text: str):
        """The input that already holds this text: proof that the link opened the right place."""
        want = norm(text)[:300]
        for el in self.all(hwnd, UIA_EDIT):
            if want and want in norm(self.text(el)):
                return el
        return None

    def button(self, hwnd, test, *types: int):
        return next((b for b in self.all(hwnd, *(types or (UIA_BUTTON,)))
                     if test(self.name(b))), None)


# ---- jobs ------------------------------------------------------------------

def open_uri(uri: str) -> None:
    try:
        os.startfile(uri)
    except OSError as e:
        raise Stop("Windows has no app for that link") from e


def do_selected(job) -> dict:
    """Files picked in the front File Explorer window."""
    import comtypes.client

    order = [w[0] for w in windows()]
    found: list[tuple[int, list[str]]] = []
    for w in comtypes.client.CreateObject("Shell.Application").Windows():
        try:
            items = w.Document.SelectedItems()
            paths = [items.Item(i).Path for i in range(items.Count)]
            if paths:
                found.append((order.index(w.HWND) if w.HWND in order else 999, paths))
        except Exception:                 # not a folder window
            continue
    return {"paths": min(found)[1] if found else []}


def do_clip_file(job) -> dict:
    clip_file(job["path"])
    return {}


def do_whatsapp(job) -> dict:
    """Open the chat by phone number with the text filled in, attach the file, press Send."""
    check_unlocked()
    ui, text, path = UIA(), job["text"], job.get("path")
    open_uri(f"whatsapp://send?phone={job['phone']}&text={quote(text)}")
    win = find_window(lambda exe, _: exe.startswith("whatsapp"), 20)
    if not win:
        raise Stop("WhatsApp did not open")
    hwnd = win[0]
    focus(hwnd)
    # only the chat for this number gets the text, so finding it proves the chat is right
    def ready():
        # its "this number isn't on WhatsApp" notice is a lone OK button
        return ui.box_with(hwnd, text) or ui.button(hwnd, lambda n: norm(n) == "ok")

    wait_for(ready, 25, 0.5)
    box = ui.box_with(hwnd, text)
    if not box:
        raise Stop("WhatsApp did not open a chat for that number. Check the number, and that "
                   "WhatsApp is signed in on the laptop. Nothing was sent")

    def is_send(name: str) -> bool:
        return bool(re.fullmatch(r"send( \d+ selected)?", norm(name)))

    if path:
        name, stem = norm(Path(path).name), norm(Path(path).stem)

        def named() -> int:
            return sum(name in t or stem in t for t in (
                norm(ui.name(e)) for e in ui.all(hwnd, UIA_TEXT_TYPE, UIA_BUTTON, UIA_IMAGE,
                                                 UIA_GROUP)))

        clip_file(path)
        focus(hwnd)
        if not ui.box_with(hwnd, text):
            raise Stop("the chat changed while I was working. Nothing was sent")
        earlier = named()
        buttons = {norm(ui.name(b)) for b in ui.all(hwnd, UIA_BUTTON)}
        box.SetFocus()
        need_front(hwnd)
        chord(VK_CONTROL, VK_V)

        def preview():
            # The chat's own Send button would send only the text, so wait for proof that the
            # attachment screen is up: the file is named once more than before, or (a picture
            # shows only itself) the chat's Attach button has made way for new ones.
            now = {norm(ui.name(b)) for b in ui.all(hwnd, UIA_BUTTON)}
            swapped = "attach" in buttons and "attach" not in now and len(now - buttons) >= 2
            return ui.button(hwnd, is_send) if named() > earlier or swapped else None

        send = wait_for(preview, 20, 0.5)
        if not send:
            raise Stop("WhatsApp did not show the file ready to send. Nothing was sent; the "
                       "chat is open with the file on the clipboard")
    else:
        send = wait_for(lambda: ui.button(hwnd, is_send), 5)
        if not send:
            raise Stop("I could not find WhatsApp's Send button. The message is typed in the "
                       "chat but not sent")
    if job.get("rehearse"):
        return {"ready": True}
    need_front(hwnd)
    ui.press(send)
    if not wait_for(lambda: ui.box_with(hwnd, text) is None, 15, 0.5):
        raise Stop("I pressed Send but WhatsApp still shows the message as not sent. Check the chat")
    return {"sent": True}


def do_claude(job) -> dict:
    """Open a new Claude chat with the prompt filled in, then press Enter."""
    check_unlocked()
    ui, prompt = UIA(), job["prompt"]
    open_uri("claude://claude.ai/new?q=" + quote(prompt, safe=""))
    win = find_window(lambda exe, _: exe == "claude.exe", 20)
    if not win:
        raise Stop("Claude did not open")
    time.sleep(1.5)                       # the link brings its own window forward: use that one
    front = user32.GetForegroundWindow()
    hwnd = front if front and exe_of(front) == "claude.exe" else win[0]
    focus(hwnd)

    def filled() -> bool:
        # the Claude app hides its page from UI Automation, so fall back to copying the box
        return ui.box_with(hwnd, prompt) is not None or copied(hwnd) == norm(prompt)

    before = read_clip_text()
    try:
        if not wait_for(filled, 20, 1):
            raise Stop("I opened Claude but could not confirm the prompt is in its box, so I did "
                       "not press Enter. Check it there and send it yourself")
        if job.get("rehearse"):
            return {"ready": True}
        need_front(hwnd)
        chord(VK_CONTROL, VK_END)         # drop the selection before Enter
        need_front(hwnd)
        chord(VK_RETURN)
        time.sleep(1.5)
        if filled():
            raise Stop("the prompt is in Claude's box but it was not sent. Press Enter there")
        return {"sent": True}
    finally:
        if before is not None:
            clip_text(before)


def copied(hwnd) -> str:
    """The text of the input the cursor is in: select all, copy, read. Changes nothing in it."""
    need_front(hwnd)
    clip_text("")
    chord(VK_CONTROL, VK_A)
    chord(VK_CONTROL, VK_C)
    time.sleep(0.4)
    return norm(read_clip_text() or "")


PLAY = re.compile(r"^play (?!pause)(.+)", re.I)


def do_play(job) -> dict:
    """Open Spotify on the search and press the first Play button in it. Works while locked:
    the button is pressed through UI Automation, without keys."""
    ui = UIA()
    open_uri(job["uri"])
    app = job["uri"].startswith("spotify:")

    def match(exe, title):
        return exe == "spotify.exe" if app else "spotify" in title.lower()

    win = find_window(match, 25)
    if not win:
        raise Stop("Spotify did not open")
    hwnd = win[0]
    want = [w for w in re.findall(r"\w+", job.get("query", "").lower()) if len(w) > 2]

    def pick():
        names = [(b, PLAY.match(ui.name(b))) for b in ui.all(hwnd, UIA_BUTTON)]
        hits = [(b, m.group(1)) for b, m in names if m]
        good = [h for h in hits if any(w in h[1].lower() for w in want)]
        return (good or ([] if want else hits) or [None])[0]

    got = wait_for(pick, job.get("wait", 20), 0.7)
    if not got:
        return {"playing": "", "why": "opened"}
    if job.get("rehearse"):
        return {"playing": got[1], "ready": True}
    ui.press(got[0])
    started = wait_for(lambda: ui.button(hwnd, lambda n: norm(n) == "pause"
                                         or norm(n).startswith("pause ")), 8, 0.5)
    return {"playing": got[1] if started else "", "why": "" if started else "pressed"}


def _app_window(app: str):
    want = norm(app)
    win = find_window(lambda exe, title: want in norm(title) or want.replace(" ", "")
                      in exe.removesuffix(".exe"), 12)
    if not win:
        raise Stop(f"I could not find an open {app} window")
    return win


def do_type(job) -> dict:
    """Put text into the app's input. Never presses Enter, never types into a command window."""
    check_unlocked()
    hwnd, exe, _ = _app_window(job["app"])
    if exe in SHELLS:
        raise Stop("I don't type into command windows")
    focus(hwnd)
    time.sleep(0.4)
    ui = UIA()
    focused = ui.root.GetFocusedElement()
    if focused.CurrentControlType not in (UIA_EDIT, UIA_DOCUMENT):
        boxes = ui.all(hwnd, UIA_DOCUMENT, UIA_EDIT)
        if len(boxes) != 1:
            raise Stop(f"I could not tell which box to type in. Click it in {job['app']} first")
        boxes[0].SetFocus()
    before = read_clip_text()
    clip_text(job["text"])
    need_front(hwnd)
    chord(VK_CONTROL, VK_V)
    time.sleep(0.6)
    if before is not None:
        clip_text(before)
    return {}


def do_click(job) -> dict:
    """Press one button by its exact name."""
    check_unlocked()
    if NEVER_CLICK.search(job["button"]):
        raise Stop("I don't press that kind of button. Please do it yourself")
    hwnd, exe, _ = _app_window(job["app"])
    if exe in SHELLS:
        raise Stop("I don't control command windows")
    focus(hwnd)
    ui, want = UIA(), norm(job["button"])
    hits = wait_for(lambda: [b for b in ui.all(hwnd, UIA_BUTTON, UIA_HYPERLINK, 50011, 50019, 50007)
                             if norm(ui.name(b)) == want], 8, 0.5)
    if not hits:
        raise Stop(f"I could not find a button called \"{job['button']}\" there")
    if len(hits) > 1:
        raise Stop(f"there are {len(hits)} buttons called \"{job['button']}\", so I pressed none")
    ui.press(hits[0])
    return {}


JOBS = {"selected": do_selected, "clip_file": do_clip_file, "whatsapp": do_whatsapp,
        "claude": do_claude, "play": do_play, "type": do_type, "click": do_click}


def main() -> None:
    try:
        job = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        out = {"ok": True, **JOBS[job["job"]](job)}
    except Stop as e:
        out = {"ok": False, "error": str(e)}
    except Exception as e:
        out = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:160]}"}
    sys.stdout.buffer.write(json.dumps(out).encode("utf-8"))


if __name__ == "__main__":
    main()
