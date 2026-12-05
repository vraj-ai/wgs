"""Slice 9 RED tests: RTSS profile writer and NVIDIA DRS adapter.

The RTSS INI writer is tested with a temp Profiles dir. The NVIDIA DRS
adapter is tested with the pythonnet bridge mocked at the boundary — we
never load NvAPIWrapper.Net.dll in tests.
"""

from __future__ import annotations

import os
import subprocess
import sys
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
    assert "[Framerate]" in content
    assert "Limit=240" in content
    assert "LimitDenominator=1" in content


def test_rtss_writer_overwrites_existing(tmp_path: Path) -> None:
    profiles_dir = tmp_path / "Profiles"
    profiles_dir.mkdir(parents=True, exist_ok=True)
    target = profiles_dir / "HollowKnight.exe.cfg"
    target.write_text(
        "[Profile]\nApplication=HollowKnight.exe\nFramerateLimit=4000\n",
        encoding="utf-8",
    )

    from wgo.framecap.rtss import write_rtss_profile

    write_rtss_profile(
        exe_name="HollowKnight.exe", fps_limit=240, profiles_dir=str(profiles_dir)
    )
    content = target.read_text(encoding="utf-8")
    assert "Limit=240" in content
    assert "FramerateLimit=4000" in content


def test_rtss_writer_limit_zero_disables_cap(tmp_path: Path) -> None:
    profiles_dir = tmp_path / "Profiles"
    profiles_dir.mkdir(parents=True, exist_ok=True)

    from wgo.framecap.rtss import write_rtss_profile

    write_rtss_profile(exe_name="HK.exe", fps_limit=0, profiles_dir=str(profiles_dir))
    content = (profiles_dir / "HK.exe.cfg").read_text(encoding="utf-8")
    assert "Limit=0" in content


def test_read_rtss_profile_returns_limit(tmp_path: Path) -> None:
    profiles_dir = tmp_path / "Profiles"
    profiles_dir.mkdir(parents=True, exist_ok=True)
    (profiles_dir / "HK.exe.cfg").write_text(
        "[Profile]\nApplication=HK.exe\nFramerateLimit=144\nLimitFramerate=1\n",
        encoding="utf-8",
    )

    from wgo.framecap.rtss import read_rtss_profile

    result = read_rtss_profile("HK.exe", profiles_dir=str(profiles_dir))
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

    assert read_drs_setting("FortniteClient.exe", "0x1057EB71").status == "unavailable"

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


# --- Slice 17: bundled NvAPIWrapper.Net.dll + real DRS bridge -----------------


def test_bundled_nvapi_dll_is_present_at_the_production_path() -> None:
    """The DLL must ship inside the package, at the path the loader actually uses."""
    from wgo.gpu.nvapi import _dll_path

    path = _dll_path()
    assert path.name == "NvAPIWrapper.Net.dll"
    assert path.parent.name == "native"
    assert path.exists(), f"bundled NvAPIWrapper.Net.dll missing at {path}"
    assert path.stat().st_size > 100_000


def test_try_load_nvapi_is_false_when_bundled_dll_is_absent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """INV-FAIL-NVAPI: a missing DLL degrades, it does not raise."""
    import wgo.gpu.nvapi as nvapi

    monkeypatch.setattr(nvapi, "_nvapi_loaded", False)
    monkeypatch.setattr(nvapi, "_dll_path", lambda: tmp_path / "NvAPIWrapper.Net.dll")

    assert nvapi._try_load_nvapi() is False


def test_try_load_nvapi_is_false_when_add_reference_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A corrupt/incompatible DLL must degrade, not propagate a CLR error."""
    import wgo.gpu.nvapi as nvapi

    monkeypatch.setattr(nvapi, "_nvapi_loaded", False)

    def _boom(_path: str) -> None:
        raise RuntimeError("Unable to find assembly")

    monkeypatch.setattr(nvapi, "_add_reference", _boom)

    assert nvapi._try_load_nvapi() is False


def test_write_drs_setting_returns_failed_result_when_bridge_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """INV-FAIL-NVAPI: driver absent mid-call -> failed DrsResult, never an exception."""
    import wgo.gpu.nvapi as nvapi

    monkeypatch.setattr(nvapi, "_nvapi_loaded", True)

    def _boom(*_args: object, **_kwargs: object) -> bool:
        raise RuntimeError("NVAPI_API_NOT_INITIALIZED")

    monkeypatch.setattr(nvapi, "_bridge_read_drs", _boom)
    monkeypatch.setattr(nvapi, "_bridge_write_drs", _boom)

    result = nvapi.write_drs_setting("FortniteClient.exe", "0x1057EB71", 2)
    assert result.success is False
    assert "NVAPI_API_NOT_INITIALIZED" in result.message


def test_write_drs_setting_returns_failed_result_when_bridge_returns_false(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import wgo.gpu.nvapi as nvapi

    monkeypatch.setattr(nvapi, "_nvapi_loaded", True)
    monkeypatch.setattr(nvapi, "_bridge_read_drs", lambda *_a, **_k: 1)
    monkeypatch.setattr(nvapi, "_bridge_write_drs", lambda *_a, **_k: False)

    result = nvapi.write_drs_setting("FortniteClient.exe", "0x1057EB71", 2)
    assert result.success is False
    assert result.before_value == 1
    assert result.after_value is None


def test_read_drs_setting_returns_none_when_bridge_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """INV-FAIL-NVAPI: a raising read degrades to None."""
    import wgo.gpu.nvapi as nvapi

    monkeypatch.setattr(nvapi, "_nvapi_loaded", True)

    def _boom(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("NVAPI_ERROR")

    monkeypatch.setattr(nvapi, "_bridge_read_drs", _boom)

    assert nvapi.read_drs_setting("FortniteClient.exe", "0x1057EB71").status == "unavailable"


def test_write_drs_setting_survives_a_before_read_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failing before-read must not abort an otherwise valid write."""
    import wgo.gpu.nvapi as nvapi

    monkeypatch.setattr(nvapi, "_nvapi_loaded", True)

    def _boom(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("read exploded")

    monkeypatch.setattr(nvapi, "_bridge_read_drs", _boom)
    monkeypatch.setattr(nvapi, "_bridge_write_drs", lambda *_a, **_k: True)

    result = nvapi.write_drs_setting("FortniteClient.exe", "0x1057EB71", 2)
    assert result.success is True
    assert result.before_value is None
    assert result.after_value == 2


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("0x1057EB71", 0x1057EB71), ("0X1057eb71", 0x1057EB71), ("274197361", 0x1057EB71)],
)
def test_parse_setting_id_accepts_hex_and_decimal(raw: str, expected: int) -> None:
    from wgo.gpu.nvapi import _parse_setting_id

    assert _parse_setting_id(raw) == expected


@pytest.mark.parametrize("raw", ["", "not-an-id", "0x", "0xZZZ", "-1"])
def test_parse_setting_id_rejects_garbage(raw: str) -> None:
    from wgo.gpu.nvapi import _parse_setting_id

    with pytest.raises(ValueError):
        _parse_setting_id(raw)


def test_write_drs_setting_rejects_a_malformed_setting_id() -> None:
    """Hostile input degrades to a failed DrsResult, not a traceback."""
    from wgo.gpu.nvapi import write_drs_setting

    result = write_drs_setting("FortniteClient.exe", "not-an-id", 2)
    assert result.success is False
    assert "not-an-id" in result.message


def test_base_profile_sentinel_is_readable_but_never_writable() -> None:
    """INV-SEC-4: apply's blast radius is the DRS profile for the game's exe.

    The driver's global Base Profile applies to *every* application, so writing
    it would be a system-wide change. The read-only smoke path may resolve it;
    the write path must refuse it.
    """
    import wgo.gpu.nvapi as nvapi

    session = object()

    # Read path (create=False) may still resolve the sentinel.
    class _ReadSession:
        BaseProfile = "BASE"

    assert (
        nvapi._resolve_profile(_ReadSession(), nvapi._BASE_PROFILE_SENTINEL, create=False)
        == "BASE"
    )

    # Write path (create=True) must refuse it rather than return BaseProfile.
    with pytest.raises(ValueError, match="Base Profile"):
        nvapi._resolve_profile(session, nvapi._BASE_PROFILE_SENTINEL, create=True)


def test_write_drs_setting_refuses_the_base_profile_sentinel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """INV-SEC-4 at the public seam: a system-wide write degrades to a failed result."""
    import wgo.gpu.nvapi as nvapi

    monkeypatch.setattr(nvapi, "_nvapi_loaded", True)
    monkeypatch.setattr(nvapi, "_bridge_read_drs", lambda *_a, **_k: None)

    def _no_session() -> object:
        raise AssertionError("must refuse before opening a DRS session")

    monkeypatch.setattr(nvapi, "_drs_session", _no_session)

    result = nvapi.write_drs_setting(nvapi._BASE_PROFILE_SENTINEL, "0x1057EB71", 2)
    assert result.success is False
    assert "Base Profile" in result.message


def test_pythonnet_bridge_stays_lazy_for_profile_and_diagnosis() -> None:
    """Importing wgo.profile / wgo.diagnosis must not drag in the CLR.

    Run in a clean subprocess: the in-process check is worthless once any
    earlier test has imported clr.
    """
    src = Path(__file__).resolve().parents[2] / "src"
    code = (
        "import sys\n"
        "import wgo.profile\n"
        "import wgo.diagnosis.engine\n"
        "import wgo.gpu.nvapi\n"
        "assert 'clr' not in sys.modules, 'pythonnet imported eagerly'\n"
        "assert 'NvAPIWrapper' not in sys.modules, 'NvAPIWrapper imported eagerly'\n"
        "assert wgo.gpu.nvapi._nvapi_loaded is False, 'DLL loaded at import time'\n"
        "print('LAZY_OK')\n"
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(src)
    proc = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, env=env, check=False
    )
    assert proc.returncode == 0, f"stdout={proc.stdout!r} stderr={proc.stderr!r}"
    assert "LAZY_OK" in proc.stdout


@pytest.mark.requires_nvidia
def test_live_drs_read_on_real_hardware() -> None:
    """Live smoke — skipped unless WGO_RUN_INTEGRATION=1. Read-only, never saves."""
    from wgo.gpu.nvapi import read_drs_setting

    state = read_drs_setting("__wgo_base_profile__", "0x1057EB71")
    assert state.status in {"explicit", "inherited", "predefined"}
    assert isinstance(state.value, int)
