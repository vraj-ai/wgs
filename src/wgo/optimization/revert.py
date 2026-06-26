"""`wgo revert` (Slice 8).

Reads the last_apply_snapshot.json and restores the saved state. Currently
handles only the power_plan change type. Slice 9 will add NVIDIA DRS,
registry, and RTSS restoration.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING

from wgo.optimization.snapshot import load_snapshot
from wgo.system.power import set_power_plan

if TYPE_CHECKING:
    pass


@dataclass(frozen=True)
class RevertResult:
    success: bool
    message: str
    restored: list[str]


def revert_last_apply() -> RevertResult:
    snapshot = load_snapshot()
    if snapshot is None:
        return RevertResult(
            success=False, message="no snapshot found — nothing to revert.", restored=[]
        )

    restored: list[str] = []
    for change in snapshot.changes:
        if change["type"] == "power_plan":
            before = change["before"]
            if isinstance(before, dict) and "guid" in before:
                guid = str(before["guid"])
                if set_power_plan(guid):
                    restored.append(f"power_plan -> {guid}")
                    sys.stdout.write(f"Reverted: power plan -> {guid}\n")
                else:
                    sys.stderr.write(f"warning: could not restore power plan {guid}\n")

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
