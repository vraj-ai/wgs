# AGENTS.md — Windows Games Optimizer

Instructions for AI agents (and humans) working on this repo.

## Project

Personal Windows game-performance optimizer for one specific laptop (Alienware m15 R6, RTX 3070 Laptop, i9-11900H, 32 GB RAM). Python 3.11+ CLI tool called `wgo`. Windows-only.

## Required reading before starting work

Follow `docs/agents/domain.md`. At minimum, read the domain glossary, context map, current phase index, relevant PRD and slices, applicable ADRs, and latest relevant handoff under `CONTEXT/`.

## Agent skills

### Issue tracker

Use GitHub Issues in `vraj-ai/wgs` for active work. See [the tracker workflow](docs/agents/issue-tracker.md).

### Triage roles

Use [the GitHub triage guide](docs/agents/triage-labels.md) when selecting work. Follow [the T3 model routes](docs/agents/model-routing.md) when delegating.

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

# Read the NVIDIA DRS profile on the target laptop
$env:WGO_RUN_INTEGRATION = "1"
python -m pytest -m requires_nvidia
Remove-Item Env:WGO_RUN_INTEGRATION

# Lint + format
ruff check .
ruff format .

# Type check
mypy src/wgo

# Run the tool
wgo --version
wgo --help
wgo profile
```

## Conventions

- **All context artifacts live under `CONTEXT/`** — never at the repo root. This is a hard rule from the user.
- **Glossary is sacred.** When a term is used in code/tests/commits, it must match `CONTEXT/CONTEXT.md`. If a new term is needed, add it to the glossary in the same PR.
- **ADRs are for hard-to-reverse decisions only.** Don't write an ADR for something easily changed. See `CONTEXT/adr/ADR-FORMAT.md`.
- **Tests verify behavior, not implementation.** Never mock internal collaborators. Mock only at the adapter boundary (e.g. mock `wgo.gpu.nvml.get_gpu_state`, never `pynvml.nvmlDeviceGetTemperature`).
- **One test → one implementation cycle.** Don't write all tests first then all impl. Tracer-bullet vertical slices.
- **Read-only commands never elevate.** Mutating commands (`apply`, `revert`, `set`) call `ensure_elevated()`. See ADR 0005.
- **No comments in code unless explicitly asked.** Use clear names and let the type signatures/docstrings do the work.
- **Commit messages** keep the subject under 72 characters and include a `Refs: #N` trailer for tracked implementation work.

## Delivery

Use `/ship` to take an issue through implementation, verification and independent review on a named branch. Open a pull request against `main` with `Closes #N`. Drive the changed CLI surface using [verify-wgo](.cursor/skills/verify-wgo/SKILL.md). After a user-facing change run `/maintain-verification-skill` to check the feature map. Run `/snapshot` before a pause and `/resume-work` to continue.

Use `/land` to merge after Windows CI passes, an independent reviewer approves the current patch and the user has granted merge authority. Do not push implementation directly to `main`, force-push, or commit secrets.

## Repo

- GitHub: https://github.com/vraj-ai/wgs
- Default branch: `main`
- Run the commands from the root of the current checkout.
