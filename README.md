# Windows Games Optimizer

`wgo` helps diagnose frame drops, stutter, wasted power and low GPU utilization on an Alienware m15 R6 with an RTX 3070 Laptop GPU. It samples the running game, explains the evidence behind each finding and saves a report under `~/.wgo/logs/`.

## Run it

On the target laptop, install from this checkout in PowerShell using `uv`:

```powershell
uv venv --python 3.11 .venv
uv pip install --python .\.venv\Scripts\python.exe -e ".[dev]"
.\.venv\Scripts\Activate.ps1
wgo setup
wgo profile
```

If the shell blocks activation, use `.\.venv\Scripts\wgo.exe` for each command. `wgo setup` checks the NVIDIA driver, RTSS, HWiNFO Remote Sensor and local profiles. On a fresh install, use `wgo add-game` to register the game's actual executable and give it a name.

With the game running, use its registered name:

```powershell
wgo diagnose "Fortnite" --symptom fps-low
wgo apply "Fortnite" --dry-run
```

A live diagnosis samples for about ten seconds. With the game closed, it reports the static checks that are still possible. Enable HWiNFO Remote Sensor on localhost port 27007 for CPU thermal observations. When a source is unavailable, the report identifies the missing evidence.

The preview explains available changes. To accept individual changes, run `wgo apply "Fortnite"`. Windows may prompt for elevation. `wgo revert` uses the before-snapshot from the last apply. Close the game before restarting it to pick up a changed GPU preference. Run `wgo` by itself for the interactive menu.

NVIDIA changes require an existing per-game driver profile and a setting that WGO can restore. WGO skips factory defaults and explains skipped changes. For RTSS profiles written by older WGO versions, revert can recover only the cap fields recorded in the old snapshot.

## Verification and development

```powershell
python -m pytest -q
python -m ruff check .
python -m mypy src/wgo
```

The read-only NVIDIA driver-settings smoke test is opt-in on the target laptop. The project verification skill drives the installed CLI with isolated profiles and records its output. See [verify-wgo](.cursor/skills/verify-wgo/SKILL.md).

Product requirements, decisions and historical handoffs live in [CONTEXT](CONTEXT/INDEX.md). New work is tracked in [GitHub Issues](https://github.com/vraj-ai/wgs/issues). For the delivery workflow and model routes, see [AGENTS.md](AGENTS.md).
