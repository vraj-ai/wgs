"""Slice 8 RED tests: apply/revert with before-snapshot.

Tests the apply orchestration with power plan only. All adapters are mocked
at the boundary — no real `powercfg` calls, no real elevation.
"""

from __future__ import annotations

import json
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


def _fake_profile(name="Fortnite", power_plan="e9a42b02-d5df-448d-aa00-03f14749eb61"):
    from wgo.profiles import GameProfile

    return GameProfile(name=name, exe_path="C:/games/fn.exe", power_plan=power_plan)


def test_apply_captures_before_snapshot(
    wgo_home: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Apply must save the current power plan to last_apply_snapshot.json."""
    from wgo.system.power import PowerPlan

    current_plan = PowerPlan(
        guid="381b4222-f694-41f0-9685-ff5bb260df2e",
        name="Balanced",
    )
    monkeypatch.setattr("wgo.optimization.apply.get_power_plan", lambda: current_plan)
    monkeypatch.setattr("wgo.optimization.apply.set_power_plan", lambda guid: True)
    monkeypatch.setattr("wgo.optimization.apply.is_elevated", lambda: True)
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _fake_profile(n))
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations("Fortnite", confirm=True)
    assert result.success
    snapshot_path = wgo_home / "last_apply_snapshot.json"
    assert snapshot_path.exists()
    data = json.loads(snapshot_path.read_text(encoding="utf-8"))
    assert data["game"] == "Fortnite"
    assert any(
        c["type"] == "power_plan" and c["before"]["guid"] == current_plan.guid
        for c in data["changes"]
    )


def test_apply_aborts_on_no_confirmation(
    wgo_home: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If the user declines the confirm prompt, nothing changes."""
    from wgo.system.power import PowerPlan

    monkeypatch.setattr(
        "wgo.optimization.apply.get_power_plan",
        lambda: PowerPlan(guid="balanced-guid", name="Balanced"),
    )
    set_calls: list[str] = []
    monkeypatch.setattr(
        "wgo.optimization.apply.set_power_plan",
        lambda guid: set_calls.append(guid) or True,
    )
    monkeypatch.setattr("wgo.optimization.apply.is_elevated", lambda: True)
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _fake_profile(n))
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations("Fortnite", confirm=True)
    assert not result.success
    assert set_calls == []


def test_dry_run_does_not_apply(
    wgo_home: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """--dry-run shows planned changes but writes nothing."""
    from wgo.system.power import PowerPlan

    monkeypatch.setattr(
        "wgo.optimization.apply.get_power_plan",
        lambda: PowerPlan(guid="balanced-guid", name="Balanced"),
    )
    set_calls: list[str] = []
    monkeypatch.setattr(
        "wgo.optimization.apply.set_power_plan",
        lambda guid: set_calls.append(guid) or True,
    )
    monkeypatch.setattr("wgo.optimization.apply.is_elevated", lambda: True)
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _fake_profile(n))

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations("Fortnite", confirm=False, dry_run=True)
    assert result.success
    assert set_calls == []
    out = capsys.readouterr().out
    assert "Ultimate Performance" in out or "power plan" in out.lower()


def test_revert_restores_power_plan(
    wgo_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Revert reads last_apply_snapshot.json and restores the saved power plan."""
    snapshot = {
        "timestamp": "2026-06-26T12:00:00",
        "game": "Fortnite",
        "changes": [
            {
                "type": "power_plan",
                "key": "active",
                "before": {"guid": "balanced-guid", "name": "Balanced"},
                "after": {"guid": "ultimate-guid", "name": "Ultimate Performance"},
            }
        ],
    }
    (wgo_home / "last_apply_snapshot.json").write_text(
        json.dumps(snapshot), encoding="utf-8"
    )
    restored: list[str] = []
    monkeypatch.setattr(
        "wgo.optimization.revert.set_power_plan",
        lambda guid: restored.append(guid) or True,
    )

    from wgo.optimization.revert import revert_last_apply

    result = revert_last_apply()
    assert result.success
    assert "balanced-guid" in restored


def test_revert_returns_failure_when_no_snapshot(
    wgo_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wgo.optimization.revert.set_power_plan", lambda guid: True)

    from wgo.optimization.revert import revert_last_apply

    result = revert_last_apply()
    assert not result.success
    assert "no snapshot" in result.message.lower()


def test_apply_returns_failure_when_game_not_found(
    wgo_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wgo.optimization.apply.is_elevated", lambda: True)
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: None)

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations("Ghost", confirm=True)
    assert not result.success


def test_apply_returns_failure_when_no_power_plan_in_profile(
    wgo_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from wgo.profiles import GameProfile

    monkeypatch.setattr("wgo.optimization.apply.is_elevated", lambda: True)
    monkeypatch.setattr(
        "wgo.optimization.apply.get_game",
        lambda n: GameProfile(name=n, exe_path="C:/games/fn.exe", power_plan=None),
    )
    monkeypatch.setattr("wgo.optimization.apply.get_power_plan", lambda: None)

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations("Fortnite", confirm=False, dry_run=True)
    assert not result.success
    assert "power" in result.message.lower()
