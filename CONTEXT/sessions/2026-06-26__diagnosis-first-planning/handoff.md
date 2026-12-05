# Handoff — diagnosis-first-planning (phase 2 planning)

**Date:** 2026-06-26
**Project:** windows-games-optimizer (`wgo`)
**Working directory:** `C:\Users\cryptix\Desktop\Work\Windows Games Optimizer`
**Session type:** Planning (`/part1`) — artifacts only, no application code.

## One-line status

Slices 1–11 are green but the tool doesn't yet diagnose or fix for real. This session planned **phase 2 (diagnosis-first completion)**: ADR 0006, PRD 0002, and issues **12–18**. **Next agent starts at issue 12.**

## Locked decisions (from grilling)

1. **Diagnosis-first, not apply-first.** The tool is an occasional diagnostic aid, not a daily automator. You state a **symptom**, it diagnoses, then helps fix. (ADR 0006.)
2. **Four symptoms in scope:** fps-low, stutter, wasted-power, gpu-underused. The symptom tailors which checks run and how findings rank.
3. **Auto-apply safe, advise risky.** Safe fixes (power plan, RTSS cap, NVIDIA DRS settings, GPU preference) are applied behind confirm + revert. Risky fixes (undervolt, repaste, close-app, in-game settings) are advised only.
4. **10-second live sample** while the game runs (catches stutter; fixes the cpu_percent cold-start zero).
5. **Degraded static diagnosis** when the game isn't running — never refuse.

## Bugs found during grilling (mislabeled in old docs as env issues)

- **NVML adapter bug** (not Python 3.14): `wgo/gpu/nvml.py` uses `nvmlInit_v2`/`nvmlDeviceGetCount_v2`/`nvmlDeviceGetHandleByIndex_v2`, which don't exist in `nvidia-ml-py` 13.610.43 → `AttributeError` swallowed by broad `except` → "driver missing." Bare names work (verified live: RTX 3070 Laptop, util=42). Fixed in **issue 12**.
- **RTSS path typo**: `wgo/setup.py` checks `RivaTutor Statistics Server` → should be `RivaTuner`. The same typo is in the prior handoff + `CONTEXT/phase-development.md`. Fixed in **issue 12**.
- **`wgo/gpu/assignment.py` never built** (PRD 0001 specified it; wrong-GPU detection depends on it). Built in **issue 13**.

## Invariants (full text in PRD 0002 → "Invariants")

- **INV-LATENCY-1**: read-only `profile`/`setup` ≤ 5 s with everything down.
- **INV-LATENCY-2**: HWiNFO connect 2 s; NVML init+read ≤ 1 s.
- **INV-SAMPLE-1**: 10 s live sample + ≤ 3 s processing.
- **INV-FAIL-{NVML,HWINFO,NVAPI,RTSS,NOGAME}**: each dependency degrades, never crashes.
- **INV-SEC-1**: read-only commands never trigger UAC.
- **INV-SEC-2**: apply/revert elevate once.
- **INV-SEC-3**: snapshot persisted before the first mutating call.
- **INV-SEC-4**: apply blast radius = the four safe-fix targets; no writes outside `HKCU`.

## Slice order (issues 12–18) — `CONTEXT/issues/0002-diagnosis-first-slices.md`

| # | Title | Blocked by |
|---|---|---|
| 12 | Bugfix: NVML `_v2` names + setup `RivaTuner` path | — |
| 13 | `wgo.gpu.assignment` (wrong-GPU + GPU preference) | — |
| 14 | `wgo.diagnosis.sampler` (10 s live sample) | 12 |
| 15 | Engine depth: WRONG_GPU + VSYNC + symptom ranking | 13, 14 |
| 16 | Symptom-driven `wgo diagnose` + report + degraded static | 15 |
| 17 | Bundle `NvAPIWrapper.Net.dll` + real DRS write path | — |
| 18 | `apply`/`revert` wiring for the full safe-fix set | 16, 17, 13 |

Each issue ships a runnable `Verification-command` (pytest target + full suite + ruff + mypy) — part2 loops against it.

**Recommended start order:** 12 → 13 → 17 (the three unblocked) → 14 → 15 → 16 → 18.

## Artifacts created this session

| Artifact | Path |
|---|---|
| ADR 0006 (diagnosis-first) | `CONTEXT/adr/0006-diagnosis-first-with-safe-fix-auto-apply.md` |
| PRD 0002 | `CONTEXT/prd/0002-diagnosis-first-completion.md` |
| Issues 12–18 | `CONTEXT/issues/0002-diagnosis-first-slices.md` |
| Glossary updates | `CONTEXT/CONTEXT.md` (Symptom, Live sample, Diagnosis report, Safe fix, Risky fix) |
| This handoff | `CONTEXT/sessions/2026-06-26__diagnosis-first-planning/handoff.md` |

## Note — unrelated config fix this session

The `/statusline` agent left `skipDangerousModePermissionPrompt: true` in `~/.claude/settings.json` (out of its remit; weakens the bypass-mode guard). Removed at the user's request; status line itself is configured and fine.

## Next action

Run `/part2` (or `/tdd`) starting at **issue 12** — the NVML + setup bugfixes. They're tiny and unblock GPU telemetry for every downstream diagnosis slice. Verification-command is in the issue.
