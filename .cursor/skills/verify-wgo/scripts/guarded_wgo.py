"""Run the real `wgo` CLI entry point behind a no-write, no-UAC tripwire.

Verification harness only. Every adapter that can change system state, the
UAC relaunch, and the raw registry write calls are replaced with a function
that prints a TRIPWIRE line and hard-exits with code 97 before anything is
written. Read paths are left untouched, so read-only commands run exactly as
a user would run them. Refuses to run at all from an elevated shell (exit 98).

WGO_VERIFY_GUARD_MODE=list prints every guarded call and exits 0.
WGO_VERIFY_GUARD_MODE=selftest calls apply's elevation entry point and must
exit 97, proving the fence holds without any UAC prompt.
"""

from __future__ import annotations

import ctypes
import importlib
import os
import re
import sys
import winreg

TRIPWIRE_EXIT = 97
ELEVATED_EXIT = 98
MUTATOR_NAME = re.compile(r"^_?(?:bridge_)?(?:set|write|save|delete|restore|relaunch|ensure)_")
GUARDED_MODULES = (
    "wgo.elevation",
    "wgo.system.power",
    "wgo.gpu.nvapi",
    "wgo.gpu.assignment",
    "wgo.framecap.rtss",
    "wgo.optimization.snapshot",
    "wgo.optimization.apply",
    "wgo.optimization.revert",
)
WINREG_WRITERS = (
    "CreateKey",
    "CreateKeyEx",
    "SetValue",
    "SetValueEx",
    "DeleteKey",
    "DeleteKeyEx",
    "DeleteValue",
)


def _tripwire(name: str):
    def blocked(*args: object, **kwargs: object) -> None:
        sys.stdout.flush()
        sys.stderr.write(f"WGO-VERIFY TRIPWIRE: {name} args={args!r} kwargs={kwargs!r}\n")
        sys.stderr.flush()
        os._exit(TRIPWIRE_EXIT)

    return blocked


def install_tripwires() -> list[str]:
    guarded: list[str] = []
    ctypes.windll.shell32.ShellExecuteW = _tripwire("shell32.ShellExecuteW")
    guarded.append("shell32.ShellExecuteW")
    for name in WINREG_WRITERS:
        setattr(winreg, name, _tripwire(f"winreg.{name}"))
        guarded.append(f"winreg.{name}")
    for module_name in GUARDED_MODULES:
        module = importlib.import_module(module_name)
        for attr in list(vars(module)):
            if MUTATOR_NAME.match(attr) and callable(getattr(module, attr)):
                qualified = f"{module_name}.{attr}"
                setattr(module, attr, _tripwire(qualified))
                guarded.append(qualified)
    return guarded


def main() -> int:
    if ctypes.windll.shell32.IsUserAnAdmin():
        sys.stderr.write("WGO-VERIFY REFUSED: shell is elevated; run from a normal shell.\n")
        return ELEVATED_EXIT
    guarded = install_tripwires()
    mode = os.environ.get("WGO_VERIFY_GUARD_MODE", "")
    if mode == "list":
        sys.stdout.write("\n".join(guarded) + "\n")
        return 0
    if mode == "selftest":
        sys.modules["wgo.optimization.apply"].ensure_elevated()
        sys.stderr.write("WGO-VERIFY SELFTEST FAILED: elevation call was not blocked.\n")
        return 1
    from wgo.cli import main as wgo_main

    return wgo_main(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
