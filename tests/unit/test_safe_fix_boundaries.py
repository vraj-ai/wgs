from __future__ import annotations

from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

from wgo.framecap.rtss import write_rtss_profile
from wgo.gpu import nvapi


def test_rtss_appends_keys_after_an_unterminated_line(tmp_path: Path) -> None:
    profile = tmp_path / "Game.exe.cfg"
    profile.write_bytes(b"[Framerate]\r\nUnrelated=1")

    write_rtss_profile("Game.exe", 60, str(tmp_path))

    assert profile.read_bytes().splitlines() == [
        b"[Framerate]",
        b"Unrelated=1",
        b"Limit=60",
        b"LimitDenominator=1",
    ]


def test_drs_profile_lookup_failure_cannot_authorize_a_new_override(monkeypatch) -> None:
    def inaccessible(_exe: str):
        raise OSError("driver session lost")

    session = SimpleNamespace(FindApplicationProfile=inaccessible)
    monkeypatch.setattr(nvapi, "_drs_session", lambda: nullcontext(session))
    monkeypatch.setattr(nvapi, "_try_load_nvapi", lambda: True)
    state = nvapi.read_drs_setting("Game.exe", "0x1057EB71")
    assert state.reversible_before() is None
    assert "driver session lost" in state.message


def test_new_application_profile_is_not_created_by_a_reversible_fix(monkeypatch) -> None:
    session = SimpleNamespace(FindApplicationProfile=lambda exe: None)
    monkeypatch.setattr(nvapi, "_drs_session", lambda: nullcontext(session))
    monkeypatch.setattr(nvapi, "_try_load_nvapi", lambda: True)
    state = nvapi.read_drs_setting("Game.exe", "0x1057EB71")
    assert state.reversible_before() is None
    assert not nvapi.write_drs_setting("Game.exe", "0x1057EB71", 1).success


def test_factory_setting_is_not_classified_as_a_user_override(monkeypatch) -> None:
    setting = SimpleNamespace(
        CurrentValue=0,
        SettingLocation="CurrentProfile",
        SettingType="Integer",
        IsCurrentValuePredefined=True,
    )
    profile = SimpleNamespace(GetSetting=lambda sid: setting)
    session = SimpleNamespace(FindApplicationProfile=lambda exe: profile)
    monkeypatch.setattr(nvapi, "_drs_session", lambda: nullcontext(session))
    monkeypatch.setattr(nvapi, "_try_load_nvapi", lambda: True)
    state = nvapi.read_drs_setting("Game.exe", "0x1057EB71")
    assert state.status == "predefined"
    assert state.value == 0
