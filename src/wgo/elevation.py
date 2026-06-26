"""Elevation helpers (Slice 8).

ctypes wrappers around `IsUserAnAdmin` and `ShellExecuteW` "runas".
Read-only commands never call these; mutating commands call `ensure_elevated()`
which re-launches the current script elevated and exits the parent.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys


def is_elevated() -> bool:
    """Return True if the current process has admin rights."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except OSError:
        return False


def relaunch_elevated() -> int:
    """Re-launch the current script with UAC. Returns the ShellExecuteW rc.

    rc > 32 means success (the elevated instance is running, parent should exit).
    rc <= 32 means failure (e.g. 1223 = ERROR_CANCELLED when user declined UAC).
    """
    params = subprocess.list2cmdline(
        [os.path.abspath(sys.argv[0])] + list(sys.argv[1:])
    )
    try:
        rc = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, params, os.getcwd(), 1
        )
    except OSError:
        return 0
    return int(rc)


def ensure_elevated() -> bool:
    """Re-launch elevated if not already. Returns True if we are now elevated.

    If we had to relaunch, the parent process exits. If the user declined UAC,
    returns False (caller should abort).
    """
    if is_elevated():
        return True
    rc = relaunch_elevated()
    if rc <= 32:
        return False
    sys.exit(0)
