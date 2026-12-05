"""`wgo apply` orchestration (Slices 8 + 18).

Slice 8 wired the power plan alone. Slice 18 extends `apply_optimizations()`
to iterate the **safe-fix set** of ADR 0006, always in this order:

1. active Windows power plan       (`wgo.system.power`)
2. NVIDIA DRS settings             (`wgo.gpu.nvapi`)
3. Windows per-app GPU preference  (`wgo.gpu.assignment`)
4. RTSS frame cap                  (`wgo.framecap.rtss`)

Each accepted step saves its before-value before calling its mutating adapter
(INV-SEC-3), so an interrupted apply leaves a rollback record. If every
attempted change is known to have left settings untouched, the previous
snapshot is restored.

Blast radius (INV-SEC-4) is exactly those four targets: the active power plan,
the DRS profile for the game's own exe, the game's value under
`HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences`, and the game's `.rtss`
profile file. Nothing else is written. In particular a diagnosis finding's
`recommended_changes` prose is **never** executed: there is no code path from
that text to a mutation. Risky fixes (ADR 0006 — CPU undervolt, fan cleaning /
repaste, closing a background process, in-game config edits) are printed as
advisories and left for the user.

Degradation:

* **INV-FAIL-NVAPI** — NvAPIWrapper / driver missing ⇒ the DRS step is skipped
  with a warning and the rest of the batch still runs.
* **INV-FAIL-RTSS** — the `.rtss` write failing ⇒ fall back to the NVIDIA
  Max Frame Rate DRS setting, snapshotting *its* before-value first.

Mutating. Elevates **once** for the whole batch (INV-SEC-2); the read-only
commands never reach this module.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from wgo.cli_text import unknown_game
from wgo.diagnosis.engine import BottleneckKind
from wgo.elevation import ensure_elevated
from wgo.framecap.rtss import (
    DEFAULT_PROFILES_DIR,
    read_rtss_profile,
    write_rtss_profile,
)
from wgo.gpu.assignment import get_windows_gpu_preference, set_windows_gpu_preference
from wgo.gpu.nvapi import read_drs_setting, write_drs_setting
from wgo.optimization.snapshot import (
    SettingChange,
    read_snapshot_bytes,
    replace_snapshot,
    save_snapshot,
)
from wgo.profiles import get_game
from wgo.system.power import PowerPlan, get_power_plan, list_power_plans, set_power_plan

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from wgo.diagnosis.engine import Bottleneck, Symptom
    from wgo.diagnosis.reporter import Diagnosis
    from wgo.profiles import GameProfile


def is_elevated() -> bool:
    """Check elevation. Tests monkeypatch this; production calls the real one."""
    from wgo.elevation import is_elevated as _real

    return _real()


#: Where `.rtss` profiles live. Module-level so tests can point it somewhere
#: harmless — nothing in the suite may write to real Program Files.
RTSS_PROFILES_DIR = DEFAULT_PROFILES_DIR

#: Frame Rate Limiter V3 — the NVIDIA-side frame cap used when RTSS is
#: unavailable (INV-FAIL-RTSS).
MAX_FRAME_RATE_SETTING_ID = "0x10835002"

_POWER_PLAN_NAMES = {
    "381b4222-f694-41f0-9685-ff5bb260df2e": "Balanced",
    "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c": "High Performance",
    "e9a42b02-d5df-448d-aa00-03f14749eb61": "Ultimate Performance",
}

#: `gpu_assignment` on a profile -> the preference name `wgo.gpu.assignment`
#: understands. Anything else means "no opinion" and plans no registry write.
_GPU_PREFERENCE_FOR_ASSIGNMENT = {
    "dgpu": "high-performance",
    "igpu": "power-saving",
}

#: Finding kinds whose recommended fixes ADR 0006 classifies as **risky**:
#: they are advised with a WHY and manual steps, and never executed by wgo.
_RISKY_FIX_KINDS = frozenset(
    {
        BottleneckKind.CPU,
        BottleneckKind.THERMAL,
        BottleneckKind.BACKGROUND_HOG,
    }
)

_NOTHING_TO_APPLY = "No safe fixes for '{game}'. No power plan, GPU setting or frame cap selected."


@dataclass(frozen=True)
class PlannedFix:
    """One safe-fix step, fully resolved before anything is mutated.

    `before`/`after` go into the snapshot verbatim. `target` is the value the
    adapter actually writes, kept separate so the snapshot stays a readable
    record rather than an adapter argument list.
    """

    type: str
    key: str
    before: object
    after: object
    target: str | int
    adapter_target: str | None
    summary: str
    why: str


@dataclass(frozen=True)
class ApplyResult:
    success: bool
    applied: list[str]
    skipped: list[str]
    message: str
    snapshot_path: str | None = None


def _recommended_power_plan(diagnosis: Diagnosis) -> PowerPlan | None:
    if diagnosis.system_state.power_source != "AC power" or not any(
        f.kind is BottleneckKind.POWER for f in diagnosis.findings
    ):
        return None
    installed = list_power_plans()
    for name in ("Ultimate Performance", "High Performance"):
        for plan in installed:
            if _POWER_PLAN_NAMES.get(plan.guid, plan.name).casefold() == name.casefold():
                return PowerPlan(plan.guid, name)
    print("No installed High Performance or Ultimate Performance power plan was found.")
    return None


def _choose_frame_cap(target_fps: int | None) -> int | None:
    if type(target_fps) is int and 0 < target_fps <= 0xFFFFFFFF:
        return target_fps
    while True:
        try:
            answer = input("Frame cap in FPS (use your display refresh rate, Enter to skip): ")
        except EOFError:
            return None
        if not answer.strip():
            return None
        try:
            fps = int(answer)
        except ValueError:
            fps = 0
        if 0 < fps <= 0xFFFFFFFF:
            return fps
        print("Enter a positive whole number of frames per second.")


def _plan_power_plan(
    profile: GameProfile, recommendation: PowerPlan | None
) -> PlannedFix | str | None:
    """Step 1. Returns a fix, an error message, or None when not applicable."""
    if profile.power_plan:
        target = PowerPlan(profile.power_plan, _POWER_PLAN_NAMES.get(profile.power_plan, "custom"))
    elif recommendation:
        target = recommendation
    else:
        return None
    before = get_power_plan()
    if before is None:
        return "cannot read current power plan — is powercfg available?"
    if target.guid.casefold() == before.guid.casefold():
        return None
    return PlannedFix(
        type="power_plan",
        key="active",
        before={"guid": before.guid, "name": before.name},
        after={"guid": target.guid, "name": target.name},
        target=target.guid,
        adapter_target=None,
        summary=(f"Power plan: {before.name} -> {target.name} ({before.guid} -> {target.guid})"),
        why=(
            "High Performance / Ultimate Performance reduces CPU power "
            "throttling in games. Balanced (the default) throttles under load."
        ),
    )


def _plan_drs(profile: GameProfile, exe_name: str) -> list[PlannedFix]:
    """Step 2. One fix per NVIDIA setting configured on the profile."""
    fixes: list[PlannedFix] = []
    for setting_id, value in sorted(profile.nvidia_settings.items()):
        if not isinstance(value, (str, int)) or isinstance(value, bool):
            sys.stderr.write(
                f"warning: unsupported NVIDIA setting {setting_id} ({value!r}); skipping.\n"
            )
            continue
        state = read_drs_setting(exe_name, str(setting_id))
        before_state = state.reversible_before()
        if before_state is None:
            sys.stderr.write(
                f"warning: DRS {setting_id}: cannot prove state ({state.reversibility_error()}).\n"
            )
            continue
        fixes.append(
            PlannedFix(
                type="drs",
                key=str(setting_id),
                before=before_state,
                after={"value": value},
                target=value,
                adapter_target=exe_name,
                summary=(
                    f"NVIDIA DRS {setting_id} for {exe_name}: "
                    f"{state.value!r} ({state.status}) -> {value!r}"
                ),
                why=(
                    "Driver-level settings apply only to this game's own DRS profile. "
                    "The prior override state is recorded exactly, and `wgo revert` "
                    "restores it or removes only the scoped override wgo created."
                ),
            )
        )
    return fixes


def _plan_gpu_preference(profile: GameProfile, findings: Sequence[Bottleneck]) -> PlannedFix | None:
    """Step 3. Only planned when a diagnosis actually found the wrong GPU."""
    if not any(f.kind is BottleneckKind.WRONG_GPU for f in findings):
        return None
    preference = _GPU_PREFERENCE_FOR_ASSIGNMENT.get(profile.gpu_assignment)
    if preference is None:
        sys.stderr.write(
            f"warning: unsupported gpu_assignment {profile.gpu_assignment!r}; skipping.\n"
        )
        return None
    try:
        before_raw = get_windows_gpu_preference(profile.exe_path)
    except (OSError, TypeError) as exc:
        sys.stderr.write(
            f"warning: skipping GPU preference; existing payload cannot be read safely: {exc}\n"
        )
        return None
    from wgo.gpu.assignment import merge_windows_gpu_preference_payload

    try:
        after_raw = merge_windows_gpu_preference_payload(before_raw, preference)
    except ValueError as exc:
        sys.stderr.write(
            f"warning: skipping GPU preference; existing payload is unsafe to edit: {exc}\n"
        )
        return None
    before_name = _preference_name(before_raw)
    return PlannedFix(
        type="gpu_preference",
        key="preference",
        before={"value": before_raw, "preference": before_name},
        after={"value": after_raw, "preference": preference},
        target=preference,
        adapter_target=profile.exe_path,
        summary=(
            f"Windows GPU preference for {profile.exe_path}: "
            f"{before_raw or '(not set)'} -> {preference}"
        ),
        why=(
            "Only the GpuPreference entry is changed; every other registry payload "
            "byte is preserved, and the original payload is restored exactly by `wgo revert`."
        ),
    )


def _preference_name(raw: str | None) -> str | None:
    """Map a raw `GpuPreference=N;` registry value back to a preference name."""
    if raw is None:
        return None
    for name, value in _RAW_PREFERENCE_VALUES.items():
        if raw.strip() == value:
            return name
    return None


#: The raw registry payloads `wgo.gpu.assignment` writes, mirrored here so the
#: snapshot can record a restorable preference *name* alongside the raw value.
_RAW_PREFERENCE_VALUES = {
    "power-saving": "GpuPreference=1;",
    "high-performance": "GpuPreference=2;",
}


def _plan_frame_cap(profile: GameProfile, exe_name: str) -> PlannedFix | None:
    """Step 4. RTSS frame cap, from the profile's configured cap."""
    if profile.frame_cap is None:
        return None
    try:
        before = read_rtss_profile(exe_name, profiles_dir=RTSS_PROFILES_DIR)
    except OSError as exc:
        sys.stderr.write(
            f"warning: skipping RTSS frame cap; existing profile cannot be read safely: {exc}\n"
        )
        return None
    if before is None:
        before_state: dict[str, object] = {"exists": False, "layout": "native"}
        before_text = "(no profile)"
    else:
        import base64

        before_state = {
            "exists": True,
            "layout": "native",
            "content_base64": base64.b64encode(before.content).decode("ascii"),
            "framerate_limit": before.framerate_limit,
            "limit_enabled": before.limit_enabled,
        }
        before_text = f"{before.framerate_limit:g} fps"
    return PlannedFix(
        type="rtss_frame_cap",
        key="framerate_limit",
        before=before_state,
        after={
            "exists": True,
            "layout": "native",
            "framerate_limit": profile.frame_cap,
            "limit_enabled": profile.frame_cap > 0,
        },
        target=profile.frame_cap,
        adapter_target=exe_name,
        summary=(f"RTSS frame cap for {exe_name}: {before_text} -> {profile.frame_cap} fps"),
        why=(
            "Only framerate keys are changed; original RTSS profile bytes "
            "are captured exactly for `wgo revert`."
        ),
    )


def _build_plan(
    profile: GameProfile, findings: Sequence[Bottleneck], recommended_plan: PowerPlan | None
) -> tuple[list[PlannedFix], str | None]:
    """Resolve the safe-fix set, in ADR 0006 order. Reads only — no mutations."""
    exe_name = Path(profile.exe_path).name
    plan: list[PlannedFix] = []

    power = _plan_power_plan(profile, recommended_plan)
    if isinstance(power, str):
        return [], power
    if power is not None:
        plan.append(power)

    plan.extend(_plan_drs(profile, exe_name))

    preference = _plan_gpu_preference(profile, findings)
    if preference is not None:
        plan.append(preference)

    cap = _plan_frame_cap(profile, exe_name)
    if cap is not None:
        plan.append(cap)

    return plan, None


def _print_plan(plan: Sequence[PlannedFix]) -> None:
    if not plan:
        return
    sys.stdout.write("\nPlanned safe fixes (all reversible with `wgo revert`):\n")
    for index, fix in enumerate(plan, start=1):
        sys.stdout.write(f"  {index}. {fix.summary}\n     WHY: {fix.why}\n")


def _print_risky_advisories(findings: Sequence[Bottleneck]) -> None:
    """Surface risky fixes as advice. This function never executes anything.

    Recommendation text comes from the diagnosis engine and is treated as
    untrusted display data: newlines are flattened so a multi-line string
    cannot fake extra output lines, and it is printed, never interpreted.
    """
    advisories = [
        (finding.kind.value, " ".join(rec.split()))
        for finding in findings
        if finding.kind in _RISKY_FIX_KINDS
        for rec in finding.recommended_changes
    ]
    if not advisories:
        return
    sys.stdout.write("\nAdvisory — risky fixes wgo will NOT apply (ADR 0006). Do these yourself:\n")
    for kind, text in advisories:
        sys.stdout.write(f"  [{kind}] {text}\n")


def apply_optimizations(
    game_name: str,
    confirm: bool = True,
    dry_run: bool = False,
    findings: Sequence[Bottleneck] | None = None,
    *,
    symptom: Symptom | None = None,
) -> ApplyResult:
    """Apply the safe-fix set for the given game profile.

    Args:
        game_name: the registered game to fix.
        confirm: prompt `[y/N]` before each step. Declined steps are skipped,
            not fatal — the rest of the batch still runs.
        dry_run: print the plan and the advisories, mutate nothing.
        findings: diagnosis output (`wgo.diagnosis.engine.diagnose`). Supplies
            the WHY, gates the GPU-preference fix on an actual WRONG_GPU
            finding, and surfaces risky fixes. Its `recommended_changes` text
            is *never* executed.
        symptom: collect a fresh diagnosis for this symptom and resolve its
            targets. The CLI and menu use this path.

    Returns:
        An `ApplyResult`. `snapshot_path` is set whenever anything was mutated.
    """
    profile = get_game(game_name)
    if profile is None:
        return ApplyResult(
            success=False,
            applied=[],
            skipped=[],
            message=unknown_game(game_name),
        )

    if not dry_run and not is_elevated():
        relaunch = ["apply"]
        if symptom is not None:
            relaunch.extend(["--symptom", symptom.value])
        if not ensure_elevated([*relaunch, "--", game_name]):
            return ApplyResult(False, [], ["all"], "Elevation declined. No changes applied.")

    recommended_plan = None
    if symptom is not None:
        from wgo.diagnosis.reporter import collect_diagnosis

        diagnosis = collect_diagnosis(profile, symptom)
        findings = diagnosis.findings
        if not profile.power_plan:
            recommended_plan = _recommended_power_plan(diagnosis)
        if profile.frame_cap is None and any(f.kind is BottleneckKind.VSYNC for f in findings):
            profile = replace(profile, frame_cap=_choose_frame_cap(profile.target_fps))

    findings = list(findings or [])
    plan, error = _build_plan(profile, findings, recommended_plan)
    if error is not None:
        return ApplyResult(success=False, applied=[], skipped=[], message=error)

    _print_plan(plan)
    _print_risky_advisories(findings)

    if not plan:
        return ApplyResult(
            success=dry_run and symptom is not None,
            applied=[],
            skipped=[],
            message=_NOTHING_TO_APPLY.format(game=game_name),
        )

    if dry_run:
        return ApplyResult(
            success=True,
            applied=[],
            skipped=[f"{fix.type} (dry-run)" for fix in plan],
            message="dry-run — nothing applied.",
            snapshot_path=None,
        )

    # The snapshot records only what wgo is actually about to change. A step's
    # before-value is appended immediately before that step's own mutating call
    # — never up front for the whole plan. Persisting the full plan eagerly
    # would make `wgo revert` act on steps the user *declined*: it would delete
    # a `.rtss` file or reset a power plan that wgo never touched, destroying
    # settings the user made by hand. Declined means untouched, in both
    # directions.
    changes: list[SettingChange] = []
    snapshot_path: str | None = None
    previous_snapshot: bytes | None = None

    def _persist_snapshot() -> None:
        """Keep before-values on disk for all writes that may have taken effect."""
        nonlocal snapshot_path
        if changes:
            snapshot_path = save_snapshot(game_name, changes)
        else:
            replace_snapshot(previous_snapshot)
            snapshot_path = None

    applied: list[str] = []
    skipped: list[str] = []

    for step, fix in enumerate(plan, start=1):
        sys.stdout.write(f"\n[{step}/{len(plan)}] {fix.summary}\n  WHY: {fix.why}\n")
        if confirm:
            try:
                answer = input("Apply this change? [y/N] ")
            except EOFError:
                answer = ""
            if answer.strip().lower() not in {"y", "yes"}:
                skipped.append(f"{fix.type} (declined)")
                continue

        first_change = not changes
        if first_change:
            previous_snapshot = read_snapshot_bytes()
        changes.append(
            SettingChange(
                type=fix.type,
                key=fix.key,
                before=fix.before,
                after=fix.after,
                target=fix.adapter_target,
            )
        )
        _persist_snapshot()
        if first_change:
            sys.stdout.write(f"\nBefore-snapshot saved: {snapshot_path}\n")

        if fix.type == "power_plan":
            _apply_power_plan(fix, applied, skipped)
        elif fix.type == "drs":
            _apply_drs(fix, applied, skipped)
        elif fix.type == "gpu_preference":
            _apply_gpu_preference(fix, applied, skipped)
        elif fix.type == "rtss_frame_cap":
            _apply_frame_cap(fix, applied, skipped, changes, _persist_snapshot)

    if not applied:
        return ApplyResult(
            success=False,
            applied=[],
            skipped=skipped,
            message="nothing applied — every change was declined or unavailable.",
            snapshot_path=snapshot_path,
        )

    sys.stdout.write(f"\nApplied {len(applied)} change(s). Undo with `wgo revert`.\n")
    return ApplyResult(
        success=True,
        applied=applied,
        skipped=skipped,
        message="ok",
        snapshot_path=snapshot_path,
    )


def _apply_power_plan(fix: PlannedFix, applied: list[str], skipped: list[str]) -> None:
    if set_power_plan(str(fix.target)):
        applied.append("power_plan")
        return
    skipped.append("power_plan (powercfg failed)")
    sys.stderr.write("warning: powercfg /setactive failed — power plan unchanged.\n")


def _apply_drs(fix: PlannedFix, applied: list[str], skipped: list[str]) -> None:
    """INV-FAIL-NVAPI: a failed DRS write is a skip with a warning, not a crash."""
    result = write_drs_setting(str(fix.adapter_target), fix.key, fix.target)
    if result.success:
        applied.append(f"drs:{fix.key}")
        return
    skipped.append(f"drs:{fix.key} (unavailable)")
    sys.stderr.write(f"warning: {result.message}\n")


def _apply_gpu_preference(fix: PlannedFix, applied: list[str], skipped: list[str]) -> None:
    try:
        set_windows_gpu_preference(str(fix.adapter_target), str(fix.target))
    except (OSError, ValueError) as exc:
        skipped.append("gpu_preference (registry write failed)")
        sys.stderr.write(f"warning: could not set the GPU preference: {exc}\n")
    else:
        applied.append("gpu_preference")


def _apply_frame_cap(
    fix: PlannedFix,
    applied: list[str],
    skipped: list[str],
    changes: list[SettingChange],
    persist_snapshot: Callable[[], None],
) -> None:
    """RTSS frame cap, falling back to NVIDIA Max Frame Rate (INV-FAIL-RTSS)."""
    exe_name = str(fix.adapter_target)
    fps = int(fix.target)
    try:
        write_rtss_profile(exe_name=exe_name, fps_limit=fps, profiles_dir=RTSS_PROFILES_DIR)
    except (OSError, ValueError) as exc:
        changes.pop()
        persist_snapshot()
        sys.stderr.write(
            f"warning: RTSS profile write failed ({exc}) — falling back to NVIDIA Max Frame Rate.\n"
        )
    else:
        applied.append("rtss_frame_cap")
        return
    state = read_drs_setting(exe_name, MAX_FRAME_RATE_SETTING_ID)
    before_state = state.reversible_before()
    if before_state is None:
        skipped.append("frame_cap (nvidia fallback unsafe)")
        sys.stderr.write(
            f"warning: NVIDIA fallback: cannot prove state ({state.reversibility_error()}).\n"
        )
        return
    changes.append(
        SettingChange(
            type="drs",
            key=MAX_FRAME_RATE_SETTING_ID,
            before=before_state,
            after={"value": fps},
            target=exe_name,
        )
    )
    persist_snapshot()
    result = write_drs_setting(exe_name, MAX_FRAME_RATE_SETTING_ID, fps)
    if result.success:
        applied.append("frame_cap (nvidia max frame rate)")
        return
    skipped.append("frame_cap (rtss and nvapi both unavailable)")
    sys.stderr.write(
        f"warning: {result.message} Set the {fps} fps cap manually in the NVIDIA Control Panel.\n"
    )
