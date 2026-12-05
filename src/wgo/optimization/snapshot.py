"""Snapshot save/load for the apply/revert flow (Slices 8 + 18).

The before-snapshot captures every system setting the apply step will touch —
all four safe-fix types of ADR 0006: the active power plan GUID, the NVIDIA DRS
settings for the game's exe, the game's Windows per-app GPU preference, and the
game's RTSS profile contents. Stored at ~/.wgo/last_apply_snapshot.json so
`wgo revert` can restore it.

It is written **before the first mutating call** (INV-SEC-3), so an apply that
dies part way through the batch still leaves a fully revertable record.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

from wgo import config

if TYPE_CHECKING:
    from collections.abc import Sequence


@dataclass(frozen=True)
class SettingChange:
    """A single before/after change captured during apply.

    `target` names the *thing* the adapter needs in order to undo the change —
    the game's exe name for a DRS setting or an RTSS profile, its full exe path
    for the registry GPU preference. The power plan is system-wide and needs
    none, so it stays `None`. Snapshots written before Slice 18 have no
    `target` key at all; `revert` treats a missing one as `None`.
    """

    type: str
    key: str
    before: object
    after: object
    target: str | None = None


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
    payload = json.dumps(asdict(snap), indent=2, ensure_ascii=False) + "\n"
    replace_snapshot(payload.encode("utf-8"))
    return str(config.SNAPSHOT_PATH)


def read_snapshot_bytes() -> bytes | None:
    try:
        return config.SNAPSHOT_PATH.read_bytes()
    except FileNotFoundError:
        return None


def replace_snapshot(payload: bytes | None) -> None:
    """Atomically install snapshot bytes, or remove the provisional snapshot."""
    path = config.SNAPSHOT_PATH
    if payload is None:
        path.unlink(missing_ok=True)
        return
    fd, temporary = tempfile.mkstemp(prefix=f"{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary)
        raise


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
    if not isinstance(data, dict) or not isinstance(data.get("changes"), list):
        return None
    return ApplySnapshot(
        timestamp=str(data.get("timestamp", "")),
        game=str(data.get("game", "")),
        changes=list(data.get("changes", [])),
    )
