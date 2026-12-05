# GitHub Issues

[GitHub Issues](https://github.com/vraj-ai/wgs/issues) holds the active queue. The historical Linear identifiers in the July handoff identify earlier work.

1. Read the issue, its comments, dependencies and any open PR. Continue an existing branch when one already owns the work.
2. Use `/issues` to file a separately verifiable outcome with its acceptance criteria, verification command and corresponding CLI journey.
3. Use `/ship` to build and verify the change on a named branch. Include `Refs: #N` in commits and `Closes #N` in the PR against `main`.
4. Record the Windows checks, observed CLI behavior, hardware limitations and independent review in the PR. Use `/land` with explicit merge authority. GitHub closes linked issues when the PR merges.

The archived phase-2 imports (#13–#19) retain their original history.
