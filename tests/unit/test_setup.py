"""Slice 10 RED tests: wgo setup onboarding checker.

Tests the dependency checker with all checks mocked at the boundary.
"""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def wgo_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "wgo_home"
    home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("wgo.config.WGO_HOME", home)
    monkeypatch.setattr("wgo.config.PROFILES_PATH", home / "profiles.json")
    monkeypatch.setattr("wgo.config.SNAPSHOT_PATH", home / "last_apply_snapshot.json")
    monkeypatch.setattr("wgo.config.LOG_DIR", home / "logs")
    return home


def test_setup_all_dependencies_present(
    wgo_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("wgo.setup.hwinfo_remote_sensor_reachable", lambda: True)
    monkeypatch.setattr("wgo.setup.nvidia_driver_present", lambda: True)
    monkeypatch.setattr("wgo.setup.rtss_profiles_dir_writable", lambda: True)
    monkeypatch.setattr("wgo.setup.profiles_file_exists", lambda: True)

    from wgo.setup import run_setup

    exit_code = run_setup()
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "All dependencies satisfied" in out


def test_setup_reports_missing_hwinfo(
    wgo_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("wgo.setup.hwinfo_remote_sensor_reachable", lambda: False)
    monkeypatch.setattr("wgo.setup.nvidia_driver_present", lambda: True)
    monkeypatch.setattr("wgo.setup.rtss_profiles_dir_writable", lambda: True)
    monkeypatch.setattr("wgo.setup.profiles_file_exists", lambda: True)

    from wgo.setup import run_setup

    exit_code = run_setup()
    assert exit_code == 1
    out = capsys.readouterr().out
    assert "HWiNFO" in out
    assert "27007" in out


def test_setup_reports_missing_nvidia_driver(
    wgo_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("wgo.setup.hwinfo_remote_sensor_reachable", lambda: True)
    monkeypatch.setattr("wgo.setup.nvidia_driver_present", lambda: False)
    monkeypatch.setattr("wgo.setup.rtss_profiles_dir_writable", lambda: True)
    monkeypatch.setattr("wgo.setup.profiles_file_exists", lambda: True)

    from wgo.setup import run_setup

    exit_code = run_setup()
    assert exit_code == 1
    out = capsys.readouterr().out
    assert "NVIDIA" in out


def test_setup_reports_missing_rtss(
    wgo_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("wgo.setup.hwinfo_remote_sensor_reachable", lambda: True)
    monkeypatch.setattr("wgo.setup.nvidia_driver_present", lambda: True)
    monkeypatch.setattr("wgo.setup.rtss_profiles_dir_writable", lambda: False)
    monkeypatch.setattr("wgo.setup.profiles_file_exists", lambda: True)

    from wgo.setup import run_setup

    exit_code = run_setup()
    assert exit_code == 1
    out = capsys.readouterr().out
    assert "RTSS" in out


def test_setup_creates_wgo_home_if_missing(
    wgo_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import shutil

    shutil.rmtree(wgo_home)
    monkeypatch.setattr("wgo.setup.hwinfo_remote_sensor_reachable", lambda: True)
    monkeypatch.setattr("wgo.setup.nvidia_driver_present", lambda: True)
    monkeypatch.setattr("wgo.setup.rtss_profiles_dir_writable", lambda: True)
    monkeypatch.setattr("wgo.setup.profiles_file_exists", lambda: False)

    from wgo.setup import run_setup

    run_setup()
    assert wgo_home.exists()


def test_rtss_profiles_dir_uses_rivatuner_not_rivatutor() -> None:
    """Regression (Slice 12): the RTSS install dir is `RivaTuner`, not `RivaTutor`.

    The typo made `wgo setup` report a false failure even when RTSS was installed.
    """
    from wgo.setup import RTSS_PROFILES_DIR

    assert "RivaTuner" in str(RTSS_PROFILES_DIR)
    assert "RivaTutor" not in str(RTSS_PROFILES_DIR)
