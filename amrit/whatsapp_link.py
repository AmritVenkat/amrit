"""The WhatsApp connection: brings the chats of a linked number into `chats`. Reading only.

For testing it uses wacli (github.com/openclaw/wacli), an unofficial WhatsApp Web client. That
breaks WhatsApp's terms and can get the scanned number restricted or banned, so it is never set
up by itself: the user runs `akshaya whatsapp link`, reads the warning and scans the QR code.

Kept replaceable: the rest of Akshaya only knows `ready`, `linked`, `link`, `sync`, `messages`
and `unlink`, and the rows `messages` yields. Another connection needs just these.

Nothing here can send: `_run` takes only the commands in `ALLOWED`.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from amrit import config

NAME = "wacli"
VERSION = "0.31.0"
ALLOWED = {("auth",), ("auth", "status"), ("auth", "logout"), ("sync",), ("messages", "export")}
PAGE = 5000

WARNING = """This links a WhatsApp number to an unofficial tool (wacli), for testing.

  - It breaks WhatsApp's rules. WhatsApp can restrict or ban the number you scan with.
    A spare number is safer than your main one.
  - It only reads: Akshaya can't send, delete or mark anything through it.
  - Your chats are stored on this laptop, not encrypted, in your own user folder.
  - To stop: akshaya whatsapp unlink  (or WhatsApp on the phone, Linked devices)."""


class LinkError(Exception):
    """A plain-English reason the connection did not work."""


def program() -> Path:
    return config.home() / "tools" / f"wacli-{VERSION}" / "wacli.exe"


def store() -> Path:
    return config.home() / "wacli"


def ready() -> bool:
    return program().is_file()


def _args(command: tuple[str, ...], options: list[str], read_only: bool) -> list[str]:
    if command not in ALLOWED:
        raise LinkError("that is not something I do through this connection")
    return [str(program()), "--store", str(store()), *(["--read-only"] if read_only else []),
            *command, *options]


def _run(*command: str, options: list[str] = (), read_only: bool = False, show: bool = False,
         timeout: float | None = 120) -> dict:
    """`show`: let it use the terminal (the QR code, progress); else its JSON answer."""
    args = _args(command, list(options), read_only)
    if not ready():
        raise LinkError("the WhatsApp tool is not on this laptop yet")
    try:
        if show:
            if subprocess.run(args, timeout=timeout).returncode:
                raise LinkError("WhatsApp did not finish. The lines above say why")
            return {}
        r = subprocess.run([args[0], "--json", *args[1:]], capture_output=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = json.loads(r.stdout.decode("utf-8", "replace") or "{}")
    except subprocess.TimeoutExpired:
        raise LinkError("WhatsApp did not answer in time") from None
    except (OSError, ValueError) as e:
        raise LinkError("the WhatsApp tool did not work") from e
    if not out.get("success"):
        raise LinkError("the WhatsApp tool could not do that")     # its words may name a chat
    return out.get("data") or {}


def linked() -> bool:
    return ready() and (store() / "session.db").exists() and bool(
        _run("auth", "status", read_only=True).get("authenticated"))


def link(everything: bool = True) -> None:
    """Shows the QR code in this terminal, then takes in what the phone hands over."""
    from amrit.daemon import _owner_only

    store().mkdir(parents=True, exist_ok=True)
    _owner_only(store())
    _run("auth", options=["--full-history"] if everything else [], show=True, timeout=None)


def sync() -> None:
    """New messages since last time. Quiet: contacts don't see the number as online."""
    _run("sync", options=["--once", "--presence-mode", "quiet", "--max-db-size", "2GB"],
         show=True, timeout=1800)


def unlink() -> None:
    """Remove this laptop from the phone's linked devices and delete what the tool kept."""
    try:
        if linked():
            _run("auth", "logout", show=True)
    finally:
        for name in ("session.db", "wacli.db"):
            for end in ("", "-wal", "-shm"):
                (store() / (name + end)).unlink(missing_ok=True)


def _row(m: dict) -> tuple[str, str, str, str] | None:
    """(chat, sender, time, text) or None for what holds no words."""
    text = m.get("Text") or m.get("MediaCaption") or ""
    if not text.strip():
        text = f"({m['MediaType']}{': ' + m['Filename'] if m.get('Filename') else ''})" \
            if m.get("MediaType") else ""
    if not text or m.get("Revoked") or m.get("DeletedForMe") or m.get("ReactionToID"):
        return None
    chat = m.get("ChatName") or str(m.get("ChatJID", "")).partition("@")[0]
    who = "You" if m.get("FromMe") else m.get("SenderName") or (
        chat if not str(m.get("ChatJID", "")).endswith("@g.us")
        else str(m.get("SenderJID", "")).partition("@")[0].partition(":")[0])
    try:
        at = datetime.fromisoformat(m["Timestamp"]).astimezone().replace(tzinfo=None, microsecond=0)
    except (KeyError, TypeError, ValueError):
        return None
    return (chat, who, at.isoformat(" "), text) if chat else None


def messages() -> Iterator[tuple[str, str, str, str]]:
    """Every message the connection has, oldest first."""
    cursor = ""
    while True:
        data = _run("messages", "export", read_only=True, options=[
            "--limit", str(PAGE), *(["--cursor", cursor] if cursor else [])])
        for m in data.get("messages") or []:
            row = _row(m)
            if row:
                yield row
        page = data.get("page") or {}
        cursor = page.get("next_cursor") or ""
        if not page.get("has_more") or not cursor:
            return
