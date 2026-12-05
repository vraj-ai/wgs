# Context — Windows Games Optimizer

A personal tool to diagnose and fix game performance problems on a specific laptop (Alienware m15 R6, RTX 3070 Laptop, i9-11900H, 32 GB RAM). This file is a **glossary** — definitions of terms we use when talking about the tool and the system it manages. No implementation details here.

## Hardware terms

- **Laptop** — The Alienware m15 R6 being optimized. Single target machine.
- **dGPU** — Discrete GPU. On this laptop: NVIDIA RTX 3070 Laptop GPU.
- **iGPU** — Integrated GPU. On this laptop: Intel UHD Graphics (part of the i9-11900H).
- **MUX switch** — Hardware/firmware multiplexer that chooses which GPU drives the display directly. **MUXed (dGPU mode)** = dGPU drives panel directly. **MUXed-off (hybrid)** = dGPU renders to a framebuffer the iGPU copies to the panel (adds latency).
- **Built-in panel** — Laptop's built-in 240 Hz display.
- **External monitor** — A 27" 1440p 300 Hz ASUS TUF VG27AQM5A on a VESA arm (planned).
- **Ultrawide** — A 1080p 75 Hz ultrawide (~32–34") also in use.

## Software tools

- **NVIDIA App** — NVIDIA's newer unified app (replaces GeForce Experience). Used for driver updates and some game settings.
- **NVIDIA Control Panel** — NVIDIA's classic 3D settings UI (power management mode, preferred GPU, VSync, etc.). A separate program from the NVIDIA App despite the similar name.
- **MSI Afterburner** — GPU overclocking/monitoring tool. Provides GPU clocks, utilization, temp, VRAM. Has its own overlay but RTSS is preferred. Free for personal use.
- **RTSS (RivaTuner Statistics Server)** — Frame-time/fps overlay and frame cap. Usually bundled with the MSI Afterburner installer but a separate program. The standard for in-game overlays on Windows.
- **HWiNFO64** — Free sensor monitoring tool. The only free tool that exposes thermal throttling flags (PROCHOT, BDPROCHOT, THERMAL_STATUS_2) and per-core CPU power draw. Feeds the RTSS overlay via a plugin.
- **Hone** — Commercial/freemium game optimization software. Prior art for what we're building; applies Windows/NVIDIA/game tweaks automatically. May conflict with this tool if both apply overlapping changes.
- **Chris Titus WinUtil / hellzerg Optimizer** — One-shot Windows debloat/tweak utilities. Run once, not persistent. Important to know if one was run because it may have changed default Windows behaviors we rely on.
- **Alienware Command Center** — Dell's bundled software for Alienware laptops. Manages RGB, power profiles, and some game library features. Often a resource hog; not needed for our purposes.

## Power and thermals

- **AC power** — Laptop plugged into the wall.
- **Battery power** — Laptop running on battery.
- **Power plan** — Windows power profile (e.g. Balanced, High Performance, Ultimate Performance, a custom plan).
- **NVIDIA Power Management Mode** — NVIDIA Control Panel setting. Prefer Maximum Performance / Optimal Power / Adaptive.
- **Thermal throttling** — CPU or GPU reducing clock speed to stay under a temperature limit.
- **Power throttling** — CPU or GPU reducing performance because of a power limit (common on battery, or when a laptop's total system power draw exceeds the adapter's limit).
- **CPU bottleneck** — Workload where the CPU can't feed frames to the GPU fast enough; GPU utilization sits below ~90% while CPU is saturated on a relevant thread.

## Games (first-class targets)

- **Fortnite** — Runs in Performance Mode (lowest settings). Target: max fps for the 300 Hz monitor. Currently drops to 30–40 fps from a ~100 fps baseline.
- **Forza Horizon 6** — Runs 40–60 fps at 20–70% GPU usage. Target: balanced (image quality vs fps). Suspected non-GPU bottleneck.
- **Hollow Knight** — Runs ~4000 fps uncapped. Target: cap at refresh rate to stop wasting GPU/CPU power.
- **Clicker / low-demand games** — Catch-all bucket. Target: don't care about fps, just don't waste resources.

## Tool concepts

- **Profile (system)** — A snapshot of system state at a moment in time: AC/battery, active power plan, NVIDIA DRS settings, per-process GPU assignment, CPU/GPU temps and clocks, throttling flags, top resource consumers.
- **Profile (per-game)** — A saved configuration for a specific game: friendly name, install path, game executable path (for detection), target fps, target monitor, power plan, NVIDIA settings, GPU assignment, frame cap, game-config tweaks.
- **Game executable** — The `.exe` file that is the actual game process when the game is running (not the launcher that wraps it). For Fortnite this is `FortniteClient-Win64-Shipping.exe`, not the Epic Games Launcher.
- **Install path** — The directory on disk containing the game executable.
- **Process path** — The full filesystem path of a running process's executable. Used for game detection: the tool enumerates running processes via psutil, gets each one's `exe` path, and compares against the install path + exe filename stored in per-game profiles.
- **Detection (hybrid)** — The algorithm that decides which game the user is currently playing: enumerate running processes, match process paths against stored profile paths. If exactly one match, use it (with a yes/no confirm). If zero or multiple matches, fall back to a manual selection menu.
- **Add-game flow** — The interactive process of registering a new game with the tool: user provides a friendly name, picks the game's `.exe` via a native Windows file picker (tkinter), tool stores the path in a new per-game profile in `~/.wgo/profiles.json`. No elevation required.
- **Diagnosis** — The act of identifying which bottleneck (CPU, thermal, power, VSync, wrong-GPU, background-hog) explains a **symptom** the user reports for a given game. Diagnosis is the tool's primary purpose; applying fixes is the optional follow-through. It runs against a **live sample** taken while the game is running.
- **Symptom** — A user's plain-language complaint about a game, the entry point to a diagnosis. Four canonical symptoms: **fps-low** (fps far below the expected baseline, e.g. Fortnite dropping 100→30), **stutter** (janky frame pacing / hitching / input lag despite an acceptable average fps), **wasted-power** (uncapped fps generating heat and fan noise for no benefit, e.g. Hollow Knight at 4000 fps), **gpu-underused** (dGPU sitting at 20–70% with no obvious reason, e.g. Forza). Each symptom tailors which bottleneck checks run and how findings are ranked.
- **Live sample** — A short window (a few seconds) during which the tool reads sensors repeatedly while the game runs, so transient symptoms (utilization dips, throttling, background spikes) are actually observed. Also resolves the cold-start `cpu_percent` reading of 0.
- **Diagnosis report** — A timestamped, human-readable record of one diagnosis run (symptom, observed sample, findings with WHY, recommended fixes), written to `~/.wgo/logs/`. The "diagnose file" the user keeps or shares.
- **Optimization** — Applying a set of changes (or producing a recommendation) to move a game toward its target. Split into **safe fixes** and **risky fixes**.
- **Safe fix** — A fully-reversible system change the tool may apply itself behind a confirm prompt, captured in the before-snapshot for `wgo revert`: power plan switch, RTSS frame cap, NVIDIA DRS settings (Power Management Mode, VSync, Max Frame Rate), and per-app GPU preference (NVIDIA DRS + Windows registry).
- **Risky fix** — A change the tool only **advises** on, never applies: CPU undervolt, fan cleaning / repaste, closing a background process, or editing a game's own in-game settings. Reported with a WHY and concrete steps for the user to do manually.
- **Confirm step** — Any change classed as risky or irreversible is shown to the user and requires explicit confirmation before applying.
- **Before-snapshot** — A saved copy of relevant system state (power plan GUID, NVIDIA DRS settings, registry keys) captured immediately before applying an optimization. Enables `wgo revert` to undo the last apply.
- **Revert** — Restores the system state saved in the before-snapshot. The safety net that makes the confirm step meaningful.

## Telemetry sources

- **NVML** (NVIDIA Management Library) — NVIDIA's compute-oriented telemetry API via `nvml.dll`. Read-only: GPU utilization, temperature, power draw, VRAM, clocks, P-state. Wrapped by the `nvidia-ml-py` Python package. Cannot read or write NVIDIA Control Panel (DRS) settings.
- **NVAPI** — NVIDIA's driver configuration API via `nvapi64.dll`. The backend behind NVIDIA Control Panel, NVIDIA App, and GeForce Experience. Reads and writes DRS (Driver Settings Registry) profiles: power management mode, VSync, Max Frame Rate, preferred GPU, texture filtering. Not directly Python-callable; bridged via pythonnet loading `NvAPIWrapper.Net.dll`.
- **HWiNFO TCP protocol** — HWiNFO's "Remote Sensor" binary TCP protocol on port 27007. Exposes all sensor data (CPU per-core clocks, package power, throttling flags PROCHOT/BDPROCHOT/THERMAL_STATUS_2, GPU temp/power, VRM temps) without the 12-hour trial limit of the Shared Memory feature. Enabled in HWiNFO Settings → Remote Sensor. The only free source of thermal throttling flags on this laptop.
- **psutil** — Python library for process, battery, and CPU frequency info. Covers: AC vs battery, running processes with exe paths, top CPU/RAM consumers, basic CPU freq.
- **Windows powercfg** — `powercfg /getactivescheme` reads the active power plan; `powercfg /setactive <GUID>` switches it. No admin required to switch the current user's scheme.
- **Windows registry (UserGpuPreferences)** — `HKCU\Software\Microsoft\DirectX\UserGpuPreferences` stores per-app GPU preference (Power Saving / High Performance). Readable and writable from Python via `winreg` without admin. Windows-level GPU assignment that can override NVIDIA DRS.
- **Loaded-module heuristic** — Inferring GPU assignment from the graphics drivers loaded by a process. On the Laptop, NVIDIA driver modules indicate the dGPU and Intel driver modules indicate the iGPU. A mixed, empty or unreadable driver list leaves the assignment unknown.

## NVIDIA settings

- **DRS profile** — A per-application profile in NVIDIA's Driver Settings Registry, keyed by executable filename. Stores settings like Power Management Mode, VSync, Max Frame Rate for that specific app. Read/written via NVAPI.
- **Power Management Mode** — NVIDIA DRS setting (`PreferredPerformanceState`, `0x1057EB71`). Values: Prefer Maximum Performance / Optimal Power / Adaptive. Controls whether the GPU can downclock when idle.
- **Preferred Graphics Processor** — Two competing systems: NVIDIA DRS Shim settings (per-app in DRS profile) AND Windows Graphics preference (registry `UserGpuPreferences`). Both must be set for reliable dGPU assignment on a hybrid laptop.
- **Max Frame Rate (NVIDIA)** — NVIDIA DRS setting (`0x10835002`, Frame Rate Limiter V3). Per-app. Hex value is plain FPS int (e.g. `0x78` = 120). Adds ~2 frames latency; RTSS is lower-latency but NVIDIA's works as fallback and for games that block RTSS injection.
- **VSync (NVIDIA)** — Two DRS settings: `VSyncMode` (`0xA879CF`) and `VSyncTearControl` (`0x5A375C`). On a G-SYNC/variable-refresh panel, typically set VSync off in NVCP and let VRR handle tearing.

## Frame cap mechanisms

- **RTSS profile file** — Plain-text INI file at `C:\Program Files (x86)\RivaTuner Statistics Server\Profiles\<game>.exe.cfg`. The `[Framerate]` section stores the cap in `Limit` and `LimitDenominator`. A zero limit disables the cap. RTSS must be restarted (or not running) when the file is written. Adds ~1 frame latency. The lowest-latency universal frame cap.
- **In-game config (Fortnite)** — `%LOCALAPPDATA%\FortniteGame\Saved\Config\WindowsClient\GameUserSettings.ini`, key `FrameRateLimit=` (float, `0` = unlimited). Editable while game is closed; cloud sync must be off or the file reverts.
- **In-game config (Hollow Knight)** — Unity PlayerPrefs binary blob at `%USERPROFILE%\AppData\LocalLow\Team Cherry\Hollow Knight\Preferences`. No native frame cap key; vsync is the only engine-level throttle. Use RTSS or NVIDIA Max Frame Rate instead.
- **In-game config (Forza Horizon 5/6)** — Binary Microsoft Connected Storage blob, not text-editable. Use RTSS or NVIDIA Max Frame Rate for the cap.

## CLI structure

- **wgo command** — The entry point. Run with no arguments → interactive menu. Run with a subcommand → that command directly. Maps to `wgo.cli:main` via pyproject.toml console_scripts.
- **Interactive menu** — Default mode when `wgo` is run without args. Numbered list of actions (profile, diagnose, apply, add-game, list, revert, exit). Each action explains WHY before doing anything risky.
- **Read-only commands** — `wgo profile`, `wgo diagnose`, `wgo list`, `wgo status`. Never trigger UAC.
- **Mutating commands** — `wgo apply`, `wgo revert`, `wgo set`. Trigger UAC elevation via `ShellExecuteW` with verb `runas`. The non-elevated parent process exits after relaunch; the elevated child re-reads profiles from `~/.wgo/profiles.json` (admin can read user files).
- **Add-game flow** — Non-elevated (writes only to `~/.wgo/profiles.json`). Uses tkinter's native Windows file picker to select the game's `.exe`.

## Config storage

- **Profiles file** — Single JSON file at `~/.wgo/profiles.json` (resolves to `C:\Users\<user>\.wgo\profiles.json`). Human-readable, editable by hand. Contains all per-game profiles.
- **Before-snapshot file** — `~/.wgo/last_apply_snapshot.json`. Captured before each `wgo apply`; consumed by `wgo revert`.
- **Session logs** — `~/.wgo/logs/` directory. Per-session diagnostic output.
- **Config dir** — `~/.wgo/`. Created on first run. User-owned, no elevation.

## Monitors and frame pacing

- **Refresh rate** — How many times per second a monitor can show a new frame (e.g. 240 Hz, 300 Hz, 75 Hz).
- **Frame cap** — A limit on the fps a game is allowed to produce. Should be tied to the target monitor's refresh rate when the game exceeds it.
- **VSync** — Synchronizes frame delivery to the monitor's refresh. On a 300 Hz panel with a game hitting 250 fps uncapped, VSync or a frame cap can reduce tearing and wasted render work.
- **G-SYNC / FreeSync** — Variable refresh rate tech (if a monitor supports it) that matches the panel's refresh to the game's output, reducing tearing without the full cost of VSync.
