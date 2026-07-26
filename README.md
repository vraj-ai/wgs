# Windows Games Optimizer

A personal Windows CLI that diagnoses and safely fixes game-performance problems on an Alienware m15 R6 with an RTX 3070 Laptop GPU, i9-11900H, and 32 GB RAM.

`wgo` profiles the machine, detects likely CPU/GPU/power/thermal bottlenecks, manages per-game profiles, and applies reversible optimizations with explicit confirmation.

## Status

The phase-1 CLI and phase-2 Slices 12–13 are implemented. The remaining diagnosis-first work is tracked as Slices 14–18 in Linear team `WIN`, with the historical specifications in `CONTEXT/issues/0002-diagnosis-first-slices.md`.

Implemented commands include:

- `wgo setup`
- `wgo profile`
- `wgo diagnose`
- `wgo add-game`
- `wgo apply`
- `wgo revert`

Hardware-dependent integrations degrade safely when NVML, HWiNFO, RTSS, or NvAPIWrapper is unavailable.

## Development setup

Python 3.11 or newer is required. The application only targets Windows.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Run the quality gate:

```powershell
python -m pytest -q
python -m ruff check .
python -m mypy src/wgo
```

Hardware integration tests are separate from the mocked unit suite and require the target laptop and its supporting applications.

## Repository layout

- `src/wgo/` — application source
- `tests/` — behavioral unit and integration tests
- `CONTEXT/` — glossary, ADRs, PRDs, slice specifications, sessions, and handoffs
- `docs/agents/` — issue-tracker, pipeline-role, and domain-consumption conventions
- `.github/workflows/ci.yml` — Windows pull-request quality gate

## Agent and contributor context

Read `AGENTS.md` before changing the project. It points to:

- `docs/agents/issue-tracker.md` — Linear `WIN` workflow authority and GitHub mirror rules
- `docs/agents/triage-labels.md` — pipeline-role to Linear-state mapping
- `docs/agents/domain.md` — how to consume the existing `CONTEXT/` knowledge base

The domain glossary is `CONTEXT/CONTEXT.md`; the context index is `CONTEXT/INDEX.md`.