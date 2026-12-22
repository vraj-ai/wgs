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

## Frontier models and delivery

Frontier models (Opus 5.6, Sonnet 5.6, Gemini 4 Neon, DeepSeek V4.1 Flash 1214, SWE 2.1 and Grok 4.7) can carry ambitious, end-to-end autonomous tasks. Give them the outcome, the hard rules and the verification command, and let them plan, build, verify and open the PR. Do not split the work into timid, step-by-step instructions or add check-ins the task does not need.

- Swarms and parallel subagents are allowed when the user has authorized them. Give each worker a bounded task, exclusive ownership of its edits, an acceptance test and evidence to return. The lead integrates the result and re-runs verification.
- Use the direct subscriptions: Claude, Google AI Pro, OpenCode Go, Devin Pro and xAI.
- Delivery follows `ship` v5.2.0 and `land` v2.1.0 from vraj-ai/skills. Work on a named branch and open the pull request ready for review, never as a draft. `land` drives it to merge-ready.
- Never push to `main`. Never merge, and never arm auto-merge. Merging needs the owner's explicit yes.
- Never commit secrets, tokens, cookies or `.env` files.
- Verification stays mandatory: run the Gate commands above. Keep the evidence with the PR.
- Every hard safety rule and PR quality standard elsewhere in this file still applies. Frontier capability widens scope; it does not relax a rule.
