# AGENTS.md — Windows Games Optimizer

Instructions for AI agents (and humans) working on this repo.

## Project

Personal Windows game-performance optimizer for one specific laptop (Alienware m15 R6, RTX 3070 Laptop, i9-11900H, 32 GB RAM). Python 3.11+ CLI tool called `wgo`. Windows-only.

## Required reading before starting work

1. `CONTEXT/CONTEXT.md` — domain glossary. Use these terms verbatim in code, tests, and commit messages.
2. `CONTEXT/CONTEXT-MAP.md` — where every context artifact lives (all under `CONTEXT/`).
3. `CONTEXT/prd/0001-windows-games-optimizer.md` — the PRD with user stories and module breakdown.
4. `CONTEXT/issues/0001-slices.md` — the 11 tracer-bullet slices and their dependencies.
5. `CONTEXT/adr/0001` through `0005` — locked architectural decisions. Do not contradict these.
6. `.sessions/INDEX.md` (if it exists) — most recent session handoff.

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
- **Commit messages** follow `<subject> [task #<id>]` format if a task ID is known. Keep the subject line under 72 chars.

## Push on task complete

When a task (todo) is marked completed, commit and push to `origin/main`. Never force-push. Never commit secrets. See `push-on-task-complete` skill.

## Repo

- GitHub: https://github.com/VrajGupta/windows-games-optimizer (private)
- Default branch: `main`
- Working directory: `C:\Users\cryptix\Desktop\Work\Windows Games Optimizer`
