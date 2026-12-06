# AGENTS.md — Windows Games Optimizer

`wgo` is a Windows-only Python CLI that diagnoses and fixes game performance on one laptop (Alienware m15 R6, RTX 3070 Laptop, i9-11900H). Set it up as described in [README.md](README.md).

## Gate

Run the CI checks before you hand off:

```powershell
python -m pytest -q; python -m ruff check .; python -m ruff format --check .; python -m mypy src/wgo
```

## Judgment calls no check catches

- Never run plain `wgo apply` or `wgo revert` here to try a change. They elevate and write the power plan, NVIDIA driver settings, the registry and RTSS profiles. Use `wgo apply <name> --dry-run` or unit tests with adapter doubles.
- Mock at the adapter boundary, such as `wgo.gpu.nvml.get_gpu_state`. Fake the third-party call behind an adapter only in that adapter's own tests.
- Build in vertical slices: one failing test, then the code that passes it.

## Enforced rules

| Rule | Enforced by |
| --- | --- |
| Read-only commands never elevate | `test_only_mutating_commands_reach_uac_elevation` |
| No new code comments | `test_source_comments_never_grow` |
| Context artifacts live under `CONTEXT/` | `test_markdown_lives_in_its_designated_place` |
| Docs name real commands, paths and links | `test_living_docs_name_real_commands_and_paths`, `test_markdown_links_resolve` |
| Commit subject ≤ 72 chars; `Refs: #N` when Python source changes | `test_branch_commit_messages_follow_the_convention` |
| Formatting | `ruff format --check` in CI |

All of these live in `tests/unit/test_repo_rules.py`. When a correction repeats, add a check there rather than a line here.
