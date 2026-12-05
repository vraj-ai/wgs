# CLI surface and menu

`wgo` prints its version and help for every subcommand. Run with no arguments, it shows a numbered menu that runs the same handlers as the subcommands, prints the equivalent subcommand as a hint after each action, and exits on `9` or EOF.

## Sub-features

- `cli-version` prints `wgo <version>`.
- `cli-help` lists profile, add-game, list, list-games, delete, detect, apply, revert, diagnose, setup.
- `cli-help-diagnose` shows `--symptom` with fps-low, stutter, wasted-power, gpu-underused.
- `cli-help-apply` shows whether `--dry-run` exists. This gates the dry-run feature.
- `menu-exit` shows 9 numbered items and exits 0.
- `menu-list` runs item 6 (List saved games) and prints the "Next time, you can run `wgo list`" hint.

## How to get to it (user POV)

- `wgo --version`, `wgo --help`, `wgo <command> --help`.
- `wgo` with no arguments, then type a number.

## Driving it with verify-wgo.ps1

Preconditions:

- The doctor passes. The temp profile is empty, so the menu's list action has no games to show.

- **Version.** Step `cli-version` runs `wgo --version`. Exit 0, and stdout contains `wgo 0.1.0` (the version imported from source).
- **Help.** Step `cli-help` runs `wgo --help`. Exit 0, and each subcommand starts an indented line.
- **Per-command help.** Steps `cli-help-diagnose` and `cli-help-apply` run `wgo diagnose --help` and `wgo apply --help`.
- **Menu exit.** Step `menu-exit` runs `wgo` with stdin `9`. Exit 0, the header `what do you want to do?` appears, and there are 9 numbered lines.
- **Menu action.** Step `menu-list` runs `wgo` with stdin `6`,`9`. Stdout has `No profiles yet` and the `wgo list` hint.

## Gotchas

- argparse wraps long subcommand names (`list-games`) onto their own line. Match `^    <name>(\s|$)`, not `<name> `.
- Menu item numbers are positional. If an item is added, `9` stops meaning Exit. Update the menu steps and this file together.
- Menu items 2 (diagnose) and 3 (apply) read a game name from stdin. Never drive menu item 3: it calls plain apply, which elevates (the tripwire would end the run with exit 97).
