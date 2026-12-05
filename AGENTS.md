# AGENTS.md — Windows Games Optimizer

`wgo` is a Windows-only Python CLI that diagnoses and fixes game performance on one laptop (Alienware m15 R6, RTX 3070 Laptop, i9-11900H). Set it up as described in [README.md](README.md).

## Gate

Run the CI checks before you hand off:

```powershell
python -m pytest -q; python -m ruff check .; python -m ruff format --check .; python -m mypy src/wgo
```

## Judgment calls no check catches

- Never run plain `wgo apply` or `wgo revert` here to try a change. They elevate and write the power plan, NVIDIA driver settings, the registry and RTSS profiles. Use `wgo apply <name> --dry-run`, unit tests with adapter doubles, or [verify-wgo](.cursor/skills/verify-wgo/SKILL.md).
- Mock at the adapter boundary, such as `wgo.gpu.nvml.get_gpu_state`. Fake the third-party call behind an adapter only in that adapter's own tests.
- Use the terms in [CONTEXT/CONTEXT.md](CONTEXT/CONTEXT.md). Add a missing term there in the same change.
- Write an ADR only for a hard-to-reverse decision. If a change conflicts with an ADR, say so instead of overriding it.
- Build in vertical slices: one failing test, then the code that passes it.

For product history, read [docs/agents/domain.md](docs/agents/domain.md).

## Delivery

GitHub Issues in `vraj-ai/wgs` hold the queue; see [the tracker workflow](docs/agents/issue-tracker.md), [triage](docs/agents/triage-labels.md) and [model routes](docs/agents/model-routing.md). Use `/ship` on a named branch and open a PR against `main` with `Closes #N`. Use `/land` only after Windows CI passes, an independent reviewer approves the current patch and the user grants merge authority. Never push implementation to `main` or force-push.

## Enforced rules

| Rule | Enforced by |
| --- | --- |
| Read-only commands never elevate (ADR 0005) | `test_only_mutating_commands_reach_uac_elevation` |
| No new code comments | `test_source_comments_never_grow` |
| Context artifacts live under `CONTEXT/` | `test_markdown_lives_in_its_designated_place` |
| Docs name real commands, paths and links | `test_living_docs_name_real_commands_and_paths`, `test_markdown_links_resolve` |
| Glossary symptoms match the CLI | `test_glossary_symptoms_match_the_cli` |
| ADRs are numbered and carry a status | `test_adrs_are_numbered_and_carry_status` |
| Commit subject ≤ 72 chars; `Refs: #N` when `src/` changes | `test_branch_commit_messages_follow_the_convention` |
| Formatting | `ruff format --check` in CI |

All of these live in `tests/unit/test_repo_rules.py`. When a correction repeats, add a check there rather than a line here.
