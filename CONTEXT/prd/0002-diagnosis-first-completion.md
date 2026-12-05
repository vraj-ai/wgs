# PRD: Diagnosis-First Completion (`wgo` phase 2)

- **Status**: Ready for agent
- **Date**: 2026-06-26
- **Tracks**: ADR 0006 (diagnosis-first), builds on PRD 0001 and ADRs 0001–0005
- **Continues user stories**: 42–52 (PRD 0001 covered 1–41)

## Problem Statement

Slices 1–11 shipped: the `wgo` CLI installs, runs, and has 57 green tests. But "tests green" is not "it works on the laptop." Three gaps block real use:

1. **Diagnosis is thin and partly blind.** The engine only flags CPU / thermal / power / background-hog. It cannot detect wrong-GPU (the game rendering on the iGPU) or VSync / missing-frame-cap — the two causes most likely behind the user's actual complaints. And GPU telemetry returns "unavailable" because of a real adapter bug (see below), so the engine can't see GPU utilization at all.
2. **`apply` does almost nothing.** `apply_optimizations()` only switches the power plan. Slice 9's NVIDIA DRS and RTSS adapters were built and tested but never wired in, and `NvAPIWrapper.Net.dll` was never bundled, so DRS writes no-op.
3. **`wgo setup` reports false failures** from two code bugs mislabeled in the docs as environment problems.

This phase makes the tool actually diagnose and fix, reframed around how the user will really use it (ADR 0006): occasionally, to figure out *why* a game feels wrong, then auto-apply the safe fixes.

### Confirmed bugs (found during grilling, not env issues)

- **NVML adapter bug.** `wgo/gpu/nvml.py` calls `nvmlInit_v2()` / `nvmlDeviceGetCount_v2()` / `nvmlDeviceGetHandleByIndex_v2()`. In the installed `nvidia-ml-py` 13.610.43 those `_v2` names do not exist → `AttributeError`, swallowed by a broad `except Exception` → reported as "driver missing." The bare names work (verified live: util=42, RTX 3070 Laptop). This is **not** a Python 3.14 incompatibility.
- **RTSS path typo.** `wgo/setup.py` checks `C:\Program Files (x86)\RivaTutor Statistics Server\Profiles` — "RivaTu**t**or" should be "RivaTu**n**er". The check can never pass.

## Solution

A **symptom-driven, diagnosis-first** tool. The user picks a symptom, the tool takes a 10-second **live sample** while the game runs, returns ranked findings with WHY, saves a **diagnosis report** to `~/.wgo/logs/`, and offers to auto-apply the **safe fixes** (power plan, RTSS frame cap, NVIDIA DRS settings, per-app GPU preference) behind a confirm prompt and a before-snapshot for `wgo revert`. **Risky fixes** (undervolt, repaste, close-app, in-game settings) are advised only. Read-only diagnosis never triggers UAC; apply elevates once.

## User Stories

42. As the laptop owner, I want to start a diagnosis by picking my **symptom** (fps-low / stutter / wasted-power / gpu-underused) from the menu, so that I describe the problem in my own words.
43. As the laptop owner, I want diagnosis to take a **10-second live sample** while the game runs, so that transient issues (utilization dips, throttling, background spikes, stutter) are actually observed and `cpu_percent` isn't a cold-start zero.
44. As the laptop owner, I want diagnosis to detect whether the game is rendering on the **iGPU instead of the dGPU** (wrong-GPU), so that the most common hybrid-laptop fps killer is caught.
45. As the laptop owner, I want diagnosis to detect **VSync / missing-frame-cap** issues, so that wasted-power and tearing causes are flagged.
46. As the laptop owner, I want each diagnosis saved as a timestamped **diagnosis report** in `~/.wgo/logs/`, so that I can review or share it.
47. As the laptop owner, I want diagnosis to still run a **degraded static** pass when the game isn't running, so that I'm never at a dead end.
48. As the laptop owner, I want the tool to **auto-apply the safe fixes** (power plan, RTSS cap, NVIDIA Power Management Mode, GPU preference) with a confirm and a revert, so that the easy wins happen without manual fiddling.
49. As the laptop owner, I want the tool to **only advise** (never apply) the risky fixes (undervolt, repaste, close app, change in-game settings), so that it never does something it can't cleanly undo.
50. As the laptop owner, I want `wgo revert` to restore **all four** safe-fix setting types, so that any auto-apply is fully undoable.
51. As the laptop owner, I want `wgo setup` to correctly detect my **NVIDIA driver and RTSS install**, so that onboarding doesn't show false failures.
52. As the laptop owner, I want NVIDIA DRS writes to **actually work** (`NvAPIWrapper.Net.dll` bundled), so that the GPU-side safe fixes apply.

## Invariants (acceptance constraints)

These are non-negotiable. Every issue that touches one restates it; part2's red-team targets them.

### Performance budgets
- **INV-LATENCY-1**: read-only `wgo profile` and `wgo setup` return in **≤ 5 s** even with every optional dependency (HWiNFO, NVML, NvAPIWrapper, RTSS) unavailable. Each probe is individually time-bounded.
- **INV-LATENCY-2**: HWiNFO TCP connect timeout is **2 s** (already implemented); NVML init+read is budgeted **≤ 1 s**.
- **INV-SAMPLE-1**: a diagnosis takes a **10-second** live sample while the game runs, then returns within the sample window + **≤ 3 s** of processing.

### Failure modes (degrade, never crash)
- **INV-FAIL-NVML**: NVIDIA driver/NVML missing → skip GPU findings, the report states GPU telemetry is unavailable, all other findings still produced.
- **INV-FAIL-HWINFO**: Remote Sensor unreachable → skip thermal/throttling findings, advise enabling it. Thermal diagnosis is optional, not required.
- **INV-FAIL-NVAPI**: `NvAPIWrapper.Net.dll`/driver missing → skip DRS apply steps; frame-cap apply falls back to NVIDIA Max Frame Rate; if that is also unavailable, advise the manual change. No crash.
- **INV-FAIL-RTSS**: RTSS missing → frame-cap apply falls back to NVIDIA Max Frame Rate.
- **INV-FAIL-NOGAME**: target game not running → run the degraded static diagnosis (US 47), never refuse outright.

### Security / permission boundaries (ADR 0005)
- **INV-SEC-1**: every read-only command (`profile`, `diagnose`, `list`, `detect`, `setup`) **never triggers UAC**.
- **INV-SEC-2**: `apply`/`revert` elevate **once** via `ShellExecuteW runas` for the whole batch; the elevated child re-reads profiles from disk.
- **INV-SEC-3**: the before-snapshot is captured and persisted **before the first mutating call**. (Testable: interrupt apply mid-batch — revert still restores what was changed.)
- **INV-SEC-4**: apply's blast radius is exactly the four safe-fix types (active power plan, the DRS profile for the game's exe, `HKCU\Software\Microsoft\DirectX\UserGpuPreferences`, the game's RTSS `.exe.cfg` file). Nothing system-wide beyond the active power plan; no registry writes outside `HKCU`.

## Implementation Decisions

### Bugfixes (do first — they unblock diagnosis)
- **`wgo.gpu.nvml`**: use the bare NVML names (`nvmlInit`, `nvmlDeviceGetCount`, `nvmlDeviceGetHandleByIndex`); narrow the `except Exception` so a real driver-missing case is distinguished from a code bug (let `AttributeError` surface in dev, catch `NVMLError`/`ImportError`).
- **`wgo.setup`**: fix the `RivaTuner` path typo; correct the same typo in handoff/phase docs.

### New / extended modules
- **`wgo.gpu.assignment`** (new): `get_process_gpu(pid)` via the loaded-module heuristic (`nvwgf2um.dll` loaded ⇒ dGPU) using `psutil.Process.memory_maps()`; `get_windows_gpu_preference(exe_path)` / `set_windows_gpu_preference(exe_path, pref)` via `winreg` on `HKCU\...\UserGpuPreferences`. Deep module.
- **`wgo.diagnosis.engine`** (extend): add `WRONG_GPU` and `VSYNC` findings; accept a `Symptom` to rank/filter findings; consume a multi-read live sample (min/avg/max utilization, peak CPU thread, any throttling flag seen during the window) rather than a single snapshot. Stays a pure function over data.
- **`wgo.diagnosis.sampler`** (new): takes the 10-second live sample (repeated reads of NVML + HWiNFO + psutil), returns an aggregated `LiveSample` dataclass. Encapsulates timing; the engine stays pure.
- **`wgo.diagnosis.reporter`** (extend): write the timestamped diagnosis report to `~/.wgo/logs/`; format symptom-ranked findings.
- **`wgo.optimization.apply`** (extend): iterate the safe-fix set produced by diagnosis — power plan → NVIDIA DRS (`wgo.gpu.nvapi`) → registry GPU preference (`wgo.gpu.assignment`) → RTSS (`wgo.framecap.rtss`), each captured in the before-snapshot, each confirmed, with the documented fallbacks. Risky fixes are never applied.
- **`wgo.optimization.revert`** (extend): restore all four safe-fix types from the snapshot.
- **`wgo.menu`** (extend): symptom picker as the diagnosis entry point.

### Packaging
- Bundle `NvAPIWrapper.Net.dll` at `src/wgo/native/`; uncomment the `force-include` line in `pyproject.toml`. Source: NvAPIWrapper GitHub releases. (Manual download step — document in `wgo setup` hint and the issue.)

## Testing Decisions

- The diagnosis engine stays a **pure function over data**; tests feed synthetic `LiveSample` + `Symptom` and assert the `Bottleneck` list, including the new `WRONG_GPU` and `VSYNC` kinds and symptom-based ranking.
- The sampler is tested with a mocked clock and mocked adapter reads (no real 10-second wait, no real hardware).
- `wgo.gpu.assignment`: mock `psutil.Process.memory_maps()` and `winreg` at the adapter boundary.
- Apply orchestration: all four adapters mocked; assert ordering, snapshot-before-first-mutation (INV-SEC-3), confirm respected, and that revert restores all four types.
- Regression tests for the two bugfixes: NVML adapter returns `available=True` against a faked `pynvml` exposing only the bare names; setup's RTSS check points at the correct `RivaTuner` path.

## Out of Scope

- **In-game config editing** (`wgo.framecap.ingame`) — deferred indefinitely (ADR 0006). Fortnite/Hollow Knight/Forza config formats are fragile; advise the user instead.
- **Monitor enumeration** (`wgo.system.monitors`, PRD 0001 US 7) — not required for the four symptoms; deferred unless a finding needs refresh-rate data it can't get otherwise.
- **NVIDIA App / GeForce Experience auto-optimize detection** (US 30) and **Hone detection** (US 31) — deferred; nice-to-have warnings, not on the diagnosis critical path.
- **Tray daemon / auto-apply on game launch**, **GUI**, **undervolt integration** — out per PRD 0001.

## Further Notes

- Built TDD-first per `/tdd`. Bugfix issues first (they unblock everything), then diagnosis depth, then apply wiring.
- All context artifacts under `CONTEXT/`.
- Repo: https://github.com/VrajGupta/windows-games-optimizer (private), default branch `main`.
