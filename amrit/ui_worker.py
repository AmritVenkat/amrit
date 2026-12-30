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
import difflib
import json
import os
import re
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path
from urllib.parse import quote

from amrit.safety import NEVER_CLICK

VK_RETURN, VK_SHIFT, VK_CONTROL, VK_MENU, VK_END = 0x0D, 0x10, 0x11, 0x12, 0x23
VK_A, VK_C, VK_V, VK_DELETE = 0x41, 0x43, 0x56, 0x2E
CF_UNICODETEXT, CF_HDROP = 13, 15
UIA_BUTTON, UIA_EDIT, UIA_DOCUMENT, UIA_HYPERLINK = 50000, 50004, 50030, 50005
UIA_TEXT_TYPE, UIA_IMAGE, UIA_GROUP, UIA_ROW = 50020, 50006, 50026, 50029
UIA_CONTROL_TYPE = 30003
UIA_INVOKE, UIA_VALUE, UIA_TEXT = 10000, 10002, 10014
# typing into these would run commands
SHELLS = {"cmd.exe", "powershell.exe", "pwsh.exe", "windowsterminal.exe", "openconsole.exe",
          "conhost.exe", "mintty.exe", "wsl.exe", "bash.exe", "python.exe", "regedit.exe",
          "mmc.exe", "taskmgr.exe"}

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
kernel32.CreateToolhelp32Snapshot.restype = _P
kernel32.CloseHandle.argtypes = [_P]
user32.WindowFromPoint.argtypes, user32.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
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


def wait_for(fn, seconds: float, every: float = 0.1):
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
        if is_front(hwnd):
            return
        key(VK_MENU)                      # Windows only lets the last-used app take the front
        user32.SetForegroundWindow(hwnd)
        key(VK_MENU, up=True)
        if wait_for(lambda: is_front(hwnd), 0.25, 0.02):
            return
    if not is_front(hwnd):
        raise Stop("Windows would not bring that app to the front")


class _Proc(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                ("heap", _P), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                ("parent", wintypes.DWORD), ("prio", wintypes.LONG), ("flags", wintypes.DWORD),
                ("exe", wintypes.WCHAR * 260)]


def pid_of(hwnd) -> int:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def parent_of(pid: int) -> int:
    """The process that started this one; 0 when unknown."""
    snap = kernel32.CreateToolhelp32Snapshot(2, 0)
    row = _Proc(ctypes.sizeof(_Proc))
    try:
        more = kernel32.Process32FirstW(_P(snap), ctypes.byref(row))
        while more:
            if row.pid == pid:
                return row.parent
            more = kernel32.Process32NextW(_P(snap), ctypes.byref(row))
        return 0
    finally:
        kernel32.CloseHandle(snap)


def part_of(win, hwnd) -> bool:
    """WhatsApp's page is a separate WebView2 window, started by WhatsApp itself, and it takes
    the front when the page gets the focus. Another app's page does not count."""
    return win == hwnd or bool(win) and (
        exe_of(win) == "msedgewebview2.exe" and parent_of(pid_of(win)) == pid_of(hwnd))


def is_front(hwnd) -> bool:
    return part_of(user32.GetForegroundWindow(), hwnd)


def need_front(hwnd) -> None:
    """Right before a key press: the person may have switched windows meanwhile."""
    if not is_front(hwnd):
        raise Stop("another window came to the front, so I stopped before pressing anything")


class _Key(ctypes.Structure):
    _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("extra", ctypes.c_void_p)]


class _Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("key", _Key), ("pad", ctypes.c_ubyte * 8)]


def type_text(text: str) -> None:
    """Type any characters, emoji too, whatever the keyboard layout. Line breaks become
    Shift+Enter: a plain Enter would send."""
    for i, line in enumerate(text.replace("\r", "").split("\n")):
        if i:
            chord(VK_SHIFT, VK_RETURN)
        raw = line.encode("utf-16-le")
        units = [int.from_bytes(raw[k:k + 2], "little") for k in range(0, len(raw), 2)]
        keys = [_Input(1, _Key(0, u, flags, 0, None)) for u in units for flags in (4, 6)]
        if keys:
            user32.SendInput(len(keys), (_Input * len(keys))(*keys), ctypes.sizeof(_Input))


def click_at(hwnd, x: int, y: int) -> None:
    """One mouse click, only where this window is really what is under it."""
    need_front(hwnd)
    if not part_of(user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(x, y)), 2), hwnd):
        raise Stop("something covers that spot, so I pressed nothing")
    was = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(was))
    user32.SetCursorPos(x, y)
    time.sleep(0.03)
    user32.mouse_event(2, 0, 0, 0, 0)
    user32.mouse_event(4, 0, 0, 0, 0)
    time.sleep(0.03)
    user32.SetCursorPos(was.x, was.y)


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

    def tabs(self, hwnd) -> list:
        """The browser's own tabs (outside the page)."""
        try:
            found = self.root.ElementFromHandle(hwnd).FindAll(
                4, self.root.CreatePropertyCondition(UIA_CONTROL_TYPE, 50019))
            return [found.GetElement(i) for i in range(found.Length)]
        except Exception:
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
        api = self.api
        for pattern, iface, do in (              # a switch, tab or list has no Invoke
                (UIA_INVOKE, api.IUIAutomationInvokePattern, lambda p: p.Invoke()),
                (10015, api.IUIAutomationTogglePattern, lambda p: p.Toggle()),
                (10010, api.IUIAutomationSelectionItemPattern, lambda p: p.Select()),
                (10005, api.IUIAutomationExpandCollapsePattern, lambda p: p.Expand())):
            try:
                got = el.GetCurrentPattern(pattern)
                if not got:
                    continue
                got = got.QueryInterface(iface)
            except Exception:                    # not that kind of control
                continue
            try:
                return do(got)
            except Exception as e:               # it may have acted: never try a second way
                raise Stop("that button could not be pressed") from e
        raise Stop("that button could not be pressed")

    def box_is(self, hwnd, text: str):
        """(the input that holds exactly this text or None, how many inputs there are). A short
        message like "hi" is part of many other drafts, so "contains" would prove nothing."""
        boxes = self.all(hwnd, UIA_EDIT)
        return next((b for b in boxes if norm(self.text(b)) == norm(text)), None), len(boxes)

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


def do_read_clip(job) -> dict:
    """The copied text, read only when the user asks to save it."""
    wait_for(lambda: user32.OpenClipboard(None) and user32.CloseClipboard(), 2, 0.05)
    return {"text": read_clip_text()}


def first_match(rows: list[tuple[str, int]], want: str) -> int | None:
    """Which of WhatsApp's search results to open: the one with exactly this name, else the
    highest one whose name has the words. (Results also list chats that only mention them.)"""
    words = re.findall(r"\w+", want.lower())
    hits = [(norm(name) != norm(want), top, i) for i, (name, top) in enumerate(rows)
            if words and all(any(t.startswith(w) for t in re.findall(r"\w+", name.lower()))
                             for w in words)]
    return min(hits)[2] if hits else None


def is_chat_of(name: str, label: str, before: str) -> bool:
    """A chat's message box is called "Type a message to <name>": proof of whose chat is open.
    Unless it says exactly that, it must also have changed since the click ("Kavish family" may
    have been open before). Emoji in names are pictures in the list, so words are compared."""
    if label == "type a message to " + norm(name):
        return True
    words = set(re.findall(r"\w+", norm(name)))
    return bool(words) and label != before and words <= set(re.findall(r"\w+", label))


def _leaves(walk, el) -> str:
    """The text inside an element. Loose words are missing from the usual (control) view."""
    child, out = walk.GetFirstChildElement(el), []
    while child:
        out.append(_leaves(walk, child))
        child = walk.GetNextSiblingElement(child)
    return "".join(out) or (el.CurrentName or "" if el.CurrentControlType == UIA_TEXT_TYPE else "")


def _results(ui: UIA, hwnd, want: str) -> tuple[bool, list[tuple[str, int]], list[tuple[int, int]]]:
    """(are these search results, (name, top) of each chat that may be the one, where to
    click each)."""
    names, spots = [], []
    walk = ui.root.RawViewWalker
    # Results have headings ("Chats", "Contacts", "Messages") under the search box; the usual
    # list has none there. The open chat on the right has headings and rows of its own.
    try:
        field = next(e for e in ui.all(hwnd, UIA_EDIT)
                     if "html-input" in (e.CurrentClassName or "")).CurrentBoundingRectangle
        searched = any("html-h2" in (e.CurrentClassName or "")
                       and e.CurrentBoundingRectangle.top > field.top
                       and e.CurrentBoundingRectangle.left < field.right
                       for e in ui.all(hwnd, UIA_TEXT_TYPE))
    except Exception:
        return False, [], []
    if not searched:
        return False, [], []
    for row in ui.all(hwnd, UIA_ROW):
        try:
            box = row.CurrentBoundingRectangle
            if box.bottom - box.top < 50 or box.left > field.right or box.top < field.top:
                continue                                       # a heading, a cell, a message
            cells = row.FindAll(4, ui.root.CreatePropertyCondition(UIA_CONTROL_TYPE, UIA_ROW))
            head = cells.GetElement(0) if cells.Length else None
            part = walk.GetFirstChildElement(head) if head else None
            if not part:
                continue
            if first_match([(head.CurrentName or "", 0)], want) is None:   # name and time
                continue
            name = " ".join(_leaves(walk, part).split())
            if name:
                names.append((name, box.top))
                spots.append(((box.left + box.right) // 2, (box.top + box.bottom) // 2))
        except Exception:                                      # the list changed under us
            continue
    return True, names, spots


def whatsapp_input(ui: UIA, hwnd, search: bool):
    """WhatsApp's search box, or the open chat's message box."""
    try:
        return next((e for e in ui.all(hwnd, UIA_EDIT)
                     if ("html-input" in (e.CurrentClassName or "")) == search), None)
    except Exception:
        return None


def fill_search(ui: UIA, hwnd, text: str) -> None:
    whatsapp_input(ui, hwnd, True).GetCurrentPattern(UIA_VALUE).QueryInterface(
        ui.api.IUIAutomationValuePattern).SetValue(text)


def open_by_name(ui: UIA, hwnd, want: str) -> tuple[str, object]:
    """Search WhatsApp for a name and open the first person or group it shows.
    Returns (the name shown there, its message box)."""
    def inputs(search: bool):
        return whatsapp_input(ui, hwnd, search)

    def fill(text: str) -> None:
        fill_search(ui, hwnd, text)

    if not wait_for(lambda: inputs(True), 15, 0.05):
        raise Stop("I could not find WhatsApp's search box. Check that WhatsApp is signed in "
                   "on the laptop. Nothing was sent")
    try:
        fill(want)
    except Exception as e:
        raise Stop("I could not type in WhatsApp's search box. Nothing was sent") from e

    # results arrive in parts (messages first, then chats): take one that has stopped moving
    seen: tuple = ()
    since = 0.0

    def settled():
        nonlocal seen, since
        ok, names, spots = _results(ui, hwnd, want)
        i = first_match(names, want) if ok else None
        now = (names[i][0], spots[i]) if i is not None else ()
        if now != seen:
            seen, since = now, time.monotonic()
        return seen if seen and time.monotonic() - since >= 0.3 else None

    hit = wait_for(settled, 5, 0.03)
    if not hit:
        try:
            fill("")
        except Exception:
            pass
        raise Stop(f"WhatsApp's search shows nobody called {want}. Nothing was sent. Check the "
                   "spelling there, or tell me the number: \"save contact "
                   f"{want} +91...\"")
    name, (x, y) = hit
    old = inputs(False)
    was = norm(ui.name(old)) if old else ""
    click_at(hwnd, x, y)

    def opened():
        box = inputs(False)
        return box if box and is_chat_of(name, norm(ui.name(box)), was) else None

    box = wait_for(opened, 6, 0.03)
    if not box:
        raise Stop(f"I found {name} in WhatsApp but could not open a chat to write in. "
                   "Nothing was sent")
    return name, box


def write_in(ui: UIA, hwnd, box, text: str) -> None:
    if ui.text(box).strip():
        raise Stop("that chat already has an unsent message in it, so I left it alone. Send or "
                   "clear it, then ask me again")
    # Keys pressed while the page is still taking the focus get lost, so look, and type again.
    for wait in (1, 1.5, 3):
        box.SetFocus()
        if not wait_for(lambda: box.CurrentHasKeyboardFocus, 2, 0.02):
            break
        time.sleep(0.05)
        need_front(hwnd)
        type_text(text)
        if wait_for(lambda: ui.box_is(hwnd, text)[0], wait, 0.03):
            return
        clear_box(hwnd, box)              # it was empty before, so this is only my own typing
        time.sleep(0.1)
    raise Stop("I could not get the message into the chat's box. Nothing was sent")


def clear_box(hwnd, box) -> None:
    box.SetFocus()
    time.sleep(0.05)
    need_front(hwnd)
    chord(VK_CONTROL, VK_A)
    chord(VK_DELETE)


def _wait_for_link(ui: UIA, hwnd, text: str) -> None:
    # Only the chat for this number gets the text, so seeing it arrive proves the chat is right.
    # If it was there from the first look, it may be an old draft in the chat that was open
    # before: give the link time to change chats, then look again.
    clear, noticed = False, 0.0

    def ready():
        nonlocal clear, noticed
        box, inputs = ui.box_is(hwnd, text)
        if box:
            return True
        clear = clear or inputs > 0
        # Its "this number isn't on WhatsApp" notice is a lone OK button. One left open from
        # an earlier try looks the same, so it only counts once it has stayed for a while.
        if ui.button(hwnd, lambda n: norm(n) == "ok"):
            noticed = noticed or time.monotonic()
            return time.monotonic() - noticed > 2.5
        noticed = 0.0
        return False

    wait_for(ready, 25, 0.05)
    if not clear:
        time.sleep(1.5)


def do_whatsapp(job) -> dict:
    """Open the chat, by phone number with the text filled in or by name through WhatsApp's own
    search, attach the file, press Send."""
    check_unlocked()
    ui, text, path, to = UIA(), job["text"], job.get("path"), ""
    open_uri("whatsapp://" if job.get("find") else
             f"whatsapp://send?phone={job['phone']}&text={quote(text)}")
    win = find_window(lambda exe, _: exe.startswith("whatsapp"), 20)
    if not win:
        raise Stop("WhatsApp did not open")
    hwnd = win[0]
    focus(hwnd)
    if job.get("find"):
        to, box = open_by_name(ui, hwnd, job["find"])
        write_in(ui, hwnd, box, text)
    else:
        _wait_for_link(ui, hwnd, text)
    box, _ = ui.box_is(hwnd, text)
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
        if not ui.box_is(hwnd, text)[0]:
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
        send = wait_for(lambda: ui.button(hwnd, is_send), 5, 0.05)
        if not send:
            raise Stop("I could not find WhatsApp's Send button. The message is typed in the "
                       "chat but not sent")
    if job.get("rehearse"):
        if to and not path:
            clear_box(hwnd, box)
        return {"ready": True, "to": to}

    def gone() -> bool:                   # an unreadable page (no inputs at all) proves nothing
        box, inputs = ui.box_is(hwnd, text)
        return box is None and inputs > 0

    need_front(hwnd)
    ui.press(send)
    if not wait_for(gone, 15, 0.05):
        raise Stop("I pressed Send but WhatsApp still shows the message as not sent. Check the chat")
    if to:
        try:
            fill_search(ui, hwnd, "")     # leave the search box as it was
        except Exception:
            pass
    return {"sent": True, "to": to}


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


BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe",
            "arc.exe", "zen.exe"}
OWN = {"amrit-desktop.exe"}


def is_locked() -> bool:
    try:
        check_unlocked()
        return False
    except Stop:
        return True


def is_app(name: str, exe: str, title: str) -> bool:
    """Is this window that app's? "Notepad" is not "Notepad++"."""
    want = norm(name)
    return bool(want) and (exe.removesuffix(".exe") == want.replace(" ", "") or bool(
        re.search(rf"(?<![\w]){re.escape(want)}(?![\w+#])", norm(title))))


def open_front(kind: str, target: str, name: str = "") -> int:
    """Open it and bring its window to the front, over Touge's own. Returns the window
    (0 when none was found). Windows starts things a background service opens behind the
    window in use, so this has to be done by hand."""
    before = {h: t for h, _, t in windows()}
    if kind == "app":
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{target}"])
    elif kind == "select":
        subprocess.Popen(f'explorer.exe /select,"{target}"')
    else:
        open_uri(target)
    web = target.startswith(("http://", "https://"))
    folder = kind == "select" or (kind == "path" and os.path.isdir(target))
    start = time.monotonic()

    def look():
        now = [w for w in windows() if w[1] not in OWN and w[1] != "lockapp.exe"]
        if web:
            now = [w for w in now if w[1] in BROWSERS]
        elif folder:
            now = [w for w in now if w[1] == "explorer.exe" and w[2] != "Program Manager"]
        new = [w for w in now if w[0] not in before]
        if new:
            return new[0]
        waited = time.monotonic() - start
        if web and now and (now[0][2] != before.get(now[0][0]) or waited > 4):
            return now[0]                 # a new tab goes to the browser window used last
        if not web and waited > (1.5 if folder else 4):     # it was open already
            return next((w for w in now if is_app(name, w[1], w[2])), None)
        return None

    win = wait_for(look, 8, 0.25)
    if not win:
        return 0
    if not is_locked():
        try:
            focus(win[0])
        except Stop:                      # opened all the same
            pass
    return win[0]


def do_open(job) -> dict:
    return {"front": bool(open_front(job["kind"], job["target"], job.get("name", "")))}


PLAY = re.compile(r"^play (.+)", re.I)
SMALL = {"the", "and", "song", "songs", "music", "track", "video", "play", "by", "from", "for", "of"}


def matches(query: str, name: str) -> bool:
    """Is this the song or artist asked for? Close spellings and joined words count
    ("sidsriram" is "Sid Sriram"); shared filler like "song" does not."""
    words = re.findall(r"\w+", name.lower())
    have = words + ["".join(p) for p in zip(words, words[1:])]
    want = [w for w in re.findall(r"\w+", query.lower()) if w not in SMALL]
    hits = sum(w in have or (len(w) > 3 and bool(difflib.get_close_matches(w, have, 1, 0.8)))
               for w in want)
    return bool(want) and hits * 2 >= len(want)


PLAYER = re.compile(r"^(play|pause)\b.*(\(k\)|shortcut)", re.I)      # YouTube's own button


PLAYER_TITLE = "Touge Music"         # desktop/src/music.rs


def player_window() -> int:
    """Spotify inside the Touge window: a child window with its own title. 0 when closed."""
    found: list[int] = []

    def child(hwnd, _):
        if title_of(hwnd) == PLAYER_TITLE:
            found.append(hwnd)
        return not found

    def top(hwnd, _):                      # also a hidden window: the song goes on there
        if title_of(hwnd) and exe_of(hwnd) in OWN:
            user32.EnumChildWindows(hwnd, _ENUM(child), 0)
        return not found

    user32.EnumWindows(_ENUM(top), 0)
    return found[0] if found else 0


def open_player(url: str) -> int:
    """Show this Spotify page in Touge's Music tab. 0 when the app does not open it."""
    from amrit import desktop_ctl

    was = player_window()
    if not desktop_ctl.launch(music=url):
        return 0
    if was:
        time.sleep(1.2)                    # let it leave the page it was on
    return wait_for(lambda: (h := player_window()) and user32.IsWindowVisible(h) and h, 25, 0.3) or 0


def do_player(job) -> dict:
    if not open_player(job["url"]):
        open_front("path", job["url"], "spotify")
    return {}


def pause_music(ui: UIA) -> None:
    """Don't leave the last song running under the new one. Best effort: only the tab showing
    in each browser window can be reached."""
    own = player_window()
    for hwnd, exe, title in windows() + ([(own, "spotify.exe", "")] if own else []):
        low = title.lower()
        music = exe == "spotify.exe" or (exe in BROWSERS and ("\u2022" in title or "spotify" in low))
        if music or (exe in BROWSERS and "youtube" in low):
            b = ui.button(hwnd, lambda n: norm(n) == "pause" if music
                          else bool(PLAYER.match(n)) and norm(n).startswith("pause"))
            if b:
                try:
                    ui.press(b)
                except Stop:
                    pass


def pause_tab(ui: UIA, title: str) -> int:
    """Pause the video Touge itself started earlier, when its tab is behind others. Other
    playing tabs are the user's own and stay as they are."""
    want, n = norm(title)[:60], 0
    for hwnd, exe, _ in windows() if want else ():
        if exe not in BROWSERS:
            continue
        for tab in ui.tabs(hwnd):
            name = norm(ui.name(tab))
            if want in name and name.endswith("audio playing"):
                try:
                    tab.GetCurrentPattern(10010).QueryInterface(
                        ui.api.IUIAutomationSelectionItemPattern).Select()
                except Exception:
                    continue
                b = wait_for(lambda: ui.button(hwnd, lambda x: bool(PLAYER.match(x))
                                               and norm(x).startswith("pause")), 3, 0.3)
                if b:
                    ui.press(b)
                    n += 1
    return n


def do_play(job) -> dict:
    """Open Spotify on the search and press Play on the song asked for, never on another one.
    Works while locked: the button is pressed through UI Automation, without keys."""
    ui, query = UIA(), job.get("query", "")
    app = job["uri"].startswith("spotify:")
    if not job.get("rehearse"):
        pause_music(ui)
        pause_tab(ui, job.get("last", ""))
    hwnd = open_player(job["uri"]) if job.get("inside") else 0
    if not hwnd:
        hwnd = open_front("path", job["uri"], "spotify")
    if app or not hwnd:
        win = find_window(lambda exe, title: exe == "spotify.exe" if app
                          else "spotify" in title.lower(), 20)
        if not win:
            raise Stop("Spotify did not open")
        hwnd = win[0]

    def pick():
        # songs are "Play <title> by <artist>"; the sidebar's own lists have no " by "
        names = [(b, m.group(1)) for b in ui.all(hwnd, UIA_BUTTON) if (m := PLAY.match(ui.name(b)))]
        if query:
            return next(((b, n) for b, n in names if " by " in n and matches(query, n)), None)
        return next(((b, n) for b, n in names if norm(n) == "liked songs"), None)

    got = wait_for(pick, job.get("wait", 20), 0.7)
    if not got:
        return {"playing": "", "why": "missing"}
    if job.get("rehearse"):
        return {"playing": got[1], "ready": True}
    was = bool(ui.button(hwnd, lambda n: norm(n) == "pause"))
    ui.press(got[0])
    started = wait_for(lambda: ui.button(hwnd, lambda n: norm(n) == norm("pause " + got[1])
                                         or (not was and norm(n) == "pause")), 8, 0.5)
    return {"playing": got[1] if started else "", "why": "" if started else "pressed"}


def do_youtube(job) -> dict:
    """Open one video and make sure it runs: browsers sometimes hold autoplay back."""
    ui = UIA()
    pause_music(ui)
    pause_tab(ui, job.get("last", ""))
    hwnd = open_front("path", job["url"], "youtube")
    if not hwnd:
        return {"playing": False}
    pressed = 0.0

    def state() -> bool:
        nonlocal pressed
        b = ui.button(hwnd, lambda n: bool(PLAYER.match(n)))
        name = norm(ui.name(b)) if b else ""
        if name.startswith("play") and time.monotonic() - max(pressed, start + 2) > 3:
            pressed = time.monotonic()
            try:
                ui.press(b)
            except Stop:
                pass
        return name.startswith("pause")

    start = time.monotonic()
    return {"playing": bool(wait_for(state, 20, 0.6))}


def _app_window(app: str):
    win = find_window(lambda exe, title: is_app(app, exe, title), 12)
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
    want = norm(job["text"])[:60]
    if ui.box_with(hwnd, job["text"]) or any(
            want in norm(ui.text(d)) for d in ui.all(hwnd, UIA_DOCUMENT)):
        return {"seen": True}
    if not job.get("see"):
        return {"seen": None}
    from amrit import ocr

    words = {w for ln in seen_text(hwnd)[0] for w in norm(ocr.text_of(ln)).split()}
    mine = norm(job["text"]).split()[:30]
    return {"seen": bool(mine) and sum(w in words for w in mine) * 2 >= len(mine)}


def same_page(title: str) -> str:
    """A title without its counts: "(3) Inbox" and "(4) Inbox" are the same page."""
    return norm(re.sub(r"\d+", "", title))


def do_click(job) -> dict:
    """Press one button by its exact name."""
    check_unlocked()
    if NEVER_CLICK.search(job["button"]):
        raise Stop("I don't press that kind of button. Please do it yourself")
    hwnd, exe, title = _app_window(job["app"])
    if exe in SHELLS:
        raise Stop("I don't control command windows")
    if job.get("page") and same_page(title) != same_page(job["page"]):
        raise Stop("that window shows something else now, so I pressed nothing. Ask me again")
    focus(hwnd)
    ui, want = UIA(), norm(job["button"])
    see = bool(job.get("see"))
    before = seen_text(hwnd) if see else ([], 0, 0)
    were = {w[0] for w in windows()} if see else set()
    hits = wait_for(lambda: [b for b in ui.all(hwnd, UIA_BUTTON, UIA_HYPERLINK, 50011, 50019, 50007,
                                               *(PILOT_KINDS if job.get("page") else ()))
                             if norm(ui.name(b)) == want], 3 if see else 8, 0.5)
    spots: list[tuple[int, int]] = []
    if not hits and see:                  # the app hides its buttons: find the words by sight
        from amrit import ocr

        spots = ocr.find(before[0], job["button"])
    n = len(hits) or len(spots)
    if not n:
        raise Stop(f"I could not find a button called \"{job['button']}\" there"
                   + ("" if see else ". With screen reading on I could look for it by sight"))
    if n > 1:
        raise Stop(f"there are {n} things called \"{job['button']}\" there, so I pressed none")
    if hits:
        ui.press(hits[0])
    else:
        x, y = before[1] + spots[0][0], before[2] + spots[0][1]
        need_front(hwnd)
        if not part_of(user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(x, y)), 2), hwnd):
            raise Stop("something covers that button, so I pressed nothing")
        user32.SetCursorPos(x, y)
        time.sleep(0.05)
        user32.mouse_event(2, 0, 0, 0, 0)
        user32.mouse_event(4, 0, 0, 0, 0)
    if not see:
        return {"seen": None}
    time.sleep(1)
    if not user32.IsWindow(hwnd) or {w[0] for w in windows()} - were:
        return {"seen": True}             # it closed, or opened something
    from amrit import ocr

    now = [ocr.text_of(ln) for ln in seen_text(hwnd)[0]]
    return {"seen": now != [ocr.text_of(ln) for ln in before[0]]}


# never read: password managers, private browsing, sign-in prompts
SECRET = re.compile(r"1password|bitwarden|keepass|lastpass|dashlane|proton ?pass|authenticator|"
                    r"incognito|inprivate|private browsing|credential|windows security|"
                    r"password", re.I)


def seen_text(hwnd) -> tuple[list, int, int]:
    """(OCR lines, left, top) of a window. No words when it can't be read."""
    from amrit import ocr

    try:
        png, x, y = ocr.picture(hwnd)
        return ocr.read(png), x, y
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return [], 0, 0


def do_look(job) -> dict:
    """The text of the window in use, not counting Touge's own."""
    from amrit import ocr

    check_unlocked()
    wins = [w for w in windows() if w[1] not in OWN and w[2] != "Program Manager"
            and w[1] not in ("textinputhost.exe", "lockapp.exe", "clicktodo.exe")
            and not user32.IsIconic(w[0]) and not cloaked(w[0])]
    if not wins:
        raise Stop("no window is open besides mine")
    hwnd, exe, title = wins[0]
    if SECRET.search(f"{exe} {title}"):
        raise Stop("the window in front looks private (passwords or private browsing), so I "
                   "don't read it")
    lines, _, _ = seen_text(hwnd)
    return {"app": exe.removesuffix(".exe"), "title": title,
            "text": "\n".join(ocr.text_of(ln) for ln in lines),
            "others": [t for _, e, t in wins[1:9] if not SECRET.search(f"{e} {t}")]}


def cloaked(hwnd) -> bool:
    """Store apps that sleep in the background still count as visible windows."""
    v = wintypes.DWORD()
    ctypes.WinDLL("dwmapi").DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(v), 4)
    return bool(v.value)


# ---- laptop control (amrit/pilot.py) -------------------------------------------------------

# control type -> what the model calls it
PILOT_KINDS = {UIA_BUTTON: "button", 50002: "checkbox", 50003: "combo", UIA_EDIT: "box",
               UIA_HYPERLINK: "link", 50007: "item", 50011: "menu", 50013: "radio", 50019: "tab",
               50024: "tree", 50031: "button", UIA_DOCUMENT: "box"}
P_RECT, P_TYPE, P_NAME, P_ENABLED, P_PASSWORD, P_OFFSCREEN = 30001, 30003, 30005, 30010, 30019, 30022
P_TOGGLE, P_VALUE = 30086, 30045
MAX_ITEMS = 250
ADDRESS = re.compile(r"address (?:and search )?bar|enter address|search or enter", re.I)
PILOT_KEYS = {"back": (VK_MENU, 0x25), "forward": (VK_MENU, 0x27), "refresh": (0x74,),
              "new tab": (VK_CONTROL, 0x54), "next tab": (VK_CONTROL, 0x09),
              "previous tab": (VK_CONTROL, VK_SHIFT, 0x09), "close tab": (VK_CONTROL, 0x57),
              "reopen tab": (VK_CONTROL, VK_SHIFT, 0x54), "zoom in": (VK_CONTROL, 0xBB),
              "zoom out": (VK_CONTROL, 0xBD), "full screen": (0x7A,),
              "top": (VK_CONTROL, 0x24), "bottom": (VK_CONTROL, VK_END)}
NOT_A_WINDOW = ("textinputhost.exe", "lockapp.exe", "clicktodo.exe")
MOVED = 40                             # pixels: a nudge of the desk is not "stop"
TAKEN = "you moved the mouse, so it's yours again"
ESCAPED = "you pressed Esc"


class Watch(threading.Thread):
    """Notices the person taking over: the mouse moves, or Esc. Paused while we act ourselves."""

    def __init__(self):
        super().__init__(daemon=True)
        self.why, self.ours = "", threading.Event()
        self.at = self.spot()

    @staticmethod
    def spot() -> tuple[int, int]:
        p = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def run(self) -> None:
        user32.GetAsyncKeyState(0x1B)            # forget an Esc from before
        while not self.why:
            if user32.GetAsyncKeyState(0x1B) & 0x8001:
                self.why = ESCAPED
            elif self.ours.is_set():
                self.at = self.spot()
            else:
                x, y = self.spot()
                if abs(x - self.at[0]) + abs(y - self.at[1]) > MOVED:
                    self.why = TAKEN
            time.sleep(0.03)

    def check(self) -> None:
        if self.why:
            raise Stop(self.why)


class PilotSession:
    """Looks and acts in the window in use, for one request. Decides nothing."""

    def __init__(self):
        self.ui = UIA()
        self.els: list = []
        self.hwnd = 0
        self.watch = Watch()
        self.watch.start()
        r = self.ui.root
        self.cache = r.CreateCacheRequest()
        for p in (P_RECT, P_TYPE, P_NAME, P_ENABLED, P_PASSWORD, P_OFFSCREEN, P_TOGGLE, P_VALUE):
            self.cache.AddProperty(p)
        self.want = None
        for t in PILOT_KINDS:
            c = r.CreatePropertyCondition(P_TYPE, t)
            self.want = c if self.want is None else r.CreateOrCondition(self.want, c)

    def front(self) -> tuple[int, str, str]:
        for hwnd, exe, title in windows():
            if (exe not in OWN and exe not in NOT_A_WINDOW and title != "Program Manager"
                    and not user32.IsIconic(hwnd) and not cloaked(hwnd)):
                return hwnd, exe, title
        raise Stop("no window is open besides mine")

    def site(self, hwnd) -> str:
        """What the browser's address bar shows."""
        r = self.ui.root
        try:
            found = r.ElementFromHandle(hwnd).FindAllBuildCache(
                4, r.CreatePropertyCondition(P_TYPE, UIA_EDIT), self.cache)
            for i in range(found.Length):
                el = found.GetElement(i)
                if ADDRESS.search(el.CachedName or ""):
                    return str(el.GetCachedPropertyValue(P_VALUE) or "")
        except Exception:
            pass
        return ""                          # unknown: treated as private

    def items(self, hwnd) -> list[dict]:
        """The named, enabled controls on show, in the window's own order."""
        r, out, els = self.ui.root, [], []
        try:
            top = r.ElementFromHandle(hwnd)
            page = top.FindFirst(4, r.CreatePropertyCondition(P_TYPE, UIA_DOCUMENT))
            web = bool(page) and page.CurrentFrameworkId == "Chrome"
            found = (page if web else top).FindAllBuildCache(4, self.want, self.cache)
            seen = set()
            for i in range(found.Length):
                el = found.GetElement(i)
                name = norm_keep(el.CachedName)
                kind = PILOT_KINDS.get(el.CachedControlType)
                box = el.CachedBoundingRectangle
                if (not kind or not el.CachedIsEnabled or el.CachedIsOffscreen or el.CachedIsPassword
                        or box.right - box.left < 3 or box.bottom - box.top < 3
                        or (web and el.CachedControlType == UIA_DOCUMENT)):
                    continue
                if not name:
                    if kind != "box":
                        continue           # nobody could say what it does
                    name = "text box"
                spot = (kind, name, box.left, box.top)
                if spot in seen:
                    continue
                seen.add(spot)
                row = {"id": len(els), "n": len(els) + 1, "kind": kind, "name": name[:120]}
                if kind in ("checkbox", "button"):
                    on = el.GetCachedPropertyValue(P_TOGGLE)
                    if on in (0, 1) and _can_toggle(el):
                        row["on"], row["kind"] = bool(on), "switch" if kind == "button" else kind
                if kind == "box":
                    row["full"] = bool(str(el.GetCachedPropertyValue(P_VALUE) or "").strip())
                els.append(el)
                out.append(row)
                if len(out) >= MAX_ITEMS:
                    break
        except Exception:                  # the page changed under us: look again
            return []
        self.els = els
        return out

    def look(self, quick: bool = False, settle: bool = False) -> dict:
        hwnd, exe, title = self.front()
        self.hwnd = hwnd
        out = {"app": exe.removesuffix(".exe"), "title": title, "items": [],
               "site": self.site(hwnd) if exe in BROWSERS else ""}
        # not even listed: the caller refuses these windows
        if quick or SECRET.search(f"{exe} {title}") or exe in SHELLS:
            return out
        end, was = time.monotonic() + (3 if settle else 1.5), None
        while True:                        # two looks alike: it stopped loading
            self.watch.check()
            now = self.items(hwnd)
            sign = [(i["kind"], i["name"], i.get("on")) for i in now]
            if (sign and sign == was) or time.monotonic() > end:
                break
            was = sign
            time.sleep(0.12)
        out["items"] = now
        out["title"] = title_of(hwnd) or title
        if exe in BROWSERS:                # the page may have changed while it loaded
            out["site"] = self.site(hwnd)
        return out

    def target(self, step: dict):
        """The control that was listed under this number, if it is still the same one."""
        try:
            el = self.els[step["id"]]
            same = norm_keep(el.CurrentName)[:120] == step["name"] or step["name"] == "text box"
        except Exception:
            same = False
        if not same:
            raise Stop("the window changed before I could press that")
        return el

    def act(self, step: dict) -> None:
        do, hwnd = step["do"], self.hwnd
        if not user32.IsWindow(hwnd):
            raise Stop("that window closed")
        if exe_of(hwnd) in SHELLS or SECRET.search(title_of(hwnd)):
            raise Stop("I don't control that window")
        if do == "keys" and step["keys"] in ("minimize", "maximize"):
            user32.ShowWindow(hwnd, 6 if step["keys"] == "minimize" else 3)
            return
        focus(hwnd)
        if do == "press":
            if NEVER_CLICK.search(step["name"]):
                raise Stop("I don't press that kind of button. Please do it yourself")
            self.ui.press(self.target(step))
        elif do == "fill":
            self.fill(self.target(step), step)
        elif do == "keys":
            need_front(hwnd)
            chord(*PILOT_KEYS[step["keys"]])
        elif do == "scroll":
            self.scroll(hwnd, step["way"])

    def scroll(self, hwnd, way: str) -> None:
        """Turn the wheel over the middle of the window: works whatever has the focus."""
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        x, y = (r.left + r.right) // 2, (r.top + r.bottom) // 2
        need_front(hwnd)
        if not part_of(user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(x, y)), 2), hwnd):
            raise Stop("something covers that window")
        was = Watch.spot()
        user32.SetCursorPos(x, y)
        time.sleep(0.03)
        for _ in range(5):
            user32.mouse_event(0x0800, 0, 0, 120 if way == "up" else -120 & 0xFFFFFFFF, 0)
            time.sleep(0.02)
        time.sleep(0.05)
        user32.SetCursorPos(*was)

    def fill(self, el, step: dict) -> None:
        """Type into this box and no other. Text already in it is replaced only in a search box."""
        el.SetFocus()
        if not wait_for(lambda: el.CurrentHasKeyboardFocus, 0.6, 0.05):
            raise Stop("I could not click into that box")
        if self.ui.text(el).strip():
            if not step.get("enter"):
                raise Stop("that box already has text in it, so I left it alone")
            need_front(self.hwnd)
            chord(VK_CONTROL, VK_A)
        need_front(self.hwnd)
        type_text(step["text"])
        want = norm(step["text"])
        there = wait_for(lambda: want in norm(self.ui.text(el)), 1.5, 0.05)
        if step.get("enter"):
            if not there:
                raise Stop("I typed it but can't see it in that box, so I didn't press Enter")
            need_front(self.hwnd)
            if not el.CurrentHasKeyboardFocus:
                raise Stop("the box lost its place, so I didn't press Enter")
            chord(VK_RETURN)

    def do(self, step: dict) -> dict:
        self.watch.check()
        check_unlocked()
        if step["do"] == "look":
            self.watch.ours.set()          # opening a window can move things: start fresh
            time.sleep(0.05)
            self.watch.ours.clear()
            return self.look(bool(step.get("quick")), bool(step.get("settle")))
        self.watch.ours.set()
        try:
            self.act(step)
            time.sleep(0.05)
        finally:
            self.watch.ours.clear()
        if step["do"] == "keys" and step["keys"] == "close tab":
            time.sleep(0.2)
        return self.look(quick=bool(step.get("last")))


def norm_keep(s) -> str:
    """One line, capitals kept."""
    return " ".join(re.sub(r"[\u200b-\u200f\u2060\ufeff\u00a0]", " ", s or "").split())


def _can_toggle(el) -> bool:
    try:
        return bool(el.GetCurrentPattern(10015))
    except Exception:
        return False


def pilot_loop(session, lines, out) -> None:
    """One JSON step a line in, one JSON answer a line out, until the input closes."""
    for line in lines:
        try:
            got = {"ok": True, **session.do(json.loads(line))}
        except Stop as e:
            got = {"ok": False, "error": str(e)}
        except Exception as e:             # what it says could name things on the screen
            got = {"ok": False, "error": f"that did not work ({type(e).__name__})"}
        out.write(json.dumps(got).encode("utf-8") + b"\n")
        out.flush()


JOBS = {"look": do_look, "selected": do_selected, "clip_file": do_clip_file,
        "read_clip": do_read_clip, "whatsapp": do_whatsapp,
        "claude": do_claude, "play": do_play, "player": do_player,
        "youtube": do_youtube, "open": do_open, "type": do_type, "click": do_click}


def main() -> None:
    try:
        user32.SetProcessDpiAwarenessContext(_P(-4))   # real pixels on scaled screens
        if "warm" in sys.argv:            # started ahead: do the slow part before the job arrives
            UIA()
        if "pilot" in sys.argv:           # stays for one request, many steps
            return pilot_loop(PilotSession(), sys.stdin.buffer, sys.stdout.buffer)
        job = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        out = {"ok": True, **JOBS[job["job"]](job)}
    except Stop as e:
        out = {"ok": False, "error": str(e)}
    except Exception as e:
        out = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:160]}"}
    sys.stdout.buffer.write(json.dumps(out).encode("utf-8"))


if __name__ == "__main__":
    main()
