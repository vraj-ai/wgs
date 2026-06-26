"""Snapshot save/load for the apply/revert flow (Slice 8).

The before-snapshot captures every system setting the apply step will touch:
power plan GUID, (future) NVIDIA DRS settings, (future) Windows registry GPU
preferences, (future) RTSS profile contents. Stored at
~/.wgo/last_apply_snapshot.json so `wgo revert` can restore it.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

from wgo import config

if TYPE_CHECKING:
    from collections.abc import Sequence


@dataclass(frozen=True)
class SettingChange:
    """A single before/after change captured during apply."""

    type: str
    key: str
    before: object
    after: object


@dataclass(frozen=True)
class ApplySnapshot:
    """Full snapshot of what apply did, written for revert to read."""

    timestamp: str
    game: str
    changes: list[dict[str, object]] = field(default_factory=list)


def save_snapshot(game: str, changes: Sequence[SettingChange]) -> str:
    """Persist the snapshot. Returns the path written."""
    config.ensure_wgo_home()
    snap = ApplySnapshot(
        timestamp=datetime.now().isoformat(),
        game=game,
        changes=[asdict(c) for c in changes],
    )
    path = config.SNAPSHOT_PATH
    path.write_text(
        json.dumps(asdict(snap), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return str(path)


def load_snapshot() -> ApplySnapshot | None:
    """Return the last apply snapshot, or None if no snapshot exists."""
    path = config.SNAPSHOT_PATH
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as ex:
        sys.stderr.write(f"warning: snapshot file malformed ({ex}); ignoring.\n")
        return None
    if not isinstance(data, dict) or "changes" not in data:
        return None
    return ApplySnapshot(
        timestamp=str(data.get("timestamp", "")),
        game=str(data.get("game", "")),
        changes=list(data.get("changes", [])),
    )
