"""Unit tests for the CLI entry point (Slice 1 + Slice 11)."""

from __future__ import annotations

import pytest

from wgo import __version__
from wgo.cli import main


def test_version_flag_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert __version__ in captured.out


def test_no_args_prints_help_and_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main([])
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "usage:" in captured.out.lower() or "usage:" in captured.err.lower()


def test_help_flag_prints_usage(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "wgo" in captured.out.lower()
    assert "profile" in captured.out.lower()


def test_profile_subcommand_is_registered() -> None:
    """Slice 2 stub: the `profile` subcommand must exist in the parser."""
    parser = None
    from wgo.cli import build_parser

    parser = build_parser()
    # argparse stores subparsers under _subparsers
    assert parser._subparsers is not None  # noqa: SLF001
    # The `profile` choice should be available
    subparsers_action = parser._subparsers._group_actions[0]  # noqa: SLF001
    assert "profile" in subparsers_action.choices
