"""The bot's name and who built it. The name is fixed: Touge (峠, a mountain pass), built by Amrit.

It shows in chat, the window, the robot, phone pushes and the CLI. Every user-visible name
goes through bot_name(). She was called Amrit, then Akshaya (until 2026-12-29). Only the name
changed: the package, ~/.amrit, the keyring service, autostart entry, exe and phone app id keep
`amrit`, so existing installs keep working.
"""

from __future__ import annotations

NAME = "Touge"
KANJI = "峠"
TAGLINE = "The mountain is the journey."
DEFAULT = NAME
COMMAND = NAME.lower()          # what the user types; `akshaya` and `amrit` keep working too
AUTHOR = "Amrit"
AUTHOR_URL = "https://github.com/AmritVenkat"
CREDIT = f"Built by {AUTHOR}"


def bot_name() -> str:
    return NAME
