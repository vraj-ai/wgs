"""Slice 3 RED tests: per-game profile storage.

Tests the profile storage layer at ~/.wgo/profiles.json. Uses a temp dir
for WGO_HOME so tests never touch the real user config.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture
def wgo_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirect ~/.wgo/ to a temp dir for the duration of the test."""
    home = tmp_path / "wgo_home"
    monkeypatch.setattr("wgo.config.WGO_HOME", home)
    monkeypatch.setattr("wgo.config.PROFILES_PATH", home / "profiles.json")
    return home


def test_add_game_creates_profiles_file(wgo_home: Path) -> None:
    from wgo.profiles import add_game

    wgo_home.mkdir(parents=True, exist_ok=True)
    exe = wgo_home / "FortniteClient.exe"
    exe.write_bytes(b"\x4d\x5a")

    add_game(name="Fortnite", exe_path=str(exe))

    data = json.loads((wgo_home / "profiles.json").read_text(encoding="utf-8"))
    assert data["version"] == 1
    assert len(data["games"]) == 1
    assert data["games"][0]["name"] == "Fortnite"
    assert data["games"][0]["exe_path"].endswith("FortniteClient.exe")


def test_list_games_returns_all(wgo_home: Path) -> None:
    from wgo.profiles import GameProfile, list_games, save_profiles

    save_profiles(
        [
            GameProfile(name="Fortnite", exe_path="C:/games/fn.exe"),
            GameProfile(name="Hollow Knight", exe_path="D:/steam/HK.exe"),
        ]
    )

    games = list_games()
    assert len(games) == 2
    assert {g.name for g in games} == {"Fortnite", "Hollow Knight"}


def test_list_games_empty_when_no_file(wgo_home: Path) -> None:
    from wgo.profiles import list_games

    games = list_games()
    assert games == []


def test_list_games_recovers_from_malformed_json(
    wgo_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from wgo.profiles import list_games

    wgo_home.mkdir(parents=True, exist_ok=True)
    (wgo_home / "profiles.json").write_text("{not valid json", encoding="utf-8")

    games = list_games()
    assert games == []
    err = capsys.readouterr().err
    assert "malformed" in err.lower() or "invalid" in err.lower()


def test_delete_game_removes_entry(wgo_home: Path) -> None:
    from wgo.profiles import GameProfile, delete_game, list_games, save_profiles

    save_profiles(
        [
            GameProfile(name="Fortnite", exe_path="C:/games/fn.exe"),
            GameProfile(name="Hollow Knight", exe_path="D:/steam/HK.exe"),
        ]
    )

    result = delete_game("Fortnite")
    assert result is True
    games = list_games()
    assert len(games) == 1
    assert games[0].name == "Hollow Knight"


def test_delete_game_returns_false_when_not_found(wgo_home: Path) -> None:
    from wgo.profiles import GameProfile, delete_game, save_profiles

    save_profiles([GameProfile(name="Fortnite", exe_path="C:/games/fn.exe")])

    result = delete_game("Nonexistent")
    assert result is False


def test_add_game_rejects_nonexistent_exe(wgo_home: Path) -> None:
    from wgo.profiles import add_game

    with pytest.raises(FileNotFoundError):
        add_game(name="Ghost", exe_path="C:/does/not/exist.exe")


def test_add_game_rejects_duplicate_name(wgo_home: Path) -> None:
    from wgo.profiles import GameProfile, add_game, save_profiles

    wgo_home.mkdir(parents=True, exist_ok=True)
    exe = wgo_home / "game.exe"
    exe.write_bytes(b"\x4d\x5a")
    save_profiles([GameProfile(name="Fortnite", exe_path=str(exe))])

    with pytest.raises(ValueError, match="already exists"):
        add_game(name="Fortnite", exe_path=str(exe))


def test_get_game_finds_by_name(wgo_home: Path) -> None:
    from wgo.profiles import GameProfile, get_game, save_profiles

    save_profiles([GameProfile(name="Fortnite", exe_path="C:/games/fn.exe")])

    game = get_game("Fortnite")
    assert game is not None
    assert game.name == "Fortnite"


def test_get_game_returns_none_when_missing(wgo_home: Path) -> None:
    from wgo.profiles import get_game

    assert get_game("Nonexistent") is None
