# Session index — windows-games-optimizer

Each row is one session. Read the most recent first. The "Next action" column
is copied from each session's "Immediate next action" section — it tells you
where the work is at a glance.

| Date | Session folder | Summary | Next action |
|---|---|---|---|
| 2026-06-26 | [diagnosis-first-planning](2026-06-26__diagnosis-first-planning/handoff.md) | Planned phase 2 (`/part1`): ADR 0006 diagnosis-first, PRD 0002, issues 12–18. Found + scoped fixes for two mislabeled bugs (NVML `_v2` names, RTSS `RivaTuner` typo) | Run `/part2` (or `/tdd`) starting at **issue 12** (NVML + setup bugfixes — unblocks GPU telemetry) |
| 2026-06-26 | [slices-2-through-11](2026-06-26__slices-2-through-11/handoff.md) | Implemented Slices 2-11 via TDD; 57 tests passing; ruff/mypy clean; verified `wgo setup`/`profile`/`list` end-to-end | Enable HWiNFO Remote Sensor on port 27007 and re-run `wgo setup` to verify thermal sensors flow; investigate NVML/Python 3.14 runtime issue |
| 2026-06-26 | [planning-and-slice-1](2026-06-26__planning-and-slice-1/handoff.md) | Grilling, PRD, 11 issues, ADRs 0001-0005, Slice 1 skeleton complete and green | Pick up Slice 2 (issue #2): wgo profile reads battery, power plan, and top processes |
