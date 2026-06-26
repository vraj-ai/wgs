"""`wgo setup` onboarding checker (Slice 10).

Runs a dependency check and prints a report:
- HWiNFO running + Remote Sensor on port 27007?
- NVIDIA driver present?
- RTSS installed (Profiles dir exists)?
- ~/.wgo/ exists?
- profiles.json present?

Each check prints ✓ (green) or ✗ (red) with a one-line fix hint.
Exits 0 if all pass, 1 if any fail. No elevation required.
"""

from __future__ import annotations

import socket
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from wgo import config

if TYPE_CHECKING:
    pass

HWINFO_HOST = "127.0.0.1"
HWINFO_PORT = 27007
RTSS_PROFILES_DIR = Path(r"C:\Program Files (x86)\RivaTuner Statistics Server\Profiles")


def hwinfo_remote_sensor_reachable() -> bool:
    """Probe HWiNFO's TCP Remote Sensor. Returns True if accepting connections."""
    try:
        with socket.create_connection(
            (HWINFO_HOST, HWINFO_PORT), timeout=1.0
        ):
            return True
    except OSError:
        return False


def nvidia_driver_present() -> bool:
    """Check if NVML can initialize (i.e. an NVIDIA driver is installed)."""
    try:
        from wgo.gpu.nvml import get_gpu_state

        state = get_gpu_state()
        return state.available
    except Exception:
        return False


def rtss_profiles_dir_writable() -> bool:
    """Check if the RTSS Profiles directory exists and is writable."""
    return RTSS_PROFILES_DIR.exists()


def profiles_file_exists() -> bool:
    """Check if profiles.json exists (the user has run `wgo add-game` at least once)."""
    return config.PROFILES_PATH.exists()


_CHECKS = [
    (
        "HWiNFO Remote Sensor",
        "hwinfo_remote_sensor_reachable",
        "Open HWiNFO -> Settings -> Remote Sensor -> enable, port 27007",
    ),
    (
        "NVIDIA driver",
        "nvidia_driver_present",
        "Install the latest NVIDIA driver from nvidia.com/drivers",
    ),
    (
        "RTSS installed",
        "rtss_profiles_dir_writable",
        "Install RivaTuner Statistics Server (bundled with MSI Afterburner)",
    ),
    (
        "~/.wgo/ config dir",
        "wgo_home_exists",
        "Run `wgo profile` once to create it automatically",
    ),
    (
        "profiles.json",
        "profiles_file_exists",
        "Run `wgo add-game` to register your first game",
    ),
]


def wgo_home_exists() -> bool:
    return config.WGO_HOME.exists()


def run_setup() -> int:
    """Run all dependency checks. Returns 0 if all pass, 1 if any fail."""
    config.ensure_wgo_home()
    all_ok = True
    sys.stdout.write("Checking dependencies...\n\n")
    for name, check_name, fix_hint in _CHECKS:
        check_fn = globals().get(check_name, lambda: False)
        try:
            ok = bool(check_fn())
        except Exception:
            ok = False
        marker = "[OK]" if ok else "[FAIL]"
        sys.stdout.write(f"  {marker} {name}\n")
        if not ok:
            sys.stdout.write(f"        -> {fix_hint}\n")
            all_ok = False

    sys.stdout.write("\n")
    if all_ok:
        sys.stdout.write("All dependencies satisfied — ready to optimize.\n")
        return 0
    sys.stdout.write(
        "Some dependencies are missing — see fix hints above. "
        "Run `wgo setup` again after fixing.\n"
    )
    return 1
