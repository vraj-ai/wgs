# wgo verification map

This directory is the maintained source for verifying the user-facing behavior of the `wgo` CLI. Read this index before driving the app, then use the matching feature file as the recipe. Everything runs through `scripts/verify-wgo.ps1`. Read-only steps call `.venv\Scripts\wgo.exe` directly. `apply --dry-run` and `revert` go through `scripts/guarded_wgo.py`.

## Baseline preconditions

- Run from a normal PowerShell, not an elevated one. The harness refuses an elevated shell.
- The repo-root `.venv` has an editable install (`pip install -e ".[dev]"`).
- `USERPROFILE` is a throwaway `%TEMP%\wgo-verify-<run>\home`, so `~/.wgo` starts empty.
- `verify-wgo.ps1 -DoctorOnly` passes: wgo is imported from this worktree and the tripwire self-test exits 97.

## Driving conventions

- Each step is one `wgo` process with stdin from a file. Prompts read their answers from it, and EOF stands in for a user who presses nothing.
- Pass names with spaces as a single argv item (`"WGO Verify Synthetic"`).
- Assert on stable strings: subcommand names, section headers, `[OK]`/`[FAIL]` markers, `Report saved to`. Never assert on live values like CPU %, the battery or process names.
- Only the harness writes `profiles.json`, as a seeded fixture. `wgo add-game` needs a GUI file picker.

## Proof and skip reporting

- CLI proof is `<step>.cmd.txt` (argv + exit code) plus stdout, stderr and stdin under `%LOCALAPPDATA%\wgo-verify\runs\<run>\`.
- Saved diagnosis reports are copied into `reports/` and checked alongside stdout.
- System side effects are checked narrowly: the active power-scheme GUID, the synthetic game's HKCU GPU preference value, and whether its RTSS `.exe.cfg` file exists.
- Labels: CLI, SYNTHETIC, SYNTHETIC-STATIC, DRY-RUN, HARDWARE, LIVE-PROCESS, LIVE-GAME. A SYNTHETIC-STATIC pass is not a LIVE-GAME pass.
- SKIP gives the unmet precondition. Never report a skipped entry point as verified through another path.

## Feature entry contract

Each feature file has an H1, one behavior paragraph, then `Sub-features`, `How to get to it (user POV)`, `Driving it with verify-wgo.ps1`, and `Gotchas`.

## Features

- [CLI surface and menu](./cli-surface.md) covers `--version`, `--help`, per-command help and the numbered interactive menu.
- [Setup check](./setup.md) covers `wgo setup` dependency markers on empty and seeded profiles.
- [System profile](./profile.md) covers the `wgo profile` report sections and the hardware-dependent content.
- [Game registry](./game-registry.md) covers `list`, `list-games`, `detect`, `delete` and the `add-game` picker limit.
- [Diagnose](./diagnose.md) covers static synthetic diagnosis, the symptom picker, an unknown game, saved reports and the opt-in live-game run.
- [Apply dry-run and revert](./apply-dry-run.md) covers `wgo apply <name> --dry-run` behind the tripwire and `wgo revert` with no snapshot.
