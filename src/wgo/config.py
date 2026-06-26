"""Config directory management (Slice 3).

`~/.wgo/` is the runtime config dir. User-owned, no elevation.
Holds profiles.json, last_apply_snapshot.json, logs/.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

WGO_HOME: Path = Path.home() / ".wgo"
PROFILES_PATH: Path = WGO_HOME / "profiles.json"
SNAPSHOT_PATH: Path = WGO_HOME / "last_apply_snapshot.json"
LOG_DIR: Path = WGO_HOME / "logs"


def ensure_wgo_home() -> Path:
    """Create ~/.wgo/ (and logs/) if missing. Returns the path."""
    WGO_HOME.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    return WGO_HOME


SCHEMA_VERSION: Final[int] = 1
