# Phase: planning

**Project:** windows-games-optimizer
**Status:** complete
**Last updated:** 2026-06-26

## Objective

Turn the user's vague request ("build a game optimizer for my laptop") into a concrete, documented plan with glossary, architectural decisions, PRD, and a tracer-bullet issue breakdown ready for implementation.

## Key Decisions

- **Language: Python 3.11+ exclusively** (ADR 0001). No PowerShell. Chosen for ecosystem (psutil, nvidia-ml-py, pythonnet), test tooling (pytest), and the user's lean.
- **Monitoring stack: HWiNFO64 (TCP) + RTSS + MSI Afterburner + NVIDIA App + NVIDIA Control Panel**. User already has all of these installed. Hone is uninstalled. The "Zactitis" tool was a one-shot debloater, irrelevant now.
- **Interface: Interactive CLI wizard** (ADR 0005). `wgo` with no args → numbered menu. Subcommands for power users. Per-subcommand UAC elevation via `ShellExecuteW` "runas".
- **Game detection: Hybrid** — match running process paths against stored profile paths. One match → auto-select with confirm. Zero/multiple → manual menu.
- **Profile storage: Single JSON at `~/.wgo/profiles.json`** (ADR implicit in PRD). Human-readable, no DB.
- **Revert safety net: Before-snapshot** captured to `~/.wgo/last_apply_snapshot.json` before every apply.
- **All context artifacts under `CONTEXT/`** — hard rule from the user.

## Accomplishments

- [2026-06-26] Created private GitHub repo `VrajGupta/windows-games-optimizer` and pushed initial CONTEXT structure.
- [2026-06-26] Resolved 5 design decisions via grilling: monitoring tools, interface, detection, storage, revert.
- [2026-06-26] Fanned out 6 parallel research subagents (NVIDIA control, WMI signals, HWiNFO, RTSS, game configs, packaging, elevation/picker).
- [2026-06-26] Wrote 5 ADRs locking language, telemetry, NVIDIA bridge, frame cap, CLI/elevation.
- [2026-06-26] Wrote PRD with 41 user stories and 20-module breakdown.
- [2026-06-26] Wrote 11-slice tracer-bullet issue breakdown.
- [2026-06-26] Published all 11 issues to GitHub (#1–#11) with `ready-for-agent` label.

## Artifacts

| Artifact | Path | Notes |
|---|---|---|
| Glossary | `CONTEXT/CONTEXT.md` | Domain terms |
| Context map | `CONTEXT/CONTEXT-MAP.md` | Where things live |
| PRD | `CONTEXT/prd/0001-windows-games-optimizer.md` | 41 user stories |
| Issue breakdown | `CONTEXT/issues/0001-slices.md` | 11 vertical slices |
| ADRs 0001–0005 | `CONTEXT/adr/` | Locked decisions |
| GitHub issues #1–#11 | https://github.com/VrajGupta/windows-games-optimizer/issues | ready-for-agent |

## Sessions

- [planning-and-slice-1](../.sessions/2026-06-26__planning-and-slice-1/handoff.md) — Grilling, PRD, 11 issues, ADRs, Slice 1 skeleton

## Open Items

None. Planning phase is complete. Slice 1 (project skeleton) is also complete and belongs to the development phase below.
