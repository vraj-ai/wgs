"""Per-game profile storage (Slice 3).

Profiles live at ~/.wgo/profiles.json as a single JSON object:
  {"version": 1, "games": [GameProfile, ...]}

Human-readable, editable by hand. Malformed files are logged and treated as
empty (so the user can still add games after a corruption).
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from wgo import config
from wgo.config import SCHEMA_VERSION, ensure_wgo_home

if TYPE_CHECKING:
    from collections.abc import Sequence


PROFILES_PATH = config.PROFILES_PATH  # re-exported for backwards compat


@dataclass(frozen=True)
class GameProfile:
    """A saved configuration for a specific game."""

    name: str
    exe_path: str
    target_fps: int | None = None
    target_monitor: str = "built-in"
    power_plan: str | None = None
    nvidia_settings: dict[str, object] = field(default_factory=dict)
    gpu_assignment: str = "dgpu"
    frame_cap: int | None = None
    frame_cap_method: str = "rtss"
    game_config_tweaks: list[dict[str, object]] = field(default_factory=list)


def _load_raw() -> dict[str, object]:
    path = config.PROFILES_PATH
    if not path.exists():
        return {"version": SCHEMA_VERSION, "games": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as ex:
        sys.stderr.write(
            f"warning: profiles.json is malformed ({ex}); starting fresh.\n"
        )
        return {"version": SCHEMA_VERSION, "games": []}
    if not isinstance(data, dict) or "games" not in data:
        sys.stderr.write("warning: profiles.json schema invalid; starting fresh.\n")
        return {"version": SCHEMA_VERSION, "games": []}
    return data


def _save_raw(data: dict[str, object]) -> None:
    ensure_wgo_home()
    config.PROFILES_PATH.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def load_games() -> list[GameProfile]:
    """Load all profiles. Returns [] if the file is missing or malformed."""
    data = _load_raw()
    raw_games = data.get("games", [])
    if not isinstance(raw_games, list):
        return []
    games: list[GameProfile] = []
    for raw in raw_games:
        if not isinstance(raw, dict) or "name" not in raw or "exe_path" not in raw:
            continue
        games.append(
            GameProfile(
                name=str(raw["name"]),
                exe_path=str(raw["exe_path"]),
                target_fps=raw.get("target_fps"),
                target_monitor=str(raw.get("target_monitor", "built-in")),
                power_plan=raw.get("power_plan"),
                nvidia_settings=dict(raw.get("nvidia_settings", {})),
                gpu_assignment=str(raw.get("gpu_assignment", "dgpu")),
                frame_cap=raw.get("frame_cap"),
                frame_cap_method=str(raw.get("frame_cap_method", "rtss")),
                game_config_tweaks=list(raw.get("game_config_tweaks", [])),
            )
        )
    return games


def save_profiles(games: Sequence[GameProfile]) -> None:
    """Overwrite profiles.json with the given game list."""
    data = {
        "version": SCHEMA_VERSION,
        "games": [asdict(g) for g in games],
    }
    _save_raw(data)


def list_games() -> list[GameProfile]:
    return load_games()


def get_game(name: str) -> GameProfile | None:
    for g in load_games():
        if g.name == name:
            return g
    return None


def add_game(name: str, exe_path: str) -> GameProfile:
    """Add a new game profile. Raises FileNotFoundError if exe is missing,
    ValueError if a game with this name already exists.
    """
    if not Path(exe_path).is_file():
        raise FileNotFoundError(f"executable does not exist: {exe_path}")
    games = load_games()
    if any(g.name == name for g in games):
        raise ValueError(f"a game named '{name}' already exists")
    profile = GameProfile(name=name, exe_path=exe_path)
    games.append(profile)
    save_profiles(games)
    return profile


def delete_game(name: str) -> bool:
    """Remove a game profile by name. Returns True if removed, False if not found."""
    games = load_games()
    remaining = [g for g in games if g.name != name]
    if len(remaining) == len(games):
        return False
    save_profiles(remaining)
    return True
