# Handoff — Linear agent pipeline setup

**Date:** 2026-07-25
**Branch:** `chore/linear-agent-pipeline`
**Base:** `1921c5b`
**Setup commit:** `45833db`

## What was configured

- Added a Windows GitHub Actions quality gate at `.github/workflows/ci.yml` for Python 3.11, pytest, Ruff, and mypy.
- Updated `AGENTS.md` to make Linear team `WIN` the workflow authority and route agents through the repository-specific tracker, triage, and domain guidance.
- Added:
  - `docs/agents/issue-tracker.md`
  - `docs/agents/triage-labels.md`
  - `docs/agents/domain.md`
- Updated `README.md` and `CONTEXT/INDEX.md` to describe the implemented CLI and current diagnosis-first phase.
- Added a tracker mapping table to `CONTEXT/issues/0002-diagnosis-first-slices.md`, including the correct blocker/readiness state and a warning that GitHub issue #16 has a stale copied body.
- Configured the official Linear MCP endpoint at user scope: `https://mcp.linear.app/mcp`.

## Verification

Run after the final repository setup edit:

```text
python -m pytest -q       80 passed
python -m ruff check .    All checks passed!
python -m mypy src/wgo    Success: no issues found in 30 source files
git diff --check          passed
```

`actionlint` was not installed, so GitHub is the first full workflow-parser/run verification surface.

## Remaining account-level action

Linear MCP is configured but reports `Needs authentication`. Authenticate it once through Claude Code/Linear OAuth, then:

1. Inspect the live `WIN` workflow states and create/rename only the states required for `Planned → Agent Ready → Coding → Debugger Ready → Debugging → Done`.
2. Connect `VrajGupta/windows-games-optimizer` through Linear's GitHub integration.
3. Import GitHub issues #15–#19 once, preserving bodies and links.
4. Reconcile issue #16 against the authoritative Slice 14 specification in `CONTEXT/issues/0002-diagnosis-first-slices.md` before making it `Agent Ready`.
5. Record final `WIN-###` IDs in the tracker mapping table.
6. Keep synchronized GitHub issues read-only; do not mutate the legacy `ready-for-agent` labels.

## Skills installer status

`npx github:VrajGupta/skills init` was deferred at the user's direction after Windows returned `EPERM` while creating a cross-directory skill symlink. Existing locally installed pipeline skills were sufficient for this setup.

## Next implementation work

After Linear import:

- Slice 14 / historical GitHub #16 — unblocked, next on the diagnosis critical path.
- Slice 17 / historical GitHub #18 — independent and unblocked.
- Slice 15 remains blocked by Slice 14; Slice 16 by Slice 15; Slice 18 by Slices 16 and 17.
