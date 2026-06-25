"""CLI entry point for the wgo command.

Dispatches to subcommand handlers. When run with no arguments, shows an
interactive numbered menu (Slice 11). For now, only --version and --help are
wired up; subcommands land in their respective slices.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wgo",
        description=(
            "Windows Games Optimizer — diagnose and fix game performance "
            "on an Alienware m15 R6."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"wgo {__import__('wgo').__version__}",
    )
    sub = parser.add_subparsers(dest="cmd", metavar="<command>")
    # Slice 2 wires up `profile`. Other slices add their subcommands here.
    sub.add_parser("profile", help="Profile this system now (battery, power plan, top processes)")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.cmd is None:
        # Slice 11 will replace this with the interactive menu.
        parser.print_help()
        return 0
    if args.cmd == "profile":
        # Slice 2 handler — not yet implemented. Fail loudly so the test
        # (tests/unit/test_cli.py::test_profile_runs) drives the impl.
        from wgo.profile import run_profile  # noqa: PLC0415

        return run_profile()
    parser.error(f"unknown command: {args.cmd}")
    return 2  # unreachable — parser.error exits


if __name__ == "__main__":
    sys.exit(main())
