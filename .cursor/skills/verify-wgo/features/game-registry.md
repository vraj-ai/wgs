# Game registry

Users register games (friendly name + exe path) in `~/.wgo/profiles.json`, list them, delete them, and ask which registered game is running right now.

## Sub-features

- `list` prints the NAME / TARGET FPS / MONITOR / EXE table, or `No profiles yet` when empty.
- `list-games` is an alias for `list`.
- `detect` reports `No registered game is currently running.`, `Detected: <name> (<exe>, PID n)`, or a pick list.
- `delete <name>` removes a profile.
- `add-game` asks for a name, then opens a tkinter file picker.

## How to get to it (user POV)

- `wgo list`, `wgo list-games`, `wgo detect`, `wgo delete "<name>"`, `wgo add-game`.
- Menu items 5 (add), 6 (list), 7 (detect).

## Driving it with verify-wgo.ps1

Preconditions:

- The harness has seeded `WGO Verify Synthetic` into the temp `profiles.json`, with a disposable executable path.

- **Empty list.** Step `menu-list` (menu item 6) prints `No profiles yet` before seeding.
- **List.** Step `list` runs `wgo list`. Exit 0, and the table includes `WGO Verify Synthetic`.
- **Detect.** Step `detect` runs `wgo detect`. Exit 0 and `No registered game is currently running.`
- **Running process.** `detect-running-fixture` starts a loopback ping from the registered path and checks its PID in the CLI output. The harness stops that process after the live diagnosis. **Other entry points:** `list-games` and `delete`. To cover `delete`, run guarded `wgo delete "WGO Verify Synthetic"` (it writes only the temp `profiles.json`), then `wgo list` should show `No profiles yet`.

## Gotchas

- `add-game` can't be driven headless (a GUI file picker). The seeded fixture stands in for it, so `add-game` stays unverified until someone drives the picker.
- `profiles.json` must be UTF-8 **without** a BOM. A BOM makes wgo print "profiles.json is malformed" and start empty.
- `detect` matches on the resolved exe path, so a stand-in process has to run from exactly the registered path.
