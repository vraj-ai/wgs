# Phase: architecture

**Project:** windows-games-optimizer
**Status:** complete
**Last updated:** 2026-06-26

## Objective

Lock the hard-to-reverse architectural decisions before implementation begins. Document each decision as an ADR so future agents don't re-litigate them.

## Key Decisions

- **ADR 0001: Language is Python 3.11+** — no PowerShell, no C#, no Rust. Single language across the whole tool.
- **ADR 0002: Telemetry via HWiNFO TCP + NVML + psutil** — HWiNFO's TCP "Remote Sensor" protocol on port 27007 (avoids the 12-hour Pro trial of Shared Memory); NVML (`nvidia-ml-py`) for NVIDIA GPU telemetry; psutil for processes/battery. LibreHardwareMonitor rejected because it can't expose PROCHOT/BDPROCHOT/THERMAL_STATUS_2.
- **ADR 0003: NVIDIA settings via NvAPIWrapper + pythonnet** — bridge to `NvAPIWrapper.Net.dll` via pythonnet's `clr.AddReference(path)`. Bundled as package data. NVIDIA Profile Inspector subprocess as documented fallback.
- **ADR 0004: Frame cap via RTSS profile files** — plain-text INI at `C:\Program Files (x86)\RivaTuner Statistics Server\Profiles\<game>.exe.cfg`. The `[Framerate]` section holds `Limit` and `LimitDenominator`. NVIDIA Max Frame Rate (DRS `0x10835002`) as fallback for anti-cheat-blocked games. In-game config for Fortnite only.
- **ADR 0005: Interactive CLI wizard with per-subcommand elevation** — `wgo` with no args → numbered menu. Read-only commands never elevate. Mutating commands call `ensure_elevated()` which re-launches via `ShellExecuteW` "runas" and exits the parent.

## Accomplishments

- [2026-06-26] Wrote and accepted ADRs 0001 through 0005.
- [2026-06-26] Verified all ADRs against research subagent findings (no contradictions).

## Artifacts

| Artifact | Path | Notes |
|---|---|---|
| ADR 0001 | `CONTEXT/adr/0001-language-is-python.md` | Python 3.11+ |
| ADR 0002 | `CONTEXT/adr/0002-telemetry-via-hwinfo-tcp-nvml-psutil.md` | HWiNFO TCP + NVML + psutil |
| ADR 0003 | `CONTEXT/adr/0003-nvidia-settings-via-nvapiwrapper-pythonnet.md` | pythonnet bridge |
| ADR 0004 | `CONTEXT/adr/0004-frame-cap-via-rtss-profile-files.md` | RTSS INI files |
| ADR 0005 | `CONTEXT/adr/0005-interactive-cli-wizard-with-per-subcommand-elevation.md` | Menu + per-subcommand UAC |

## Sessions

- [planning-and-slice-1](../.sessions/2026-06-26__planning-and-slice-1/handoff.md) — All 5 ADRs written and accepted

## Open Items

None. Architecture phase is complete. Implementation will follow the PRD's 20-module breakdown, slice by slice.
