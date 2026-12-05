"""`wgo add-game` flow (Slice 3).

Non-elevated. Uses tkinter's native Windows file picker to select the game's
`.exe`, then calls `wgo.profiles.add_game()` to persist.
"""

from __future__ import annotations

import sys

from wgo.cli_text import game_command, unknown_game


def pick_exe(initialdir: str | None = None, title: str = "Select game executable") -> str:
    """Open a native Windows file picker filtered to .exe files.

    Returns the chosen path, or "" if the user cancelled.
    """
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        sys.stderr.write("error: tkinter is not available; cannot open file picker.\n")
        return ""

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    path = filedialog.askopenfilename(
        title=title,
        initialdir=initialdir,
        filetypes=[("Executable", "*.exe"), ("All files", "*.*")],
    )
    root.destroy()
    return path or ""


def run_add_game() -> int:
    from wgo.profiles import add_game

    name = input("Friendly name for this game (e.g. Fortnite): ").strip()
    if not name:
        sys.stderr.write("error: name is required.\n")
        return 2

    exe_path = pick_exe(initialdir="C:\\Program Files", title=f"Select {name} executable")
    if not exe_path:
        sys.stdout.write("Cancelled — no game added.\n")
        return 0

    try:
        add_game(name=name, exe_path=exe_path)
    except FileNotFoundError as ex:
        sys.stderr.write(f"error: {ex}\n")
        return 1
    except ValueError as ex:
        sys.stderr.write(f"error: {ex}\n")
        return 1

    sys.stdout.write(f"Added '{name}' → {exe_path}\n")
    sys.stdout.write(
        f"Run `{game_command('diagnose', name)}` to diagnose it, "
        "or `wgo list` to see saved games.\n"
    )
    return 0


def run_list() -> int:
    from wgo.profiles import list_games

    games = list_games()
    if not games:
        sys.stdout.write("No profiles yet. Run `wgo add-game` to register a game.\n")
        return 0

    sys.stdout.write(f"{'NAME':<24} {'TARGET FPS':<12} {'MONITOR':<12} EXE\n")
    for g in games:
        fps_str = str(g.target_fps) if g.target_fps else "-"
        sys.stdout.write(
            f"{g.name[:24]:<24} {fps_str:<12} {g.target_monitor:<12} {g.exe_path}\n"
        )
    return 0


def run_delete(name: str) -> int:
    from wgo.profiles import delete_game

    if delete_game(name):
        sys.stdout.write(f"Deleted '{name}'.\n")
        return 0
    sys.stderr.write(f"error: {unknown_game(name)}\n")
    return 1
