# Setup check

`wgo setup` checks the five dependencies (HWiNFO Remote Sensor, NVIDIA driver, RTSS, `~/.wgo/`, `profiles.json`) and prints `[OK]` or `[FAIL]` with a fix hint for each one. It creates `~/.wgo/` and `logs/`, exits 0 only when everything passes, and never elevates.

## Sub-features

- `setup-empty` gives `[FAIL] profiles.json` and exit 1 on a fresh profile, and creates `~/.wgo/logs`.
- `setup-hw-*` records the HWiNFO, NVIDIA and RTSS markers (hardware-dependent).

## How to get to it (user POV)

- `wgo setup`.
- Menu item 8 (`Setup / dependency check`).

## Driving it with verify-wgo.ps1

Preconditions:

- The temp profile has no `~/.wgo` before `setup-empty`.

- **Empty profile.** Step `setup-empty` runs `wgo setup`. Exit 1, `[FAIL] profiles.json`, and `<temp home>\.wgo\logs` exists afterwards.
- **Hardware lines.** The same output gives the `setup-hw-HWiNFO-Remote-Sensor`, `setup-hw-NVIDIA-driver` and `setup-hw-RTSS-installed` INFO rows.
- **Not driven yet:** `[OK] profiles.json` after seeding. To cover it, run `wgo setup` again after the seed step.

## Gotchas

- Once all five checks pass, the exit code is 0. That depends on the hardware (HWiNFO is often off), so it is never asserted.
- The RTSS check only tests that the directory exists, despite the function name `rtss_profiles_dir_writable`.
- Menu item 8 is not driven by the journey. The subcommand and the menu call the same `run_setup`.
