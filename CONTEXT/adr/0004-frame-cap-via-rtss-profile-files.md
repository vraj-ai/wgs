# ADR 0004: Frame cap via RTSS profile files

- **Status**: Accepted
- **Date**: 2026-06-26
- **Tags**: frame-cap, rtss, nvidia

## Context

Per-game frame caps are required: Fortnite = 300 (external) / 240 (built-in), Forza = balanced, Hollow Knight = capped at refresh to stop the 4000 fps waste. Three mechanisms compete: RTSS per-application profile files (INI), NVIDIA Max Frame Rate (DRS), in-game config files.

## Decision

**Use RTSS per-application profile files as the primary frame cap mechanism.** Use NVIDIA Max Frame Rate as the fallback for games that block RTSS injection (e.g. anti-cheat). Use in-game config edits only for Fortnite (where `FrameRateLimit=` in `GameUserSettings.ini` is reliable and lower-latency than any external cap).

## Alternatives considered

- **NVIDIA Max Frame Rate only** — Works, per-app, in DRS. But adds ~2 frames of latency vs RTSS's ~1 frame. For a 240/300 Hz competitive Fortnite player, that latency matters.
- **In-game config only** — Fortnite has it (`FrameRateLimit=`), but Hollow Knight (Unity PlayerPrefs binary blob) and Forza Horizon 5/6 (Microsoft Connected Storage binary blob) do not. Not universal.
- **RTSS shared memory API** — Would let us set the cap programmatically without touching files. But RTSS exposes no documented IPC API for setting limits; the file is the contract.

## Consequences

- Positive: One universal mechanism (RTSS file) covers all games. Lowest latency. Only the frame limiter keys need to change in the INI file. Per-app profile auto-activates when RTSS detects the matching exe.
- Negative: RTSS must not be running when we write the file (it would overwrite on exit) — or we write the file and signal RTSS to reload. `C:\Program Files (x86)\RivaTuner Statistics Server\Profiles\` requires admin write access. The optimizer's `apply` command is already elevated (see ADR 0005), so this is consistent.
- Neutral: Installed RTSS templates use the full executable name plus `.cfg`, for example `FortniteClient-Win64-Shipping.exe.cfg`. In `[Framerate]`, `Limit=60` and `LimitDenominator=1` request 60 fps. A zero limit disables the cap. WGO retains the older `.rtss` filename only when reverting snapshots created by earlier versions.
