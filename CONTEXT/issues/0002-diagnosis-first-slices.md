# Issues: Diagnosis-First Completion (phase 2)

Tracer-bullet (vertical) slices for the PRD at `CONTEXT/prd/0002-diagnosis-first-completion.md`. Continues the numbering from `0001-slices.md` (slices 1–11 complete). Each slice cuts end-to-end and ships a machine-checkable `Verification-command` that exits 0 exactly when the slice is done. Run commands from the activated `.venv`.

## Slice summary

| # | Title | Type | Blocked by |
|---|---|---|---|
| 12 | Bugfix: NVML adapter `_v2` names + setup `RivaTuner` path | AFK | — |
| 13 | `wgo.gpu.assignment` — wrong-GPU heuristic + Windows GPU preference | AFK | — |
| 14 | `wgo.diagnosis.sampler` — 10-second live sample | AFK | 12 |
| 15 | Diagnosis engine depth — WRONG_GPU + VSYNC + symptom ranking | AFK | 13, 14 |
| 16 | Symptom-driven `wgo diagnose` + saved report + degraded static | AFK | 15 |
| 17 | Bundle `NvAPIWrapper.Net.dll` + real DRS write path | AFK | — |
| 18 | `wgo apply`/`revert` wiring for the full safe-fix set | AFK | 16, 17, 13 |

## Tracker mapping

Linear team `WIN` is the live workflow authority. GitHub issues are the historical import source and become read-only once linked. Fill the Linear column after the one-time import; never recreate the same slice manually through a second path. GitHub issue #16 has a stale copied body, so import its title/link but reconcile its requirements from the Slice 14 section in this file before moving it to `Agent Ready`.

| Slice | Historical GitHub issue | Linear issue | Live readiness |
|---|---|---|---|
| 12 | [#13](https://github.com/VrajGupta/windows-games-optimizer/issues/13) | — (completed before migration) | Done |
| 13 | [#14](https://github.com/VrajGupta/windows-games-optimizer/issues/14) | — (completed before migration) | Done |
| 14 | [#16](https://github.com/VrajGupta/windows-games-optimizer/issues/16) | Pending OAuth/import | Agent Ready |
| 15 | [#15](https://github.com/VrajGupta/windows-games-optimizer/issues/15) | Pending OAuth/import | Planned; blocked by Slice 14 |
| 16 | [#17](https://github.com/VrajGupta/windows-games-optimizer/issues/17) | Pending OAuth/import | Planned; blocked by Slice 15 |
| 17 | [#18](https://github.com/VrajGupta/windows-games-optimizer/issues/18) | Pending OAuth/import | Agent Ready |
| 18 | [#19](https://github.com/VrajGupta/windows-games-optimizer/issues/19) | Pending OAuth/import | Planned; blocked by Slices 16 and 17 |

---

## Slice 12 — Bugfix: NVML adapter `_v2` names + setup `RivaTuner` path

- **Type**: AFK
- **Blocked by**: None
- **User stories**: 51

### What to build

Fix two confirmed bugs that make `wgo setup` report false failures and blind the diagnosis engine to the GPU.

1. **`wgo/gpu/nvml.py`**: replace `nvmlInit_v2()` / `nvmlDeviceGetCount_v2()` / `nvmlDeviceGetHandleByIndex_v2()` with the bare names (`nvmlInit`, `nvmlDeviceGetCount`, `nvmlDeviceGetHandleByIndex`) — the `_v2` aliases do not exist in `nvidia-ml-py` 13.610.43. Narrow the `except Exception` so a genuine driver-missing case (`pynvml.NVMLError`, `ImportError`) returns `unavailable()` while a coding error (e.g. `AttributeError`) surfaces in dev instead of being silently swallowed.
2. **`wgo/setup.py`**: fix `RTSS_PROFILES_DIR` — `RivaTutor` → `RivaTuner`. Fix the same typo in `.sessions/.../handoff.md` and `CONTEXT/phase-development.md`.

### Acceptance criteria

- [ ] `get_gpu_state()` returns `available=True` against a faked `pynvml` that exposes only the bare (non-`_v2`) names — regression test
- [ ] On this laptop (live), `python -c "from wgo.gpu.nvml import get_gpu_state; assert get_gpu_state().available"` succeeds
- [ ] A real driver-missing path (faked `ImportError`/`NVMLError`) still returns `unavailable()` without raising
- [ ] `wgo.setup.RTSS_PROFILES_DIR` contains `RivaTuner` (not `RivaTutor`)
- [ ] `wgo setup` no longer reports "NVIDIA driver" missing on this laptop
- [ ] Honors **INV-LATENCY-2** (NVML init+read ≤ 1 s) and **INV-FAIL-NVML** (driver-missing degrades, never crashes)
- [ ] Full suite stays green; ruff + mypy clean

### Verification-command

```
pytest tests/unit/test_nvml.py tests/unit/test_setup.py -q && python -c "from wgo.setup import RTSS_PROFILES_DIR; assert 'RivaTuner' in str(RTSS_PROFILES_DIR)" && pytest -q && ruff check . && mypy src/wgo
```

### Blocked by

None.

---

## Slice 13 — `wgo.gpu.assignment` — wrong-GPU heuristic + Windows GPU preference

- **Type**: AFK
- **Blocked by**: None
- **User stories**: 26, 44

### What to build

New module `wgo/gpu/assignment.py`:

- `get_process_gpu(pid) -> str` — loaded-module heuristic via `psutil.Process.memory_maps()`: `nvwgf2um.dll` loaded ⇒ `"dgpu"`, else `"igpu"`. Handles `AccessDenied` / `NoSuchProcess` gracefully (returns `"unknown"`).
- `get_windows_gpu_preference(exe_path) -> str` / `set_windows_gpu_preference(exe_path, preference) -> None` — read/write `HKCU\Software\Microsoft\DirectX\UserGpuPreferences` via `winreg`. No elevation (HKCU).

### Acceptance criteria

- [ ] `get_process_gpu` returns `"dgpu"` when `nvwgf2um.dll` is in the mocked module list, `"igpu"` when not
- [ ] `get_process_gpu` returns `"unknown"` (no crash) on `AccessDenied` / `NoSuchProcess`
- [ ] `set_windows_gpu_preference` writes the `GpuPreference=2;` value for the High-Performance choice; round-trips via `get_windows_gpu_preference`
- [ ] Honors **INV-SEC-4** (registry writes only under `HKCU\...\UserGpuPreferences`) and **INV-SEC-1** (read paths never elevate)
- [ ] `winreg` and `memory_maps()` mocked at the adapter boundary — no real registry writes in tests
- [ ] ruff + mypy clean

### Verification-command

```
pytest tests/unit/test_assignment.py -q && pytest -q && ruff check . && mypy src/wgo
```

### Blocked by

None.

---

## Slice 14 — `wgo.diagnosis.sampler` — 10-second live sample

- **Type**: AFK
- **Blocked by**: 12
- **User stories**: 43

### What to build

New module `wgo/diagnosis/sampler.py`. `take_live_sample(duration_s=10.0, interval_s=0.5) -> LiveSample` repeatedly reads NVML (`wgo.gpu.nvml`), HWiNFO (`wgo.sensors.hwinfo`), and psutil top-consumers over the window and aggregates. `LiveSample` is a frozen dataclass: `gpu_util_min/avg/max`, `gpu_power_avg_w`, `peak_cpu_thread_pct`, `any_prochot`, `any_bdprochot`, `top_consumer` (name+peak %), `samples_taken`, `available` flags per source. The repeated `cpu_percent` reads fix the cold-start zero.

### Acceptance criteria

- [ ] `take_live_sample` aggregates ≥ 2 reads into one `LiveSample` (min/avg/max utilization correct over synthetic reads)
- [ ] `any_prochot` is True if PROCHOT was set in *any* read during the window
- [ ] Honors **INV-SAMPLE-1**: default window is 10 s; tests use a mocked clock so no real 10 s wait
- [ ] Honors **INV-FAIL-NVML / INV-FAIL-HWINFO**: a missing source is flagged unavailable in the sample, others still aggregate
- [ ] `LiveSample` is a frozen dataclass; sampler timing mocked, no real hardware in tests
- [ ] ruff + mypy clean

### Verification-command

```
pytest tests/unit/test_sampler.py -q && pytest -q && ruff check . && mypy src/wgo
```

### Blocked by

- Slice 12 (needs working NVML to sample)

---

## Slice 15 — Diagnosis engine depth — WRONG_GPU + VSYNC + symptom ranking

- **Type**: AFK
- **Blocked by**: 13, 14
- **User stories**: 44, 45, 42

### What to build

Extend `wgo/diagnosis/engine.py`:

- Add `Symptom` enum (`FPS_LOW`, `STUTTER`, `WASTED_POWER`, `GPU_UNDERUSED`).
- `diagnose(...)` now takes a `LiveSample` (slice 14) and a `Symptom`, plus a `process_gpu` value (slice 13). Add two finding kinds:
  - **WRONG_GPU**: `process_gpu == "igpu"` for the game ⇒ critical. Explanation: the game is rendering on the integrated GPU; force the dGPU. Recommends the safe-fix GPU-preference change.
  - **VSYNC**: gpu_util high + capped fps signature, or no frame cap configured for an uncapped game ⇒ flag. For WASTED_POWER symptom, an uncapped high-fps game recommends an RTSS cap at refresh.
- Rank/filter findings by `Symptom` (e.g. WASTED_POWER surfaces the cap finding first; GPU_UNDERUSED surfaces WRONG_GPU + CPU first). Stays a pure function over data.

### Acceptance criteria

- [ ] WRONG_GPU flagged when `process_gpu == "igpu"`; not flagged when `"dgpu"`
- [ ] VSYNC / missing-cap flagged for an uncapped game under the WASTED_POWER symptom
- [ ] Symptom ranking: findings most relevant to the chosen symptom sort first (asserted on a combined synthetic case)
- [ ] Existing CPU / thermal / power / background-hog findings still pass (no regression)
- [ ] `diagnose()` stays pure; `Bottleneck` stays frozen; synthetic `LiveSample` inputs only — no hardware
- [ ] ruff + mypy clean

### Verification-command

```
pytest tests/unit/test_diagnosis.py -q && pytest -q && ruff check . && mypy src/wgo
```

### Blocked by

- Slice 13 (WRONG_GPU needs `get_process_gpu`)
- Slice 14 (consumes `LiveSample`)

---

## Slice 16 — Symptom-driven `wgo diagnose` + saved report + degraded static

- **Type**: AFK
- **Blocked by**: 15
- **User stories**: 42, 46, 47

### What to build

Wire the engine into a real UX:

- **Symptom picker**: `wgo diagnose <game>` (and the menu) prompt for the symptom (fps-low / stutter / wasted-power / gpu-underused) before sampling.
- **Live run**: if the game is running, take the 10 s `LiveSample`, run `diagnose`, print ranked findings with WHY.
- **Degraded static** (**INV-FAIL-NOGAME**): if the game isn't running, warn that live symptoms can't be observed, then run what's possible statically (power plan, current GPU assignment, background hogs, whether a frame cap is configured) — never refuse.
- **Diagnosis report**: write a timestamped human-readable report to `~/.wgo/logs/<ts>-<game>-<symptom>.txt` (symptom, sample, findings, recommended fixes). Satisfies the "diagnose file" the user keeps.

### Acceptance criteria

- [ ] `wgo diagnose <game>` prompts for a symptom (mocked stdin in tests)
- [ ] Game-running path produces ranked findings and writes a report file to `~/.wgo/logs/`
- [ ] Game-not-running path runs the degraded static diagnosis and still writes a report (**INV-FAIL-NOGAME**)
- [ ] Honors **INV-SEC-1**: `wgo diagnose` never triggers UAC
- [ ] Report file is created with the expected name pattern and contains the findings (temp `~/.wgo` in tests)
- [ ] ruff + mypy clean

### Verification-command

```
pytest tests/unit/test_diagnosis.py tests/unit/test_menu.py tests/unit/test_diagnose_report.py -q && pytest -q && ruff check . && mypy src/wgo
```

### Blocked by

- Slice 15 (needs the extended engine)

---

## Slice 17 — Bundle `NvAPIWrapper.Net.dll` + real DRS write path

- **Type**: AFK
- **Blocked by**: None
- **User stories**: 52

### What to build

Make NVIDIA DRS writes real. Download `NvAPIWrapper.Net.dll` from the NvAPIWrapper GitHub releases and place it at `src/wgo/native/NvAPIWrapper.Net.dll`. Uncomment the `force-include` line in `pyproject.toml`. Verify `wgo/gpu/nvapi.py` loads it via path-based `clr.AddReference` and can read a DRS setting on this laptop. Keep graceful degradation (**INV-FAIL-NVAPI**) when the DLL or driver is absent.

### Acceptance criteria

- [ ] `src/wgo/native/NvAPIWrapper.Net.dll` exists and is packaged (`force-include` active)
- [ ] `wgo/gpu/nvapi.py` loads the DLL via pythonnet and returns a successful `DrsResult` for a read on this laptop (live smoke)
- [ ] With the DLL absent (mocked), `write_drs_setting` returns a failed `DrsResult` — no crash (**INV-FAIL-NVAPI**)
- [ ] The pythonnet bridge stays lazily loaded so `wgo profile` / `wgo diagnose` don't require .NET
- [ ] DLL provenance noted in the PR/commit; not a secret
- [ ] ruff + mypy clean

### Verification-command

```
pytest tests/unit/test_framecap_and_drs.py -q && python -c "from pathlib import Path; import wgo; assert (Path(wgo.__file__).parent / 'native' / 'NvAPIWrapper.Net.dll').exists()" && pytest -q && ruff check . && mypy src/wgo
```

### Blocked by

None.

---

## Slice 18 — `wgo apply`/`revert` wiring for the full safe-fix set

- **Type**: AFK
- **Blocked by**: 16, 17, 13
- **User stories**: 48, 49, 50

### What to build

Extend `wgo/optimization/apply.py` so `apply_optimizations()` iterates the **safe-fix set** produced by a diagnosis: power plan → NVIDIA DRS (`wgo.gpu.nvapi`) → Windows registry GPU preference (`wgo.gpu.assignment`) → RTSS frame cap (`wgo.framecap.rtss`). Each step captures its before-value into the snapshot **before** mutating (**INV-SEC-3**), displays the planned change with a WHY, confirms `[y/N]`, applies, with the documented fallbacks (**INV-FAIL-NVAPI / INV-FAIL-RTSS**). Risky fixes are never applied (**ADR 0006**). Extend `wgo/optimization/revert.py` to restore all four setting types.

### Acceptance criteria

- [ ] `apply_optimizations()` iterates all four safe-fix types in order, each captured in the before-snapshot with old + new value
- [ ] **INV-SEC-3**: snapshot is persisted before the first mutating call — interrupting after step 2 still leaves a revertable snapshot (tested)
- [ ] **INV-SEC-4**: no writes outside the four documented targets (asserted on the mocked adapter calls)
- [ ] `wgo revert` restores power plan, DRS settings, registry GPU preference, and RTSS profile
- [ ] RTSS write failure falls back to NVIDIA Max Frame Rate (**INV-FAIL-RTSS**); NvAPIWrapper missing skips DRS with a warning (**INV-FAIL-NVAPI**)
- [ ] Risky-fix recommendations are surfaced but never executed
- [ ] **INV-SEC-2**: apply/revert elevate once; read-only paths unaffected
- [ ] All four adapters mocked; ordering, snapshot, confirm, and revert asserted; ruff + mypy clean

### Verification-command

```
pytest tests/unit/test_apply_revert.py tests/unit/test_framecap_and_drs.py -q && pytest -q && ruff check . && mypy src/wgo
```

### Blocked by

- Slice 16 (apply consumes diagnosis recommendations)
- Slice 17 (DRS writes need the bundled DLL)
- Slice 13 (registry GPU preference)
