# Issue tracker: Linear

Linear is the planning and workflow authority for this repository.

- Workspace: [Windows Game Optimizer](https://linear.app/windows-game-optimizer)
- Team: [WIN](https://linear.app/windows-game-optimizer/team/WIN/all)
- Issue identifiers: `WIN-###`
- GitHub repository: [VrajGupta/windows-games-optimizer](https://github.com/VrajGupta/windows-games-optimizer)

## Authority

Use Linear for issue creation, workflow state, assignment, dependencies, comments, and closure. After the GitHub integration is connected, GitHub Issues are a read-only legacy/import surface. Never use GitHub issue labels or state changes to move synchronized work through the pipeline.

If chat, GitHub, and Linear disagree, re-read Linear. Linear wins.

## Workflow

Use the exact workflow state names returned by the live `WIN` team. The intended pipeline is:

```text
Planned → Agent Ready → Coding → Debugger Ready → Debugging → Done
```

- **Planned** — specified or being planned, but blocked or not ready for implementation.
- **Agent Ready** — unblocked and ready for the planner/coder pipeline.
- **Coding** — claimed by the coding role; exactly one ticket per run unless batch work is explicitly authorized.
- **Debugger Ready** — implementation and its Verification-command completed; awaiting an independent checker.
- **Debugging** — claimed by the independent debugger.
- **Done** — independently accepted and its evidence recorded.

A blocked ticket stays in `Planned`; blocked does not mean failed. Match state names against the live team before every mutation. Re-read the issue after every write and include the observed state in the evidence comment.

## Ticket protocol

1. Read `docs/agents/domain.md` and the relevant project context before selecting work.
2. Fetch the Linear issue, comments, dependencies, and exact Verification-command.
3. Confirm all blockers are `Done` before moving it to `Agent Ready` or `Coding`.
4. Claim one issue and move it through only the transition owned by the current role.
5. Record concise evidence in Linear, then re-read the issue to verify the write.
6. Do not mutate the corresponding GitHub issue, including its labels, comments, assignment, or state.

## Branches, commits, and pull requests

Use Linear's generated branch name when available. Otherwise use:

```text
fix/WIN-123-short-slug
feat/WIN-123-short-slug
```

Every implementation commit must include a trailer:

```text
Refs: WIN-123
```

Open a pull request against `main`, link the Linear issue, and preserve the ticket's acceptance criteria and Verification-command in the PR description. A PR or CI result is evidence; Linear remains the workflow authority.

## Existing GitHub issues

GitHub issues `#15`–`#19` predate this configuration. Import/link them once through Linear's supported GitHub importer, then record their `WIN-###` mappings in `CONTEXT/issues/0002-diagnosis-first-slices.md`. Do not independently recreate them, and do not enable multiple sync/import paths.

The existing `ready-for-agent` GitHub label is legacy metadata. Do not add, remove, or use it for synchronized work unless Linear's documented integration behavior has been verified to make that mutation safe.

## Authentication failures

If Linear authentication expires or an integration write cannot be performed, reauthenticate once. If access still fails, stop tracker writes and report the exact blocked action. Never substitute `gh issue` writes for a failed Linear write and never repeatedly retry OAuth.