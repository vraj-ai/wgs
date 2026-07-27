"""NVIDIA DRS (Driver Settings Registry) adapter (Slices 9 + 17).

Bridges to `NvAPIWrapper.Net.dll` via pythonnet's `clr.AddReference(path)`.
The DLL is bundled as package data under `src/wgo/native/` — see
`src/wgo/native/README.md` for provenance. Loading is **path-based** so
editable installs work without the GAC (ADR 0003).

The bridge is **lazily** loaded: nothing in this module imports `clr` or the
NvAPIWrapper namespace at import time, so `wgo profile` / `wgo diagnose` run
on machines with no .NET runtime and no NVIDIA driver.

Degrades gracefully (**INV-FAIL-NVAPI**): if pythonnet is missing, the DLL
can't be loaded, or the driver rejects the call, DRS reads return None and
writes return a failed `DrsResult`. Nothing in this module raises.

DRS setting IDs (from NVIDIA Profile Inspector's `Reference.xml`):
- 0x1057EB71 — PreferredPerformanceState (Power Management Mode)
- 0xA879CF   — VSyncMode (Vertical Sync)
- 0x5A375C   — VSyncTearControl
- 0x10835002 — Frame Rate Limiter V3 (Max Frame Rate)
- 0x10F9DC81 — ShimRenderingMode (Preferred GPU)
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

#: Filename of the bundled assembly. The upstream NuGet package `NvAPIWrapper.Net`
#: ships the assembly as `NvAPIWrapper.dll`; we bundle it under the package-id name
#: used throughout ADR 0003 and `pyproject.toml`. `Assembly.LoadFrom` resolves by
#: manifest, not filename, so the rename is safe.
_DLL_NAME = "NvAPIWrapper.Net.dll"

#: Sentinel exe name meaning "read/write the driver's Base Profile" rather than an
#: application profile. Used by the live smoke test.
_BASE_PROFILE_SENTINEL = "__wgo_base_profile__"

_UINT32_MAX = 0xFFFFFFFF

#: INV-SEC-4 refusal. The Base Profile applies to every application on the system,
#: so it is readable but never writable.
_BASE_PROFILE_WRITE_REFUSAL = (
    "refusing to write the driver's global Base Profile "
    "(INV-SEC-4: writes are scoped to the game's own DRS profile)"
)

_nvapi_loaded: bool = False


def _dll_path() -> Path:
    """Absolute path to the bundled NvAPIWrapper assembly."""
    return Path(__file__).resolve().parent.parent / "native" / _DLL_NAME


def _add_reference(path: str) -> None:
    """Path-based `clr.AddReference`. Split out so tests can force it to fail."""
    import clr

    clr.AddReference(path)


def _try_load_nvapi() -> bool:
    """Try to load NvAPIWrapper.Net.dll via pythonnet. Returns True on success."""
    global _nvapi_loaded
    if _nvapi_loaded:
        return True

    dll_path = _dll_path()
    if not dll_path.exists():
        return False

    try:
        _add_reference(str(dll_path))
    except Exception:
        return False

    _nvapi_loaded = True
    return True


def _parse_setting_id(setting_id: str) -> int:
    """Parse a DRS setting id (``"0x1057EB71"`` or decimal) into a UInt32.

    Raises ValueError on anything that is not a valid unsigned 32-bit id.
    """
    text = str(setting_id).strip()
    if not text:
        raise ValueError("empty DRS setting id")

    base = 16 if text.lower().startswith("0x") else 10
    try:
        value = int(text, base)
    except ValueError as exc:
        raise ValueError(f"invalid DRS setting id: {setting_id!r}") from exc

    if not 0 <= value <= _UINT32_MAX:
        raise ValueError(f"DRS setting id out of UInt32 range: {setting_id!r}")
    return value


@contextmanager
def _drs_session() -> Iterator[object]:
    """Open a DRS session, always disposing it. Never calls Save() itself."""
    from NvAPIWrapper.DRS import DriverSettingsSession

    session = DriverSettingsSession.CreateAndLoad()
    try:
        yield session
    finally:
        session.Dispose()


def _resolve_profile(session: object, exe: str, *, create: bool) -> object | None:
    """Find the DRS profile governing `exe`, optionally creating one.

    INV-SEC-4: the driver's global Base Profile applies to every application, so
    it is readable (the live smoke test) but never writable — apply's blast radius
    is the DRS profile for the game's exe, nothing system-wide.
    """
    if exe == _BASE_PROFILE_SENTINEL:
        if create:
            raise ValueError(_BASE_PROFILE_WRITE_REFUSAL)
        return session.BaseProfile  # type: ignore[attr-defined]

    try:
        profile = session.FindApplicationProfile(exe)  # type: ignore[attr-defined]
    except Exception:
        profile = None
    if profile is not None:
        return profile

    if not create:
        return None

    from NvAPIWrapper.DRS import DriverSettingsProfile, ProfileApplication

    profile = DriverSettingsProfile.CreateProfile(session, f"wgo - {exe}")
    ProfileApplication.CreateApplication(profile, exe)
    return profile


def _bridge_read_drs(exe: str, setting_id: str) -> object | None:
    """Read a DRS setting through NvAPIWrapper. Read-only — never saves."""
    sid = _parse_setting_id(setting_id)
    with _drs_session() as session:
        profile = _resolve_profile(session, exe, create=False)
        if profile is None:
            return None
        setting = profile.GetSetting(sid)  # type: ignore[attr-defined]
        if setting is None:
            return None
        return setting.CurrentValue


def _bridge_write_drs(exe: str, setting_id: str, value: object) -> bool:
    """Write a DRS setting through NvAPIWrapper and persist the session."""
    if exe == _BASE_PROFILE_SENTINEL:
        # Refuse before opening a driver session at all (INV-SEC-4).
        raise ValueError(_BASE_PROFILE_WRITE_REFUSAL)

    sid = _parse_setting_id(setting_id)
    with _drs_session() as session:
        profile = _resolve_profile(session, exe, create=True)
        if profile is None:
            return False

        from System import UInt32

        if isinstance(value, str):
            profile.SetSetting(UInt32(sid), value)  # type: ignore[attr-defined]
        else:
            numeric = int(value)  # type: ignore[call-overload]
            if not 0 <= numeric <= _UINT32_MAX:
                raise ValueError(f"DRS value out of UInt32 range: {value!r}")
            profile.SetSetting(UInt32(sid), UInt32(numeric))  # type: ignore[attr-defined]

        session.Save()  # type: ignore[attr-defined]
    return True


def _safe_read(exe: str, setting_id: str) -> object | None:
    """`_bridge_read_drs` with every failure flattened to None (INV-FAIL-NVAPI)."""
    try:
        return _bridge_read_drs(exe, setting_id)
    except Exception:
        return None


@dataclass(frozen=True)
class DrsResult:
    success: bool
    message: str
    before_value: object | None = None
    after_value: object | None = None


_UNAVAILABLE_MESSAGE = (
    "NvAPIWrapper.Net.dll or pythonnet not available — "
    "NVIDIA DRS writes skipped. Run `wgo setup` for guidance."
)


def read_drs_setting(exe: str, setting_id: str) -> object | None:
    """Read a DRS setting for the given app. Returns None if unavailable."""
    if not _try_load_nvapi():
        return None
    return _safe_read(exe, setting_id)


def write_drs_setting(exe: str, setting_id: str, value: object) -> DrsResult:
    """Write a DRS setting for the given app. Returns a DrsResult, never raises."""
    try:
        _parse_setting_id(setting_id)
    except ValueError as exc:
        return DrsResult(success=False, message=f"DRS write failed: {exc}")

    if not _try_load_nvapi():
        return DrsResult(success=False, message=_UNAVAILABLE_MESSAGE)

    before = _safe_read(exe, setting_id)

    try:
        written = _bridge_write_drs(exe, setting_id, value)
    except Exception as exc:
        return DrsResult(
            success=False,
            message=f"DRS write failed for {exe} / {setting_id}: {exc}",
            before_value=before,
        )

    if not written:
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
