"""The user's own small address book: who "Manohar" is on WhatsApp and Gmail.

`~/.amrit/contacts.json`, a list of {"name", "phone", "email"}. Only what the user saved
(chat, `touge contacts add`, or an answer to "what's their number?"). Never put in a prompt.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import time
from pathlib import Path

from amrit import config

MAX = 500
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
PHONE = re.compile(r"(?<![\w@.])\+?\d[\d\s().-]{6,18}\d(?![\w@])")


class ContactError(ValueError):
    pass


def path() -> Path:
    return config.home() / "contacts.json"


def list_all() -> list[dict]:
    try:
        rows = json.loads(path().read_text(encoding="utf-8"))
        return [{"name": str(r["name"]), "phone": str(r.get("phone") or ""),
                 "email": str(r.get("email") or "")} for r in rows if r.get("name")]
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return []


def _write(rows: list[dict]) -> None:
    from amrit.daemon import _owner_only

    config.ensure_home()
    tmp = path().with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path())
    _owner_only(path())


def clean_phone(raw: str) -> str:
    """Digits with the country code, no "+". A bare 10-digit Indian mobile number gets 91 when
    this laptop runs on Indian time; any other number must come with its country code."""
    raw = raw.strip()
    digits = re.sub(r"\D", "", raw)
    plus = raw.startswith("+") or digits.startswith("00")
    digits = digits.removeprefix("00")
    india = -time.timezone == 19800
    if not plus and india:
        if len(digits) == 11 and digits[0] == "0":
            digits = digits[1:]
        if len(digits) == 10 and digits[0] in "6789":
            return "91" + digits
    if not plus and len(digits) <= 10:
        raise ContactError("Include the country code, like +91 98765 43210.")
    if not 8 <= len(digits) <= 15:
        raise ContactError("That doesn't look like a phone number with its country code.")
    return digits


def show_phone(phone: str) -> str:
    return "+" + phone


def _words(s: str) -> list[str]:
    return re.findall(r"\w+", s.lower())


def find(name: str) -> list[dict]:
    """Exact name first, else everyone whose name holds all the words, else close spellings."""
    want = _words(name)
    rows = list_all()
    exact = [r for r in rows if _words(r["name"]) == want]
    some = exact or [r for r in rows if want and set(want) <= set(_words(r["name"]))]
    # "manhar" for Manohar: the card shows the saved name and number before anything goes
    return some or [r for r in rows if want and all(
        len(w) > 3 and difflib.get_close_matches(w, _words(r["name"]), 1, 0.8) for w in want)]


def save(name: str, phone: str = "", email: str = "") -> dict:
    """Add a contact, or fill in / replace the details of the one with this exact name."""
    name = " ".join(name.split())[:60]
    if not _words(name):
        raise ContactError("A contact needs a name.")
    if phone:
        phone = clean_phone(phone)
    if email and not EMAIL.fullmatch(email.strip()):
        raise ContactError("That doesn't look like an email address.")
    if not phone and not email:
        raise ContactError("Give a phone number or an email address.")
    rows = list_all()
    row = next((r for r in rows if _words(r["name"]) == _words(name)), None)
    if row is None:
        if len(rows) >= MAX:
            raise ContactError("The address book is full.")
        row = {"name": name, "phone": "", "email": ""}
        rows.append(row)
    row["phone"], row["email"] = phone or row["phone"], email.strip() or row["email"]
    _write(rows)
    return row


def remove(name: str) -> bool:
    rows = list_all()
    left = [r for r in rows if _words(r["name"]) != _words(name)]
    if len(left) == len(rows):
        return False
    _write(left)
    return True


SAVE = re.compile(
    r"^\W*(?:(?:hey|ok|please|pls|touge|akshaya|thor|can you)\W+)*(?:save|add|store|update|new)\s+"
    r"(?:a |the |new )?(?:contact|number|phone number|email)\s*(?:of|for|:)?\s*(?P<rest>.+)$",
    re.I | re.S)


def parse(text: str) -> tuple[str, str, str] | None:
    """"save contact Manohar +91 98..., j@x.com" -> (name, phone, email); None if it isn't one."""
    m = SAVE.match(text)
    if not m:
        return None
    rest = m.group("rest")
    mail = EMAIL.search(rest)
    rest2 = rest.replace(mail.group(0), " ") if mail else rest
    phone = PHONE.search(rest2)
    if phone:
        rest2 = rest2.replace(phone.group(0), " ")
    if not mail and not phone:
        return None
    name = re.sub(r"\b(is|as|number|phone|whatsapp|email|mail|gmail|and|with|on|at|his|her|their"
                  r"|to|my|contacts?)\b|'s\b|[^\w\s.'-]", " ", rest2, flags=re.I)
    name = " ".join(name.split()).strip(" .-'")
    return (name, phone.group(0) if phone else "", mail.group(0) if mail else "") if name else None
