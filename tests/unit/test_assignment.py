"""Slice 13 RED tests: wgo.gpu.assignment — wrong-GPU heuristic + Windows GPU pref.

Mocks `psutil.Process` and `winreg` at the adapter boundary.
No real registry writes; no real process introspection.
"""

from __future__ import annotations

import winreg
from types import SimpleNamespace

import pytest


def _fake_proc_with_maps(paths: list[str]):
    """Return a fake psutil.Process whose memory_maps() yields `paths`."""
    maps = [SimpleNamespace(path=p) for p in paths]
    return SimpleNamespace(memory_maps=lambda: maps)


def test_get_process_gpu_returns_dgpu_when_nvidia_dll_loaded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The loaded-module heuristic: nvwgf2um.dll in memory maps ⇒ dGPU."""
    from wgo.gpu import assignment

    monkeypatch.setattr(
        "psutil.Process",
        lambda pid: _fake_proc_with_maps(
            [
                r"C:\Windows\System32\kernel32.dll",
                r"C:\Windows\System32\nvwgf2um.dll",
                r"C:\Windows\System32\user32.dll",
            ]
        ),
    )
    result = assignment.get_process_gpu(1234)
    assert result == "dgpu"


@pytest.mark.parametrize(
    ("driver_names", "expected"),
    [
        (["nvldumdx.dll"], "dgpu"),
        (["nvwgf2umx.dll"], "dgpu"),
        (["igd10iumd64.dll"], "igpu"),
        (["igd12umd64.dll", "nvldumdx.dll"], "unknown"),
        (["kernel32.dll", "user32.dll"], "unknown"),
    ],
)
def test_gpu_assignment_requires_unambiguous_driver_evidence(
    monkeypatch: pytest.MonkeyPatch, driver_names: list[str], expected: str,
) -> None:
    from wgo.gpu import assignment

    monkeypatch.setattr(
        "psutil.Process", lambda pid: _fake_proc_with_maps(driver_names)
    )
    assert assignment.get_process_gpu(1234) == expected


def test_get_process_gpu_case_insensitive_dll_match(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DLL name match must be case-insensitive (Windows paths vary)."""
    from wgo.gpu import assignment

    monkeypatch.setattr(
        "psutil.Process",
        lambda pid: _fake_proc_with_maps([r"C:\Windows\System32\NvWGF2UM.dll"]),
    )
    result = assignment.get_process_gpu(1234)
    assert result == "dgpu"


def test_get_process_gpu_no_substring_false_positive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Red-team fix: basename match, not substring. `nvwgf2um.dll.bak` or
    `notnvwgf2um.dll` must NOT trigger a false dGPU detection.
    """
    from wgo.gpu import assignment

    monkeypatch.setattr(
        "psutil.Process",
        lambda pid: _fake_proc_with_maps(
            [
                r"C:\temp\nvwgf2um.dll.bak",
                r"C:\temp\notnvwgf2um.dll",
                r"C:\Windows\System32\kernel32.dll",
            ]
        ),
    )
    result = assignment.get_process_gpu(1234)
    assert result == "unknown"


def test_get_process_gpu_returns_unknown_on_negative_pid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Red-team fix: psutil.Process(-1) raises ValueError — must return 'unknown'."""
    from wgo.gpu import assignment

    monkeypatch.setattr("psutil.Process", lambda pid: (_ for _ in ()).throw(ValueError("bad pid")))
    result = assignment.get_process_gpu(-1)
    assert result == "unknown"


def test_get_process_gpu_empty_maps_returns_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from wgo.gpu import assignment

    monkeypatch.setattr(
        "psutil.Process", lambda pid: _fake_proc_with_maps([])
    )
    result = assignment.get_process_gpu(1234)
    assert result == "unknown"


def test_get_process_gpu_handles_none_path_in_maps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A map entry with path=None must not crash — skip it."""
    from wgo.gpu import assignment

    monkeypatch.setattr(
        "psutil.Process",
        lambda pid: _fake_proc_with_maps([None, r"C:\Windows\System32\kernel32.dll"]),
    )
    result = assignment.get_process_gpu(1234)
    assert result == "unknown"


def test_get_process_gpu_returns_unknown_on_access_denied(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AccessDenied (e.g. system process) must not crash — return 'unknown'."""
    import psutil

    from wgo.gpu import assignment

    def boom(pid):
        raise psutil.AccessDenied()

    monkeypatch.setattr("psutil.Process", boom)
    result = assignment.get_process_gpu(4)
    assert result == "unknown"


def test_get_process_gpu_returns_unknown_on_no_such_process(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Process exited between enumeration and inspection — return 'unknown'."""
    import psutil

    from wgo.gpu import assignment

    def boom(pid):
        raise psutil.NoSuchProcess(9999)

    monkeypatch.setattr("psutil.Process", boom)
    result = assignment.get_process_gpu(9999)
    assert result == "unknown"


def test_get_windows_gpu_preference_reads_existing_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Read the GpuPreference value from HKCU\\...\\UserGpuPreferences."""
    from wgo.gpu import assignment

    store = {r"C:\Games\Fortnite.exe": "GpuPreference=2;"}

    class FakeKey:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

    def fake_open_key(root, subkey, reserved=0, access=0):
        return FakeKey()

    def fake_query_value_ex(key, value_name):
        if value_name not in store:
            raise FileNotFoundError("value not found")
        return (store[value_name], winreg.REG_SZ)

    monkeypatch.setattr("winreg.HKEY_CURRENT_USER", 0x80000001)
    monkeypatch.setattr("winreg.OpenKey", fake_open_key)
    monkeypatch.setattr("winreg.QueryValueEx", fake_query_value_ex)
    monkeypatch.setattr("winreg.CloseKey", lambda key: None)

    result = assignment.get_windows_gpu_preference(r"C:\Games\Fortnite.exe")
    assert result == "GpuPreference=2;"


def test_get_windows_gpu_preference_returns_none_when_not_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No preference stored for this exe ⇒ return None (not a crash)."""
    from wgo.gpu import assignment

    class FakeKey:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

    def fake_open_key(root, subkey, reserved=0, access=0):
        raise FileNotFoundError("key not found")

    def fake_query_value_ex(key, value_name):
        raise FileNotFoundError("value not found")

    monkeypatch.setattr("winreg.HKEY_CURRENT_USER", 0x80000001)
    monkeypatch.setattr("winreg.OpenKey", fake_open_key)
    monkeypatch.setattr("winreg.QueryValueEx", fake_query_value_ex)

    result = assignment.get_windows_gpu_preference(r"C:\Games\Unknown.exe")
    assert result is None


def test_set_windows_gpu_preference_writes_high_performance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """set_windows_gpu_preference(pref='high-performance') writes GpuPreference=2;."""
    from wgo.gpu import assignment

    written: dict[str, str] = {}

    class FakeKey:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

    def fake_create_key_ex(root, subkey, reserved=0, access=0):
        return FakeKey()

    def fake_set_value_ex(key, value_name, reserved, value_type, value):
        written[value_name] = value

    monkeypatch.setattr("winreg.HKEY_CURRENT_USER", 0x80000001)
    monkeypatch.setattr("winreg.CreateKeyEx", fake_create_key_ex)
    monkeypatch.setattr("winreg.SetValueEx", fake_set_value_ex)
    monkeypatch.setattr("winreg.CloseKey", lambda key: None)

    assignment.set_windows_gpu_preference(r"C:\Games\Fortnite.exe", "high-performance")
    assert written[r"C:\Games\Fortnite.exe"] == "GpuPreference=2;"


def test_set_windows_gpu_preference_writes_power_saving(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """set_windows_gpu_preference(pref='power-saving') writes GpuPreference=1;."""
    from wgo.gpu import assignment

    written: dict[str, str] = {}

    class FakeKey:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

    def fake_create_key_ex(root, subkey, reserved=0, access=0):
        return FakeKey()

    def fake_set_value_ex(key, value_name, reserved, value_type, value):
        written[value_name] = value

    monkeypatch.setattr("winreg.HKEY_CURRENT_USER", 0x80000001)
    monkeypatch.setattr("winreg.CreateKeyEx", fake_create_key_ex)
    monkeypatch.setattr("winreg.SetValueEx", fake_set_value_ex)
    monkeypatch.setattr("winreg.CloseKey", lambda key: None)

    assignment.set_windows_gpu_preference(r"C:\Games\Hollow.exe", "power-saving")
    assert written[r"C:\Games\Hollow.exe"] == "GpuPreference=1;"


def test_set_windows_gpu_preference_creates_missing_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Red-team fix: on a fresh Windows install the UserGpuPreferences key may
    not exist. set_windows_gpu_preference must use CreateKeyEx (creates-or-opens)
    instead of OpenKey, so it doesn't crash with FileNotFoundError.
    """
    from wgo.gpu import assignment

    written: dict[str, str] = {}
    created = False

    class FakeKey:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

    def fake_create_key_ex(root, subkey, reserved=0, access=0):
        nonlocal created
        created = True
        return FakeKey()

    def fake_set_value_ex(key, value_name, reserved, value_type, value):
        written[value_name] = value

    monkeypatch.setattr("winreg.HKEY_CURRENT_USER", 0x80000001)
    monkeypatch.setattr("winreg.CreateKeyEx", fake_create_key_ex)
    monkeypatch.setattr("winreg.SetValueEx", fake_set_value_ex)
    monkeypatch.setattr("winreg.CloseKey", lambda key: None)

    assignment.set_windows_gpu_preference(r"C:\Games\NewGame.exe", "high-performance")
    assert created is True
    assert written[r"C:\Games\NewGame.exe"] == "GpuPreference=2;"


def test_set_windows_gpu_preference_surfaces_permission_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Red-team fix: if the registry ACL denies write (PermissionError), the
    function must raise a clear error — not an uncaught crash. We assert it
    raises PermissionError (the caller in apply.py will catch and degrade).
    """
    import pytest

    from wgo.gpu import assignment

    class FakeKey:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

    def fake_create_key_ex(root, subkey, reserved=0, access=0):
        raise PermissionError("[WinError 5] Access is denied")

    monkeypatch.setattr("winreg.HKEY_CURRENT_USER", 0x80000001)
    monkeypatch.setattr("winreg.CreateKeyEx", fake_create_key_ex)

    with pytest.raises(PermissionError):
        assignment.set_windows_gpu_preference(r"C:\Games\Locked.exe", "high-performance")


def test_set_then_get_round_trips(monkeypatch: pytest.MonkeyPatch) -> None:
    """Write a preference, then read it back — round-trip via the same fake store."""
    from wgo.gpu import assignment

    store: dict[str, str] = {}

    class FakeKey:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

    def fake_create_key_ex(root, subkey, reserved=0, access=0):
        return FakeKey()

    def fake_open_key(root, subkey, reserved=0, access=0):
        return FakeKey()

    def fake_set_value_ex(key, value_name, reserved, value_type, value):
        store[value_name] = value

    def fake_query_value_ex(key, value_name):
        if value_name not in store:
            raise FileNotFoundError("not set")
        return (store[value_name], winreg.REG_SZ)

    monkeypatch.setattr("winreg.HKEY_CURRENT_USER", 0x80000001)
    monkeypatch.setattr("winreg.CreateKeyEx", fake_create_key_ex)
    monkeypatch.setattr("winreg.OpenKey", fake_open_key)
    monkeypatch.setattr("winreg.SetValueEx", fake_set_value_ex)
    monkeypatch.setattr("winreg.QueryValueEx", fake_query_value_ex)
    monkeypatch.setattr("winreg.CloseKey", lambda key: None)

    assignment.set_windows_gpu_preference(r"C:\Games\Forza.exe", "high-performance")
    result = assignment.get_windows_gpu_preference(r"C:\Games\Forza.exe")
    assert result == "GpuPreference=2;"


def test_registry_subkey_is_usergupreferences() -> None:
    """INV-SEC-4: registry writes go ONLY to HKCU\\...\\UserGpuPreferences."""
    from wgo.gpu import assignment

    assert "UserGpuPreferences" in assignment.USER_GPU_PREFERENCES_SUBKEY
    assert "DirectX" in assignment.USER_GPU_PREFERENCES_SUBKEY
