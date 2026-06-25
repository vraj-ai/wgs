# ADR 0003: NVIDIA settings via NvAPIWrapper + pythonnet

- **Status**: Accepted
- **Date**: 2026-06-26
- **Tags**: nvidia, dependencies, settings

## Context

The optimizer must read AND write NVIDIA Control Panel settings: Power Management Mode, VSync, Max Frame Rate, Preferred GPU, Texture Filtering. These live in NVIDIA's Driver Settings Registry (DRS), accessible only via NVAPI (`nvapi64.dll`) — not NVML, not the registry, not WMI. Python cannot call NVAPI directly.

## Decision

**Bridge to `NvAPIWrapper.Net.dll` via `pythonnet`** (clr module). Ship the DLL as package data under `src/wgo/native/`. Load it with a path-based `clr.AddReference(absolute_path)` so editable installs work without the GAC.

## Alternatives considered

- **NVIDIA Profile Inspector subprocess** — Generate `.nip` XML files and shell out to `nvidiaProfileInspector.exe -silentImport`. Works without pythonnet. But: requires shipping Profile Inspector separately, no read path (only export-then-parse), slower, harder to test, adds a binary dependency outside pip.
- **ctypes against nvapi64.dll directly** — Technically possible. But NVAPI's C API is undocumented surface area; function ordinals change across driver versions; the maintenance burden is enormous. NvAPIWrapper already wraps this safely.
- **nvidia-ml-py (pynvml)** — Wrong API. NVML is telemetry-only; it cannot read or write DRS settings. Eliminated early.

## Consequences

- Positive: Full programmatic read/write of every NVCP setting. NvAPIWrapper is MIT-licensed, 375★, actively maintained (targeting NVAPI R410). pythonnet is a standard wheel. In-process, no subprocess.
- Negative: `pythonnet` requires .NET Framework 4.7.2+ runtime (standard on Win10 1903+/Win11). Adds a CLR-hosting step to startup. If NvAPIWrapper breaks on a future driver, we fall back to NVIDIA Profile Inspector as documented in this ADR's context.
- Neutral: We bundle `NvAPIWrapper.Net.dll` (MIT) but NOT `nvapi64.dll` (NVIDIA proprietary, ships with the driver). The tool degrades gracefully if no NVIDIA driver is present — non-GPU subcommands still work.
