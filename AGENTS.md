# AGENTS.md — Windows Games Optimizer

Instructions for AI agents (and humans) working on this repo.

## Project

Personal Windows game-performance optimizer for one specific laptop (Alienware m15 R6, RTX 3070 Laptop, i9-11900H, 32 GB RAM). Python 3.11+ CLI tool called `wgo`. Windows-only.

## Required reading before starting work

Follow `docs/agents/domain.md`. At minimum, read the domain glossary, context map, current phase index, relevant PRD and slices, applicable ADRs, and latest relevant handoff under `CONTEXT/`.

## Agent skills

### Issue tracker

Linear team `WIN` is the workflow authority; linked GitHub issues are read-only. See `docs/agents/issue-tracker.md`.

### Triage roles

Pipeline roles map to Linear workflow states, not GitHub stage labels. See `docs/agents/triage-labels.md`.

### Domain docs

This is a single bounded context with all authoritative project artifacts under `CONTEXT/`. See `docs/agents/domain.md`.

## Commands

```powershell
# Install (dev mode)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# Run tests (unit only — integration is auto-skipped)
pytest

# Run integration tests (real hardware, requires admin)
$env:WGO_RUN_INTEGRATION = "1"
pytest -m integration

# Lint + format
ruff check .
ruff format .

# Type check
mypy src/wgo

# Run the tool
wgo --version
wgo --help
wgo profile            # once Slice 2 is merged
```

## Conventions

- **All context artifacts live under `CONTEXT/`** — never at the repo root. This is a hard rule from the user.
- **Glossary is sacred.** When a term is used in code/tests/commits, it must match `CONTEXT/CONTEXT.md`. If a new term is needed, add it to the glossary in the same PR.
- **ADRs are for hard-to-reverse decisions only.** Don't write an ADR for something easily changed. See `CONTEXT/adr/ADR-FORMAT.md`.
- **Tests verify behavior, not implementation.** Never mock internal collaborators. Mock only at the adapter boundary (e.g. mock `wgo.gpu.nvml.get_gpu_state`, never `pynvml.nvmlDeviceGetTemperature`).
- **One test → one implementation cycle.** Don't write all tests first then all impl. Tracer-bullet vertical slices.
- **Read-only commands never elevate.** Mutating commands (`apply`, `revert`, `set`) call `ensure_elevated()`. See ADR 0005.
- **No comments in code unless explicitly asked.** Use clear names and let the type signatures/docstrings do the work.
- **Commit messages** keep the subject under 72 characters and include a `Refs: WIN-###` trailer for tracked implementation work.

## Delivery

Use a Linear-linked branch and pull request against `main`. Do not push implementation work directly to `main`, mutate synchronized GitHub issues, force-push, or commit secrets. Linear owns workflow state; GitHub provides source control, pull requests, and CI evidence.

## Repo

- GitHub: https://github.com/VrajGupta/windows-games-optimizer (private)
- Default branch: `main`
- Working directory: `C:\Users\cryptix\Desktop\Work\Windows Games Optimizer`
