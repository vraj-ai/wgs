"""NVIDIA DRS (Driver Settings Registry) adapter (Slice 9).

Bridges to `NvAPIWrapper.Net.dll` via pythonnet's `clr.AddReference(path)`.
The DLL is bundled as package data under `src/wgo/native/`.

Degrades gracefully: if pythonnet is missing or the DLL can't be loaded,
DRS reads return None and writes return a failed `DrsResult`. The rest of
the tool (profile, diagnose) still works.

DRS setting IDs (from NVIDIA Profile Inspector's `Reference.xml`):
- 0x1057EB71 — PreferredPerformanceState (Power Management Mode)
- 0xA879CF   — VSyncMode (Vertical Sync)
- 0x5A375C   — VSyncTearControl
- 0x10835002 — Frame Rate Limiter V3 (Max Frame Rate)
- 0x10F9DC81 — ShimRenderingMode (Preferred GPU)
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass

_nvapi_loaded: bool = False


def _try_load_nvapi() -> bool:
    """Try to load NvAPIWrapper.Net.dll via pythonnet. Returns True on success."""
    global _nvapi_loaded
    if _nvapi_loaded:
        return True
    try:
        import clr
    except ImportError:
        return False

    dll_path = Path(__file__).parent.parent / "native" / "NvAPIWrapper.Net.dll"
    if not dll_path.exists():
        return False

    try:
        clr.AddReference(str(dll_path))
        _nvapi_loaded = True
        return True
    except Exception:
        return False


def _bridge_write_drs(exe: str, setting_id: str, value: object) -> bool:
    """Call NvAPIWrapper to write a DRS setting. Implemented in Slice 9; for now,
    this is a stub that always returns False until the pythonnet bridge is wired.
    """
    return False


def _bridge_read_drs(exe: str, setting_id: str) -> object | None:
    """Call NvAPIWrapper to read a DRS setting. Stub until bridge is wired."""
    return None


@dataclass(frozen=True)
class DrsResult:
    success: bool
    message: str
    before_value: object | None = None
    after_value: object | None = None


def read_drs_setting(exe: str, setting_id: str) -> object | None:
    """Read a DRS setting for the given app. Returns None if unavailable."""
    if not _try_load_nvapi():
        return None
    return _bridge_read_drs(exe, setting_id)


def write_drs_setting(exe: str, setting_id: str, value: object) -> DrsResult:
    """Write a DRS setting for the given app. Returns a DrsResult."""
    if not _try_load_nvapi():
        return DrsResult(
            success=False,
            message=(
                "NvAPIWrapper.Net.dll or pythonnet not available — "
                "NVIDIA DRS writes skipped. Run `wgo setup` for guidance."
            ),
        )
    before = _bridge_read_drs(exe, setting_id)
    if not _bridge_write_drs(exe, setting_id, value):
        return DrsResult(
            success=False,
            message=f"DRS write failed for {exe} / {setting_id}",
            before_value=before,
        )
    return DrsResult(
        success=True,
        message=f"DRS write ok: {exe} / {setting_id} = {value}",
        before_value=before,
        after_value=value,
    )
