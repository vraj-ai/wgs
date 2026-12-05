"""Restore the settings recorded by the last apply snapshot."""

from __future__ import annotations

import base64
import binascii
import sys
import winreg
from dataclasses import dataclass, field

from wgo.elevation import ensure_elevated
from wgo.framecap.rtss import (
    DEFAULT_PROFILES_DIR,
    delete_legacy_rtss_profile,
    delete_rtss_profile,
    write_legacy_rtss_profile,
    write_rtss_profile_bytes,
)
from wgo.gpu.assignment import USER_GPU_PREFERENCES_SUBKEY, write_windows_gpu_preference_payload
from wgo.gpu.nvapi import delete_drs_setting, write_drs_setting
from wgo.optimization.snapshot import load_snapshot
from wgo.system.power import set_power_plan

RTSS_PROFILES_DIR = DEFAULT_PROFILES_DIR


def is_elevated() -> bool:
    """Check elevation. Tests monkeypatch this; production calls the real one."""
    from wgo.elevation import is_elevated as _real

    return _real()


def delete_windows_gpu_preference(exe_path: str) -> bool:
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            USER_GPU_PREFERENCES_SUBKEY,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.DeleteValue(key, exe_path)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return True


@dataclass(frozen=True)
class RevertResult:
    success: bool
    message: str
    restored: list[str]
    failed: list[str] = field(default_factory=list)


def _restore_power_plan(before: dict[str, object], restored: list[str]) -> str | None:
    guid = str(before.get("guid", ""))
    if not guid:
        return "power_plan snapshot has no guid"
    if set_power_plan(guid):
        restored.append(f"power_plan -> {guid}")
        sys.stdout.write(f"Reverted: power plan -> {guid}\n")
        return None
    return f"could not restore power plan {guid}"


def _restore_drs(
    key: str, target: str | None, before: dict[str, object], restored: list[str]
) -> str | None:
    if not target:
        return f"DRS change {key} has no recorded exe"
    state = before.get("state")
    if state in {"inherited", "absent"}:
        result = delete_drs_setting(target, key)
        if result.success:
            restored.append(f"drs:{key} -> (scoped override removed)")
            sys.stdout.write(f"Reverted: removed scoped DRS override {key} for {target}\n")
            return None
        return result.message
    if state == "explicit":
        value = before.get("value")
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            return f"DRS snapshot for {key} has an unrestorable explicit value {value!r}"
        result = write_drs_setting(target, key, value)
        if result.success:
            restored.append(f"drs:{key} -> {value!r}")
            sys.stdout.write(f"Reverted: DRS {key} for {target} -> {value!r}\n")
            return None
        return result.message
    if state is None and "value" in before:
        return (
            f"legacy DRS snapshot for {key} cannot prove whether the previous state "
            "was missing, inherited, or a read failure; no DRS mutation was made"
        )
    return f"DRS snapshot for {key} has unknown state {state!r}"


def _restore_gpu_preference(
    target: str | None, before: dict[str, object], restored: list[str]
) -> str | None:
    if not target:
        return "gpu_preference change has no exe path"
    if "value" not in before:
        return f"GPU preference snapshot for {target} has no recorded value"
    payload = before.get("value")
    if payload is None:
        if delete_windows_gpu_preference(target):
            restored.append(f"gpu_preference -> (removed) {target}")
            sys.stdout.write(f"Reverted: removed GPU preference for {target}\n")
            return None
        return f"could not remove the GPU preference for {target}"
    if not isinstance(payload, str):
        return f"gpu_preference snapshot for {target} has a non-string payload"
    try:
        write_windows_gpu_preference_payload(target, payload)
    except (OSError, TypeError) as exc:
        return f"could not restore the GPU preference payload: {exc}"
    restored.append("gpu_preference -> exact payload")
    sys.stdout.write(f"Reverted: exact GPU preference payload for {target}\n")
    return None


def _restore_frame_cap(
    target: str | None, before: dict[str, object], restored: list[str]
) -> str | None:
    if not target:
        return "rtss change has no exe name"
    if not isinstance(before.get("exists"), bool):
        return f"RTSS snapshot for {target} does not record whether the profile existed"
    layout = before.get("layout")
    if layout == "native":
        if not before.get("exists"):
            delete_rtss_profile(target, profiles_dir=RTSS_PROFILES_DIR)
            restored.append(f"rtss_frame_cap -> (absent) {target}")
            sys.stdout.write(f"Reverted: no RTSS profile remains for {target}\n")
            return None
        encoded = before.get("content_base64")
        if not isinstance(encoded, str):
            return f"RTSS snapshot for {target} does not contain exact original bytes"
        try:
            content = base64.b64decode(encoded.encode("ascii"), validate=True)
        except (UnicodeEncodeError, binascii.Error) as exc:
            return f"RTSS snapshot for {target} has invalid exact-byte data: {exc}"
        try:
            write_rtss_profile_bytes(target, content, profiles_dir=RTSS_PROFILES_DIR)
        except OSError as exc:
            return f"could not restore exact RTSS bytes: {exc}"
        restored.append("rtss_frame_cap -> exact bytes")
        sys.stdout.write(f"Reverted: exact RTSS profile bytes for {target}\n")
        return None
    if layout is not None:
        return f"RTSS snapshot for {target} has unknown layout {layout!r}"

    if not before.get("exists"):
        delete_legacy_rtss_profile(target, profiles_dir=RTSS_PROFILES_DIR)
        restored.append(f"rtss_frame_cap -> (absent legacy) {target}")
        sys.stdout.write(f"Reverted: no legacy RTSS profile remains for {target}\n")
        return None
    raw_limit = before.get("framerate_limit", 0)
    if not isinstance(raw_limit, int) or isinstance(raw_limit, bool):
        raw_limit = 0
    fps = raw_limit if before.get("limit_enabled", True) else 0
    try:
        write_legacy_rtss_profile(target, fps, profiles_dir=RTSS_PROFILES_DIR)
    except OSError as exc:
        return f"could not restore the legacy RTSS profile: {exc}"
    sys.stderr.write(
        f"warning: legacy RTSS snapshot for {target} did not capture exact bytes; "
        "restored the recorded cap best-effort while preserving current file content.\n"
    )
    restored.append(f"rtss_frame_cap -> legacy {fps}")
    sys.stdout.write(f"Reverted: legacy RTSS cap for {target} -> {fps} fps\n")
    return None


def revert_last_apply() -> RevertResult:
    snapshot = load_snapshot()
    if snapshot is None:
        return RevertResult(False, "no snapshot found — nothing to revert.", [])

    if not is_elevated() and not ensure_elevated(["revert"]):
        return RevertResult(False, "elevation declined — cannot revert system changes.", [])

    restored: list[str] = []
    failed: list[str] = []
    attempted = len(snapshot.changes)
    for change in reversed(snapshot.changes):
        if not isinstance(change, dict):
            failed.append("snapshot entry is not an object")
            continue
        before = change.get("before")
        if not isinstance(before, dict):
            failed.append(f"snapshot entry {change.get('type')!r} has no usable before-value")
            continue
        raw_target = change.get("target")
        target = str(raw_target) if isinstance(raw_target, str) else None
        key = str(change.get("key", ""))
        kind = change.get("type")
        try:
            if kind == "power_plan":
                error = _restore_power_plan(before, restored)
            elif kind == "drs":
                error = _restore_drs(key, target, before, restored)
            elif kind == "gpu_preference":
                error = _restore_gpu_preference(target, before, restored)
            elif kind == "rtss_frame_cap":
                error = _restore_frame_cap(target, before, restored)
            else:
                error = f"unknown change type {kind!r}"
        except (OSError, ValueError) as exc:
            error = f"could not restore {kind} for {target or key}: {exc}"
        if error is not None:
            failed.append(error)
            sys.stderr.write(f"warning: {error}\n")

    if restored and not failed:
        return RevertResult(True, f"reverted {len(restored)} change(s).", restored, failed)
    if restored:
        return RevertResult(
            False,
            f"partially reverted {len(restored)} of {attempted} change(s); "
            f"{len(failed)} failed or were unsafe to restore.",
            restored,
            failed,
        )
    if failed:
        return RevertResult(
            False,
            f"no changes reverted; {len(failed)} failed or were unsafe to restore.",
            restored,
            failed,
        )
    return RevertResult(False, "snapshot contained no restorable changes.", restored, failed)
