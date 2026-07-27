"""Interactive menu (Slice 11).

When `wgo` is run with no arguments, this module shows a numbered menu that
dispatches to the same handlers as the subcommands. After each action,
control returns to the menu. "Exit" returns 0.

Each menu item prints the equivalent subcommand as a hint so the user
learns the commands incrementally.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from wgo.gpu.nvml import format_gpu_report, get_gpu_state_or_unavailable
from wgo.sensors.hwinfo import format_sensor_report, read_sensors
from wgo.system.power import get_battery_state, get_power_plan
from wgo.system.processes import ProcessInfo, top_consumers, top_memory_consumers

if TYPE_CHECKING:
    pass


def _format_battery() -> str:
    battery = get_battery_state()
    if battery is None:
        return "Battery: unavailable\n"
    source = "AC power" if battery.power_plugged else "Battery power"
    return f"Power source: {source}\n  Battery: {battery.percent:.0f}%\n"


def _format_power_plan() -> str:
    plan = get_power_plan()
    if plan is None:
        return "Power plan: unavailable\n"
    return f"Power plan: {plan.name} ({plan.guid})\n"


def _format_top_consumers(processes: list[ProcessInfo], label: str) -> str:
    if not processes:
        return f"{label}: none found\n"
    lines = [f"{label}:"]
    for i, p in enumerate(processes, start=1):
        cpu = f"{p.cpu_percent:.1f}% CPU"
        ram = f"{p.rss_mb:.0f} MB"
        lines.append(f"  {i}. {p.name} (pid {p.pid}) — {cpu} / {ram}")
    return "\n".join(lines) + "\n"


def run_profile() -> int:
    """In-menu profile handler (reuses the same adapters)."""
    sys.stdout.write(_format_battery())
    sys.stdout.write(_format_power_plan())
    sys.stdout.write(_format_top_consumers(top_consumers(5), "Top 5 CPU consumers"))
    sys.stdout.write(_format_top_consumers(top_memory_consumers(5), "Top 5 RAM consumers"))
    sys.stdout.write(format_gpu_report([get_gpu_state_or_unavailable()]))
    sys.stdout.write(format_sensor_report(read_sensors()))
    return 0


_MENU_ITEMS = [
    ("Profile this system now", "wgo profile"),
    ("Diagnose a running game", "wgo diagnose <game>"),
    ("Apply optimizations for a game", "wgo apply <game>"),
    ("Revert last apply", "wgo revert"),
    ("Add a new game", "wgo add-game"),
    ("List saved games", "wgo list"),
    ("Detect running game", "wgo detect"),
    ("Setup / dependency check", "wgo setup"),
    ("Exit", None),
]


def _dispatch(choice: int) -> int:
    """Run the menu item at 1-indexed `choice`. Returns 0 to continue, 1 to exit."""
    label, hint = _MENU_ITEMS[choice - 1]
    if label == "Exit":
        return 1

    if hint is None:
        sys.stdout.write("Not yet wired in menu.\n")
        return 0

    # Dispatch by hint — each handler is a thin wrapper that can be mocked
    if hint == "wgo profile":
        run_profile()
    elif hint.startswith("wgo diagnose"):
        sys.stdout.write("Enter game name to diagnose: ")
        name = input().strip()
        # `run_diagnose` runs the symptom picker itself when no symptom is
        # supplied, so the menu and the subcommand ask the same question in
        # the same words before any sampling happens (Slice 16).
        from wgo.diagnosis.reporter import run_diagnose  # noqa: PLC0415

        run_diagnose(name)
    elif hint.startswith("wgo apply"):
        sys.stdout.write("Enter game name to apply: ")
        name = input().strip()
        from wgo.optimization.apply import apply_optimizations  # noqa: PLC0415

        apply_optimizations(name, confirm=True)
    elif hint == "wgo revert":
        from wgo.optimization.revert import revert_last_apply  # noqa: PLC0415

        revert_last_apply()
    elif hint == "wgo add-game":
        from wgo.add_game import run_add_game  # noqa: PLC0415

        run_add_game()
    elif hint == "wgo list":
        from wgo.add_game import run_list  # noqa: PLC0415

        run_list()
    elif hint == "wgo detect":
        from wgo.detection import detect_running_game  # noqa: PLC0415
        from wgo.profiles import list_games  # noqa: PLC0415

        result = detect_running_game(list_games())
        if result and result.match_count == 1 and result.profile:
            sys.stdout.write(f"Detected: {result.profile.name} (PID {result.pid})\n")
        else:
            sys.stdout.write("No single match.\n")
    elif hint == "wgo setup":
        from wgo.setup import run_setup  # noqa: PLC0415

        run_setup()

    sys.stdout.write(f"\n— Next time, you can run `{hint}` to skip this menu.\n")
    return 0


def _print_menu() -> None:
    sys.stdout.write("\nWindows Games Optimizer — what do you want to do?\n")
    for i, (label, hint) in enumerate(_MENU_ITEMS, start=1):
        if hint:
            sys.stdout.write(f"  {i:>2}. {label}  ({hint})\n")
        else:
            sys.stdout.write(f"  {i:>2}. {label}\n")
    sys.stdout.write("> ")


def run_menu() -> int:
    """Main menu loop. Returns exit code (0 = clean exit)."""
    while True:
        _print_menu()
        try:
            choice_str = input().strip()
        except EOFError:
            return 0

        if not choice_str.isdigit():
            sys.stdout.write("Invalid choice — enter a number.\n")
            continue

        choice = int(choice_str)
        if choice < 1 or choice > len(_MENU_ITEMS):
            sys.stdout.write("Invalid choice — out of range.\n")
            continue

        if _dispatch(choice) == 1:
            return 0
