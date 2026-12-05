"""Slice 16 RED tests: symptom-driven `wgo diagnose`, saved report, degraded static.

Covers:

* the symptom picker (prompted, mocked stdin) and the scriptable `--symptom` flag
* the live path — 10 s `LiveSample` (INV-SAMPLE-1), ranked findings, saved report
* the degraded static path (INV-FAIL-NOGAME) — never refuses, still writes a report
* the report surfacing the observed GPU assignment, *including* `"unknown"`
* INV-SEC-1 — `wgo diagnose` never elevates

Every test runs against a temp `~/.wgo` and mocked adapters. `take_live_sample`
is always mocked, so no test ever waits a real 10 seconds.
"""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from wgo.detection import DetectionResult, ProcessMatch
from wgo.diagnosis import reporter
from wgo.diagnosis.engine import Symptom
from wgo.diagnosis.sampler import LiveSample, TopConsumer
from wgo.gpu.nvml import GpuState
from wgo.profiles import GameProfile
from wgo.sensors.hwinfo import SensorSnapshot
from wgo.system.power import BatteryState, PowerPlan

GAME = GameProfile(
    name="Fortnite",
    exe_path=r"C:\Games\Fortnite\FortniteClient-Win64-Shipping.exe",
)

CAPPED_GAME = GameProfile(
    name="Fortnite",
    exe_path=r"C:\Games\Fortnite\FortniteClient-Win64-Shipping.exe",
    frame_cap=141,
)

#: `<ts>-<game>-<symptom>.txt` — the name pattern the ticket specifies.
REPORT_NAME_RE = re.compile(
    r"^\d{8}T\d{6}-[a-z0-9][a-z0-9-]*-"
    r"(?:fps-low|stutter|wasted-power|gpu-underused)\.txt$"
)


def _sample(**overrides: Any) -> LiveSample:
    base: dict[str, Any] = {
        "gpu_util_min": 91.0,
        "gpu_util_avg": 98.0,
        "gpu_util_max": 100.0,
        "gpu_power_avg_w": 115.0,
        "peak_cpu_thread_pct": 34.0,
        "any_prochot": False,
        "any_bdprochot": True,
        "top_consumer": TopConsumer(name="chrome.exe", peak_cpu_pct=34.0),
        "samples_taken": 20,
        "nvml_available": True,
        "hwinfo_available": True,
        "psutil_available": True,
    }
    base.update(overrides)
    return LiveSample(**base)


def _gpu_state(available: bool = True) -> GpuState:
    if not available:
        return GpuState.unavailable()
    return GpuState(
        name="NVIDIA GeForce RTX 3070 Laptop GPU",
        utilization_pct=98.0,
        temperature_c=72.0,
        power_w=115.0,
        power_limit_w=125.0,
        clock_mhz=1700.0,
        memory_clock_mhz=7000.0,
        vram_used_mb=6000.0,
        vram_total_mb=8000.0,
        available=True,
    )


@pytest.fixture
def wgo_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirect `~/.wgo` at the config seam so no test touches the real profile."""
    home = tmp_path / ".wgo"
    monkeypatch.setattr("wgo.config.WGO_HOME", home)
    monkeypatch.setattr("wgo.config.PROFILES_PATH", home / "profiles.json")
    monkeypatch.setattr("wgo.config.SNAPSHOT_PATH", home / "last_apply_snapshot.json")
    monkeypatch.setattr("wgo.config.LOG_DIR", home / "logs")
    return home


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, wgo_home: Path) -> SimpleNamespace:
    """Mock every adapter the reporter reaches for. No hardware, no real sampling."""
    state = SimpleNamespace(
        home=wgo_home,
        logs=wgo_home / "logs",
        game=GAME,
        sample_calls=[],
        gpu_pid_calls=[],
        sample=_sample(),
        process_gpu="dgpu",
        running_pid=None,
    )

    monkeypatch.setattr(
        reporter, "get_game", lambda name: state.game if name == GAME.name else None
    )
    monkeypatch.setattr(
        reporter, "get_battery_state", lambda: BatteryState(power_plugged=True, percent=100.0)
    )
    monkeypatch.setattr(
        reporter, "get_power_plan", lambda: PowerPlan(guid="{guid}", name="Balanced")
    )
    monkeypatch.setattr(
        reporter,
        "list_processes",
        lambda **kwargs: [
            SimpleNamespace(name="chrome.exe", pid=10, cpu_percent=34.0, rss_mb=500.0)
        ],
    )
    monkeypatch.setattr(reporter, "get_gpu_state_or_unavailable", lambda: _gpu_state())
    monkeypatch.setattr(
        reporter,
        "read_sensors",
        lambda: SensorSnapshot(
            available=True,
            cpu_temp_c=85.0,
            prochot=False,
            bdprochot=True,
            vrm_temp_c=95.0,
        ),
    )

    def _detect(profiles: Any) -> DetectionResult:
        if state.running_pid is None:
            return DetectionResult(profile=None, pid=None, match_count=0, all_matches=[])
        match = ProcessMatch(profile=profiles[0], pid=state.running_pid)
        return DetectionResult(
            profile=profiles[0],
            pid=state.running_pid,
            match_count=1,
            all_matches=[match],
        )

    monkeypatch.setattr(reporter, "detect_running_game", _detect)

    def _get_process_gpu(pid: int) -> str:
        state.gpu_pid_calls.append(pid)
        return str(state.process_gpu)

    monkeypatch.setattr(reporter, "get_process_gpu", _get_process_gpu)

    def _take_live_sample(duration_s: float = 10.0, interval_s: float = 0.5) -> LiveSample:
        state.sample_calls.append((duration_s, interval_s))
        return state.sample

    monkeypatch.setattr(reporter, "take_live_sample", _take_live_sample)
    return state


def _feed_stdin(monkeypatch: pytest.MonkeyPatch, answers: list[str]) -> list[str]:
    """Mock stdin with `answers`; returns the list of prompts input() was given."""
    seen: list[str] = []
    it = iter(answers)

    def _input(prompt: str = "") -> str:
        seen.append(prompt)
        try:
            return next(it)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr("builtins.input", _input)
    return seen


def _only_report(logs: Path) -> Path:
    files = sorted(logs.glob("*.txt"))
    assert len(files) == 1, f"expected exactly one report, found {[f.name for f in files]}"
    return files[0]


# --------------------------------------------------------------------------
# Symptom picker
# --------------------------------------------------------------------------


def test_diagnose_prompts_for_symptom_and_lists_all_four(
    env: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env.running_pid = 4242
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0

    out = capsys.readouterr().out
    for spelling in ("fps-low", "stutter", "wasted-power", "gpu-underused"):
        assert spelling in out, f"symptom {spelling!r} not offered in the picker"


def test_symptom_choice_reaches_the_engine(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The picked symptom must be the one `diagnose()` ranks with."""
    env.running_pid = 4242
    captured: dict[str, Any] = {}
    real_diagnose = reporter.diagnose

    def _spy(*args: Any, **kwargs: Any) -> Any:
        captured.update(kwargs)
        return real_diagnose(*args, **kwargs)

    monkeypatch.setattr(reporter, "diagnose", _spy)
    _feed_stdin(monkeypatch, ["3"])  # wasted-power

    assert reporter.run_diagnose(GAME.name) == 0
    assert captured["symptom"] is Symptom.WASTED_POWER


def test_symptom_accepts_the_cli_spelling(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.running_pid = 4242
    captured: dict[str, Any] = {}
    real_diagnose = reporter.diagnose
    monkeypatch.setattr(
        reporter,
        "diagnose",
        lambda *a, **k: (captured.update(k), real_diagnose(*a, **k))[1],
    )
    _feed_stdin(monkeypatch, ["gpu-underused"])

    assert reporter.run_diagnose(GAME.name) == 0
    assert captured["symptom"] is Symptom.GPU_UNDERUSED


def test_invalid_symptom_choice_reprompts(
    env: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env.running_pid = 4242
    _feed_stdin(monkeypatch, ["", "banana", "0", "9", "2"])

    assert reporter.run_diagnose(GAME.name) == 0
    out = capsys.readouterr().out
    assert out.count("not a symptom") >= 4
    assert _only_report(env.logs).name.endswith("-stutter.txt")


def test_symptom_prompt_on_eof_falls_back_to_a_default(
    env: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Piped/empty stdin must not crash or refuse — INV-FAIL-NOGAME's spirit."""
    env.running_pid = 4242
    _feed_stdin(monkeypatch, [])

    assert reporter.run_diagnose(GAME.name) == 0
    assert "fps-low" in capsys.readouterr().out
    assert _only_report(env.logs).name.endswith("-fps-low.txt")


def test_explicit_symptom_skips_the_prompt(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Scriptable path: `--symptom` supplied, so stdin is never read."""
    env.running_pid = 4242

    def _boom(prompt: str = "") -> str:
        raise AssertionError("stdin must not be read when --symptom was supplied")

    monkeypatch.setattr("builtins.input", _boom)

    assert reporter.run_diagnose(GAME.name, symptom=Symptom.STUTTER) == 0
    assert _only_report(env.logs).name.endswith("-stutter.txt")


def test_cli_diagnose_accepts_symptom_flag(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The production entry point — `wgo diagnose <game> --symptom <s>`."""
    from wgo.cli import main

    env.running_pid = 4242
    monkeypatch.setattr(
        "builtins.input",
        lambda prompt="": (_ for _ in ()).throw(
            AssertionError("stdin must not be read with --symptom")
        ),
    )

    assert main(["diagnose", GAME.name, "--symptom", "wasted-power"]) == 0
    assert _only_report(env.logs).name.endswith("-wasted-power.txt")


def test_cli_diagnose_without_flag_prompts(
    env: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from wgo.cli import main

    env.running_pid = 4242
    _feed_stdin(monkeypatch, ["4"])

    assert main(["diagnose", GAME.name]) == 0
    assert "gpu-underused" in capsys.readouterr().out
    assert _only_report(env.logs).name.endswith("-gpu-underused.txt")


def test_cli_rejects_an_unknown_symptom_spelling(env: SimpleNamespace) -> None:
    from wgo.cli import main

    with pytest.raises(SystemExit) as exc:
        main(["diagnose", GAME.name, "--symptom", "computer-slow"])
    assert exc.value.code != 0


# --------------------------------------------------------------------------
# Live path
# --------------------------------------------------------------------------


def test_live_path_takes_a_ten_second_sample(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """INV-SAMPLE-1: the diagnosis window is 10 seconds."""
    env.running_pid = 4242
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    assert len(env.sample_calls) == 1
    assert env.sample_calls[0][0] == 10.0


def test_live_path_passes_sample_and_process_gpu_to_the_engine(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.running_pid = 4242
    env.process_gpu = "igpu"
    captured: dict[str, Any] = {}
    real_diagnose = reporter.diagnose
    monkeypatch.setattr(
        reporter,
        "diagnose",
        lambda *a, **k: (captured.update(k), real_diagnose(*a, **k))[1],
    )
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    assert env.gpu_pid_calls == [4242]
    assert captured["live_sample"] is env.sample
    assert captured["process_gpu"] == "igpu"


def test_live_path_prints_ranked_findings_with_why(
    env: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env.running_pid = 4242
    env.process_gpu = "igpu"
    _feed_stdin(monkeypatch, ["4"])  # gpu-underused ranks WRONG_GPU first

    assert reporter.run_diagnose(GAME.name) == 0
    out = capsys.readouterr().out
    assert "WRONG_GPU" in out
    assert out.index("WRONG_GPU") < out.index("BACKGROUND_HOG")
    assert "integrated GPU" in out


def test_live_path_writes_a_report_with_the_expected_name(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.running_pid = 4242
    _feed_stdin(monkeypatch, ["3"])

    assert reporter.run_diagnose(GAME.name) == 0
    report = _only_report(env.logs)
    assert REPORT_NAME_RE.match(report.name), report.name
    assert "fortnite" in report.name
    assert report.name.endswith("-wasted-power.txt")


def test_report_contains_symptom_sample_findings_and_fixes(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.running_pid = 4242
    env.process_gpu = "igpu"
    _feed_stdin(monkeypatch, ["3"])

    assert reporter.run_diagnose(GAME.name) == 0
    text = _only_report(env.logs).read_text(encoding="utf-8")

    assert "wasted-power" in text
    assert "Fortnite" in text
    assert "Live sample" in text
    assert "20" in text  # samples_taken
    assert "98" in text  # gpu_util_avg
    assert "chrome.exe" in text
    assert "Findings" in text
    assert "Recommended fixes" in text
    assert "integrated GPU" in text  # the WHY, not just the label
    assert "wgo apply -- 'Fortnite'" in text


def test_report_path_is_returned_and_announced(
    env: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env.running_pid = 4242
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    report = _only_report(env.logs)
    assert report.name in capsys.readouterr().out


def test_game_name_with_hostile_characters_yields_a_safe_filename(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A profile name is user input; it must never escape ~/.wgo/logs/."""
    env.game = GameProfile(name=r"../../Evil: Game*?", exe_path=r"C:\evil.exe")
    monkeypatch.setattr(reporter, "get_game", lambda name: env.game)
    env.running_pid = 4242
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(env.game.name) == 0
    report = _only_report(env.logs)
    assert report.parent == env.logs
    assert REPORT_NAME_RE.match(report.name), report.name


# --------------------------------------------------------------------------
# Degraded static path — INV-FAIL-NOGAME
# --------------------------------------------------------------------------


def test_not_running_warns_and_never_refuses(
    env: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env.running_pid = None
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    out = capsys.readouterr().out
    assert "not running" in out
    assert "cannot be observed" in out
    assert "Findings" in out or "bottleneck" in out


def test_not_running_takes_no_live_sample(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.running_pid = None
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    assert env.sample_calls == []
    assert env.gpu_pid_calls == []


def test_not_running_still_writes_a_report(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.running_pid = None
    _feed_stdin(monkeypatch, ["2"])

    assert reporter.run_diagnose(GAME.name) == 0
    report = _only_report(env.logs)
    assert REPORT_NAME_RE.match(report.name), report.name
    text = report.read_text(encoding="utf-8")
    assert "static" in text.lower()
    assert "not running" in text


def test_static_report_covers_the_four_static_checks(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Power plan, GPU assignment, background hogs, frame cap — all still checked."""
    env.running_pid = None
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    text = _only_report(env.logs).read_text(encoding="utf-8")
    assert "Power plan:" in text
    assert "Balanced" in text
    assert "GPU assignment:" in text
    assert "Frame cap:" in text
    assert "not configured" in text
    assert "chrome.exe" in text  # background hog still detected statically


def test_static_report_shows_a_configured_frame_cap(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.game = CAPPED_GAME
    env.running_pid = None
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    text = _only_report(env.logs).read_text(encoding="utf-8")
    assert "Frame cap:" in text
    assert "141" in text


def test_unknown_game_still_refuses_and_writes_nothing(
    env: SimpleNamespace, capsys: pytest.CaptureFixture[str]
) -> None:
    """A game that was never registered is a user error, not a degraded run."""
    assert reporter.run_diagnose("Nonexistent") == 1
    assert not env.logs.exists() or list(env.logs.glob("*.txt")) == []
    error = capsys.readouterr().err
    assert "no game named" in error.lower()
    assert "wgo list" in error


# --------------------------------------------------------------------------
# process_gpu == "unknown" must not vanish
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("observed", "expected"),
    [
        ("dgpu", "dedicated"),
        ("igpu", "integrated"),
        ("unknown", "unknown"),
    ],
)
def test_report_states_the_observed_gpu_assignment(
    env: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    observed: str,
    expected: str,
) -> None:
    """The engine emits no finding for "unknown"; the report must still say so."""
    env.running_pid = 4242
    env.process_gpu = observed
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    text = _only_report(env.logs).read_text(encoding="utf-8")
    section = text.split("GPU assignment:", 1)[1].split("\n\n", 1)[0]
    assert expected in section.lower()


def test_unknown_gpu_assignment_explains_why_it_is_unknown(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.running_pid = 4242
    env.process_gpu = "unknown"
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    text = _only_report(env.logs).read_text(encoding="utf-8")
    lowered = text.lower()
    assert "could not" in lowered or "couldn't" in lowered
    assert "access" in lowered  # AccessDenied is the common cause


# --------------------------------------------------------------------------
# Empty findings must not become a false all-clear
# --------------------------------------------------------------------------

HEALTH_CLAIM = "looks healthy"


def test_no_findings_on_the_degraded_path_does_not_claim_health(
    env: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Game not running + nothing fired is NOT evidence of a healthy system.

    No live sample was taken and the GPU assignment could not be observed, so
    an unqualified all-clear would assert facts this run never measured.
    """
    env.running_pid = None
    monkeypatch.setattr(reporter, "diagnose", lambda *a, **k: [])
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    out = capsys.readouterr().out
    text = _only_report(env.logs).read_text(encoding="utf-8")

    assert HEALTH_CLAIM not in text, "report claims health it never observed"
    assert HEALTH_CLAIM not in out, "stdout claims health it never observed"
    assert "not observed" in text.lower()
    assert "was not running" in text.lower()


def test_no_findings_with_unknown_gpu_assignment_does_not_claim_health(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The common AccessDenied case: `get_process_gpu` could not determine it."""
    env.running_pid = 4242
    env.process_gpu = "unknown"
    monkeypatch.setattr(reporter, "diagnose", lambda *a, **k: [])
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    text = _only_report(env.logs).read_text(encoding="utf-8")

    assert HEALTH_CLAIM not in text
    assert "not observed" in text.lower()
    assert "which gpu" in text.lower()


def test_no_findings_with_dead_telemetry_does_not_claim_health(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.running_pid = 4242
    env.sample = _sample(nvml_available=False, hwinfo_available=False)
    monkeypatch.setattr(reporter, "diagnose", lambda *a, **k: [])
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    text = _only_report(env.logs).read_text(encoding="utf-8")

    assert HEALTH_CLAIM not in text
    assert "nvml" in text.lower() or "gpu telemetry" in text.lower()


def test_no_findings_with_everything_observed_may_report_health(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Guard against over-correcting: a fully observed clean run may say so."""
    env.running_pid = 4242
    env.process_gpu = "dgpu"
    monkeypatch.setattr(reporter, "diagnose", lambda *a, **k: [])
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    text = _only_report(env.logs).read_text(encoding="utf-8")

    assert HEALTH_CLAIM in text
    assert "not observed" not in text.lower()


def test_unobserved_inputs_lists_each_missing_source(env: SimpleNamespace) -> None:
    """Unit-level: the helper naming what a run could not measure."""
    nothing = reporter.unobserved_inputs(None, "unknown", game_running=False)
    assert len(nothing) == 2

    everything = reporter.unobserved_inputs(_sample(), "dgpu", game_running=True)
    assert everything == []

    partial = reporter.unobserved_inputs(
        _sample(psutil_available=False), "igpu", game_running=True
    )
    assert len(partial) == 1
    assert "psutil" in partial[0].lower()


# --------------------------------------------------------------------------
# Degraded sources — never print the -1.0 sentinel
# --------------------------------------------------------------------------


def _sample_section(text: str) -> str:
    body = text.split("Live sample", 1)[1]
    return body.split("Static checks", 1)[0]


def test_unavailable_nvml_never_prints_the_sentinel(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.running_pid = 4242
    env.sample = _sample(
        gpu_util_min=-1.0,
        gpu_util_avg=-1.0,
        gpu_util_max=-1.0,
        gpu_power_avg_w=-1.0,
        nvml_available=False,
    )
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    section = _sample_section(_only_report(env.logs).read_text(encoding="utf-8"))
    assert "-1" not in section, section
    assert "unavailable" in section.lower()


def test_unavailable_psutil_never_prints_the_sentinel(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.running_pid = 4242
    env.sample = _sample(
        peak_cpu_thread_pct=-1.0, top_consumer=None, psutil_available=False
    )
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    section = _sample_section(_only_report(env.logs).read_text(encoding="utf-8"))
    assert "-1" not in section, section


def test_failed_core_counters_preserve_process_observations_without_a_cpu_claim(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch,
) -> None:
    env.running_pid = 4242
    env.sample = _sample(gpu_util_avg=15.0, peak_cpu_thread_pct=-1.0)
    monkeypatch.setattr(
        reporter, "list_processes", lambda **kwargs: [SimpleNamespace(pid=3, name="helper.exe", cpu_percent=900)]
    )
    assert reporter.run_diagnose(GAME.name, symptom=Symptom.FPS_LOW) == 0
    report = _only_report(env.logs).read_text(encoding="utf-8")
    sample = _sample_section(report)
    cpu_line = next(line for line in sample.splitlines() if line.startswith("Peak logical CPU:"))
    assert "unavailable" in cpu_line
    assert "chrome.exe" in sample
    assert "[CPU]" not in report
    assert "-1%" not in report


def test_unavailable_hwinfo_reports_throttling_as_unknown(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.running_pid = 4242
    env.sample = _sample(
        any_prochot=False, any_bdprochot=False, hwinfo_available=False
    )
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    section = _sample_section(_only_report(env.logs).read_text(encoding="utf-8"))
    throttling_line = section.split("Throttling", 1)[1].split("\n", 1)[0]
    assert "unavailable" in throttling_line.lower()
    assert "PROCHOT" not in throttling_line


def test_gpu_telemetry_down_still_writes_a_report(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """INV-FAIL-NVML: the report states GPU telemetry is unavailable, no crash."""
    env.running_pid = 4242
    env.sample = _sample(
        nvml_available=False,
        gpu_util_min=-1.0,
        gpu_util_avg=-1.0,
        gpu_util_max=-1.0,
        gpu_power_avg_w=-1.0,
    )
    monkeypatch.setattr(reporter, "get_gpu_state_or_unavailable", lambda: _gpu_state(False))
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    text = _only_report(env.logs).read_text(encoding="utf-8")
    assert "GPU telemetry unavailable" in text
    assert "[THERMAL]" in text


def test_no_battery_and_no_power_plan_do_not_crash(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    env.running_pid = None
    monkeypatch.setattr(reporter, "get_battery_state", lambda: None)
    monkeypatch.setattr(reporter, "get_power_plan", lambda: None)
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    text = _only_report(env.logs).read_text(encoding="utf-8")
    assert "unknown" in text.lower()


def test_detection_failure_degrades_to_static(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`detect_running_game` returns None when the process list can't be read."""
    monkeypatch.setattr(reporter, "detect_running_game", lambda profiles: None)
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    assert env.sample_calls == []
    assert _only_report(env.logs).exists()


def test_unwritable_log_dir_does_not_lose_the_diagnosis(
    env: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """If the report can't be saved, findings are still printed and we warn."""
    env.running_pid = 4242

    def _boom(*args: Any, **kwargs: Any) -> Path:
        raise OSError("disk full")

    monkeypatch.setattr(reporter, "write_report", _boom)
    _feed_stdin(monkeypatch, ["1"])

    assert reporter.run_diagnose(GAME.name) == 0
    captured = capsys.readouterr()
    assert "bottleneck" in captured.out.lower()
    assert "could not save" in (captured.out + captured.err).lower()


# --------------------------------------------------------------------------
# INV-SEC-1 — diagnose never elevates
# --------------------------------------------------------------------------


@pytest.mark.parametrize("running", [True, False])
def test_diagnose_never_elevates(
    env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, running: bool
) -> None:
    """INV-SEC-1: no UAC on the read-only diagnosis path, live or degraded."""
    import ctypes

    from wgo import elevation
    from wgo.cli import main

    env.running_pid = 4242 if running else None

    def _boom(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("wgo diagnose must never elevate (INV-SEC-1)")

    monkeypatch.setattr(elevation, "ensure_elevated", _boom)
    monkeypatch.setattr(elevation, "relaunch_elevated", _boom)
    monkeypatch.setattr(elevation, "is_elevated", _boom)
    monkeypatch.setattr(ctypes.windll.shell32, "ShellExecuteW", _boom)

    assert main(["diagnose", GAME.name, "--symptom", "fps-low"]) == 0
