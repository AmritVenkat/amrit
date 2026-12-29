"""Who the bot is right now, and who built it.

She has three characters and one switch: Touge (峠, a mountain pass), Akshaya and Thor. The choice
is one word in ~/.amrit/character, so the daemon, the CLI, the robot, the window and the phone
all follow it. Every user-visible name goes through bot_name(). What a character looks like
(plates, colours) is in scripts/make_helmet.py, what it is called by voice is in wake.py.

Only what is shown changes with the character: the package, ~/.amrit, the keyring service, the
commands, autostart entry, exe and phone app keep their names, so installs keep working.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Character:
    id: str
    name: str
    tagline: str
    call: str           # what the user says to wake it
    said: str           # how an English voice must spell the name to say it right
    about: str


CHARACTERS = {c.id: c for c in (
    Character("touge", "Touge", "The mountain is the journey.", "Touge", "Toh-geh",
              "a white mecha helmet, 峠, Japanese for a mountain pass"),
    Character("akshaya", "Akshaya", "Every thread holds.", "Akshaya", "Akshaya",
              "a masked spider hero, Sanskrit for never running out"),
    Character("thor", "Thor", "Strike once. Strike true.", "Hey Thor", "Thor",
              "the Norse thunder god with winged helmet and hammer"),
)}
DEFAULT = "touge"
COMMAND = "touge"               # what the user types; `akshaya` and `amrit` keep working too
AUTHOR = "Amrit"
AUTHOR_URL = "https://github.com/AmritVenkat"
CREDIT = f"Built by {AUTHOR}"


def _path():
    from amrit import config

    return config.home() / "character"


def character() -> Character:
    """The chosen one; Touge when nothing (or nonsense) was chosen."""
    try:
        chosen = _path().read_text(encoding="utf-8").strip().lower()
    except (OSError, UnicodeDecodeError):
        chosen = DEFAULT
    return CHARACTERS.get(chosen, CHARACTERS[DEFAULT])


def set_character(who: str) -> Character:
    """Raises ValueError for one there is no drawing of."""
    found = CHARACTERS.get(str(who).strip().lower())
    if found is None:
        raise ValueError("Characters: " + ", ".join(c.name for c in CHARACTERS.values()) + ".")
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(found.id, encoding="utf-8")
    os.replace(tmp, path)
    return found


def bot_name() -> str:
    return character().name
