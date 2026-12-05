"""GPU assignment heuristics + Windows per-app GPU preference (Slice 13).

Two responsibilities:

1. **Wrong-GPU detection** — `get_process_gpu(pid)` uses the loaded-module
   heuristic to identify a single graphics driver vendor in the process.

2. **Windows per-app GPU preference** — read/write
   `HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences` via `winreg`.
   This is the Windows-level GPU assignment that can override NVIDIA DRS on a
   hybrid laptop. HKCU only — no elevation (INV-SEC-1, INV-SEC-4).
"""

from __future__ import annotations

import os.path
import winreg

import psutil

USER_GPU_PREFERENCES_SUBKEY = r"Software\Microsoft\DirectX\UserGpuPreferences"

_NVIDIA_DRIVERS = {"nvwgf2um.dll", "nvwgf2umx.dll", "nvldumdx.dll", "nvldumd.dll"}
_INTEL_DRIVERS = {
    "igdumdim64.dll", "igd10iumd64.dll", "igd12umd64.dll",
    "igdumdim32.dll", "igd10iumd32.dll", "igd12umd32.dll",
}

_PREFERENCE_VALUES = {
    "power-saving": "GpuPreference=1;",
    "high-performance": "GpuPreference=2;",
}


def get_process_gpu(pid: int) -> str:
    """Heuristic: which GPU is the process with `pid` rendering on?

    Returns unknown when process inspection fails or the modules do not
    identify a single graphics driver vendor.
    """
    try:
        proc = psutil.Process(pid)
        maps = proc.memory_maps()
    except (psutil.AccessDenied, psutil.NoSuchProcess, ValueError):
        return "unknown"
    modules = {os.path.basename(m.path or "").lower() for m in maps}
    nvidia = not modules.isdisjoint(_NVIDIA_DRIVERS)
    intel = not modules.isdisjoint(_INTEL_DRIVERS)
    if nvidia == intel:
        return "unknown"
    return "dgpu" if nvidia else "igpu"


def get_windows_gpu_preference(exe_path: str) -> str | None:
    """Read the per-app GPU preference for `exe_path` from the registry.

    Returns the `GpuPreference=N;` string, or `None` if not set.
    HKCU only — no elevation.
    """
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, USER_GPU_PREFERENCES_SUBKEY
        ) as key:
            value, _ = winreg.QueryValueEx(key, exe_path)
            return value
    except FileNotFoundError:
        return None


def set_windows_gpu_preference(exe_path: str, preference: str) -> None:
    """Write the per-app GPU preference for `exe_path` to the registry.

    `preference` is `"high-performance"` (GpuPreference=2;) or
    `"power-saving"` (GpuPreference=1;). HKCU only — no elevation.

    Uses `CreateKeyEx` (creates-or-opens) so the write works on a fresh
    Windows install where the `UserGpuPreferences` key doesn't exist yet.
    Raises `PermissionError` if the registry ACL denies write — the caller
    (apply) catches and degrades.
    """
    value = _PREFERENCE_VALUES.get(preference)
    if value is None:
        raise ValueError(
            f"preference must be one of {list(_PREFERENCE_VALUES)!r}, got {preference!r}"
        )
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER,
        USER_GPU_PREFERENCES_SUBKEY,
        reserved=0,
        access=winreg.KEY_SET_VALUE,
    ) as key:
        winreg.SetValueEx(key, exe_path, 0, winreg.REG_SZ, value)
