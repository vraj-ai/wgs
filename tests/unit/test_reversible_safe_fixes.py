from __future__ import annotations

import base64
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

PMM_SETTING = "0x1057EB71"
MAX_FRAME_RATE = "0x10835002"
EXE_PATH = r"C:\Games\FortniteClient.exe"
EXE_NAME = "FortniteClient.exe"


@pytest.fixture
def wgo_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "wgo-home"
    home.mkdir()
    monkeypatch.setattr("wgo.config.WGO_HOME", home)
    monkeypatch.setattr("wgo.config.PROFILES_PATH", home / "profiles.json")
    monkeypatch.setattr("wgo.config.SNAPSHOT_PATH", home / "last_apply_snapshot.json")
    monkeypatch.setattr("wgo.config.LOG_DIR", home / "logs")
    return home


def _write_snapshot(home: Path, changes: list[dict[str, object]]) -> None:
    payload = {"timestamp": "2026-12-05T12:00:00", "game": "Fortnite", "changes": changes}
    (home / "last_apply_snapshot.json").write_text(json.dumps(payload), encoding="utf-8")


def _drs_success(success: bool = True, message: str = "ok"):
    from wgo.gpu.nvapi import DrsResult

    return DrsResult(success=success, message=message)


def _wrong_gpu_finding():
    from wgo.diagnosis.engine import Bottleneck, BottleneckKind

    return Bottleneck(
        kind=BottleneckKind.WRONG_GPU,
        severity="critical",
        explanation="the game is on the integrated GPU",
        recommended_changes=["use the dedicated GPU"],
    )


@pytest.mark.parametrize(
    ("location", "status"),
    [
        ("CurrentProfile", "explicit"),
        ("GlobalProfile", "inherited"),
        ("BaseProfile", "inherited"),
        ("DefaultProfile", "inherited"),
    ],
)
def test_read_drs_setting_distinguishes_explicit_from_inherited(
    monkeypatch: pytest.MonkeyPatch, location: str, status: str
) -> None:
    import wgo.gpu.nvapi as nvapi

    monkeypatch.setattr(nvapi, "_nvapi_loaded", True)
    monkeypatch.setattr(
        nvapi,
        "_bridge_read_drs",
        lambda *_args: SimpleNamespace(value=7, location=location, setting_type="Integer"),
    )

    state = nvapi.read_drs_setting(EXE_NAME, PMM_SETTING)

    assert state.status == status
    assert state.value == 7
    assert state.location == location
    assert state.reversible_before() is not None


def test_read_drs_setting_distinguishes_absent_from_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import wgo.gpu.nvapi as nvapi

    monkeypatch.setattr(nvapi, "_nvapi_loaded", True)
    monkeypatch.setattr(nvapi, "_bridge_read_drs", lambda *_args: None)
    absent = nvapi.read_drs_setting(EXE_NAME, PMM_SETTING)

    def boom(*_args: object) -> object:
        raise RuntimeError("driver read failed")

    monkeypatch.setattr(nvapi, "_bridge_read_drs", boom)
    failed = nvapi.read_drs_setting(EXE_NAME, PMM_SETTING)

    assert absent.status == "absent"
    assert absent.reversible_before() == {"state": "absent"}
    assert failed.status == "unavailable"
    assert failed.reversible_before() is None
    assert "driver read failed" in failed.message


def test_read_drs_setting_treats_an_unknown_location_as_unprovable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import wgo.gpu.nvapi as nvapi

    monkeypatch.setattr(nvapi, "_nvapi_loaded", True)
    monkeypatch.setattr(
        nvapi,
        "_bridge_read_drs",
        lambda *_args: SimpleNamespace(value=7, location="FutureLocation", setting_type="Integer"),
    )

    state = nvapi.read_drs_setting(EXE_NAME, PMM_SETTING)

    assert state.status == "unavailable"
    assert "FutureLocation" in state.message


def test_explicit_drs_state_with_an_unrestorable_value_is_not_reversible() -> None:
    from wgo.gpu.nvapi import DrsSettingState

    state = DrsSettingState(
        status="explicit", value=b"bytes", location="CurrentProfile", setting_type="Binary"
    )

    assert state.reversible_before() is None
    assert "cannot be restored" in state.reversibility_error()


def test_delete_drs_setting_delegates_scoped_delete(monkeypatch: pytest.MonkeyPatch) -> None:
    import wgo.gpu.nvapi as nvapi

    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(nvapi, "_nvapi_loaded", True)
    monkeypatch.setattr(
        nvapi,
        "_bridge_delete_drs",
        lambda exe, sid: calls.append((exe, sid)) or True,
    )

    result = nvapi.delete_drs_setting(EXE_NAME, PMM_SETTING)

    assert result.success
    assert calls == [(EXE_NAME, PMM_SETTING)]


def test_bridge_delete_drs_setting_removes_only_a_current_profile_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import contextlib

    import wgo.gpu.nvapi as nvapi

    deleted: list[int] = []
    saved: list[bool] = []

    class Profile:
        def GetSetting(self, sid: int) -> object:
            return SimpleNamespace(SettingLocation="CurrentProfile")

        def DeleteSetting(self, sid: object) -> None:
            deleted.append(int(sid))

    class Session:
        def Save(self) -> None:
            saved.append(True)

    @contextlib.contextmanager
    def session_cm():
        yield Session()

    monkeypatch.setattr(nvapi, "_drs_session", session_cm)
    monkeypatch.setattr(nvapi, "_resolve_profile", lambda *_args, **_kwargs: Profile())

    assert nvapi._bridge_delete_drs(EXE_NAME, PMM_SETTING) is True
    assert deleted == [int(PMM_SETTING, 16)]
    assert saved == [True]


def test_bridge_delete_drs_setting_does_not_delete_an_inherited_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import contextlib

    import wgo.gpu.nvapi as nvapi

    deleted: list[int] = []

    class Profile:
        def GetSetting(self, sid: int) -> object:
            return SimpleNamespace(SettingLocation="GlobalProfile")

        def DeleteSetting(self, sid: object) -> None:
            deleted.append(int(sid))

    @contextlib.contextmanager
    def session_cm():
        yield SimpleNamespace(Save=lambda: None)

    monkeypatch.setattr(nvapi, "_drs_session", session_cm)
    monkeypatch.setattr(nvapi, "_resolve_profile", lambda *_args, **_kwargs: Profile())

    assert nvapi._bridge_delete_drs(EXE_NAME, PMM_SETTING) is True
    assert deleted == []


def _fake_registry(monkeypatch: pytest.MonkeyPatch, store: dict[str, str]) -> None:
    class FakeKey:
        def __enter__(self):
            return self

        def __exit__(self, *args: object) -> None:
            return None

    def open_key(*_args: object, **_kwargs: object) -> FakeKey:
        return FakeKey()

    def query_value(_key: object, name: str) -> tuple[str, int]:
        if name not in store:
            raise FileNotFoundError(name)
        return store[name], 1

    def set_value(_key: object, name: str, _reserved: int, _type: int, value: str) -> None:
        store[name] = value

    monkeypatch.setattr("winreg.OpenKey", open_key)
    monkeypatch.setattr("winreg.CreateKeyEx", open_key)
    monkeypatch.setattr("winreg.QueryValueEx", query_value)
    monkeypatch.setattr("winreg.SetValueEx", set_value)


def test_gpu_preference_update_preserves_unknown_and_blank_payload_segments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from wgo.gpu.assignment import set_windows_gpu_preference

    store = {EXE_PATH: "Custom=1;;GpuPreference=1;Trailing"}
    _fake_registry(monkeypatch, store)

    set_windows_gpu_preference(EXE_PATH, "high-performance")

    assert store[EXE_PATH] == "Custom=1;;GpuPreference=2;Trailing"


def test_gpu_preference_update_appends_without_rewriting_unknown_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from wgo.gpu.assignment import set_windows_gpu_preference

    store = {EXE_PATH: "CustomFlag"}
    _fake_registry(monkeypatch, store)

    set_windows_gpu_preference(EXE_PATH, "high-performance")

    assert store[EXE_PATH] == "CustomFlag;GpuPreference=2;"


def test_gpu_preference_update_refuses_ambiguous_duplicate_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from wgo.gpu.assignment import set_windows_gpu_preference

    original = "GpuPreference=1;GpuPreference=1;"
    store = {EXE_PATH: original}
    _fake_registry(monkeypatch, store)

    with pytest.raises(ValueError, match="ambiguous"):
        set_windows_gpu_preference(EXE_PATH, "high-performance")
    assert store[EXE_PATH] == original


def test_write_windows_gpu_preference_payload_preserves_exact_string(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from wgo.gpu.assignment import write_windows_gpu_preference_payload

    store: dict[str, str] = {}
    _fake_registry(monkeypatch, store)
    payload = "Custom=1;;unknown text;GpuPreference=1;"

    write_windows_gpu_preference_payload(EXE_PATH, payload)

    assert store[EXE_PATH] == payload


def test_rtss_writer_uses_native_exe_cfg_and_preserves_unrelated_content(tmp_path: Path) -> None:
    profiles = tmp_path / "Profiles"
    profiles.mkdir()
    target = profiles / "FortniteClient.exe.cfg"
    original = (
        b"[OSD]\r\nEnableOSD=1\r\nCustom=\xff\r\n"
        b"[Framerate]\r\nLimit=30\r\nLimitDenominator=1\r\nLimitTime=33333\r\nPassiveWait=1\r\n"
        b"[Hooking]\r\nEnableHooking=1\r\n"
    )
    target.write_bytes(original)

    from wgo.framecap.rtss import write_rtss_profile

    written = write_rtss_profile(EXE_NAME, 144, profiles_dir=str(profiles))

    assert Path(written).name == "FortniteClient.exe.cfg"
    assert not (profiles / "FortniteClient.rtss").exists()
    data = target.read_bytes()
    assert b"Limit=144\r\n" in data
    assert b"LimitDenominator=1\r\n" in data
    assert b"LimitTime=0\r\n" in data
    assert b"PassiveWait=1\r\n" in data
    assert b"EnableHooking=1\r\n" in data
    assert b"Custom=\xff\r\n" in data


def test_rtss_writer_does_not_create_a_missing_profiles_dir(tmp_path: Path) -> None:
    missing = tmp_path / "missing-profiles"

    from wgo.framecap.rtss import write_rtss_profile

    with pytest.raises(FileNotFoundError):
        write_rtss_profile(EXE_NAME, 144, profiles_dir=str(missing))
    assert not missing.exists()


def test_read_rtss_profile_reads_native_cfg_and_keeps_exact_bytes(tmp_path: Path) -> None:
    profiles = tmp_path / "Profiles"
    profiles.mkdir()
    content = b"[Framerate]\nLimit=143990\nLimitDenominator=1000\nPassiveWait=1\n"
    (profiles / "FortniteClient.exe.cfg").write_bytes(content)

    from wgo.framecap.rtss import read_rtss_profile

    profile = read_rtss_profile(EXE_NAME, profiles_dir=str(profiles))

    assert profile is not None
    assert profile.framerate_limit == pytest.approx(143.99)
    assert profile.limit_enabled is True
    assert profile.content == content


def test_write_rtss_profile_bytes_restores_exact_bytes(tmp_path: Path) -> None:
    profiles = tmp_path / "Profiles"
    profiles.mkdir()
    payload = b"arbitrary\x00profile\xffbytes\r\n"

    from wgo.framecap.rtss import write_rtss_profile_bytes

    path = write_rtss_profile_bytes(EXE_NAME, payload, profiles_dir=str(profiles))

    assert Path(path).read_bytes() == payload


def test_snapshot_write_failure_leaves_previous_snapshot_intact(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import wgo.optimization.snapshot as snapshot_module
    from wgo.optimization.snapshot import SettingChange, save_snapshot

    path = wgo_home / "last_apply_snapshot.json"
    original = b'{"game":"previous","changes":[]}\n'
    path.write_bytes(original)

    def replace_boom(_src: object, _dst: object) -> None:
        raise RuntimeError("simulated interruption")

    monkeypatch.setattr(snapshot_module.os, "replace", replace_boom)

    with pytest.raises(RuntimeError, match="simulated interruption"):
        save_snapshot(
            "Fortnite",
            [SettingChange(type="power_plan", key="active", before={}, after={})],
        )

    assert path.read_bytes() == original
    assert not [p for p in wgo_home.iterdir() if ".tmp" in p.name]


def _apply_profile(
    name: str = "Fortnite",
    *,
    power_plan: str | None = None,
    nvidia_settings: dict[str, int] | None = None,
    frame_cap: int | None = None,
):
    from wgo.profiles import GameProfile

    return GameProfile(
        name=name,
        exe_path=EXE_PATH,
        power_plan=power_plan,
        nvidia_settings=nvidia_settings or {},
        frame_cap=frame_cap,
    )


def _wire_apply_common(
    monkeypatch: pytest.MonkeyPatch, profile: object
) -> dict[str, list[tuple[object, ...]]]:
    calls: dict[str, list[tuple[object, ...]]] = {"write_drs": [], "write_rtss": []}
    monkeypatch.setattr("wgo.optimization.apply.is_elevated", lambda: True)
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda _name: profile)
    monkeypatch.setattr(
        "wgo.optimization.apply.write_drs_setting",
        lambda *args: calls["write_drs"].append(args) or _drs_success(),
    )
    monkeypatch.setattr(
        "wgo.optimization.apply.write_rtss_profile",
        lambda *args, **kwargs: calls["write_rtss"].append(args) or "written",
    )
    monkeypatch.setattr("wgo.optimization.apply.read_rtss_profile", lambda *args, **kwargs: None)
    return calls


def test_apply_skips_drs_when_prior_state_cannot_be_proven(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from wgo.gpu.nvapi import DrsSettingState
    from wgo.optimization.apply import apply_optimizations

    profile = _apply_profile(nvidia_settings={PMM_SETTING: 1})
    calls = _wire_apply_common(monkeypatch, profile)
    monkeypatch.setattr(
        "wgo.optimization.apply.read_drs_setting",
        lambda *_args: DrsSettingState(status="unavailable", message="driver read failed"),
    )

    result = apply_optimizations("Fortnite", confirm=False)

    assert not result.success
    assert calls["write_drs"] == []
    assert "cannot prove" in capsys.readouterr().err
    assert not (wgo_home / "last_apply_snapshot.json").exists()


def test_apply_snapshots_inherited_drs_state_as_deletable(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from wgo.gpu.nvapi import DrsSettingState
    from wgo.optimization.apply import apply_optimizations

    profile = _apply_profile(nvidia_settings={PMM_SETTING: 1})
    calls = _wire_apply_common(monkeypatch, profile)
    monkeypatch.setattr(
        "wgo.optimization.apply.read_drs_setting",
        lambda *_args: DrsSettingState(
            status="inherited", value=0, location="GlobalProfile", setting_type="Integer"
        ),
    )

    result = apply_optimizations("Fortnite", confirm=False)

    assert result.success
    assert calls["write_drs"] == [(EXE_NAME, PMM_SETTING, 1)]
    data = json.loads((wgo_home / "last_apply_snapshot.json").read_text(encoding="utf-8"))
    assert data["changes"][0]["before"]["state"] == "inherited"


def test_nvidia_frame_cap_fallback_is_skipped_when_prior_state_cannot_be_proven(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from wgo.gpu.nvapi import DrsSettingState
    from wgo.optimization.apply import apply_optimizations

    profile = _apply_profile(frame_cap=144)
    calls = _wire_apply_common(monkeypatch, profile)

    def rtss_failure(*_args: object, **_kwargs: object) -> str:
        raise PermissionError("RTSS is not installed here")

    monkeypatch.setattr("wgo.optimization.apply.write_rtss_profile", rtss_failure)
    monkeypatch.setattr(
        "wgo.optimization.apply.read_drs_setting",
        lambda *_args: DrsSettingState(status="unavailable", message="driver read failed"),
    )

    result = apply_optimizations("Fortnite", confirm=False)

    assert not result.success
    assert calls["write_drs"] == []
    err = capsys.readouterr().err
    assert "NVIDIA" in err
    assert "cannot prove" in err
    assert result.snapshot_path is None
    assert not (wgo_home / "last_apply_snapshot.json").exists()


def test_nvidia_frame_cap_fallback_records_inherited_before_state(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from wgo.gpu.nvapi import DrsSettingState
    from wgo.optimization.apply import apply_optimizations

    profile = _apply_profile(frame_cap=144)
    calls = _wire_apply_common(monkeypatch, profile)

    def rtss_failure(*_args: object, **_kwargs: object) -> str:
        raise PermissionError("no RTSS")

    monkeypatch.setattr("wgo.optimization.apply.write_rtss_profile", rtss_failure)
    monkeypatch.setattr(
        "wgo.optimization.apply.read_drs_setting",
        lambda *_args: DrsSettingState(
            status="inherited", value=0, location="GlobalProfile", setting_type="Integer"
        ),
    )

    result = apply_optimizations("Fortnite", confirm=False)

    assert result.success
    assert calls["write_drs"] == [(EXE_NAME, MAX_FRAME_RATE, 144)]
    data = json.loads((wgo_home / "last_apply_snapshot.json").read_text(encoding="utf-8"))
    fallback = [c for c in data["changes"] if c["type"] == "drs" and c["key"] == MAX_FRAME_RATE]
    assert fallback[0]["before"]["state"] == "inherited"
    assert all(c["type"] != "rtss_frame_cap" for c in data["changes"])


def test_revert_deletes_drs_override_for_inherited_or_absent_before_state(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr("wgo.optimization.revert.is_elevated", lambda: True)
    monkeypatch.setattr(
        "wgo.optimization.revert.delete_drs_setting",
        lambda exe, sid: calls.append((exe, sid)) or _drs_success(),
    )
    _write_snapshot(
        wgo_home,
        [
            {
                "type": "drs",
                "key": PMM_SETTING,
                "target": EXE_NAME,
                "before": {"state": "inherited", "value": 0, "location": "GlobalProfile"},
                "after": {"value": 1},
            },
            {
                "type": "drs",
                "key": MAX_FRAME_RATE,
                "target": EXE_NAME,
                "before": {"state": "absent"},
                "after": {"value": 144},
            },
        ],
    )

    from wgo.optimization.revert import revert_last_apply

    result = revert_last_apply()

    assert result.success
    assert calls == [(EXE_NAME, MAX_FRAME_RATE), (EXE_NAME, PMM_SETTING)]
    assert len(result.restored) == 2


def test_revert_restores_explicit_drs_value(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, str, object]] = []
    monkeypatch.setattr("wgo.optimization.revert.is_elevated", lambda: True)
    monkeypatch.setattr(
        "wgo.optimization.revert.write_drs_setting",
        lambda exe, sid, value: calls.append((exe, sid, value)) or _drs_success(),
    )
    _write_snapshot(
        wgo_home,
        [
            {
                "type": "drs",
                "key": PMM_SETTING,
                "target": EXE_NAME,
                "before": {"state": "explicit", "value": 0, "location": "CurrentProfile"},
                "after": {"value": 1},
            }
        ],
    )

    from wgo.optimization.revert import revert_last_apply

    result = revert_last_apply()

    assert result.success
    assert calls == [(EXE_NAME, PMM_SETTING, 0)]


def test_legacy_drs_none_is_not_deleted_because_failure_and_missing_are_indistinguishable(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("wgo.optimization.revert.is_elevated", lambda: True)
    monkeypatch.setattr(
        "wgo.optimization.revert.delete_drs_setting",
        lambda *_args: pytest.fail("legacy ambiguous state must not be deleted"),
    )
    monkeypatch.setattr(
        "wgo.optimization.revert.write_drs_setting",
        lambda *_args: pytest.fail("legacy ambiguous state must not be rewritten"),
    )
    _write_snapshot(
        wgo_home,
        [
            {
                "type": "drs",
                "key": PMM_SETTING,
                "target": EXE_NAME,
                "before": {"value": None},
                "after": {"value": 1},
            }
        ],
    )

    from wgo.optimization.revert import revert_last_apply

    result = revert_last_apply()

    assert not result.success
    assert result.failed
    assert "cannot prove" in result.failed[0]


def test_partial_revert_is_reported_as_partial(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("wgo.optimization.revert.is_elevated", lambda: True)
    monkeypatch.setattr("wgo.optimization.revert.set_power_plan", lambda _guid: True)
    monkeypatch.setattr(
        "wgo.optimization.revert.delete_drs_setting",
        lambda *_args: pytest.fail("ambiguous legacy state must not mutate"),
    )
    _write_snapshot(
        wgo_home,
        [
            {
                "type": "power_plan",
                "key": "active",
                "target": None,
                "before": {"guid": "balanced", "name": "Balanced"},
                "after": {"guid": "ultimate", "name": "Ultimate"},
            },
            {
                "type": "drs",
                "key": PMM_SETTING,
                "target": EXE_NAME,
                "before": {"value": None},
                "after": {"value": 1},
            },
        ],
    )

    from wgo.optimization.revert import revert_last_apply

    result = revert_last_apply()

    assert not result.success
    assert len(result.restored) == 1
    assert len(result.failed) == 1
    assert "partially reverted 1 of 2" in result.message


def test_revert_restores_exact_registry_payload_including_unknown_and_blank_data(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr("wgo.optimization.revert.is_elevated", lambda: True)
    monkeypatch.setattr(
        "wgo.optimization.revert.write_windows_gpu_preference_payload",
        lambda exe, payload: calls.append((exe, payload)),
    )
    payload = "Custom=1;;unknown text;GpuPreference=1;"
    _write_snapshot(
        wgo_home,
        [
            {
                "type": "gpu_preference",
                "key": "preference",
                "target": EXE_PATH,
                "before": {"value": payload, "preference": "power-saving"},
                "after": {"value": "GpuPreference=2;", "preference": "high-performance"},
            }
        ],
    )

    from wgo.optimization.revert import revert_last_apply

    result = revert_last_apply()

    assert result.success
    assert calls == [(EXE_PATH, payload)]


def test_apply_frame_cap_snapshot_contains_exact_rtss_bytes(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from wgo.optimization.apply import apply_optimizations

    payload = b"[Framerate]\r\nLimit=60\r\nCustom=\xff\r\n"
    profile = _apply_profile(frame_cap=144)
    _wire_apply_common(monkeypatch, profile)
    monkeypatch.setattr(
        "wgo.optimization.apply.read_rtss_profile",
        lambda *_args, **_kwargs: SimpleNamespace(
            framerate_limit=60.0,
            limit_enabled=True,
            content=payload,
        ),
    )

    result = apply_optimizations("Fortnite", confirm=False)

    assert result.success
    data = json.loads((wgo_home / "last_apply_snapshot.json").read_text(encoding="utf-8"))
    before = data["changes"][0]["before"]
    assert before["layout"] == "native"
    assert base64.b64decode(before["content_base64"]) == payload


def test_revert_restores_exact_rtss_bytes_from_base64_snapshot(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, bytes, str]] = []
    payload = b"exact\x00bytes\xff"
    monkeypatch.setattr("wgo.optimization.revert.is_elevated", lambda: True)
    monkeypatch.setattr(
        "wgo.optimization.revert.write_rtss_profile_bytes",
        lambda exe, content, profiles_dir: calls.append((exe, content, profiles_dir)) or "path",
    )
    _write_snapshot(
        wgo_home,
        [
            {
                "type": "rtss_frame_cap",
                "key": "framerate_limit",
                "target": EXE_NAME,
                "before": {
                    "exists": True,
                    "layout": "native",
                    "content_base64": base64.b64encode(payload).decode("ascii"),
                },
                "after": {"exists": True, "framerate_limit": 144},
            }
        ],
    )

    from wgo.optimization.revert import RTSS_PROFILES_DIR, revert_last_apply

    result = revert_last_apply()

    assert result.success
    assert calls == [(EXE_NAME, payload, RTSS_PROFILES_DIR)]


def test_legacy_rtss_absent_snapshot_removes_legacy_rtss_not_native_cfg(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    legacy_calls: list[str] = []
    monkeypatch.setattr("wgo.optimization.revert.is_elevated", lambda: True)
    monkeypatch.setattr(
        "wgo.optimization.revert.delete_legacy_rtss_profile",
        lambda exe, profiles_dir: legacy_calls.append(exe) or True,
    )
    monkeypatch.setattr(
        "wgo.optimization.revert.delete_rtss_profile",
        lambda *_args, **_kwargs: pytest.fail("legacy snapshot must not delete a native cfg"),
    )
    _write_snapshot(
        wgo_home,
        [
            {
                "type": "rtss_frame_cap",
                "key": "framerate_limit",
                "target": EXE_NAME,
                "before": {"exists": False},
                "after": {"exists": True, "framerate_limit": 144},
            }
        ],
    )

    from wgo.optimization.revert import revert_last_apply

    result = revert_last_apply()

    assert result.success
    assert legacy_calls == [EXE_NAME]


def test_legacy_rtss_numeric_snapshot_is_best_effort_and_preserves_current_file_content(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[tuple[str, int, str]] = []
    monkeypatch.setattr("wgo.optimization.revert.is_elevated", lambda: True)
    monkeypatch.setattr(
        "wgo.optimization.revert.write_legacy_rtss_profile",
        lambda exe, fps, profiles_dir: calls.append((exe, fps, profiles_dir)) or "path",
    )
    _write_snapshot(
        wgo_home,
        [
            {
                "type": "rtss_frame_cap",
                "key": "framerate_limit",
                "target": EXE_NAME,
                "before": {"exists": True, "framerate_limit": 60, "limit_enabled": True},
                "after": {"exists": True, "framerate_limit": 144},
            }
        ],
    )

    from wgo.optimization.revert import RTSS_PROFILES_DIR, revert_last_apply

    result = revert_last_apply()

    assert result.success
    assert calls == [(EXE_NAME, 60, RTSS_PROFILES_DIR)]
    assert "exact bytes" in capsys.readouterr().err


def test_locked_rtss_profile_does_not_prevent_later_restores(
    wgo_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from wgo.optimization import revert

    def locked(*args, **kwargs):
        raise PermissionError("RTSS profile is locked")

    plans = []
    monkeypatch.setattr(revert, "is_elevated", lambda: True)
    monkeypatch.setattr(revert, "delete_rtss_profile", locked)
    monkeypatch.setattr(revert, "set_power_plan", lambda guid: plans.append(guid) or True)
    _write_snapshot(
        wgo_home,
        [
            {"type": "power_plan", "before": {"guid": "original"}},
            {
                "type": "rtss_frame_cap",
                "target": EXE_NAME,
                "before": {"layout": "native", "exists": False},
            },
        ],
    )

    result = revert.revert_last_apply()

    assert plans == ["original"]
    assert not result.success
    assert len(result.failed) == 1
    assert "RTSS profile is locked" in result.failed[0]
