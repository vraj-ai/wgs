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

- **Profile (system)** — A snapshot of system state at a moment in time (AC/battery, power plan, NVIDIA settings, GPU assignments, temps, background hogs).
- **Profile (per-game)** — A saved configuration for a specific game: target fps, target monitor, power plan, NVIDIA settings, GPU assignment, frame cap, game-config tweaks.
- **Diagnosis** — The act of identifying which bottleneck (CPU, thermal, power, VSync, wrong-GPU, background-hog) explains low GPU usage for a given game.
- **Optimization** — Applying a set of changes (or producing a recommendation) to move a game toward its target.
- **Confirm step** — Any change classed as risky or irreversible is shown to the user and requires explicit confirmation before applying.

## Monitors and frame pacing

- **Refresh rate** — How many times per second a monitor can show a new frame (e.g. 240 Hz, 300 Hz, 75 Hz).
- **Frame cap** — A limit on the fps a game is allowed to produce. Should be tied to the target monitor's refresh rate when the game exceeds it.
- **VSync** — Synchronizes frame delivery to the monitor's refresh. On a 300 Hz panel with a game hitting 250 fps uncapped, VSync or a frame cap can reduce tearing and wasted render work.
- **G-SYNC / FreeSync** — Variable refresh rate tech (if a monitor supports it) that matches the panel's refresh to the game's output, reducing tearing without the full cost of VSync.
