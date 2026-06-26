"""`wgo apply` orchestration (Slice 8).

For Slice 8, only the power plan optimization is wired. Captures the current
power plan GUID to the before-snapshot, displays the planned change with a
WHY explanation, confirms, runs `powercfg /setactive <guid>`, and writes
the snapshot. `wgo revert` reads it back.

Mutating. Elevates via `ensure_elevated()` if not already admin.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING

from wgo.elevation import ensure_elevated
from wgo.optimization.snapshot import SettingChange, save_snapshot
from wgo.profiles import get_game
from wgo.system.power import PowerPlan, get_power_plan, set_power_plan

if TYPE_CHECKING:
    pass


def is_elevated() -> bool:
    """Check elevation. Tests monkeypatch this; production calls the real one."""
    from wgo.elevation import is_elevated as _real

    return _real()


_POWER_PLAN_NAMES = {
    "381b4222-f694-41f0-9685-ff5bb260df2e": "Balanced",
    "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c": "High Performance",
    "e9a42b02-d5df-448d-aa00-03f14749eb61": "Ultimate Performance",
}


def _explain_power_plan_change(before: PowerPlan, after_guid: str) -> str:
    after_name = _POWER_PLAN_NAMES.get(after_guid, "custom")
    return (
        f"Switch power plan from {before.name} to {after_name} "
        f"({before.guid} -> {after_guid})\n"
        "  — High Performance / Ultimate Performance reduces CPU power "
        "throttling in games. Balanced (the default) throttles under load."
    )


@dataclass(frozen=True)
class ApplyResult:
    success: bool
    applied: list[str]
    skipped: list[str]
    message: str
    snapshot_path: str | None = None


def apply_optimizations(
    game_name: str, confirm: bool = True, dry_run: bool = False
) -> ApplyResult:
    """Apply optimizations for the given game profile.

    For Slice 8, only the power plan is applied. Captures the before-state,
    confirms (unless confirm=False or dry_run=True), applies, and saves the
    snapshot for revert.
    """
    if not is_elevated() and not ensure_elevated():
        return ApplyResult(
            success=False,
            applied=[],
            skipped=["all"],
            message="elevation declined — cannot apply system changes.",
        )

    profile = get_game(game_name)
    if profile is None:
        return ApplyResult(
            success=False,
            applied=[],
            skipped=[],
            message=f"no game named '{game_name}' — run `wgo add-game` first.",
        )

    if not profile.power_plan:
        return ApplyResult(
            success=False,
            applied=[],
            skipped=[],
            message=(
                f"'{game_name}' has no power_plan set; nothing to apply. "
                "Edit the profile's power_plan field first."
            ),
        )

    before_plan = get_power_plan()
    if before_plan is None:
        return ApplyResult(
            success=False,
            applied=[],
            skipped=[],
            message="cannot read current power plan — is powercfg available?",
        )

    planned_change = _explain_power_plan_change(before_plan, profile.power_plan)
    sys.stdout.write("Planned change:\n" + planned_change + "\n")

    if dry_run:
        return ApplyResult(
            success=True,
            applied=[],
            skipped=["power_plan (dry-run)"],
            message="dry-run — nothing applied.",
            snapshot_path=None,
        )

    if confirm:
        answer = input("Apply this change? [y/N] ").strip().lower()
        if answer not in {"y", "yes"}:
            return ApplyResult(
                success=False,
                applied=[],
                skipped=["power_plan (declined)"],
                message="user declined — nothing changed.",
            )

    if not set_power_plan(profile.power_plan):
        return ApplyResult(
            success=False,
            applied=[],
            skipped=["power_plan"],
            message="powercfg /setactive failed — power plan not changed.",
        )

    change = SettingChange(
        type="power_plan",
        key="active",
        before={"guid": before_plan.guid, "name": before_plan.name},
        after={
            "guid": profile.power_plan,
            "name": _POWER_PLAN_NAMES.get(profile.power_plan, "custom"),
        },
    )
    snapshot_path = save_snapshot(game_name, [change])
    sys.stdout.write(f"Applied. Snapshot saved: {snapshot_path}\n")
    return ApplyResult(
        success=True,
        applied=["power_plan"],
        skipped=[],
        message="ok",
        snapshot_path=snapshot_path,
    )
