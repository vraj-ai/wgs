"""PowerShell commands and messages for selecting a registered game."""

from __future__ import annotations

import re
from subprocess import list2cmdline


def game_command(command: str, name: str) -> str:
    """Preserve native argv even with Windows PowerShell's legacy quote handling."""
    if '"' in name or name.endswith("\\"):
        prefix = "Start-Process wgo -NoNewWindow -Wait -ArgumentList"
        argument = list2cmdline([command, "--", name])
    else:
        prefix = f"wgo {command} --"
        argument = name
    quoted = re.sub("['\u2018\u2019\u201a\u201b]", lambda match: match[0] * 2, argument)
    return f"{prefix} '{quoted}'"


def unknown_game(name: str) -> str:
    return (
        f"No game named '{name}'. Run `wgo list` to check its exact name "
        "or `wgo add-game` to register it."
    )
