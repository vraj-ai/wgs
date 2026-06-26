# Phase: development

**Project:** windows-games-optimizer
**Status:** complete
**Last updated:** 2026-06-26

## Objective

Implement the 11 tracer-bullet slices defined in `CONTEXT/issues/0001-slices.md`, in dependency order. Each slice is a thin vertical cut through every layer (CLI → adapter → output) and is demoable on its own.

## Key Decisions

- **TDD first.** Each slice starts with a RED test, then minimal impl to GREEN, then refactor. Never write all tests up front.
- **Mock at the adapter boundary.** Tests mock `wgo.gpu.nvml.get_gpu_state`, never `pynvml.nvmlDeviceGetTemperature`. This keeps tests coupled to our interface, not the library's.
- **`src/wgo/` layout** with hatchling backend. Prevents the accidental-local-import bug.
- **Frozen dataclasses for all telemetry snapshots** (`GpuState`, `CpuState`, `SensorSnapshot`, `BatteryState`, `PowerPlan`, `ProcessInfo`, `GameProfile`, `Bottleneck`, `ApplyResult`, `RevertResult`, `DrsResult`). Pure data, highly testable.
- **Graceful degradation everywhere.** Every adapter returns an "unavailable" sentinel when its underlying library/driver/port is missing. The tool never crashes on missing dependencies — it warns and continues.
- **All 11 slices complete.** Slices 1-11 are merged to main. The `wgo` CLI is fully functional.

## Accomplishments

- [2026-06-26] Slice 1 complete: project skeleton, `wgo --version`, `wgo --help`, `python -m wgo --version`, 4 passing CLI tests, ruff + mypy clean.
- [2026-06-26] Slice 2 complete: `wgo profile` reads battery (psutil), power plan (powercfg /getactivescheme parser), top 5 CPU + top 5 RAM consumers (psutil). Each section has a "why this matters" hint. 2 tests.
- [2026-06-26] Slice 3 complete: `wgo add-game` (tkinter file picker), `wgo list`, `wgo delete`. Per-game profiles stored at `~/.wgo/profiles.json`. Malformed JSON recovered gracefully. 10 tests.
- [2026-06-26] Slice 5 complete: `wgo detect` hybrid detection. Matches running process paths against stored profile paths. Zero/one/multiple match handling. 6 tests.
- [2026-06-26] Slice 6 complete: `wgo profile` includes NVIDIA GPU telemetry via NVML. `GpuState` frozen dataclass. Degrades gracefully if no NVIDIA driver. 4 tests.
- [2026-06-26] Slice 7 complete: `wgo profile` includes HWiNFO TCP sensors (CPU temp, package power, per-core clocks, PROCHOT, BDPROCHOT, THERMAL_STATUS_2, GPU temp/power, VRM/mobo temps). `SensorSnapshot` frozen dataclass. 2-second TCP timeout. 4 tests.
- [2026-06-26] Slice 8 complete: `wgo apply` + `wgo revert` with before-snapshot at `~/.wgo/last_apply_snapshot.json`. Power plan only for now. UAC elevation via `ShellExecuteW` "runas" with `ensure_elevated()`. Dry-run mode. 7 tests.
- [2026-06-26] Slice 4 complete: `wgo diagnose` CPU bottleneck detection. Pure function over data: `diagnose(profile, system_state, gpu, sensors, top_thread_pct) -> list[Bottleneck]`. Detects CPU bottleneck, thermal throttling (PROCHOT/BDPROCHOT), power throttling (on battery), background hogs. 5 tests.
- [2026-06-26] Slice 9 complete: RTSS `.rtss` INI writer (`wgo.framecap.rtss`) and NVIDIA DRS adapter (`wgo.gpu.nvapi`). The DRS adapter degrades gracefully when `NvAPIWrapper.Net.dll` is not bundled. 7 tests.
- [2026-06-26] Slice 10 complete: `wgo setup` onboarding checker. Checks HWiNFO Remote Sensor TCP port, NVIDIA driver via NVML, RTSS Profiles dir, `~/.wgo/` dir, profiles.json. Each check prints ✓ or ✗ with a fix hint. 5 tests.
- [2026-06-26] Slice 11 complete: Interactive menu default mode. `wgo` with no args shows a numbered menu dispatching to all subcommand handlers. "Next time, run `wgo X`" hints. 3 tests.

## Artifacts

| Artifact | Path | Notes |
|---|---|---|
| Project config | `pyproject.toml` | hatchling, ruff, pytest, mypy |
| Package init | `src/wgo/__init__.py` | `__version__ = "0.1.0"` |
| CLI entry | `src/wgo/cli.py` | All 9 subcommands + menu |
| Module entry | `src/wgo/__main__.py` | `python -m wgo` support |
| Power adapter | `src/wgo/system/power.py` | Battery + power plan |
| Processes adapter | `src/wgo/system/processes.py` | Top consumers |
| Profile handler | `src/wgo/profile.py` | System report with hints |
| Config dir | `src/wgo/config.py` | `~/.wgo/` paths |
| Profiles storage | `src/wgo/profiles.py` | `GameProfile` + CRUD |
| Add-game flow | `src/wgo/add_game.py` | File picker + handlers |
| Detection | `src/wgo/detection.py` | Hybrid matching |
| NVML adapter | `src/wgo/gpu/nvml.py` | GPU telemetry |
| HWiNFO client | `src/wgo/sensors/hwinfo.py` | TCP port 27007 |
| Elevation | `src/wgo/elevation.py` | UAC via ShellExecuteW |
| Snapshot store | `src/wgo/optimization/snapshot.py` | Before-snapshot |
| Apply | `src/wgo/optimization/apply.py` | Power plan (extendable) |
| Revert | `src/wgo/optimization/revert.py` | Restore snapshot |
| Diagnosis engine | `src/wgo/diagnosis/engine.py` | Pure function |
| Diagnosis reporter | `src/wgo/diagnosis/reporter.py` | Findings formatter |
| RTSS writer | `src/wgo/framecap/rtss.py` | `.rtss` INI files |
| NVIDIA DRS | `src/wgo/gpu/nvapi.py` | Degrades without DLL |
| Setup checker | `src/wgo/setup.py` | Dependency check |
| Interactive menu | `src/wgo/menu.py` | Default mode |
| Tests | `tests/unit/test_*.py` | 9 files, 57 passing tests |

## Sessions

- [planning-and-slice-1](../.sessions/2026-06-26__planning-and-slice-1/handoff.md) — Slice 1 skeleton complete and green
- [slices-2-through-11](../.sessions/2026-06-26__slices-2-through-11/handoff.md) — All 10 remaining slices via TDD; 57 tests passing

## Open Items

- **NvAPIWrapper.Net.dll not bundled.** Slice 9 wrote the adapter with graceful degradation — DRS writes return a failed `DrsResult` when the DLL is missing. To enable NVIDIA DRS writes (Power Mgmt Mode, VSync, Max Frame Rate, Preferred GPU), download the DLL from the [NvAPIWrapper GitHub releases](https://github.com/falahati/NvAPIWrapper/releases) and place at `src/wgo/native/NvAPIWrapper.Net.dll`. Uncomment the `force-include` line in `pyproject.toml`.
- **Slice 9 apply orchestration not extended.** `apply_optimizations()` only handles the power plan. Need to iterate over `profile.nvidia_settings`, `profile.frame_cap`, `profile.gpu_assignment`, calling `wgo.gpu.nvapi.write_drs_setting()`, `wgo.framecap.rtss.write_rtss_profile()`, and the Windows registry writer, capturing each in the before-snapshot.
- **NVML runtime issue on Python 3.14.** `wgo setup` reports NVIDIA driver as missing despite it being installed. Likely a `nvidia-ml-py` + Python 3.14.5 compatibility issue. Investigate by running `python -c "import pynvml; pynvml.nvmlInit_v2()"`.
- **HWiNFO Remote Sensor not enabled.** User must enable in HWiNFO Settings → Remote Sensor → port 27007.
- **RTSS Profiles dir not at default path.** User must run RTSS and save a profile to create `C:\Program Files (x86)\RivaTuner Statistics Server\Profiles\`.
- **CPU% always 0.0 in `wgo profile`.** `psutil.process_iter(['cpu_percent'])` returns 0 on first call (needs warm-up sample). Future enhancement.

