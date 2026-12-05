"""Slice 5 RED tests: hybrid game detection.

Tests the detection module against synthetic process lists. No real psutil
calls — the adapter boundary is mocked.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from wgo.detection import detect_running_game
from wgo.profiles import GameProfile


def _profile(name: str, exe: str) -> GameProfile:
    return GameProfile(name=name, exe_path=exe)


def _process(pid: int, exe: str | None) -> object:
    return SimpleNamespace(pid=pid, exe=exe)


def test_detection_reads_executable_path_from_the_process_adapter(monkeypatch, tmp_path) -> None:
    game = _profile("Game", str(tmp_path / "Game.exe"))
    fields = {"pid": 127, "name": "Game.exe", "exe": game.exe_path}

    def process_iter(attrs):
        return [SimpleNamespace(info={key: fields.get(key) for key in attrs})]

    monkeypatch.setattr("psutil.process_iter", process_iter)
    result = detect_running_game([game])
    assert result is not None
    assert result.pid == 127


def test_no_match_returns_empty_result(monkeypatch: pytest.MonkeyPatch) -> None:
    profiles = [_profile("Fortnite", "C:/Epic/Fortnite.exe")]
    processes = [_process(100, "C:/Windows/explorer.exe")]

    monkeypatch.setattr("wgo.detection.list_processes", lambda: processes)
    result = detect_running_game(profiles)
    assert result is not None
    assert result.match_count == 0
    assert result.profile is None
    assert result.pid is None


def test_single_match_returns_result(monkeypatch: pytest.MonkeyPatch) -> None:
    profiles = [_profile("Fortnite", "C:/Epic/Fortnite.exe")]
    processes = [
        _process(100, "C:/Windows/explorer.exe"),
        _process(5000, "C:/Epic/Fortnite.exe"),
    ]

    monkeypatch.setattr("wgo.detection.list_processes", lambda: processes)
    result = detect_running_game(profiles)
    assert result is not None
    assert result.profile.name == "Fortnite"
    assert result.pid == 5000
    assert result.match_count == 1


def test_multiple_matches_returns_result_with_all(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profiles = [
        _profile("Fortnite", "C:/Epic/Fortnite.exe"),
        _profile("Hollow Knight", "D:/Steam/HollowKnight.exe"),
    ]
    processes = [
        _process(5000, "C:/Epic/Fortnite.exe"),
        _process(6000, "D:/Steam/HollowKnight.exe"),
    ]

    monkeypatch.setattr("wgo.detection.list_processes", lambda: processes)
    result = detect_running_game(profiles)
    assert result is not None
    assert result.match_count == 2
    assert {r.profile.name for r in result.all_matches} == {"Fortnite", "Hollow Knight"}


def test_processes_with_none_exe_are_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    profiles = [_profile("Fortnite", "C:/Epic/Fortnite.exe")]
    processes = [
        _process(1, None),
        _process(2, None),
        _process(5000, "C:/Epic/Fortnite.exe"),
    ]

    monkeypatch.setattr("wgo.detection.list_processes", lambda: processes)
    result = detect_running_game(profiles)
    assert result is not None
    assert result.pid == 5000


def test_access_denied_does_not_crash(monkeypatch: pytest.MonkeyPatch) -> None:
    """psutil raises AccessDenied for system processes — must be swallowed."""

    def raising_list():
        raise PermissionError("simulated AccessDenied")

    monkeypatch.setattr("wgo.detection.list_processes", raising_list)
    result = detect_running_game([_profile("Fortnite", "C:/Epic/Fortnite.exe")])
    assert result is None


def test_match_by_full_path_not_just_exe_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two games with the same exe name must not false-positive."""
    profiles = [
        _profile("Game A", "C:/FolderA/launcher.exe"),
        _profile("Game B", "C:/FolderB/launcher.exe"),
    ]
    processes = [_process(100, "C:/FolderB/launcher.exe")]

    monkeypatch.setattr("wgo.detection.list_processes", lambda: processes)
    result = detect_running_game(profiles)
    assert result is not None
    assert result.profile.name == "Game B"
