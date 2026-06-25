# Phase: development

**Project:** windows-games-optimizer
**Status:** in-progress
**Last updated:** 2026-06-26

## Objective

Implement the 11 tracer-bullet slices defined in `CONTEXT/issues/0001-slices.md`, in dependency order. Each slice is a thin vertical cut through every layer (CLI → adapter → output) and is demoable on its own.

## Key Decisions

- **TDD first.** Each slice starts with a RED test, then minimal impl to GREEN, then refactor. Never write all tests up front.
- **Mock at the adapter boundary.** Tests mock `wgo.gpu.nvml.get_gpu_state`, never `pynvml.nvmlDeviceGetTemperature`. This keeps tests coupled to our interface, not the library's.
- **`src/wgo/` layout** with hatchling backend. Prevents the accidental-local-import bug.
- **Frozen dataclasses for all telemetry snapshots** (`GpuState`, `CpuState`, `SensorSnapshot`, `BatteryState`). Pure data, highly testable.
- **Slice 1 is complete.** Slices 2–11 are open on GitHub with the `ready-for-agent` label.

## Accomplishments

- [2026-06-26] Slice 1 complete: project skeleton, `wgo --version`, `wgo --help`, `python -m wgo --version`, 4 passing CLI tests, ruff + mypy clean. `pip install -e ".[dev]"` works on Python 3.14.5.

## Artifacts

| Artifact | Path | Notes |
|---|---|---|
| Project config | `pyproject.toml` | hatchling, ruff, pytest, mypy |
| Package init | `src/wgo/__init__.py` | `__version__ = "0.1.0"` |
| CLI entry | `src/wgo/cli.py` | argparse with `profile` subcommand stub |
| Module entry | `src/wgo/__main__.py` | `python -m wgo` support |
| Test config | `tests/conftest.py` | Auto-skip integration tests |
| CLI tests | `tests/unit/test_cli.py` | 4 passing tests |
| AGENTS.md | `AGENTS.md` | Conventions for AI agents |

## Sessions

- [planning-and-slice-1](../.sessions/2026-06-26__planning-and-slice-1/handoff.md) — Slice 1 skeleton complete and green

## Open Items

- **Slice 2** (issue #2): `wgo profile` reads battery, power plan, top processes. Next to implement.
- **Slice 3** (issue #3): `wgo add-game` + `wgo list`. Can run in parallel with Slice 2 (both only depend on Slice 1).
- **Slices 4–11**: blocked by earlier slices per the dependency table in `CONTEXT/issues/0001-slices.md`.
- **NvAPIWrapper.Net.dll** not yet bundled — Slice 9 will add it. The `force-include` line in `pyproject.toml` is commented out until then.
- **HWiNFO Remote Sensor** not yet enabled on the user's machine — Slice 7 will detect and warn; Slice 10's `wgo setup` will guide the user through enabling it.
