"""Slice 9 RED tests: RTSS profile writer and NVIDIA DRS adapter.

The RTSS INI writer is tested with a temp Profiles dir. The NVIDIA DRS
adapter is tested with the pythonnet bridge mocked at the boundary — we
never load NvAPIWrapper.Net.dll in tests.
"""

from __future__ import annotations

from pathlib import Path

import pytest


def test_rtss_writer_creates_profile_file(tmp_path: Path) -> None:
    profiles_dir = tmp_path / "Profiles"
    profiles_dir.mkdir(parents=True, exist_ok=True)

    from wgo.framecap.rtss import write_rtss_profile

    path = write_rtss_profile(
        exe_name="FortniteClient.exe",
        fps_limit=240,
        profiles_dir=str(profiles_dir),
    )
    assert Path(path).exists()
    content = Path(path).read_text(encoding="utf-8")
    assert "[Profile]" in content
    assert "FortniteClient.exe" in content
    assert "FramerateLimit=240" in content
    assert "LimitFramerate=1" in content


def test_rtss_writer_overwrites_existing(tmp_path: Path) -> None:
    profiles_dir = tmp_path / "Profiles"
    profiles_dir.mkdir(parents=True, exist_ok=True)
    target = profiles_dir / "HollowKnight.rtss"
    target.write_text(
        "[Profile]\nApplication=HollowKnight.exe\nFramerateLimit=4000\n",
        encoding="utf-8",
    )

    from wgo.framecap.rtss import write_rtss_profile

    write_rtss_profile(
        exe_name="HollowKnight.exe", fps_limit=240, profiles_dir=str(profiles_dir)
    )
    content = target.read_text(encoding="utf-8")
    assert "FramerateLimit=240" in content
    assert "FramerateLimit=4000" not in content


def test_rtss_writer_limit_zero_disables_cap(tmp_path: Path) -> None:
    profiles_dir = tmp_path / "Profiles"
    profiles_dir.mkdir(parents=True, exist_ok=True)

    from wgo.framecap.rtss import write_rtss_profile

    write_rtss_profile(exe_name="HK.exe", fps_limit=0, profiles_dir=str(profiles_dir))
    content = (profiles_dir / "HK.rtss").read_text(encoding="utf-8")
    assert "LimitFramerate=0" in content
    assert "FramerateLimit=0" in content


def test_read_rtss_profile_returns_limit(tmp_path: Path) -> None:
    profiles_dir = tmp_path / "Profiles"
    profiles_dir.mkdir(parents=True, exist_ok=True)
    (profiles_dir / "HK.rtss").write_text(
        "[Profile]\nApplication=HK.exe\nFramerateLimit=144\nLimitFramerate=1\n",
        encoding="utf-8",
    )

    from wgo.framecap.rtss import read_rtss_profile

    result = read_rtss_profile("HK.rtss", profiles_dir=str(profiles_dir))
    assert result is not None
    assert result.framerate_limit == 144
    assert result.limit_enabled is True


def test_read_rtss_profile_returns_none_when_missing(tmp_path: Path) -> None:
    profiles_dir = tmp_path / "Profiles"
    profiles_dir.mkdir(parents=True, exist_ok=True)

    from wgo.framecap.rtss import read_rtss_profile

    result = read_rtss_profile("nonexistent.rtss", profiles_dir=str(profiles_dir))
    assert result is None


def test_nvidia_drs_adapter_unavailable_without_dll(monkeypatch: pytest.MonkeyPatch) -> None:
    """When pythonnet/NvAPIWrapper is missing, DRS reads return None (degrade)."""
    monkeypatch.setattr("wgo.gpu.nvapi._nvapi_loaded", False)
    monkeypatch.setattr("wgo.gpu.nvapi._try_load_nvapi", lambda: False)

    from wgo.gpu.nvapi import read_drs_setting, write_drs_setting

    assert read_drs_setting("FortniteClient.exe", "0x1057EB71") is None

    result = write_drs_setting("FortniteClient.exe", "0x1057EB71", 2)
    assert result.success is False
    assert "NvAPIWrapper" in result.message or "unavailable" in result.message.lower()


def test_nvidia_drs_adapter_writes_when_loaded(monkeypatch: pytest.MonkeyPatch) -> None:
    """When pythonnet is loaded, DRS writes delegate to the bridge."""
    monkeypatch.setattr("wgo.gpu.nvapi._nvapi_loaded", True)

    written: list[tuple[str, str, object]] = []

    def _fake_write(exe: str, setting_id: str, value: object) -> bool:
        written.append((exe, setting_id, value))
        return True

    monkeypatch.setattr("wgo.gpu.nvapi._bridge_write_drs", _fake_write)

    from wgo.gpu.nvapi import write_drs_setting

    result = write_drs_setting("FortniteClient.exe", "0x1057EB71", 2)
    assert result.success is True
    assert ("FortniteClient.exe", "0x1057EB71", 2) in written
