"""CLI entry point for the wgo command.

Dispatches to subcommand handlers. When run with no arguments, shows an
interactive numbered menu (Slice 11). Read-only commands never elevate;
mutating commands (apply, revert, set) call `ensure_elevated()`.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from wgo.diagnosis.engine import Symptom


def _symptom_choices() -> tuple[Symptom, ...]:
    """Symptom spellings offered by `--symptom`, in picker order.

    Imported lazily so building the parser does not drag in the diagnosis
    package for unrelated subcommands.
    """
    from wgo.diagnosis.engine import Symptom as _Symptom  # noqa: PLC0415

    return (
        _Symptom.FPS_LOW,
        _Symptom.STUTTER,
        _Symptom.WASTED_POWER,
        _Symptom.GPU_UNDERUSED,
    )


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

    sub.add_parser(
        "profile",
        help="Profile this system now (battery, power plan, top processes)",
    )
    sub.add_parser("add-game", help="Add a new game via the file picker")
    sub.add_parser("list", help="List all saved game profiles")
    sub.add_parser("list-games", help="Alias for `list`")
    sub.add_parser("delete", help="Delete a saved game profile").add_argument(
        "name", help="Friendly name of the game to delete"
    )
    sub.add_parser("detect", help="Detect which registered game is currently running")
    apply_parser = sub.add_parser("apply", help="Diagnose a game and apply safe fixes")
    apply_parser.add_argument("name", help="Friendly name of the game to optimize")
    apply_parser.add_argument("--dry-run", action="store_true", help="Preview fixes without UAC")
    apply_parser.add_argument(
        "--symptom", choices=[s.value for s in _symptom_choices()], default="fps-low",
        help="Symptom for the fresh diagnosis (default: fps-low)",
    )
    sub.add_parser("revert", help="Revert the last `wgo apply`")
    diagnose_parser = sub.add_parser(
        "diagnose", help="Diagnose bottlenecks for a game"
    )
    diagnose_parser.add_argument("name", help="Friendly name of the game to diagnose")
    diagnose_parser.add_argument(
        "--symptom",
        choices=[s.value for s in _symptom_choices()],
        default=None,
        help=(
            "What is wrong, so findings are ranked by relevance. Omit this to "
            "be asked interactively."
        ),
    )
    sub.add_parser("setup", help="Check all dependencies and report what's missing")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.cmd is None:
        from wgo.menu import run_menu  # noqa: PLC0415

        return run_menu()

    if args.cmd == "profile":
        from wgo.profile import run_profile  # noqa: PLC0415

        return run_profile()

    if args.cmd == "add-game":
        from wgo.add_game import run_add_game  # noqa: PLC0415

        return run_add_game()

    if args.cmd in ("list", "list-games"):
        from wgo.add_game import run_list  # noqa: PLC0415

        return run_list()

    if args.cmd == "delete":
        from wgo.add_game import run_delete  # noqa: PLC0415

        return run_delete(args.name)

    if args.cmd == "detect":
        from wgo.detection import detect_running_game  # noqa: PLC0415
        from wgo.profiles import list_games  # noqa: PLC0415

        profiles = list_games()
        if not profiles:
            sys.stdout.write("No profiles registered. Run `wgo add-game` first.\n")
            return 1
        result = detect_running_game(profiles)
        if result is None or result.match_count == 0:
            sys.stdout.write("No registered game is currently running.\n")
            return 0
        if result.match_count == 1 and result.profile and result.pid:
            sys.stdout.write(
                f"Detected: {result.profile.name} "
                f"({result.profile.exe_path}, PID {result.pid})\n"
            )
            return 0
        sys.stdout.write("Multiple registered games running — pick one:\n")
        for i, m in enumerate(result.all_matches if result.all_matches else [], start=1):
            sys.stdout.write(f"  {i}. {m.profile.name} (PID {m.pid})\n")
        return 0

    if args.cmd == "apply":
        from wgo.diagnosis.engine import Symptom as _Symptom
        from wgo.optimization.apply import apply_optimizations  # noqa: PLC0415

        apply_result = apply_optimizations(
            args.name, dry_run=args.dry_run, symptom=_Symptom(args.symptom)
        )
        if apply_result.message != "ok":
            print(apply_result.message, file=sys.stdout if apply_result.success else sys.stderr)
        return 0 if apply_result.success else 1

    if args.cmd == "revert":
        from wgo.optimization.revert import revert_last_apply  # noqa: PLC0415

        revert_result = revert_last_apply()
        if not revert_result.success:
            print(revert_result.message, file=sys.stderr)
        return 0 if revert_result.success else 1

    if args.cmd == "diagnose":
        # Read-only path — never elevates (INV-SEC-1). `--symptom` is optional;
        # without it `run_diagnose` asks interactively before sampling.
        from wgo.diagnosis.engine import Symptom as _Symptom  # noqa: PLC0415
        from wgo.diagnosis.reporter import run_diagnose  # noqa: PLC0415

        symptom = _Symptom(args.symptom) if args.symptom else None
        return run_diagnose(args.name, symptom=symptom)

    if args.cmd == "setup":
        from wgo.setup import run_setup  # noqa: PLC0415

        return run_setup()

    parser.error(f"unknown command: {args.cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
