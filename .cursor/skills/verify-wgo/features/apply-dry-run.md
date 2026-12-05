# Apply dry-run and revert

`wgo apply <name> --dry-run` runs a fresh diagnosis, prints the planned safe fixes in ADR 0006 order (power plan, NVIDIA DRS, Windows GPU preference, RTSS frame cap) with a WHY for each, prints the risky-fix advisories, and changes nothing. `wgo revert` with no snapshot reports there is nothing to revert. Real `apply` and real `revert` elevate and write system settings. This skill never runs them.

## Sub-features

- `apply-dry-run` prints the plan and `dry-run — nothing applied.` with no elevation, no snapshot and no system change.
- `revert-empty` exits 1 with "nothing to revert" before any elevation.

## How to get to it (user POV)

- `wgo apply "<name>" --dry-run [--symptom ...]`. This needs a build whose `wgo apply --help` lists `--dry-run`. Commit `096087b` (0.1.0) lacks it.
- `wgo revert`.
- Menu item 3 is plain apply. **Never drive it.**

## Driving it with verify-wgo.ps1

Preconditions:

- `cli-help-apply` must report `--dry-run` present. A missing option fails verification.
- The shell is not elevated, and the doctor's tripwire self-test passed.
- `WGO Verify Synthetic` is seeded with power plan High Performance and frame cap 60, so the plan is not empty.

- **Dry-run.** Step `apply-dry-run` runs guarded `wgo apply "WGO Verify Synthetic" --dry-run` with empty stdin. Pass needs all of: no tripwire (exit != 97), exit 0, `Planned safe fixes`, `Power plan:`, `RTSS frame cap`, `dry-run` in the output, no `<temp home>\.wgo\last_apply_snapshot.json`, and the same power-scheme GUID, synthetic GPU preference and synthetic RTSS `.exe.cfg` file existence before and after.
- **Revert, empty.** Step `revert-empty` runs guarded `wgo revert`. Exit 1, and no tripwire.

## Gotchas

- Dry-run still reads live state (powercfg, the RTSS profile file, NvAPI when the profile has `nvidia_settings`), so the plan text depends on the machine.
- Not exercised: the DRS step (the synthetic profile has no `nvidia_settings`) and the GPU-preference step (needs a WRONG_GPU finding, which a static diagnosis can't produce).
- Dry-run proves the plan, not a real apply or a revert round-trip. Both stay unverified by this skill on purpose, because they need UAC and real writes.
- Exit 97 with `WGO-VERIFY TRIPWIRE: <call>` means the build tried to elevate or write during dry-run. That is a product bug. Report it and never rerun without the guard.
- Gate on the help text, not the version. The version stays `0.1.0` across these builds.
