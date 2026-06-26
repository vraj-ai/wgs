"""Power and battery state adapters (Slice 2).

Wraps `powercfg` for the active Windows power plan and `psutil` for battery.
All Win32/process complexity lives here — callers see plain dataclasses.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING

import psutil

if TYPE_CHECKING:
    pass


@dataclass(frozen=True)
class BatteryState:
    """Snapshot of battery state at a moment in time."""

    power_plugged: bool
    percent: float


@dataclass(frozen=True)
class PowerPlan:
    """The active Windows power plan."""

    guid: str
    name: str


_POWERCFG_RE = re.compile(
    r"GUID:\s*([0-9a-fA-F-]{36})\s*\(([^)]+)\)"
)


def get_battery_state() -> BatteryState | None:
    """Return the current battery state, or None if no battery is present."""
    battery = psutil.sensors_battery()
    if battery is None:
        return None
    return BatteryState(
        power_plugged=bool(battery.power_plugged),
        percent=float(battery.percent),
    )


def get_power_plan() -> PowerPlan | None:
    """Return the active Windows power plan by parsing `powercfg /getactivescheme`.

    Returns None if powercfg is missing or the output cannot be parsed.
    """
    try:
        result = subprocess.run(
            ["powercfg", "/getactivescheme"],
            capture_output=True,
            text=True,
            check=False,
            shell=False,
        )
    except FileNotFoundError:
        return None

    output = (result.stdout or "") + (result.stderr or "")
    match = _POWERCFG_RE.search(output)
    if not match:
        return None
    return PowerPlan(guid=match.group(1), name=match.group(2).strip())


def set_power_plan(guid: str) -> bool:
    """Switch the active power plan via `powercfg /setactive <guid>`.

    Switching the current user's active scheme typically does not require
    elevation. Returns True on success.
    """
    try:
        result = subprocess.run(
            ["powercfg", "/setactive", guid],
            capture_output=True,
            text=True,
            check=False,
            shell=False,
        )
        return result.returncode == 0
    except FileNotFoundError:
        return False
