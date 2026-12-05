"""Hybrid game detection (Slice 5).

Enumerates running processes via psutil, compares each process's exe path
against stored GameProfile.exe_path values. Falls back to manual selection
on ambiguity (zero or multiple matches).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from wgo.profiles import GameProfile
from wgo.system.processes import matching_executables

if TYPE_CHECKING:
    from collections.abc import Sequence


@dataclass(frozen=True)
class ProcessMatch:
    """A single process that matched a stored profile."""

    profile: GameProfile
    pid: int


@dataclass(frozen=True)
class DetectionResult:
    """Result of running detection against the process list.

    - `match_count == 0`: no registered game running (None-ish result).
    - `match_count == 1`: auto-selectable (with a yes/no confirm).
    - `match_count > 1`: ambiguous — caller shows a numbered menu.
    """

    profile: GameProfile | None
    pid: int | None
    match_count: int
    all_matches: list[ProcessMatch]


def _normalize(path: str) -> str:
    """Normalize a path for comparison (lowercase, resolve separators)."""
    return str(Path(path).resolve()).lower()


def detect_running_game(profiles: Sequence[GameProfile]) -> DetectionResult | None:
    """Find which registered game is currently running.

    Returns None if the process list can't be read at all. Returns a
    DetectionResult with match_count=0 if no games match. With match_count=1,
    `profile` and `pid` are set. With match_count>1, `all_matches` is set
    and `profile`/`pid` are None (caller picks).
    """
    try:
        names = {Path(profile.exe_path).name.casefold() for profile in profiles}
        processes = matching_executables(names)
    except (PermissionError, OSError):
        return None

    profile_paths = {_normalize(p.exe_path): p for p in profiles}

    matches: list[ProcessMatch] = []
    for pid, exe in processes:
        normalized = _normalize(exe)
        if normalized in profile_paths:
            matches.append(ProcessMatch(profile=profile_paths[normalized], pid=pid))

    if not matches:
        return DetectionResult(profile=None, pid=None, match_count=0, all_matches=[])

    if len(matches) == 1:
        return DetectionResult(
            profile=matches[0].profile,
            pid=matches[0].pid,
            match_count=1,
            all_matches=matches,
        )

    return DetectionResult(
        profile=None,
        pid=None,
        match_count=len(matches),
        all_matches=matches,
    )
