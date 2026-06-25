# ADR 0005: Interactive CLI wizard with per-subcommand elevation

- **Status**: Accepted
- **Date**: 2026-06-26
- **Tags**: cli, ux, elevation

## Context

The user said: walk step-by-step, explain WHY each change helps, ask before risky changes, not familiar enough with CLI to recall subcommands. The tool also needs admin rights for system changes (power plans are user-level, but NVIDIA DRS writes and RTSS profile writes need admin).

## Decision

**`wgo` with no arguments → interactive numbered menu.** `wgo <subcommand>` → runs that command directly (for users who learn the commands). **Elevation is opt-in per subcommand**: read-only commands (`profile`, `diagnose`, `list`, `status`, `add-game`) never trigger UAC; mutating commands (`apply`, `revert`, `set`) call `ensure_elevated()` which re-launches via `ShellExecuteW` with verb `runas` and exits the non-elevated parent.

## Alternatives considered

- **GUI app (PyQt/Tkinter)** — Visual, can show telemetry charts. But: painful to test, overkill for one user, the user didn't ask for it, and we'd spend more time on the GUI than the optimizer logic.
- **Tray daemon** — Auto-detects launched games, auto-applies profiles. True "set and forget." But: detection of "which game just launched" is finicky on Windows, hides what it's doing (bad for learning), conflicts with the "explain WHY" requirement.
- **One-shot CLI commands only (no menu)** — Scriptable, composable. But the user explicitly said they can't recall commands from memory; the menu is the access path for them.
- **Always-elevate** — Simpler model (every run is admin). But: UAC prompts on every `wgo profile` are annoying and unsafe (read-only commands shouldn't need admin).

## Consequences

- Positive: User-friendly default (menu) with power-user escape hatch (subcommands). Elevation only when needed — read-only diagnosis never triggers UAC. Clean separation of profile authoring (user-level, `~/.wgo/`) from system mutation (admin).
- Negative: Two code paths (menu + subcommands) to maintain — mitigated by having the menu just call the same subcommand handlers. Elevation relaunch loses in-memory state — mitigated by re-reading profiles from disk in the elevated instance.
- Neutral: The menu prints "Next time, you can run `wgo diagnose` to skip this menu" hints to teach commands incrementally.
