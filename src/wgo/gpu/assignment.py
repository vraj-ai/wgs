"""GPU assignment heuristics and Windows per-app GPU preference."""

from __future__ import annotations

import os.path
import re
import winreg

import psutil

USER_GPU_PREFERENCES_SUBKEY = r"Software\Microsoft\DirectX\UserGpuPreferences"

_NVIDIA_DRIVERS = {"nvwgf2um.dll", "nvwgf2umx.dll", "nvldumdx.dll", "nvldumd.dll"}
_INTEL_DRIVERS = {
    "igdumdim64.dll",
    "igd10iumd64.dll",
    "igd12umd64.dll",
    "igdumdim32.dll",
    "igd10iumd32.dll",
    "igd12umd32.dll",
}

_PREFERENCE_VALUES = {
    "power-saving": "GpuPreference=1;",
    "high-performance": "GpuPreference=2;",
}
_PREFERENCE_SEGMENT = re.compile(r"^\s*gpupreference\s*=", re.IGNORECASE)


def get_process_gpu(pid: int) -> str:
    """Heuristic: which GPU is the process with `pid` rendering on?"""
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
    """Read the raw per-app preference payload, or None when absent."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, USER_GPU_PREFERENCES_SUBKEY) as key:
            value, value_type = winreg.QueryValueEx(key, exe_path)
    except FileNotFoundError:
        return None
    if value_type != winreg.REG_SZ or not isinstance(value, str):
        raise TypeError(f"GPU preference for {exe_path} is not a REG_SZ string")
    return value


def merge_windows_gpu_preference_payload(existing: str | None, preference: str) -> str:
    entry = _PREFERENCE_VALUES.get(preference)
    if entry is None:
        raise ValueError(
            f"preference must be one of {list(_PREFERENCE_VALUES)!r}, got {preference!r}"
        )
    if not existing:
        return entry
    segments = existing.split(";")
    matches = [
        index for index, segment in enumerate(segments) if _PREFERENCE_SEGMENT.match(segment)
    ]
    if len(matches) > 1:
        raise ValueError("ambiguous GPU preference payload: duplicate GpuPreference entries")
    if matches:
        segments[matches[0]] = entry[:-1]
        return ";".join(segments)
    separator = "" if existing.endswith(";") else ";"
    return existing + separator + entry


def write_windows_gpu_preference_payload(exe_path: str, payload: str) -> None:
    if not isinstance(payload, str):
        raise TypeError("GPU preference payload must be a string")
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER,
        USER_GPU_PREFERENCES_SUBKEY,
        reserved=0,
        access=winreg.KEY_SET_VALUE,
    ) as key:
        winreg.SetValueEx(key, exe_path, 0, winreg.REG_SZ, payload)


def set_windows_gpu_preference(exe_path: str, preference: str) -> None:
    existing = get_windows_gpu_preference(exe_path)
    write_windows_gpu_preference_payload(
        exe_path, merge_windows_gpu_preference_payload(existing, preference)
    )
