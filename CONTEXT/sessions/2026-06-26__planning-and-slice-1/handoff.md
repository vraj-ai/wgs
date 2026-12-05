# Handoff — planning-and-slice-1

**Date:** 2026-06-26
**Project:** windows-games-optimizer (`wgo`)
**Working directory:** `C:\Users\cryptix\Desktop\Work\Windows Games Optimizer`

## What was accomplished this session

- Created private GitHub repo `VrajGupta/windows-games-optimizer` and pushed initial CONTEXT structure.
- Ran `/grill-with-docs`: resolved decisions on monitoring tools (HWiNFO64 + RTSS + MSI Afterburner already installed), interface (interactive CLI wizard), game detection (hybrid process-path matching), per-game profile storage (single JSON at `~/.wgo/profiles.json`), revert safety net (before-snapshot), and frame cap mechanism (RTSS `.rtss` files primary, NVIDIA Max Frame Rate fallback, Fortnite in-game config).
- Fanned out 6 parallel research subagents covering: NVIDIA programmatic control, Windows WMI signals, HWiNFO shared memory access, RTSS frame cap control, game config file locations, Python packaging, and Windows elevation + file picker patterns.
- Wrote 5 ADRs (`CONTEXT/adr/0001` through `0005`) locking language, telemetry, NVIDIA bridge, frame cap, and CLI/elevation.
- Wrote the PRD (`CONTEXT/prd/0001-windows-games-optimizer.md`) with 41 user stories, 20 modules, and full testing decisions.
- Wrote the issue breakdown (`CONTEXT/issues/0001-slices.md`) with 11 tracer-bullet vertical slices in dependency order.
- Published all 11 issues to the GitHub issue tracker (#1–#11) with the `ready-for-agent` label.
- Implemented Slice 1 (project skeleton): `pyproject.toml` with hatchling, `src/wgo/` layout, `cli.py` with argparse + `--version` + `--help`, `__main__.py`, `tests/conftest.py` with auto-skip for integration tests, and 4 passing CLI tests.

## Current state

- **Slice 1 is complete and green.** `pip install -e ".[dev]"` works on Python 3.14.5. `wgo --version` → `wgo 0.1.0`. `pytest` → 4 passed. `ruff check .` clean. `mypy src/wgo` clean.
- Python venv at `.venv/` (Python 3.14.5 — user has 3.14 installed system-wide; project requires >=3.11 so this is fine).
- All 11 issues are open on GitHub and ready for an AFK agent to grab. Slice 1's issue (#1) should be closed by this work.
- The `CONTEXT/` directory holds the glossary, ADRs, PRD, issues doc, and format guides. Nothing context-related lives at the repo root.
- `CONTEXT/sessions/` directory created for session handoffs.

## Immediate next action

**Pick up Slice 2 (issue #2): `wgo profile` reads battery, power plan, and top processes.**

Concrete first steps for the next agent:

1. Close issue #1 on GitHub (Slice 1 is done).
2. Assign yourself to issue #2.
3. Create `src/wgo/system/power.py` with a frozen `BatteryState` dataclass (`power_plugged: bool`, `percent: float`) and `get_battery_state()` wrapping `psutil.sensors_battery()`.
4. Create `src/wgo/system/processes.py` with `list_processes()` and `top_consumers(n=5)` using psutil.
5. Create `src/wgo/profile.py` with `run_profile() -> int` that orchestrates the above and prints a formatted report with "why this matters" hints.
6. Wire `run_profile` into `src/wgo/cli.py` (the `args.cmd == "profile"` branch is already there and imports it).
7. TDD: write `tests/unit/test_power.py` first (RED), implement (GREEN), refactor. Then `test_processes.py`, then `test_profile.py`.
8. Run `pytest`, `ruff check .`, `mypy src/wgo` — all must be green before push.

## Open decisions / blockers

- **NvAPIWrapper.Net.dll** is not yet bundled (deferred to Slice 9). The `force-include` line in `pyproject.toml` is commented out — Slice 9 must uncomment it and drop the DLL at `src/wgo/native/NvAPIWrapper.Net.dll`.
- **HWiNFO Remote Sensor** is not yet enabled on the user's machine. Slice 7's `wgo profile` will print a warning if it can't reach port 27007. Slice 10's `wgo setup` will guide the user through enabling it. The user has not yet been asked to enable it in HWiNFO Settings.
- **Forza Horizon 6** is not yet released. The exe name is assumed to be `ForzaHorizon6.exe` by analogy with FH5's `ForzaHorizon5.exe`. Confirm when the user installs it; the add-game flow's file picker handles this naturally.
- **Python 3.14** is what's installed system-wide. `pyproject.toml` requires `>=3.11` so this is fine, but the user should be aware that some libraries (pywin32, pythonnet) may lag behind 3.14 — they installed cleanly today (pywin32 312, pythonnet 3.1.0), but future driver/library updates should be validated.

## Artifacts created this session

| Artifact | Path | Notes |
|---|---|---|
| Glossary | `CONTEXT/CONTEXT.md` | Domain terms — hardware, software tools, telemetry sources, NVIDIA settings, frame cap mechanisms, CLI structure, config storage |
| Context map | `CONTEXT/CONTEXT-MAP.md` | Where everything lives (all under `CONTEXT/`) |
| Context format guide | `CONTEXT/CONTEXT-FORMAT.md` | Rules for the glossary |
| ADR format guide | `CONTEXT/adr/ADR-FORMAT.md` | When and how to write ADRs |
| Session format guide | `CONTEXT/sessions/SESSION-FORMAT.md` | Session log template |
| ADR 0001 | `CONTEXT/adr/0001-language-is-python.md` | Python 3.11+ exclusively |
| ADR 0002 | `CONTEXT/adr/0002-telemetry-via-hwinfo-tcp-nvml-psutil.md` | HWiNFO TCP + NVML + psutil |
| ADR 0003 | `CONTEXT/adr/0003-nvidia-settings-via-nvapiwrapper-pythonnet.md` | NvAPIWrapper + pythonnet bridge |
| ADR 0004 | `CONTEXT/adr/0004-frame-cap-via-rtss-profile-files.md` | RTSS `.rtss` INI files primary |
| ADR 0005 | `CONTEXT/adr/0005-interactive-cli-wizard-with-per-subcommand-elevation.md` | Menu default + per-subcommand UAC |
| PRD | `CONTEXT/prd/0001-windows-games-optimizer.md` | 41 user stories, 20 modules |
| Issue breakdown | `CONTEXT/issues/0001-slices.md` | 11 tracer-bullet slices |
| Project config | `pyproject.toml` | hatchling, ruff, pytest, mypy config |
| Package init | `src/wgo/__init__.py` | `__version__ = "0.1.0"` |
| CLI entry | `src/wgo/cli.py` | argparse with `profile` subcommand stub |
| Module entry | `src/wgo/__main__.py` | `python -m wgo` support |
| Test config | `tests/conftest.py` | Auto-skip integration tests |
| CLI tests | `tests/unit/test_cli.py` | 4 passing tests |
| License | `LICENSE` | MIT |
| Agent guide | `AGENTS.md` | Conventions for AI agents |

## GitHub issues published

| # | Title | URL |
|---|---|---|
| 1 | Slice 1: Project skeleton + wgo --version | https://github.com/VrajGupta/windows-games-optimizer/issues/1 |
| 2 | Slice 2: wgo profile reads battery, power plan, and top processes | https://github.com/VrajGupta/windows-games-optimizer/issues/2 |
| 3 | Slice 3: wgo add-game + wgo list per-game profiles | https://github.com/VrajGupta/windows-games-optimizer/issues/3 |
| 4 | Slice 4: wgo diagnose CPU bottleneck detection | https://github.com/VrajGupta/windows-games-optimizer/issues/4 |
| 5 | Slice 5: wgo detect hybrid game detection | https://github.com/VrajGupta/windows-games-optimizer/issues/5 |
| 6 | Slice 6: wgo profile adds NVIDIA GPU telemetry via NVML | https://github.com/VrajGupta/windows-games-optimizer/issues/6 |
| 7 | Slice 7: wgo profile adds HWiNFO TCP sensors (thermal + throttling flags) | https://github.com/VrajGupta/windows-games-optimizer/issues/7 |
| 8 | Slice 8: wgo apply + wgo revert with before-snapshot (power plan only) | https://github.com/VrajGupta/windows-games-optimizer/issues/8 |
| 9 | Slice 9: wgo apply writes NVIDIA DRS + RTSS frame cap | https://github.com/VrajGupta/windows-games-optimizer/issues/9 |
| 10 | Slice 10: wgo setup onboarding checker | https://github.com/VrajGupta/windows-games-optimizer/issues/10 |
| 11 | Slice 11: Interactive menu default mode | https://github.com/VrajGupta/windows-games-optimizer/issues/11 |

## Skills used this session

| Skill | File | Purpose |
|---|---|---|
| grill-with-docs | `C:\Users\cryptix\.agents\skills\grill-with-docs\SKILL.md` | Resolved 5 design decisions; updated glossary inline |
| to-prd | `C:\Users\cryptix\.agents\skills\to-prd\SKILL.md` | Synthesized PRD from grilling + research |
| to-issues | `C:\Users\cryptix\.agents\skills\to-issues\SKILL.md` | Broke PRD into 11 vertical slices, published to GitHub |
| tdd | `C:\Users\cryptix\.agents\skills\tdd\SKILL.md` | Set up Slice 1 skeleton; 4 green CLI tests |
| handoff | `C:\Users\cryptix\.agents\skills\handoff\SKILL.md` | Writing this doc + phase database |
| push-on-task-complete | `C:\Users\cryptix\.claude\skills\push-on-task-complete\SKILL.md` | Will commit + push after this handoff is written |

## Suggested skills for next session

- `/tdd` → to implement Slice 2 red-green-refactor cycles
- `/triage` → if any new bugs or requests come up during Slice 2 work
- `/handoff` → at the end of the next session

## Notes for the next agent

- The user said "I leave those for tmr" — they want to stop here. Do not start Slice 2 without their go-ahead.
- The user is not familiar with CLI commands from memory; the interactive menu (Slice 11) is the primary access path. Keep hint messages in all subcommand outputs.
- All context artifacts MUST live under `CONTEXT/`. This is a hard rule. The repo root is for code, tests, and standard project files only.
- Commit message format: `<subject> [task #<id>]` if a task ID is known. Keep subject under 72 chars.
- Push-on-task-complete is active — every completed todo commits and pushes to `origin/main`. Never force-push.
