"""NVIDIA DRS adapter backed by the bundled NvAPIWrapper assembly."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

_DLL_NAME = "NvAPIWrapper.Net.dll"
_BASE_PROFILE_SENTINEL = "__wgo_base_profile__"
_UINT32_MAX = 0xFFFFFFFF
_BASE_PROFILE_WRITE_REFUSAL = (
    "refusing to write the driver's global Base Profile "
    "(INV-SEC-4: writes are scoped to the game's own DRS profile)"
)
_INHERITED_LOCATIONS = {"GlobalProfile", "BaseProfile", "DefaultProfile"}

_nvapi_loaded: bool = False


def _dll_path() -> Path:
    return Path(__file__).resolve().parent.parent / "native" / _DLL_NAME


def _add_reference(path: str) -> None:
    import clr

    clr.AddReference(path)


def _try_load_nvapi() -> bool:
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
    from NvAPIWrapper.DRS import DriverSettingsSession

    session = DriverSettingsSession.CreateAndLoad()
    try:
        yield session
    finally:
        session.Dispose()


def _resolve_profile(session: object, exe: str, *, create: bool) -> object | None:
    if exe == _BASE_PROFILE_SENTINEL:
        if create:
            raise ValueError(_BASE_PROFILE_WRITE_REFUSAL)
        return session.BaseProfile  # type: ignore[attr-defined]
    profile = session.FindApplicationProfile(exe)  # type: ignore[attr-defined]
    if profile is not None:
        return profile
    if not create:
        return None

    from NvAPIWrapper.DRS import DriverSettingsProfile, ProfileApplication

    profile = DriverSettingsProfile.CreateProfile(session, f"wgo - {exe}")
    ProfileApplication.CreateApplication(profile, exe)
    return profile


@dataclass(frozen=True)
class _BridgeSetting:
    value: object
    location: str
    setting_type: str | None
    predefined: bool = False


def _bridge_read_drs(exe: str, setting_id: str) -> _BridgeSetting | None:
    sid = _parse_setting_id(setting_id)
    with _drs_session() as session:
        profile = _resolve_profile(session, exe, create=False)
        if profile is None:
            return _BridgeSetting(None, "NoProfile", None)
        setting = profile.GetSetting(sid)  # type: ignore[attr-defined]
        if setting is None:
            return None
        return _BridgeSetting(
            value=setting.CurrentValue,
            location=str(setting.SettingLocation),
            setting_type=str(setting.SettingType),
            predefined=bool(getattr(setting, "IsCurrentValuePredefined", False)),
        )


def _bridge_write_drs(exe: str, setting_id: str, value: object) -> bool:
    if exe == _BASE_PROFILE_SENTINEL:
        raise ValueError(_BASE_PROFILE_WRITE_REFUSAL)
    sid = _parse_setting_id(setting_id)
    with _drs_session() as session:
        profile = _resolve_profile(session, exe, create=False)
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


def _bridge_delete_drs(exe: str, setting_id: str) -> bool:
    if exe == _BASE_PROFILE_SENTINEL:
        raise ValueError(_BASE_PROFILE_WRITE_REFUSAL)
    sid = _parse_setting_id(setting_id)
    with _drs_session() as session:
        profile = _resolve_profile(session, exe, create=False)
        if profile is None:
            return True
        setting = profile.GetSetting(sid)  # type: ignore[attr-defined]
        if setting is None:
            return True
        location = str(setting.SettingLocation)
        if location in _INHERITED_LOCATIONS:
            return True
        if location != "CurrentProfile":
            raise ValueError(f"unrecognized DRS setting location {location!r}")
        profile.DeleteSetting(sid)  # type: ignore[attr-defined]
        session.Save()  # type: ignore[attr-defined]
    return True


def _supports_round_trip(value: object) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return 0 <= value <= _UINT32_MAX
    return isinstance(value, str)


@dataclass(frozen=True)
class DrsSettingState:
    status: str
    value: object | None = None
    location: str | None = None
    setting_type: str | None = None
    message: str = ""

    def reversible_before(self) -> dict[str, object] | None:
        if self.status == "explicit" and _supports_round_trip(self.value):
            return {
                "state": "explicit",
                "value": self.value,
                "location": self.location or "",
                "setting_type": self.setting_type or "",
            }
        if self.status == "inherited":
            payload: dict[str, object] = {
                "state": "inherited",
                "location": self.location or "",
                "setting_type": self.setting_type or "",
            }
            if _supports_round_trip(self.value):
                payload["value"] = self.value
            return payload
        if self.status == "absent":
            return {"state": "absent"}
        return None

    def reversibility_error(self) -> str:
        if self.status == "unavailable":
            return self.message or "the prior DRS state is unavailable"
        if self.status == "explicit" and not _supports_round_trip(self.value):
            return (
                f"the existing explicit DRS value {self.value!r} cannot be restored "
                "by this adapter"
            )
        if self.status not in {"explicit", "inherited", "absent"}:
            return f"the prior DRS state {self.status!r} is not understood"
        return ""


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


def read_drs_setting(exe: str, setting_id: str) -> DrsSettingState:
    if not _try_load_nvapi():
        return DrsSettingState(status="unavailable", message=_UNAVAILABLE_MESSAGE)
    try:
        setting = _bridge_read_drs(exe, setting_id)
    except Exception as exc:
        return DrsSettingState(
            status="unavailable",
            message=f"could not read DRS setting {setting_id} for {exe}: {exc}",
        )
    if setting is None:
        return DrsSettingState(status="absent")
    if not hasattr(setting, "location"):
        setting = _BridgeSetting(value=setting, location="CurrentProfile", setting_type=None)
    location = str(setting.location)
    if location == "NoProfile":
        return DrsSettingState(
            status="unavailable",
            location=location,
            message=f"no existing DRS application profile for {exe}; will not create one",
        )
    if location == "CurrentProfile" and getattr(setting, "predefined", False):
        status = "predefined"
    elif location == "CurrentProfile":
        status = "explicit"
    elif location in _INHERITED_LOCATIONS:
        status = "inherited"
    else:
        return DrsSettingState(
            status="unavailable",
            value=setting.value,
            location=location,
            setting_type=setting.setting_type,
            message=f"unrecognized DRS setting location {location!r}; cannot prove inheritance",
        )
    return DrsSettingState(
        status=status,
        value=setting.value,
        location=location,
        setting_type=setting.setting_type,
    )


def write_drs_setting(exe: str, setting_id: str, value: object) -> DrsResult:
    try:
        _parse_setting_id(setting_id)
    except ValueError as exc:
        return DrsResult(success=False, message=f"DRS write failed: {exc}")
    if exe == _BASE_PROFILE_SENTINEL:
        return DrsResult(success=False, message=f"DRS write failed: {_BASE_PROFILE_WRITE_REFUSAL}")
    if not _try_load_nvapi():
        return DrsResult(success=False, message=_UNAVAILABLE_MESSAGE)
    before_state = read_drs_setting(exe, setting_id)
    before = before_state.value if before_state.status in {"explicit", "inherited"} else None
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


def delete_drs_setting(exe: str, setting_id: str) -> DrsResult:
    try:
        _parse_setting_id(setting_id)
    except ValueError as exc:
        return DrsResult(success=False, message=f"DRS delete failed: {exc}")
    if exe == _BASE_PROFILE_SENTINEL:
        return DrsResult(success=False, message=f"DRS delete failed: {_BASE_PROFILE_WRITE_REFUSAL}")
    if not _try_load_nvapi():
        return DrsResult(success=False, message=_UNAVAILABLE_MESSAGE)
    try:
        deleted = _bridge_delete_drs(exe, setting_id)
    except Exception as exc:
        return DrsResult(
            success=False,
            message=f"DRS delete failed for {exe} / {setting_id}: {exc}",
        )
    if not deleted:
        return DrsResult(success=False, message=f"DRS delete failed for {exe} / {setting_id}")
    return DrsResult(
        success=True,
        message=f"DRS scoped override deleted: {exe} / {setting_id}",
    )
