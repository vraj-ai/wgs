# Diagnose

`wgo diagnose <name>` asks what is wrong (or takes `--symptom`), takes a 10 s live sample when the game is running or says plainly that it is not and runs the static checks, prints the static checks and ranked findings, and saves `~/.wgo/logs/<ts>-<game>-<symptom>.txt`. It never elevates.

## Sub-features

- `diagnose-synthetic` runs a static diagnosis of a non-running synthetic game with `--symptom stutter` and saves a report.
- `diagnose-picker` shows the interactive symptom picker. Stdin `3` picks wasted-power.
- `diagnose-unknown` exits 1 with `no game named` for an unregistered game.
- `live-diagnose` (opt-in) runs a live sample of a real running game.

## How to get to it (user POV)

- `wgo diagnose "<name>" [--symptom fps-low|stutter|wasted-power|gpu-underused]`.
- Menu item 2: type the game name, then pick the symptom.

## Driving it with verify-wgo.ps1

Preconditions:

- `WGO Verify Synthetic` is seeded with a frame cap of 60 via rtss, and its exe is not running.

- **Static, by flag (SYNTHETIC-STATIC).** Step `diagnose-synthetic` runs `wgo diagnose "WGO Verify Synthetic" --symptom stutter`. Exit 0, stdout has `is not running` and `Report saved to <temp home>\.wgo\logs\...-wgo-verify-synthetic-stutter.txt`. The saved report has `Symptom: stutter`, `static only` and `60 fps via rtss`, and is copied to `reports/`.
- **Picker.** Step `diagnose-picker` runs `wgo diagnose "WGO Verify Synthetic"` with stdin `3`. Stdout has `What is wrong?` and the report name ends `-wasted-power.txt`.
- **Unknown game.** Step `diagnose-unknown` runs `wgo diagnose "No Such Game" --symptom fps-low`. Exit 1, and stderr has `no game named`.
- **Running fixture (LIVE-PROCESS).** The harness starts a copy of the Windows ping executable at the registered path. The saved report must contain that PID and multiple live samples. This tests the live telemetry path with a lightweight workload.
- **Live game (LIVE-GAME, opt-in).** Start the game, then run `verify-wgo.ps1 -LiveGameExe "<full path to exe>"`. Step `live-diagnose` registers `WGO Verify Live` and expects `is running (PID`, plus `Live sample` in the saved report.

## Gotchas

- SYNTHETIC-STATIC uses real system readings with the fixture closed. LIVE-PROCESS exercises a running fixture. Only LIVE-GAME samples an actual game workload.
- Findings vary with machine load (background-hog findings can name the harness's own `python.exe`). Assert on structure, not on which findings fired.
- If `-LiveGameExe` is given but the game is not running, `live-diagnose` FAILs by design. Start the game first. Don't drop the check.
- Empty stdin without `--symptom` defaults to fps-low with `No input — defaulting`.
- Menu item 2 is not driven by the journey.
