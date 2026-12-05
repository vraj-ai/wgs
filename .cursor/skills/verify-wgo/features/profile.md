# System profile

`wgo profile` prints a read-only snapshot of this machine: power source and battery, active power plan, top 5 CPU and RAM consumers, GPU telemetry from NVML, and thermals from the HWiNFO Remote Sensor. Each section comes with a "why this matters" hint.

## Sub-features

- `profile` shows every section header and exits 0.
- `profile-hw-gpu` records the GPU line (`GPU: <name>` or `GPU: unavailable`).

## How to get to it (user POV)

- `wgo profile`.
- Menu item 1 (`Profile this system now`), which uses a shorter in-menu formatter.

## Driving it with verify-wgo.ps1

Preconditions:

- None beyond the baseline. Nothing is written.

- **Report.** Step `profile` runs `wgo profile`. Exit 0, plus `Power plan:`, `Top 5 CPU consumers`, `Top 5 RAM consumers`, a line starting `GPU`, and `Thermals & Throttling`.
- **Hardware row.** The GPU line is recorded as HARDWARE INFO. On this laptop the expected GPU is `NVIDIA GeForce RTX 3070 Laptop GPU`.

## Gotchas

- The values (CPU %, the process list, the battery) change every run. Assert on headers only.
- When HWiNFO is closed, the thermals section reads "HWiNFO Remote Sensor not reachable on port 27007". That is correct degraded output, not a failure.
- The menu's profile output differs from the subcommand's (no hints). The journey drives only the subcommand.
