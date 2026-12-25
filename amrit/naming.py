"""The bot's name and who built it. The name is fixed: Akshaya, built by Amrit.

It shows in chat, the window, the robot, phone pushes and the CLI. Every user-visible name
goes through bot_name(). Only the name changed from Amrit: the package, ~/.amrit, the keyring
service, autostart entry, exe and phone app id keep `amrit`, so existing installs keep working.
"""

from __future__ import annotations

NAME = "Akshaya"
DEFAULT = NAME
COMMAND = NAME.lower()          # what the user types; `amrit` keeps working too
AUTHOR = "Amrit"
AUTHOR_URL = "https://github.com/AmritVenkat"
CREDIT = f"Built by {AUTHOR}"


def bot_name() -> str:
    return NAME
