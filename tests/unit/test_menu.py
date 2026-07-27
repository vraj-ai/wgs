"""Slice 11 RED tests: interactive menu default mode.

When `wgo` is run with no arguments, it shows a numbered menu that
dispatches to subcommand handlers. After each action, control returns to
the menu (not exit). Mocked stdin drives the menu loop.
"""

from __future__ import annotations

import pytest

from wgo.menu import run_menu


def test_menu_shows_numbered_options(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("builtins.input", lambda prompt="": "9")
    exit_code = run_menu()
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "Windows Games Optimizer" in out
    assert "Profile" in out
    assert "Add a new game" in out
    assert "Exit" in out


def test_menu_invalid_input_reprompts(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = iter(["abc", "99", "9"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    exit_code = run_menu()
    assert exit_code == 0
    out = capsys.readouterr().out
    assert out.count("Invalid choice") >= 2


def test_menu_diagnose_asks_for_game_then_symptom(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Slice 16: the menu path prompts for the symptom before sampling."""
    calls: list[tuple[str, object]] = []
    inputs = iter(["2", "Fortnite", "3", "9"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

    def _fake_run_diagnose(name: str, symptom: object = None) -> int:
        # No symptom supplied by the menu — the reporter's picker consumes
        # the next stdin line, which is what production does.
        from wgo.diagnosis.reporter import prompt_for_symptom

        calls.append((name, symptom if symptom is not None else prompt_for_symptom()))
        return 0

    monkeypatch.setattr("wgo.diagnosis.reporter.run_diagnose", _fake_run_diagnose)

    assert run_menu() == 0
    out = capsys.readouterr().out
    assert "Enter game name to diagnose" in out
    assert "wasted-power" in out  # the symptom picker was shown

    from wgo.diagnosis.engine import Symptom

    assert calls == [("Fortnite", Symptom.WASTED_POWER)]


def test_menu_option_1_runs_profile(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = iter(["1", "9"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr("wgo.menu.run_profile", lambda: 0)

    exit_code = run_menu()
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "Next time" in out or "wgo profile" in out
