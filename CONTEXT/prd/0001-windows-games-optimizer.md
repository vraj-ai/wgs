# PRD: Windows Games Optimizer (`wgo`)

- **Status**: Ready for agent
- **Date**: 2026-06-26
- **Tracks**: ADRs 0001–0005

## Problem Statement

I have an Alienware m15 R6 (RTX 3070 Laptop, i9-11900H, 32 GB RAM) that should run games well but doesn't. Fortnite drops to 30–40 fps from a 100 fps baseline even on Performance Mode + lowest settings. Forza Horizon 6 runs 40–60 fps at only 20–70% GPU usage — the GPU isn't pegged, so something else is bottlenecking and I don't know what. Hollow Knight runs ~4000 fps uncapped, wasting power and generating heat for no benefit. I don't have a systematic way to diagnose these problems or to apply per-game optimizations safely with a way to revert.

## Solution

A Python CLI tool called `wgo` that profiles the system, diagnoses low-GPU-usage bottlenecks, and applies (or recommends) per-game optimizations with a confirm step and a revert safety net. It runs interactively by default (numbered menu) so I don't have to memorize commands, but supports direct subcommands once I learn them. Read-only operations (profile, diagnose) never trigger UAC; mutating operations (apply, revert) elevate on demand. Per-game profiles persist at `~/.wgo/profiles.json` so each game can have its own target (Fortnite = max fps for 300 Hz, Forza = balanced, Hollow Knight = cap at refresh).

## User Stories

1. As the laptop owner, I want to run `wgo` with no arguments and see a numbered menu, so that I don't have to remember subcommands.
2. As the laptop owner, I want the menu to print a one-line hint after each action ("Next time, run `wgo diagnose` to skip this menu"), so that I learn commands incrementally.
3. As the laptop owner, I want to profile my system and see AC/battery state, active power plan, NVIDIA power management mode, and which GPU each running process is using, so that I understand the current state.
4. As the laptop owner, I want the profile to show CPU per-core clocks, package power, and throttling flags (PROCHOT, BDPROCHOT, THERMAL_STATUS_2), so that I can spot thermal or power throttling.
5. As the laptop owner, I want the profile to show GPU utilization, temperature, power draw, and clocks, so that I can see whether the dGPU is being used and how hard.
6. As the laptop owner, I want the profile to list the top CPU and RAM consumers, so that I can spot background hogs.
7. As the laptop owner, I want the profile to list connected monitors and their refresh rates, so that I know what frame cap to target.
8. As the laptop owner, I want to add a new game by giving it a friendly name and picking its `.exe` from a native Windows file picker, so that registration takes seconds and there are no path typos.
9. As the laptop owner, I want the add-game flow to require no elevation, so that profile authoring doesn't trigger UAC.
10. As the laptop owner, I want to list all my saved game profiles, so that I can see what's registered.
11. As the laptop owner, I want to delete a game profile, so that I can remove games I no longer play.
12. As the laptop owner, I want the tool to detect which game is currently running by matching process paths against stored profiles, so that I don't have to alt-tab and pick manually.
13. As the laptop owner, I want detection to fall back to a manual selection menu when zero or multiple games match, so that ambiguity is resolved safely.
14. As the laptop owner, I want to diagnose a running game and have the tool flag which bottleneck explains low GPU usage (CPU, thermal, power, VSync, wrong-GPU, background-hog), so that I know what to fix.
15. As the laptop owner, I want the diagnosis to explain WHY each flag was set, so that I learn the underlying cause, not just the label.
16. As the laptop owner, I want the diagnosis to recommend specific changes per bottleneck, so that I know what the tool would do.
17. As the laptop owner, I want to apply optimizations for a game and have the tool capture a before-snapshot first, so that I can revert later.
18. As the laptop owner, I want the apply step to show me each change it will make with a yes/no confirm prompt, so that risky changes are never silent.
19. As the laptop owner, I want the apply step to elevate via UAC only when it actually needs admin (DRS writes, RTSS profile writes), so that read-only flows stay frictionless.
20. As the laptop owner, I want to revert the last apply and have the system restored to the before-snapshot state, so that bad changes are undoable.
21. As the laptop owner, I want per-game profiles to store target fps, target monitor, power plan, NVIDIA settings, GPU assignment, and frame cap, so that each game has its own optimization.
22. As the laptop owner, I want Fortnite's profile to target 300 fps on the external monitor (or 240 on built-in), set Power Management Mode to Prefer Maximum Performance, force dGPU, and cap via RTSS, so that I get back to a stable 100+ fps baseline.
23. As the laptop owner, I want Forza's profile to target balanced fps with the dGPU forced and Power Management Mode = Prefer Max, so that the GPU usage mystery gets a baseline to diagnose from.
24. As the laptop owner, I want Hollow Knight's profile to cap fps at the target monitor's refresh rate via RTSS, so that the game stops wasting 4000 fps of GPU/CPU work.
25. As the laptop owner, I want the tool to set NVIDIA Power Management Mode per-app via DRS, so that the dGPU doesn't downclock mid-game.
26. As the laptop owner, I want the tool to set the per-app preferred GPU in both NVIDIA DRS and the Windows registry (`UserGpuPreferences`), so that dGPU assignment is reliable on a hybrid laptop.
27. As the laptop owner, I want the tool to write RTSS per-application profile files with the right `[Framerate]` limit for each game, so that frame caps are enforced with low latency.
28. As the laptop owner, I want the tool to fall back to NVIDIA Max Frame Rate when RTSS injection is blocked by anti-cheat, so that caps still work on games like Fortnite.
29. As the laptop owner, I want the tool to switch the Windows power plan per-game (e.g. Ultimate Performance for Fortnite), so that CPU power throttling isn't the bottleneck.
30. As the laptop owner, I want the tool to detect if NVIDIA App or GeForce Experience auto-optimize is enabled and warn me, so that their auto-tweaks don't silently overwrite my tool's settings.
31. As the laptop owner, I want the tool to detect if Hone (or similar optimizers) is running and warn me, so that I avoid two tools fighting over the same settings.
32. As the laptop owner, I want the tool to be extensible so I can add new games later without modifying core code, so that the tool grows with my library.
33. As the laptop owner, I want the tool's source code in a GitHub repo, so that it's version-controlled and backed up.
34. As the laptop owner, I want all context docs (PRDs, ADRs, issues, handoffs, session logs) to live under `CONTEXT/` in the repo, so that nothing context-related clutters the root.
35. As the laptop owner, I want the tool to log each session to `~/.wgo/logs/`, so that I can review what changed when.
36. As the laptop owner, I want the tool to degrade gracefully if HWiNFO isn't running (skip thermal sensors, still show the rest), so that a missing telemetry source doesn't break the whole tool.
37. As the laptop owner, I want the tool to degrade gracefully if no NVIDIA driver is present (skip GPU telemetry and DRS writes, still show CPU/processes), so that the tool works even on a broken driver install.
38. As the laptop owner, I want the tool to guide me through enabling HWiNFO's Remote Sensor on port 27007 if it's not already on, so that telemetry works without me reading forum posts.
39. As the laptop owner, I want a `wgo setup` command that checks all dependencies (HWiNFO running + Remote Sensor on, NVIDIA driver present, RTSS installed, profiles dir created) and tells me what's missing, so that onboarding is one command.
40. As the laptop owner, I want the tool's tests to run without admin rights or real hardware, so that I can develop and verify safely.
41. As the laptop owner, I want the tool to explain WHY each optimization helps before applying it, so that I learn the underlying principles, not just which buttons to click.

## Implementation Decisions

### Modules

- **`wgo.cli`** — argparse-based entry point. `main(argv)` parses subcommand, dispatches to handler. Interactive menu when no subcommand. Maps to the `wgo` console_scripts entry point. Shallow module.
- **`wgo.menu`** — The interactive numbered menu. Calls into the same handler functions as the subcommand path. Prints "next time, run `wgo X`" hints. Shallow module.
- **`wgo.elevation`** — `is_elevated()`, `ensure_elevated()`, `relaunch_elevated()`. ctypes wrappers around `IsUserAnAdmin` and `ShellExecuteW` with verb `runas`. Uses `subprocess.list2cmdline` for Windows-safe arg quoting. Deep module — encapsulates all UAC complexity behind two functions.
- **`wgo.config`** — `~/.wgo/` directory management, `profiles.json` load/save, `last_apply_snapshot.json` load/save, log file rotation. Deep module — all persistence in one place.
- **`wgo.profiles`** — Per-game profile dataclass (`GameProfile`): name, exe_path, target_fps, target_monitor, power_plan, nvidia_settings, gpu_assignment, frame_cap, game_config_tweaks. `add_game()`, `list_games()`, `delete_game()`, `get_game(name)`. Deep module.
- **`wgo.detection`** — `detect_running_game(profiles)` → returns matching `GameProfile` or None. Uses psutil to enumerate processes, matches by exe path. Falls back to manual menu on ambiguity. Deep module — encapsulates the hybrid algorithm.
- **`wgo.picker`** — `pick_exe(initialdir, title)` → returns path or empty string. tkinter-based native Windows file picker with hidden root window. Shallow module.
- **`wgo.system.power`** — `get_power_plan()`, `set_power_plan(guid)`, `get_battery_state()`. Wraps `powercfg` subprocess and `psutil.sensors_battery`. Deep module — all power-plan complexity here.
- **`wgo.system.processes`** — `list_processes()`, `top_consumers(n)`, `process_path(pid)`. psutil wrappers. Shallow.
- **`wgo.system.monitors`** — `list_monitors()` → list of `(name, refresh_rate_hz, resolution)`. ctypes wrappers around `EnumDisplayDevices` + `EnumDisplaySettingsEx`. Deep module — multi-monitor layout complexity.
- **`wgo.gpu.nvml`** — `get_gpu_state()` → GPU util, temp, power, clocks, VRAM. Wraps `nvidia-ml-py`. Deep module — NVML lifecycle (init/shutdown) encapsulated.
- **`wgo.gpu.nvapi`** — `read_drs_setting(profile, setting_id)`, `write_drs_setting(profile, setting_id, value)`, `get_drs_profile(app_exe)`. Bridges to `NvAPIWrapper.Net.dll` via pythonnet. Deep module — pythonnet/NvAPIWrapper complexity isolated.
- **`wgo.gpu.assignment`** — `get_process_gpu(pid)` (loaded-module heuristic), `get_windows_gpu_preference(exe_path)`, `set_windows_gpu_preference(exe_path, preference)`. Deep module — encapsulates both NVIDIA DRS and Windows registry paths.
- **`wgo.sensors.hwinfo`** — `HwInfoRemote` client. Connects to TCP 27007, parses the binary protocol, returns sensor readings keyed by `(SensorId, ReadingId)`. Deep module — protocol parsing complexity here, exposing a simple `read_sensors()` API.
- **`wgo.framecap.rtss`** — `write_rtss_profile(exe_name, fps_limit)`, `read_rtss_profile(exe_name)`. INI file writes to `C:\Program Files (x86)\RivaTuner Statistics Server\Profiles\<game>.exe.cfg`. Deep module — RTSS file format and admin-write complexity here.
- **`wgo.framecap.nvidia`** — `set_max_frame_rate(app_exe, fps)`. Fallback when RTSS is blocked. Wraps `wgo.gpu.nvapi` to write DRS setting `0x10835002`. Shallow module.
- **`wgo.framecap.ingame`** — Game-specific in-game config editors. `set_fortnite_frame_limit(fps)`. Future: Hollow Knight, Forza. Deep module — each game's config format is a separate adapter.
- **`wgo.diagnosis.engine`** — `diagnose(game_profile, system_state, sensor_snapshot, process_gpu_map)` → list of `Bottleneck` findings with explanations. Deep module — the core diagnostic logic, pure function over data, highly testable.
- **`wgo.diagnosis.reporter`** — Formats `Bottleneck` findings as human-readable text with WHY explanations. Shallow module.
- **`wgo.optimization.apply`** — `apply_optimizations(game_profile, confirm=True)` → captures before-snapshot, iterates over the profile's settings, calls the right adapter (nvapi, rtss, power, registry), confirms each risky change. Deep module — orchestrates the apply flow.
- **`wgo.optimization.revert`** — `revert_last_apply()` → reads `last_apply_snapshot.json`, restores each setting. Deep module.
- **`wgo.setup`** — `check_dependencies()` → reports which telemetry sources are available, which are missing, and how to fix. Deep module — all onboarding logic.

### Architectural decisions

- **`src/wgo/` layout** (PEP 621, hatchling backend) — prevents accidental local-import-during-tests bug.
- **`~/.wgo/` is the runtime config dir** — user-owned, no elevation. `profiles.json`, `last_apply_snapshot.json`, `logs/` all live there.
- **All telemetry adapters return plain dataclasses** — `GpuState`, `CpuState`, `SensorSnapshot`. The diagnosis engine operates on these pure data structures, not on live calls. This makes the engine trivially testable with synthetic snapshots.
- **Before-snapshot is a JSON dump of every setting the apply step will touch** — power plan GUID, NVIDIA DRS settings per profile, Windows registry GPU preferences, RTSS profile contents. Revert reads it back and restores.
- **NVIDIA DRS writes go through `NvAPIWrapper.Net.dll`** loaded via pythonnet with a path-based `clr.AddReference` (so editable installs work). Bundled as package data under `src/wgo/native/`. Degrades gracefully if the DLL or driver is missing.
- **HWiNFO TCP client** is a Python port of `mkullber/HWiNFO-RTSS/HWiNFO.py` (2019, stable protocol). Connects to `127.0.0.1:27007`, sends `CRWH\x01` handshake, polls with `CRWH\x02`. Returns sensors keyed by `(SensorId, ReadingId)` with `LabelOrig` as the human label.
- **Elevation is per-subcommand** — read-only commands never elevate. Mutating commands call `ensure_elevated()` which re-launches via `ShellExecuteW` "runas" and exits the parent. The elevated child re-reads profiles from disk.
- **Game detection uses process path matching** — psutil enumerates processes, compares `proc.info['exe']` against stored `exe_path`. If exactly one match → confirm with `[Y/n]`. If zero or multiple → manual numbered menu.
- **Add-game flow uses tkinter's `askopenfilename`** with `root.withdraw()` to hide the Tk window and `root.attributes("-topmost", True)` to raise the dialog. Returns `""` on cancel.

### Schema changes

- `~/.wgo/profiles.json` — single JSON object: `{"games": [GameProfile, ...], "version": 1}`. Each `GameProfile` has: `name` (str), `exe_path` (str), `target_fps` (int or null), `target_monitor` (str: "built-in" / "external" / "ultrawide"), `power_plan` (str: GUID or null), `nvidia_settings` (dict of setting_id → value), `gpu_assignment` (str: "dgpu" / "igpu" / "auto"), `frame_cap` (int or null), `frame_cap_method` (str: "rtss" / "nvidia" / "ingame"), `game_config_tweaks` (list of dicts).
- `~/.wgo/last_apply_snapshot.json` — `{"timestamp": iso8601, "game": str, "changes": [{type, key, before, after}, ...]}`.

### API contracts

- `wgo.cli.main(argv: list[str] | None = None) -> int` — entry point. Returns exit code. Used by both the console_scripts launcher and `python -m wgo`.
- `wgo.profiles.GameProfile` — frozen dataclass with the fields above.
- `wgo.diagnosis.engine.diagnose(...) -> list[Bottleneck]` — pure function. `Bottleneck` is a dataclass: `kind` (enum: cpu / thermal / power / vsync / wrong_gpu / background_hog), `severity` (str), `explanation` (str), `recommended_changes` (list).
- `wgo.optimization.apply.apply_optimizations(game_profile: GameProfile, confirm: bool = True) -> ApplyResult` — returns `ApplyResult(success, applied, skipped, snapshot_path)`.

## Testing Decisions

### What makes a good test here

Tests should verify **behavior through public interfaces**, not implementation details. A test that calls `wgo.diagnosis.engine.diagnose(...)` with a synthetic `SensorSnapshot` and asserts the returned `Bottleneck` list is correct is a good test — it doesn't care how the diagnosis works internally. A test that mocks `nvmlDeviceGetTemperature` is a bad test — it couples to NVML's API surface.

### Modules to be tested (priority order)

1. **`wgo.diagnosis.engine`** — Highest priority. Pure function over data. Test with synthetic snapshots covering: CPU bottleneck (GPU util < 70%, CPU thread saturated), thermal throttling (PROCHOT flag set), power throttling (on battery + power plan = Balanced), wrong-GPU assignment (iGPU DLL loaded by game process), background hog (top consumer > 20% CPU).
2. **`wgo.profiles`** — JSON load/save round-trips, add/list/delete, malformed-file recovery.
3. **`wgo.detection`** — Hybrid algorithm: one match → auto-select, zero matches → None, multiple matches → None (caller shows menu). Use synthetic process lists.
4. **`wgo.config`** — Snapshot save/load, log file creation, directory bootstrap on first run.
5. **`wgo.system.power`** — `powercfg /getactivescheme` output parsing (use real captured output as fixture). Plan-switch command construction.
6. **`wgo.framecap.rtss`** — INI file generation (correct keys, correct section, correct filename). Use a temp dir, not the real RTSS folder.
7. **`wgo.cli`** — Subcommand dispatch, no-args menu invocation, exit codes.
8. **`wgo.optimization.apply`** — With all adapters mocked at the adapter boundary (e.g. monkeypatch `wgo.gpu.nvapi.write_drs_setting`), verify the orchestration: snapshot captured, each setting iterated, confirm prompt respected, revert restores state.

### Prior art

No existing tests in this repo (greenfield). Conventions to establish: tests live in `tests/` at root, mirror `src/wgo/` structure. Use `pytest` fixtures in `conftest.py` for shared synthetic data (e.g. `sample_sensor_snapshot`, `sample_game_profile`, `fake_running_processes`). Integration tests (real hardware) go in `tests/integration/` and are auto-skipped unless `WGO_RUN_INTEGRATION=1`.

## Out of Scope

- **GPU overclocking / undervolting** — MSI Afterburner handles this; the tool doesn't touch voltage curves. (Future scope: a `wgo undervolt` command could call Afterburner's profile system.)
- **Automatic profile switching via tray daemon** — The tool is on-demand only. Auto-detection of game launch for auto-apply is a future enhancement.
- **GUI** — No GUI. CLI only.
- **Multi-machine support** — The tool is hard-coded to this one laptop. No hardware abstraction layer for other machines.
- **Linux / macOS support** — Windows-only. The telemetry and NVIDIA paths don't exist on other OSes.
- **Game library auto-discovery from Steam/Epic** — The user picks the exe manually via the file picker. No integration with Steam Web API or Epic's catalog.
- **Per-game save data backup** — Out of scope; the tool only touches settings, not saves.
- **Network multiplayer ping optimization** — Out of scope; the tool doesn't touch network settings.
- **Distribution as a single .exe** — `pip install -e .` is the install path. PyInstaller bundling is a future nice-to-have, not a launch requirement.
- **Hone interop** — We detect Hone and warn if it's running, but we don't integrate with it or import its profiles.

## Further Notes

- The tool is built TDD-first (see `/tdd` skill). The first slice (ADR-tracer-bullet) is `wgo profile` — it exercises the full vertical: CLI dispatch → system probe → formatted output. Subsequent slices add diagnosis, profiles, detection, apply, revert, NVIDIA integration, RTSS integration, and onboarding.
- All context artifacts live under `CONTEXT/` per the user's instruction: `CONTEXT/CONTEXT.md` (glossary), `CONTEXT/adr/`, `CONTEXT/prd/`, `CONTEXT/issues/`, `CONTEXT/sessions/`, `CONTEXT/handoff/`.
- The repo is at https://github.com/VrajGupta/windows-games-optimizer (private).
- Push-on-task-complete is active — every completed todo commits and pushes to origin/main.
