# Triage roles

The engineering skills use canonical triage roles. In this repository, active pipeline roles map to Linear workflow states, not GitHub labels.

| Canonical role | Linear representation | Meaning |
| --- | --- | --- |
| `needs-triage` | `Planned` plus a triage note | Maintainer must evaluate or refine the issue |
| `needs-info` | `Planned` plus a blocking comment | Waiting for information; not implementation-ready |
| `ready-for-agent` | `Agent Ready` | Fully specified, unblocked, and ready for an agent |
| `ready-for-human` | `Planned` plus an explicit human-only note | Requires a manual, interactive, or account-level action |
| `wontfix` | Team cancellation state | Deliberately not being actioned; use the exact live state name |

## Rules

- Match every workflow state against the live `WIN` team before writing it.
- Workflow **state** is canonical; Linear labels are descriptive metadata only.
- Re-read the issue after every state mutation.
- Keep blocked tickets in `Planned` and record their blocker relationships.
- Never create GitHub stage labels for synchronized work.
- The historical GitHub `ready-for-agent` label is non-authoritative and must not be mutated by agents after Linear linking.

See `docs/agents/issue-tracker.md` for the complete stage protocol.