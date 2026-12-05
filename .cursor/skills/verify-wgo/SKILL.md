---
name: verify-wgo
description: Drive the installed `wgo` Windows Games Optimizer CLI the way a user does (help, interactive menu, setup, profile, list/detect, diagnose, and `apply --dry-run`) in a throwaway user profile, with no system writes and no UAC, and keep the proof outside the repo. Use it to prove a CLI change works on the real Windows machine, not just in unit tests.
---

# verify-wgo

`wgo` is a short-lived Windows console CLI. There is no server to start. Each check runs one process with stdin, stdout and stderr redirected to files, then reads its exit code. `scripts/verify-wgo.ps1` runs the whole journey.

## Safety contract

- Never run plain `wgo apply`, or `wgo revert` against a real snapshot. Both call `ensure_elevated()` (ADR 0005) and write the power plan, NVIDIA DRS, the HKCU GPU preference and RTSS profiles. Never drive menu item 3, which is plain apply.
- Read-only steps run the installed `.venv\Scripts\wgo.exe` directly.
- `apply --dry-run` and `revert` run through `scripts/guarded_wgo.py` instead. It calls the same `wgo.cli.main` after replacing every mutating adapter (`set_*`, `write_*`, `save_*`, `delete_*`, `restore_*`, `relaunch_*`, `ensure_*` in the elevation, power, nvapi, assignment, rtss, snapshot, apply and revert modules), `shell32.ShellExecuteW` (the UAC path) and the `winreg` create/set/delete calls with a tripwire. The tripwire exits 97 before anything is written.
- The script and the guard both refuse an elevated shell.
- `USERPROFILE` is set to `%TEMP%\wgo-verify-<run>\home`, so `~/.wgo` is a fresh, empty, per-run directory. Runs don't share state.
- Side-effect checks are deliberately narrow. They compare the active power-scheme GUID, the synthetic game's HKCU GPU preference value, the existence of its RTSS `.exe.cfg` file, and whether the real `~\.wgo` changed (compared in memory only). Nothing else from the registry or the user profile goes into the evidence.

## Launch

The repo-root `.venv` must exist with an editable install: `python -m venv .venv; .\.venv\Scripts\pip install -e ".[dev]"`. The script resolves the repo from its own location and uses `<repo>\.venv\Scripts\python.exe` and `wgo.exe`. To use another checkout or env, pass `-Source <repo>` or `-Python <env>\Scripts\python.exe`, where the env's Scripts directory also has `wgo.exe`.

## Doctor

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .cursor\skills\verify-wgo\scripts\verify-wgo.ps1 -DoctorOnly
```

The doctor is read-only. It passes when the shell is not elevated, `wgo` in the venv imports from `<repo>\src\wgo` (the editable install), every tripwire is armed, and the guard self-test exits 97. The self-test calls apply's elevation entry point to prove it is blocked without showing a UAC prompt.

## Drive

From the repo root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .cursor\skills\verify-wgo\scripts\verify-wgo.ps1
```

| Flag | Adds |
|---|---|
| `-Nvidia` | HARDWARE: the read-only live DRS integration test (`test_live_drs_read_on_real_hardware`, run with `WGO_RUN_INTEGRATION=1`). It reads the base DRS profile and never saves. |
| `-LiveGameExe "<path to game.exe>"` | LIVE-GAME: registers the exe and runs `wgo diagnose ... --symptom fps-low` with a 10 s live sample. Start the game first. |
| `-KeepProfile` | Keeps the temp home for inspection. Delete it yourself afterwards. |
| `-TimeoutSeconds N` | Kills a stuck child process by its own PID. Default 120. |

The journey order: doctor, then CLI surface and menu, then `setup` on an empty profile, then `profile`, then seed the synthetic game, then `list`/`detect`, then static diagnosis and a LIVE-PROCESS diagnosis of a running fixture, then guarded `revert` with no snapshot, then guarded `apply --dry-run`, then the optional LIVE-GAME and HARDWARE steps, then the isolation check and cleanup. The recipes are in `features/`.

The synthetic game `WGO Verify Synthetic` is written straight into the temp `profiles.json` (power plan High Performance, frame cap 60, an empty exe that never runs). The script doesn't use `add-game` because it needs a GUI file picker. A diagnosis of the synthetic game is labelled **SYNTHETIC-STATIC**. The diagnostics themselves are real (power plan, battery, processes, NVML, HWiNFO probe), but no game was running, so it never counts as a LIVE-GAME result.

### `apply --dry-run`

- **Requires** a build whose `wgo apply --help` lists `--dry-run`. Commit `096087b` doesn't have it. The version string is `0.1.0` either way, so the script gates on the help text and reports SKIP when the flag is missing.
- **Proves:** there was no elevation or write attempt, exit 0, the plan included the power-plan and RTSS steps, the output said "dry-run", no snapshot was written, and the scheme GUID, the synthetic GPU preference and the RTSS file were unchanged.
- **Limits:**
  - Dry-run still reads live state (powercfg, the RTSS file, and NvAPI when the profile has `nvidia_settings`) and runs a fresh diagnosis, so the plan text depends on the machine.
  - The DRS step and the GPU-preference step are not exercised. The synthetic profile has no `nvidia_settings`, and a static diagnosis can't produce WRONG_GPU.
  - It proves the plan only. It does not prove that a real apply works or that a revert round-trip restores anything.
  - If it ever exits 97 with `WGO-VERIFY TRIPWIRE: <call>`, that is a product bug. Never rerun it unguarded.

The default drive also launches a disposable loopback ping at the registered path. `detect-running-fixture` checks the PID and `diagnose-running-fixture` checks that its saved report contains multiple live samples. The harness terminates its fixture.

## Evidence

- Location: `%LOCALAPPDATA%\wgo-verify\runs\<yyyyMMdd-HHmmss>-<pid>\`, outside the repo and outside `%TEMP%`. The script refuses an evidence root inside the repo. The last line of output is `EVIDENCE: <dir>`.
- Files:
  - `<step>.cmd.txt` (runner, argv, exit code), plus `<step>.stdin.txt`, `<step>.stdout.txt` and `<step>.stderr.txt`.
  - `reports/`: diagnosis reports copied from the temp `~/.wgo/logs`.
  - `system-before.txt` / `system-after.txt`: the narrow state lines.
  - `doctor.txt`: version, short HEAD, dirty path count.
  - `summary.md` / `summary.json`.
  - `nvidia-integration.txt`, with `-Nvidia`.
- `profile` and `diagnose` stdout contain the machine's top process names. That is the product's own output, kept as-is.
- Status meanings: PASS and FAIL are assertions. INFO is a recorded hardware fact. SKIP is an unmet precondition and is never a pass. Script exit 0 means there was no FAIL.

## Hardware-dependent checks

`setup-hw-*` (HWiNFO Remote Sensor on 127.0.0.1:27007, NVIDIA driver, RTSS install) and `profile-hw-gpu` (NVML) are INFO rows. `nvidia-drs-read` needs the driver and the bundled NvAPIWrapper. `live-diagnose` needs a running game. Every other assertion checks structure (headers, markers, exit codes, saved files), never live values.

## Cleanup

In its `finally` block, the script deletes only the `%TEMP%\wgo-verify-<run>` directory it created and kills only the child processes it started. The evidence directory always survives. If a run is killed hard, delete the leftover `%TEMP%\wgo-verify-<run>` by hand.

## Helpers

- `scripts/verify-wgo.ps1`: the journey (commands above).
- `scripts/guarded_wgo.py`: a guarded entry point you can call by hand, e.g. `.\.venv\Scripts\python.exe -B .cursor\skills\verify-wgo\scripts\guarded_wgo.py apply "<name>" --dry-run` with `USERPROFILE` set to a scratch home. Set `WGO_VERIFY_GUARD_MODE=list` to print the guarded calls, or `selftest` to prove the fence.

Keep `features/` current with `/maintain-verification-skill`.
