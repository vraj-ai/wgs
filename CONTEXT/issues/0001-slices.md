# Issues: Windows Games Optimizer

Tracer-bullet (vertical) slices for the PRD at `CONTEXT/prd/0001-windows-games-optimizer.md`. Each slice cuts through every layer end-to-end and is demoable on its own. Slices are published to the GitHub issue tracker at https://github.com/VrajGupta/windows-games-optimizer/issues in dependency order.

## Slice summary

| # | Title | Type | Blocked by |
|---|---|---|---|
| 1 | Project skeleton + `wgo --version` | AFK | — |
| 2 | `wgo profile` reads battery, power plan, and top processes | AFK | 1 |
| 3 | `wgo add-game` + `wgo list` per-game profiles | AFK | 1 |
| 4 | `wgo diagnose` CPU bottleneck detection | AFK | 2, 3 |
| 5 | `wgo detect` hybrid game detection from running processes | AFK | 3 |
| 6 | `wgo profile` adds NVIDIA GPU telemetry via NVML | AFK | 2 |
| 7 | `wgo profile` adds HWiNFO TCP sensors (thermal + throttling flags) | AFK | 2 |
| 8 | `wgo apply` + `wgo revert` with before-snapshot (power plan only) | AFK | 3 |
| 9 | `wgo apply` writes NVIDIA DRS settings + RTSS frame cap | AFK | 8 |
| 10 | `wgo setup` onboarding checker | AFK | 6, 7 |
| 11 | Interactive menu default mode | AFK | 2, 3 |

## Slice details

### Slice 1 — Project skeleton + `wgo --version`

- **Type**: AFK
- **Blocked by**: None — can start immediately
- **User stories**: 33, 34, 40

#### What to build

Set up the Python project: `pyproject.toml` with hatchling backend, `src/wgo/` layout, `__init__.py` with `__version__`, `cli.py` with `main(argv)` that wires up argparse, `__main__.py` for `python -m wgo`. The `wgo` console_scripts entry point must work after `pip install -e .[dev]`. `wgo --version` prints the version. `wgo --help` prints usage. `pytest` runs with zero tests passing. `ruff check .` is clean. `mypy src/wgo` is clean.

This is a thin slice but it proves the whole toolchain: install → entry point → test runner → linter → type checker.

#### Acceptance criteria

- [ ] `pip install -e ".[dev]"` succeeds on Python 3.11+
- [ ] `wgo --version` prints `wgo 0.1.0`
- [ ] `wgo --help` prints usage with subcommand list
- [ ] `python -m wgo --version` works as a fallback
- [ ] `pytest` runs (can be 0 tests) and exits 0
- [ ] `ruff check .` exits 0
- [ ] `mypy src/wgo` exits 0
- [ ] `CONTEXT/` directory structure preserved (no context files at repo root)
- [ ] GitHub repo `VrajGupta/windows-games-optimizer` is the origin remote

#### Blocked by

None — can start immediately.

---

### Slice 2 — `wgo profile` reads battery, power plan, and top processes

- **Type**: AFK
- **Blocked by**: 1
- **User stories**: 3, 6, 41

#### What to build

The `wgo profile` subcommand. It reads: AC vs battery state (psutil), active Windows power plan GUID + friendly name (parse `powercfg /getactivescheme` output), and top 5 CPU + top 5 RAM consumers (psutil). It prints a formatted report. No elevation required (read-only). No NVIDIA or HWiNFO yet — those come in slices 6 and 7.

Modules to build: `wgo/system/power.py` (battery + power plan), `wgo/system/processes.py` (top consumers), and a `wgo/profile.py` handler that orchestrates them and formats output. Use dataclasses (`BatteryState`, `PowerPlan`, `ProcessInfo`) for return values so tests are easy.

Each line of output should explain WHY it matters, e.g. `Power plan: Balanced (GUID ...) — High Performance or Ultimate Performance reduces CPU power throttling in games.`

#### Acceptance criteria

- [ ] `wgo profile` runs without elevation
- [ ] Output includes: AC vs battery, charge %, active power plan (GUID + name), top 5 CPU consumers, top 5 RAM consumers
- [ ] Each section has a one-line "why this matters" hint
- [ ] `wgo profile` exits 0 on a healthy system
- [ ] `wgo profile` exits non-zero with a clear error if `powercfg` is missing
- [ ] Unit tests for `powercfg` output parsing (use real captured output as fixture) — covers Balanced / High Performance / Ultimate Performance / custom plan names
- [ ] Unit tests for top-consumer logic with synthetic process list
- [ ] No real hardware touched in tests (mock psutil at the adapter boundary)

#### Blocked by

- Slice 1

---

### Slice 3 — `wgo add-game` + `wgo list` per-game profiles

- **Type**: AFK
- **Blocked by**: 1
- **User stories**: 8, 9, 10, 11, 22, 23, 24

#### What to build

The profile authoring flow. `wgo add-game` prompts for a friendly name, opens a native Windows file picker (tkinter `askopenfilename` with hidden root, `.exe` filter, topmost), validates the picked path exists, and appends a new `GameProfile` to `~/.wgo/profiles.json`. `wgo list` prints all saved profiles. `wgo delete <name>` removes one. `~/.wgo/` is created on first run if missing. No elevation.

`GameProfile` dataclass: `name`, `exe_path`, `target_fps` (nullable), `target_monitor` (str), `power_plan` (GUID or null), `nvidia_settings` (dict), `gpu_assignment` (str), `frame_cap` (nullable), `frame_cap_method` (str), `game_config_tweaks` (list).

Default values for new profiles: `target_fps=None`, `target_monitor="built-in"`, `power_plan=None`, `nvidia_settings={}`, `gpu_assignment="dgpu"`, `frame_cap=None`, `frame_cap_method="rtss"`, `game_config_tweaks=[]`. The user can edit `profiles.json` by hand or via future `wgo edit` command (out of scope for this slice).

#### Acceptance criteria

- [ ] `wgo add-game` opens a native Windows file picker filtered to `.exe`
- [ ] Picking a file and entering a name results in a new entry in `~/.wgo/profiles.json`
- [ ] Canceling the picker returns to the prompt without writing
- [ ] `wgo list` prints each profile's name, exe path, target fps, target monitor
- [ ] `wgo list` exits 0 with "No profiles yet" message when file is empty/missing
- [ ] `wgo delete <name>` removes the matching profile and exits 0; exits non-zero if not found
- [ ] `~/.wgo/` directory and `profiles.json` created on first run
- [ ] `profiles.json` is human-readable (indented) and survives a round-trip
- [ ] Malformed `profiles.json` is detected with a clear error (not a stack trace)
- [ ] `wgo add-game` runs without elevation (writes to `~/.wgo/` only)
- [ ] Unit tests for `profiles.py` (add/list/delete, round-trip, malformed-file recovery)
- [ ] File picker is mocked in tests (don't actually open a GUI)

#### Blocked by

- Slice 1

---

### Slice 4 — `wgo diagnose` CPU bottleneck detection

- **Type**: AFK
- **Blocked by**: 2, 3
- **User stories**: 14, 15, 16, 41

#### What to build

The diagnosis engine. `wgo diagnose <game>` runs the engine for that game. The engine takes a `SensorSnapshot` (GPU util %, GPU power W, top CPU thread %, PROCHOT flag, BDPROCHOT flag, on-battery bool, active power plan, top background consumer) and returns a list of `Bottleneck` findings, each with: `kind` (cpu / thermal / power / vsync / wrong_gpu / background_hog), `severity` (info / warning / critical), `explanation` (str — why this was flagged), `recommended_changes` (list of strings).

For this slice, the engine only detects **CPU bottleneck** and **background hog**. The sensor snapshot is built from the slice-2 `wgo profile` data plus psutil top-consumers. No GPU telemetry yet (slice 6) and no thermal flags (slice 7) — those findings are deferred.

Diagnosis rules for this slice:
- **CPU bottleneck**: top CPU thread > 90% AND GPU util < 70% (once slice 6 lands). For now: top CPU thread > 90% on its own is a soft indicator. Explanation: "The CPU thread feeding the GPU is saturated; the GPU is starving."
- **Background hog**: any non-game process > 20% CPU. Explanation: "`<process>` is using `<n>`% CPU — close it or set its priority to Below Normal."

`wgo diagnose <game>` requires the game to be registered (slice 3) but does not require it to be running — it can run against any registered profile. If the game isn't running, it warns and falls back to general system diagnosis.

#### Acceptance criteria

- [ ] `wgo diagnose fortnite` runs (game must be registered first via `wgo add-game`)
- [ ] Output lists 0 or more `Bottleneck` findings, each with kind/severity/explanation/recommended_changes
- [ ] CPU bottleneck detection: synthetic snapshot with top thread 95% + GPU util 50% → flagged
- [ ] Background hog detection: synthetic snapshot with `EpicGamesLauncher.exe` at 30% CPU → flagged
- [ ] Each finding includes a human-readable explanation of WHY
- [ ] `wgo diagnose` runs without elevation
- [ ] Unit tests for `diagnosis/engine.py` use synthetic `SensorSnapshot` dataclasses — no real hardware
- [ ] Tests cover: clean system (no findings), CPU bottleneck, background hog, combined findings
- [ ] `Bottleneck` is a frozen dataclass; `diagnose()` is a pure function

#### Blocked by

- Slice 2 (needs `wgo profile` data)
- Slice 3 (needs `GameProfile` for the `<game>` argument)

---

### Slice 5 — `wgo detect` hybrid game detection

- **Type**: AFK
- **Blocked by**: 3
- **User stories**: 12, 13

#### What to build

The detection module. `wgo detect` enumerates running processes via psutil, compares each process's `exe` path against stored `GameProfile.exe_path` values, and reports the match. If exactly one match → prints "Detected: `<name>` (`<exe>`, PID `<pid>`) — correct? [Y/n]". If zero matches → prints "No registered game is currently running." and exits with a hint. If multiple matches → prints a numbered menu of the matches and asks the user to pick.

This is a standalone subcommand for now (useful for debugging) but is also designed to be called from `wgo diagnose` and `wgo apply` in later slices.

#### Acceptance criteria

- [ ] `wgo detect` with no registered game running prints "No registered game is currently running"
- [ ] `wgo detect` with exactly one registered game running auto-selects it (with [Y/n] confirm)
- [ ] `wgo detect` with multiple registered games running shows a numbered menu
- [ ] Detection is by full path match (not just exe name) — two games with the same exe name don't false-positive
- [ ] Detection handles psutil `AccessDenied` / `NoSuchProcess` gracefully (skip the process, don't crash)
- [ ] `wgo detect` runs without elevation
- [ ] Unit tests for `detection.py` with synthetic process lists (mock `psutil.process_iter`)
- [ ] Tests cover: zero matches, one match, multiple matches, matched process died between enumeration and confirm

#### Blocked by

- Slice 3 (needs `GameProfile` list to match against)

---

### Slice 6 — `wgo profile` adds NVIDIA GPU telemetry via NVML

- **Type**: AFK
- **Blocked by**: 2
- **User stories**: 5

#### What to build

Add a `wgo/gpu/nvml.py` module that wraps `nvidia-ml-py` (pynvml). `get_gpu_state()` returns a `GpuState` dataclass: `utilization_pct`, `temperature_c`, `power_w`, `power_limit_w`, `clock_mhz`, `memory_clock_mhz`, `vram_used_mb`, `vram_total_mb`, `pstate`. NVML lifecycle (`nvmlInit` / `nvmlShutdown`) is encapsulated — callers never see it.

`wgo profile` now includes a GPU section in its output, with the WHY hint: "GPU utilization < 70% with high CPU usage suggests a CPU bottleneck. GPU power near the limit with low utilization suggests thermal or power throttling."

Degrade gracefully if no NVIDIA driver is present: `GpuState.unavailable()` returns a sentinel, and the profile output prints "GPU telemetry unavailable — is the NVIDIA driver installed?" instead of crashing.

#### Acceptance criteria

- [ ] `wgo profile` output now includes GPU utilization, temp, power draw, clocks, VRAM
- [ ] Each GPU metric has a one-line "why this matters" hint
- [ ] `wgo profile` exits 0 (with a warning) if no NVIDIA driver is installed
- [ ] NVML init/shutdown is encapsulated in `nvml.py` — no `nvmlInit` calls outside that module
- [ ] Unit tests mock `pynvml` at the module boundary — no real NVML calls
- [ ] Tests cover: healthy GPU state, NVML library missing, NVML init failure, no NVIDIA GPU
- [ ] `GpuState` is a frozen dataclass

#### Blocked by

- Slice 2 (extends `wgo profile`)

---

### Slice 7 — `wgo profile` adds HWiNFO TCP sensors (thermal + throttling flags)

- **Type**: AFK
- **Blocked by**: 2
- **User stories**: 4

#### What to build

Add a `wgo/sensors/hwinfo.py` module implementing the HWiNFO TCP "Remote Sensor" client. Connect to `127.0.0.1:27007`, send `CRWH\x01` + 128-byte handshake, parse the `RRWH\x01` + `PRWH\x01` response, then poll with `CRWH\x02`. Return sensor readings keyed by `(SensorId, ReadingId)` with `LabelOrig` as the human label. Port the `mkullber/HWiNFO-RTSS/HWiNFO.py` (2019, MIT) protocol implementation as the starting point.

Expose `read_sensors() -> SensorSnapshot` returning the throttling-relevant subset: CPU per-core clocks, CPU package power, CPU temperature, PROCHOT flag, BDPROCHOT flag, THERMAL_STATUS_2, GPU temp, GPU power, VRM/motherboard temps. The snapshot is a frozen dataclass.

`wgo profile` now includes a "Thermals & Throttling" section with each sensor and a hint: "PROCHOT = 1 means the CPU is requesting throttling due to thermal limit. BDPROCHOT = 1 means an external sensor (often VRM) is forcing CPU throttling."

Degrade gracefully if HWiNFO isn't running or Remote Sensor isn't enabled: print "HWiNFO Remote Sensor not reachable on port 27007 — run `wgo setup` for guidance."

#### Acceptance criteria

- [ ] `wgo profile` output includes CPU temp, per-core clocks, package power, and the three throttling flags
- [ ] Each thermal metric has a "why this matters" hint
- [ ] `wgo profile` exits 0 (with a warning) if HWiNFO isn't running
- [ ] TCP connection failure has a 2-second timeout (doesn't hang)
- [ ] Unit tests for the protocol parser use captured byte fixtures (real handshake bytes as test data)
- [ ] Tests cover: healthy sensor stream, malformed payload, connection refused, timeout
- [ ] `SensorSnapshot` is a frozen dataclass
- [ ] No real network calls in tests

#### Blocked by

- Slice 2 (extends `wgo profile`)

---

### Slice 8 — `wgo apply` + `wgo revert` with before-snapshot (power plan only)

- **Type**: AFK
- **Blocked by**: 3
- **User stories**: 17, 18, 19, 20, 29, 41

#### What to build

The apply/revert orchestration with a single optimization type (power plan) to prove the flow end-to-end. `wgo apply <game>` reads the game's profile, captures a before-snapshot of the current power plan GUID to `~/.wgo/last_apply_snapshot.json`, displays the planned change ("Switch power plan from Balanced to Ultimate Performance — reduces CPU power throttling in games"), asks `[y/N]` to confirm, runs `powercfg /setactive <guid>`, prints confirmation.

`wgo revert` reads `last_apply_snapshot.json` and restores the saved power plan. Prints "Reverted: power plan → Balanced."

This slice introduces the elevation pattern: `wgo apply` and `wgo revert` call `ensure_elevated()` (from `wgo/elevation.py`), which re-launches via `ShellExecuteW` "runas" if not admin and exits the parent. Read-only commands never elevate.

#### Acceptance criteria

- [ ] `wgo apply fortnite` captures the current power plan GUID before any change
- [ ] Before-snapshot is saved to `~/.wgo/last_apply_snapshot.json`
- [ ] Planned change is displayed with a WHY explanation before the confirm prompt
- [ ] Confirm prompt accepts `y` / `yes` / `Y` / Enter-to-skip (anything else aborts)
- [ ] `powercfg /setactive <guid>` is invoked and the change is verified by re-reading the active plan
- [ ] `wgo revert` restores the saved power plan
- [ ] `wgo revert` exits non-zero if no snapshot exists
- [ ] `wgo apply` and `wgo revert` trigger UAC if not already elevated
- [ ] Read-only commands (`profile`, `diagnose`, `list`) never trigger UAC
- [ ] `wgo apply --dry-run` shows planned changes without applying
- [ ] Unit tests for snapshot save/load, dry-run, and the confirm prompt
- [ ] Unit tests for elevation decision logic (mock `IsUserAnAdmin` and `ShellExecuteW`)

#### Blocked by

- Slice 3 (needs `GameProfile`)

---

### Slice 9 — `wgo apply` writes NVIDIA DRS settings + RTSS frame cap

- **Type**: AFK
- **Blocked by**: 8
- **User stories**: 17, 18, 22, 23, 24, 25, 26, 27, 28, 41

#### What to build

Extend `wgo apply` to also write NVIDIA DRS settings (Power Management Mode, VSync, Max Frame Rate, Preferred GPU) via the `wgo/gpu/nvapi.py` module (pythonnet bridge to `NvAPIWrapper.Net.dll`), and RTSS frame cap via `wgo/framecap/rtss.py` (INI file writes). Also write the Windows `UserGpuPreferences` registry value for the per-app GPU preference.

Each setting change is captured in the before-snapshot (old value + new value), so `wgo revert` restores NVIDIA DRS settings, RTSS profile, and the registry value too. RTSS profile writes target `C:\Program Files (x86)\RivaTuner Statistics Server\Profiles\<exename>.rtss` and require admin.

`wgo apply` now iterates: power plan → NVIDIA DRS settings → Windows registry GPU preference → RTSS frame cap. Each step captures its before-value, displays the planned change with a WHY explanation, confirms, applies, and appends to the snapshot.

If `NvAPIWrapper.Net.dll` is missing or the NVIDIA driver is absent, the NVIDIA steps are skipped with a warning (not a crash). If RTSS isn't installed, the frame cap step falls back to NVIDIA Max Frame Rate (DRS setting `0x10835002`).

#### Acceptance criteria

- [ ] `wgo apply fortnite` now also sets Power Management Mode = Prefer Maximum Performance (DRS `0x1057EB71`)
- [ ] `wgo apply fortnite` writes the Windows `UserGpuPreferences` registry value for the Fortnite exe
- [ ] `wgo apply hollowknight` writes an RTSS `.rtss` profile with `FramerateLimit=<refresh>` and `LimitFramerate=1`
- [ ] `wgo apply` falls back to NVIDIA Max Frame Rate if RTSS profile write fails or RTSS isn't installed
- [ ] Each NVIDIA/registry/RTSS change is captured in the before-snapshot with old + new value
- [ ] `wgo revert` restores all four setting types (power plan, DRS, registry, RTSS)
- [ ] `wgo apply` degrades gracefully if NvAPIWrapper or the driver is missing (warning, not crash)
- [ ] The pythonnet bridge is loaded lazily (only when a DRS write is needed) so `wgo profile` doesn't require .NET
- [ ] Unit tests for the RTSS INI writer (use temp dir, not the real RTSS folder)
- [ ] Unit tests for the registry writer (mock `winreg` at the adapter boundary)
- [ ] Unit tests for the apply orchestration with all adapters mocked — verify ordering, snapshot, confirm, revert

#### Blocked by

- Slice 8 (needs the apply/revert/snapshot flow)

---

### Slice 10 — `wgo setup` onboarding checker

- **Type**: AFK
- **Blocked by**: 6, 7
- **User stories**: 38, 39

#### What to build

`wgo setup` runs a dependency check and prints a report: HWiNFO running? Remote Sensor enabled on 27007? NVIDIA driver present? RTSS installed? `~/.wgo/` created? `profiles.json` present? Each check is a green ✓ or red ✗ with a one-line fix hint. If all green, prints "All dependencies satisfied — ready to optimize."

The HWiNFO Remote Sensor check attempts a TCP connect to 127.0.0.1:27007 with a 1-second timeout. If it fails, the fix hint is: "Open HWiNFO → Settings → Remote Sensor → enable, port 27007."

This is the onboarding command new users (or future-you after a reinstall) run first.

#### Acceptance criteria

- [ ] `wgo setup` checks: HWiNFO process running, Remote Sensor TCP port 27007 reachable, NVIDIA driver present, RTSS installed (Profiles dir exists), `~/.wgo/` exists, `profiles.json` exists
- [ ] Each check prints ✓ (green) or ✗ (red) with a one-line fix hint
- [ ] `wgo setup` exits 0 if all checks pass, non-zero if any fail
- [ ] `wgo setup` runs without elevation
- [ ] Unit tests for each check with mocked dependencies

#### Blocked by

- Slice 6 (needs NVML check)
- Slice 7 (needs HWiNFO TCP check)

---

### Slice 11 — Interactive menu default mode

- **Type**: AFK
- **Blocked by**: 2, 3
- **User stories**: 1, 2

#### What to build

When `wgo` is run with no arguments, show a numbered menu:

```
Windows Games Optimizer — what do you want to do?
  1. Profile this system now         (wgo profile)
  2. Diagnose a running game         (wgo diagnose <game>)
  3. Apply optimizations for a game   (wgo apply <game>)
  4. Revert last apply               (wgo revert)
  5. Add a new game                  (wgo add-game)
  6. List saved games                (wgo list)
  7. Delete a saved game             (wgo delete <name>)
  8. Detect running game             (wgo detect)
  9. Setup / dependency check        (wgo setup)
  10. Exit
>
```

Each menu item dispatches to the same handler as the subcommand. After each action completes, the menu re-prints with a hint: "Next time, you can run `wgo profile` to skip this menu."

This is a thin shell over the existing subcommand handlers — no new business logic.

#### Acceptance criteria

- [ ] `wgo` with no args shows the numbered menu
- [ ] Picking a number runs the corresponding subcommand handler
- [ ] After the action completes, control returns to the menu (not exit)
- [ ] "Exit" option (10) exits with code 0
- [ ] Invalid input (non-number, out of range) re-prompts
- [ ] Each menu item prints the equivalent subcommand as a hint
- [ ] Subcommands (`wgo profile` etc.) still work directly and bypass the menu
- [ ] Unit tests for the menu loop with mocked stdin

#### Blocked by

- Slice 2 (profile)
- Slice 3 (add-game, list, delete)
