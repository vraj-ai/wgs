"""`wgo revert` (Slices 8 + 18).

Reads `~/.wgo/last_apply_snapshot.json` and puts back what `wgo apply` changed.
Slice 8 handled the power plan; Slice 18 restores all four safe-fix types of
ADR 0006:

* `power_plan`      -> `powercfg /setactive <before guid>`
* `drs`             -> the game's own DRS profile, previous value
* `gpu_preference`  -> the game's value under `HKCU\\...\\UserGpuPreferences`
* `rtss_frame_cap`  -> the game's `.rtss` profile file

Where a setting did **not exist** before apply created it, restoring means
*removing* it rather than inventing a value: the registry value is deleted and
the `.rtss` file is deleted. A DRS setting that had no previous value is the
one case we cannot undo — the adapter exposes no delete — so it is reported
honestly instead of being silently left in place.

Every change is restored independently: one malformed or unrestorable entry
warns and the rest of the batch still runs. Elevates **once** for the whole
batch (INV-SEC-2), and only once there is actually a snapshot to restore, so a
pointless UAC prompt never appears.
"""

from __future__ import annotations

import sys
import winreg
from dataclasses import dataclass

from wgo.elevation import ensure_elevated
from wgo.framecap.rtss import (
    DEFAULT_PROFILES_DIR,
    delete_rtss_profile,
    write_rtss_profile,
)
from wgo.gpu.assignment import USER_GPU_PREFERENCES_SUBKEY, set_windows_gpu_preference
from wgo.gpu.nvapi import write_drs_setting
from wgo.optimization.snapshot import load_snapshot
from wgo.system.power import set_power_plan

#: Where `.rtss` profiles live. Module-level so tests can point it somewhere
#: harmless — nothing in the suite may write to real Program Files.
RTSS_PROFILES_DIR = DEFAULT_PROFILES_DIR


def is_elevated() -> bool:
    """Check elevation. Tests monkeypatch this; production calls the real one."""
    from wgo.elevation import is_elevated as _real

    return _real()


def delete_windows_gpu_preference(exe_path: str) -> bool:
    """Remove the per-app GPU preference apply created. Returns True if removed.

    The exact inverse of `set_windows_gpu_preference` for the case where no
    preference existed beforehand. Scoped to the same single documented target
    — the game's own value under `HKCU\\Software\\Microsoft\\DirectX\\
    UserGpuPreferences` (INV-SEC-4). The key itself is left alone.
    """
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            USER_GPU_PREFERENCES_SUBKEY,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.DeleteValue(key, exe_path)
    except OSError:
        return False
    return True


@dataclass(frozen=True)
class RevertResult:
    success: bool
    message: str
    restored: list[str]


def _restore_power_plan(before: dict[str, object], restored: list[str]) -> None:
    guid = str(before.get("guid", ""))
    if not guid:
        sys.stderr.write("warning: power_plan snapshot has no guid; skipping.\n")
        return
    if set_power_plan(guid):
        restored.append(f"power_plan -> {guid}")
        sys.stdout.write(f"Reverted: power plan -> {guid}\n")
    else:
        sys.stderr.write(f"warning: could not restore power plan {guid}\n")


def _restore_drs(
    key: str, target: str | None, before: dict[str, object], restored: list[str]
) -> None:
    if not target:
        sys.stderr.write(
            f"warning: DRS change {key} has no recorded exe; skipping.\n"
        )
        return
    value = before.get("value")
    if value is None:
        # The setting had no value before apply created it, and the NvAPI
        # adapter exposes no delete. Say so rather than pretend.
        sys.stderr.write(
            f"warning: DRS setting {key} for {target} had no previous value — "
            "wgo cannot remove it. Reset it in the NVIDIA Control Panel.\n"
        )
        return
    result = write_drs_setting(target, key, value)
    if result.success:
        restored.append(f"drs:{key} -> {value!r}")
        sys.stdout.write(f"Reverted: DRS {key} for {target} -> {value!r}\n")
    else:
        sys.stderr.write(f"warning: {result.message}\n")


def _restore_gpu_preference(
    target: str | None, before: dict[str, object], restored: list[str]
) -> None:
    if not target:
        sys.stderr.write("warning: gpu_preference change has no exe path; skipping.\n")
        return
    preference = before.get("preference")
    if preference is None:
        if delete_windows_gpu_preference(target):
            restored.append(f"gpu_preference -> (removed) {target}")
            sys.stdout.write(f"Reverted: removed GPU preference for {target}\n")
        else:
            sys.stderr.write(
                f"warning: could not remove the GPU preference for {target}\n"
            )
        return
    try:
        set_windows_gpu_preference(target, str(preference))
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"warning: could not restore the GPU preference: {exc}\n")
    else:
        restored.append(f"gpu_preference -> {preference}")
        sys.stdout.write(f"Reverted: GPU preference for {target} -> {preference}\n")


def _restore_frame_cap(
    target: str | None, before: dict[str, object], restored: list[str]
) -> None:
    if not target:
        sys.stderr.write("warning: rtss change has no exe name; skipping.\n")
        return
    if not before.get("exists"):
        if delete_rtss_profile(target, profiles_dir=RTSS_PROFILES_DIR):
            restored.append(f"rtss_frame_cap -> (removed) {target}")
            sys.stdout.write(f"Reverted: removed the RTSS profile for {target}\n")
        else:
            sys.stderr.write(
                f"warning: no RTSS profile to remove for {target}\n"
            )
        return
    # A profile that recorded a limit but had limiting disabled reverts to 0,
    # which is how `write_rtss_profile` spells "cap off". The snapshot is a
    # file on disk, so its fields are parsed defensively rather than trusted.
    raw_limit = before.get("framerate_limit", 0)
    if not isinstance(raw_limit, int) or isinstance(raw_limit, bool):
        sys.stderr.write(
            f"warning: RTSS snapshot for {target} has a non-numeric limit "
            f"({raw_limit!r}); restoring with the cap off.\n"
        )
        raw_limit = 0
    fps = raw_limit if before.get("limit_enabled", True) else 0
    try:
        write_rtss_profile(
            exe_name=target, fps_limit=fps, profiles_dir=RTSS_PROFILES_DIR
        )
    except OSError as exc:
        sys.stderr.write(f"warning: could not restore the RTSS profile: {exc}\n")
    else:
        restored.append(f"rtss_frame_cap -> {fps}")
        sys.stdout.write(f"Reverted: RTSS cap for {target} -> {fps} fps\n")


def revert_last_apply() -> RevertResult:
    snapshot = load_snapshot()
    if snapshot is None:
        return RevertResult(
            success=False, message="no snapshot found — nothing to revert.", restored=[]
        )

    # INV-SEC-2: one elevation for the whole restore batch, and only once we
    # know there is something to restore.
    if not is_elevated() and not ensure_elevated(["revert"]):
        return RevertResult(
            success=False,
            message="elevation declined — cannot revert system changes.",
            restored=[],
        )

    restored: list[str] = []
    for change in snapshot.changes:
        if not isinstance(change, dict):
            sys.stderr.write("warning: snapshot entry is not an object; skipping.\n")
            continue
        before = change.get("before")
        if not isinstance(before, dict):
            sys.stderr.write(
                f"warning: snapshot entry {change.get('type')!r} has no usable "
                "before-value; skipping.\n"
            )
            continue
        raw_target = change.get("target")
        target = str(raw_target) if isinstance(raw_target, str) else None
        key = str(change.get("key", ""))

        kind = change.get("type")
        if kind == "power_plan":
            _restore_power_plan(before, restored)
        elif kind == "drs":
            _restore_drs(key, target, before, restored)
        elif kind == "gpu_preference":
            _restore_gpu_preference(target, before, restored)
        elif kind == "rtss_frame_cap":
            _restore_frame_cap(target, before, restored)
        else:
            sys.stderr.write(f"warning: unknown change type {kind!r}; skipping.\n")

    if not restored:
        return RevertResult(
            success=False,
            message="snapshot contained no restorable changes.",
            restored=[],
        )

    return RevertResult(
        success=True,
        message=f"reverted {len(restored)} change(s).",
        restored=restored,
    )
