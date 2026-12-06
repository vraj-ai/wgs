"""Slice 8 + Slice 18 tests: apply/revert over the full safe-fix set.

Slice 8 covered the power plan only. Slice 18 covers all four safe-fix types
of ADR 0006 (power plan -> NVIDIA DRS -> Windows GPU preference -> RTSS frame
cap), the before-snapshot invariant (INV-SEC-3), the blast radius (INV-SEC-4),
single elevation (INV-SEC-2), and the two degradation paths (INV-FAIL-NVAPI,
INV-FAIL-RTSS).

**Every** adapter is mocked at the boundary. Nothing in this file performs a
real `powercfg` call, a real DRS write, a real registry write, a real `.rtss`
file write, or a real elevation prompt.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture
def wgo_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "wgo_home"
    home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("wgo.config.WGO_HOME", home)
    monkeypatch.setattr("wgo.config.PROFILES_PATH", home / "profiles.json")
    monkeypatch.setattr("wgo.config.SNAPSHOT_PATH", home / "last_apply_snapshot.json")
    monkeypatch.setattr("wgo.config.LOG_DIR", home / "logs")
    return home


def _fake_profile(name="Fortnite", power_plan="e9a42b02-d5df-448d-aa00-03f14749eb61"):
    from wgo.profiles import GameProfile

    return GameProfile(name=name, exe_path="C:/games/fn.exe", power_plan=power_plan)


def test_apply_captures_before_snapshot(
    wgo_home: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Apply must save the current power plan to last_apply_snapshot.json."""
    from wgo.system.power import PowerPlan

    current_plan = PowerPlan(
        guid="381b4222-f694-41f0-9685-ff5bb260df2e",
        name="Balanced",
    )
    monkeypatch.setattr("wgo.optimization.apply.get_power_plan", lambda: current_plan)
    monkeypatch.setattr("wgo.optimization.apply.set_power_plan", lambda guid: True)
    monkeypatch.setattr("wgo.optimization.apply.is_elevated", lambda: True)
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _fake_profile(n))
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations("Fortnite", confirm=True)
    assert result.success
    snapshot_path = wgo_home / "last_apply_snapshot.json"
    assert snapshot_path.exists()
    data = json.loads(snapshot_path.read_text(encoding="utf-8"))
    assert data["game"] == "Fortnite"
    assert any(
        c["type"] == "power_plan" and c["before"]["guid"] == current_plan.guid
        for c in data["changes"]
    )


def test_apply_aborts_on_no_confirmation(
    wgo_home: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If the user declines the confirm prompt, nothing changes."""
    from wgo.system.power import PowerPlan

    monkeypatch.setattr(
        "wgo.optimization.apply.get_power_plan",
        lambda: PowerPlan(guid="balanced-guid", name="Balanced"),
    )
    set_calls: list[str] = []
    monkeypatch.setattr(
        "wgo.optimization.apply.set_power_plan",
        lambda guid: set_calls.append(guid) or True,
    )
    monkeypatch.setattr("wgo.optimization.apply.is_elevated", lambda: True)
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _fake_profile(n))
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations("Fortnite", confirm=True)
    assert not result.success
    assert set_calls == []


def test_dry_run_does_not_apply(
    wgo_home: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """--dry-run shows planned changes but writes nothing."""
    from wgo.system.power import PowerPlan

    monkeypatch.setattr(
        "wgo.optimization.apply.get_power_plan",
        lambda: PowerPlan(guid="balanced-guid", name="Balanced"),
    )
    set_calls: list[str] = []
    monkeypatch.setattr(
        "wgo.optimization.apply.set_power_plan",
        lambda guid: set_calls.append(guid) or True,
    )
    monkeypatch.setattr("wgo.optimization.apply.is_elevated", lambda: True)
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _fake_profile(n))

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations("Fortnite", confirm=False, dry_run=True)
    assert result.success
    assert set_calls == []
    out = capsys.readouterr().out
    assert "Ultimate Performance" in out or "power plan" in out.lower()


def test_revert_restores_power_plan(
    wgo_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Revert reads last_apply_snapshot.json and restores the saved power plan."""
    snapshot = {
        "timestamp": "2026-06-26T12:00:00",
        "game": "Fortnite",
        "changes": [
            {
                "type": "power_plan",
                "key": "active",
                "before": {"guid": "balanced-guid", "name": "Balanced"},
                "after": {"guid": "ultimate-guid", "name": "Ultimate Performance"},
            }
        ],
    }
    (wgo_home / "last_apply_snapshot.json").write_text(json.dumps(snapshot), encoding="utf-8")
    restored: list[str] = []
    monkeypatch.setattr("wgo.optimization.revert.is_elevated", lambda: True)
    monkeypatch.setattr(
        "wgo.optimization.revert.set_power_plan",
        lambda guid: restored.append(guid) or True,
    )

    from wgo.optimization.revert import revert_last_apply

    result = revert_last_apply()
    assert result.success
    assert "balanced-guid" in restored


def test_revert_returns_failure_when_no_snapshot(
    wgo_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wgo.optimization.revert.is_elevated", lambda: True)
    monkeypatch.setattr("wgo.optimization.revert.set_power_plan", lambda guid: True)

    from wgo.optimization.revert import revert_last_apply

    result = revert_last_apply()
    assert not result.success
    assert "no snapshot" in result.message.lower()


def test_apply_returns_failure_when_game_not_found(
    wgo_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wgo.optimization.apply.is_elevated", lambda: True)
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: None)

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations("Ghost", confirm=True)
    assert not result.success


def test_apply_returns_failure_when_no_power_plan_in_profile(
    wgo_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from wgo.profiles import GameProfile

    monkeypatch.setattr("wgo.optimization.apply.is_elevated", lambda: True)
    monkeypatch.setattr(
        "wgo.optimization.apply.get_game",
        lambda n: GameProfile(name=n, exe_path="C:/games/fn.exe", power_plan=None),
    )
    monkeypatch.setattr("wgo.optimization.apply.get_power_plan", lambda: None)

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations("Fortnite", confirm=False, dry_run=True)
    assert not result.success
    assert "power" in result.message.lower()


# ---------------------------------------------------------------------------
# Slice 18 — full safe-fix set
# ---------------------------------------------------------------------------

EXE_PATH = r"C:\games\FortniteClient.exe"
EXE_NAME = "FortniteClient.exe"
ULTIMATE = "e9a42b02-d5df-448d-aa00-03f14749eb61"
PMM_SETTING = "0x1057EB71"  # PreferredPerformanceState
MAX_FRAME_RATE = "0x10835002"  # Frame Rate Limiter V3


def _full_profile(name: str = "Fortnite", **overrides: object):
    """A profile with a concrete target for every safe-fix type."""
    from wgo.profiles import GameProfile

    kwargs: dict[str, object] = {
        "name": name,
        "exe_path": EXE_PATH,
        "power_plan": ULTIMATE,
        "nvidia_settings": {PMM_SETTING: 1},
        "gpu_assignment": "dgpu",
        "frame_cap": 141,
    }
    kwargs.update(overrides)
    return GameProfile(**kwargs)  # type: ignore[arg-type]


def _wrong_gpu_finding():
    """The diagnosis finding that makes the GPU-preference fix part of the set."""
    from wgo.diagnosis.engine import Bottleneck, BottleneckKind

    return Bottleneck(
        kind=BottleneckKind.WRONG_GPU,
        severity="critical",
        explanation="Fortnite is rendering on the integrated GPU.",
        recommended_changes=["set the Windows per-app GPU preference to High-Performance"],
    )


def _risky_findings():
    """Findings whose fixes ADR 0006 classifies as risky — advise, never execute."""
    from wgo.diagnosis.engine import Bottleneck, BottleneckKind

    return [
        Bottleneck(
            kind=BottleneckKind.THERMAL,
            severity="critical",
            explanation="BDPROCHOT is ACTIVE.",
            recommended_changes=[
                "undervolt the CPU (long-term, via MSI Afterburner or Throttlestop)",
                "clean laptop fans / repaste",
            ],
        ),
        Bottleneck(
            kind=BottleneckKind.BACKGROUND_HOG,
            severity="warning",
            explanation="chrome.exe is using 45% CPU.",
            # Hostile: a recommendation that reads like a command. It must be
            # printed as inert text and never turned into an action.
            recommended_changes=["close chrome.exe\nrmdir /s /q C:\\Windows"],
        ),
    ]


class _Adapters:
    """Records every adapter call apply/revert makes, in order.

    For each *mutating* call it also records the snapshot's **contents** at
    that instant — the set of `(type, key)` pairs already persisted to disk.
    Recording mere file existence is not enough to prove INV-SEC-3: once step 1
    has created the file, `exists()` is True for every later step regardless of
    whether that step's own before-value was written first, which makes the
    assertion a tautology for everything after the first mutation.
    """

    def __init__(self) -> None:
        self.calls: list[tuple[object, ...]] = []
        self.elevation_checks = 0
        self.snapshot_at: list[tuple[tuple[object, ...], set[tuple[str, str]]]] = []

    @property
    def mutations(self) -> list[tuple[object, ...]]:
        return [c for c in self.calls if str(c[0]).startswith(("set_", "write_", "delete_"))]

    @property
    def mutation_kinds(self) -> list[object]:
        return [c[0] for c in self.mutations]

    def snapshot_when(self, predicate) -> set[tuple[str, str]]:
        """Snapshot contents at the moment of the first matching mutating call."""
        for call, entries in self.snapshot_at:
            if predicate(call):
                return entries
        raise AssertionError(f"no mutating call matched; saw {[c for c, _ in self.snapshot_at]}")


def _wire_apply(
    monkeypatch: pytest.MonkeyPatch,
    snapshot_path: Path,
    *,
    rtss_error: Exception | None = None,
    drs_ok: bool = True,
    registry_before: str | None = None,
    registry_error: Exception | None = None,
    rtss_before: object = None,
    answers: str = "y",
) -> _Adapters:
    """Mock all four adapters + elevation on `wgo.optimization.apply`."""
    from wgo.gpu.nvapi import DrsResult, DrsSettingState
    from wgo.system.power import PowerPlan

    rec = _Adapters()

    def _persisted_entries() -> set[tuple[str, str]]:
        """The (type, key) pairs currently on disk in the before-snapshot."""
        if not snapshot_path.exists():
            return set()
        data = json.loads(snapshot_path.read_text(encoding="utf-8"))
        return {(c["type"], c["key"]) for c in data["changes"]}

    def _log(name: str, *args: object) -> None:
        # Records the snapshot's CONTENTS at the moment of each mutating call —
        # this is how INV-SEC-3 is proved, per-step rather than in aggregate.
        call = (name, *args)
        rec.calls.append(call)
        if name.startswith(("set_", "write_", "delete_")):
            rec.snapshot_at.append((call, _persisted_entries()))

    def _is_elevated() -> bool:
        rec.elevation_checks += 1
        return True

    monkeypatch.setattr("wgo.optimization.apply.is_elevated", _is_elevated)
    monkeypatch.setattr(
        "wgo.optimization.apply.get_power_plan",
        lambda: PowerPlan(guid="381b4222-f694-41f0-9685-ff5bb260df2e", name="Balanced"),
    )

    def _set_power_plan(guid: str) -> bool:
        _log("set_power_plan", guid)
        return True

    monkeypatch.setattr("wgo.optimization.apply.set_power_plan", _set_power_plan)

    def _read_drs(exe: str, sid: str) -> object:
        _log("read_drs", exe, sid)
        return DrsSettingState(
            status="explicit", value=0, location="CurrentProfile", setting_type="Integer"
        )

    monkeypatch.setattr("wgo.optimization.apply.read_drs_setting", _read_drs)

    def _write_drs(exe: str, sid: str, value: object) -> DrsResult:
        _log("write_drs", exe, sid, value)
        if not drs_ok:
            return DrsResult(
                success=False,
                message="NvAPIWrapper.Net.dll or pythonnet not available",
            )
        return DrsResult(success=True, message="ok", before_value=0, after_value=value)

    monkeypatch.setattr("wgo.optimization.apply.write_drs_setting", _write_drs)

    def _get_pref(exe_path: str) -> str | None:
        _log("read_registry", exe_path)
        return registry_before

    monkeypatch.setattr("wgo.optimization.apply.get_windows_gpu_preference", _get_pref)

    def _set_pref(exe_path: str, preference: str) -> None:
        _log("write_registry", exe_path, preference)
        if registry_error is not None:
            raise registry_error

    monkeypatch.setattr("wgo.optimization.apply.set_windows_gpu_preference", _set_pref)

    def _read_rtss(exe: str, profiles_dir: str) -> object:
        _log("read_rtss", exe, profiles_dir)
        return rtss_before

    monkeypatch.setattr("wgo.optimization.apply.read_rtss_profile", _read_rtss)

    def _write_rtss(exe_name: str, fps_limit: int, profiles_dir: str) -> str:
        _log("write_rtss", exe_name, fps_limit, profiles_dir)
        if rtss_error is not None:
            raise rtss_error
        return str(Path(profiles_dir) / f"{Path(exe_name).stem}.rtss")

    monkeypatch.setattr("wgo.optimization.apply.write_rtss_profile", _write_rtss)

    replies = iter(answers.split(","))
    monkeypatch.setattr("builtins.input", lambda prompt="": next(replies, "n"))
    return rec


def _wire_revert(monkeypatch: pytest.MonkeyPatch) -> _Adapters:
    """Mock all four adapters + elevation on `wgo.optimization.revert`."""
    from wgo.gpu.nvapi import DrsResult

    rec = _Adapters()

    def _log(name: str, *args: object) -> None:
        rec.calls.append((name, *args))

    def _is_elevated() -> bool:
        rec.elevation_checks += 1
        return True

    monkeypatch.setattr("wgo.optimization.revert.is_elevated", _is_elevated)
    monkeypatch.setattr(
        "wgo.optimization.revert.set_power_plan",
        lambda guid: _log("set_power_plan", guid) or True,
    )
    monkeypatch.setattr(
        "wgo.optimization.revert.write_drs_setting",
        lambda exe, sid, value: (
            _log("write_drs", exe, sid, value) or DrsResult(success=True, message="ok")
        ),
    )
    monkeypatch.setattr(
        "wgo.optimization.revert.write_windows_gpu_preference_payload",
        lambda exe, payload: _log("write_registry", exe, payload),
    )
    monkeypatch.setattr(
        "wgo.optimization.revert.delete_drs_setting",
        lambda exe, sid: _log("delete_drs", exe, sid) or DrsResult(success=True, message="ok"),
    )
    monkeypatch.setattr(
        "wgo.optimization.revert.delete_windows_gpu_preference",
        lambda exe: _log("delete_registry", exe) or True,
    )
    monkeypatch.setattr(
        "wgo.optimization.revert.write_rtss_profile_bytes",
        lambda exe_name, content, profiles_dir: (
            _log("write_rtss_bytes", exe_name, content, profiles_dir) or "path"
        ),
    )
    monkeypatch.setattr(
        "wgo.optimization.revert.write_legacy_rtss_profile",
        lambda exe_name, fps_limit, profiles_dir: (
            _log("write_rtss", exe_name, fps_limit, profiles_dir) or "path"
        ),
    )
    monkeypatch.setattr(
        "wgo.optimization.revert.delete_legacy_rtss_profile",
        lambda exe, profiles_dir: _log("delete_legacy_rtss", exe, profiles_dir) or True,
    )
    monkeypatch.setattr(
        "wgo.optimization.revert.delete_rtss_profile",
        lambda exe, profiles_dir: _log("delete_rtss", exe, profiles_dir) or True,
    )
    return rec


def test_apply_iterates_all_four_safe_fixes_in_adr_order(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR 0006 order: power plan -> DRS -> registry GPU preference -> RTSS."""
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _full_profile(n))
    rec = _wire_apply(monkeypatch, wgo_home / "last_apply_snapshot.json", answers="y,y,y,y")

    from wgo.optimization.apply import RTSS_PROFILES_DIR, apply_optimizations

    result = apply_optimizations("Fortnite", confirm=True, findings=[_wrong_gpu_finding()])

    assert result.success, result.message
    assert rec.mutations == [
        ("set_power_plan", ULTIMATE),
        ("write_drs", EXE_NAME, PMM_SETTING, 1),
        ("write_registry", EXE_PATH, "high-performance"),
        ("write_rtss", EXE_NAME, 141, RTSS_PROFILES_DIR),
    ]


def test_snapshot_is_persisted_before_the_first_mutating_call(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """INV-SEC-3: each step's OWN before-value is on disk before it mutates.

    Asserted per-step against snapshot contents, not against file existence —
    the latter is trivially true for every step after the first.
    """
    snapshot_path = wgo_home / "last_apply_snapshot.json"
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _full_profile(n))
    rec = _wire_apply(monkeypatch, snapshot_path, answers="y,y,y,y")

    from wgo.optimization.apply import apply_optimizations

    apply_optimizations("Fortnite", confirm=True, findings=[_wrong_gpu_finding()])

    own_entry = {
        "set_power_plan": ("power_plan", "active"),
        "write_drs": ("drs", PMM_SETTING),
        "write_registry": ("gpu_preference", "preference"),
        "write_rtss": ("rtss_frame_cap", "framerate_limit"),
    }
    assert len(rec.snapshot_at) == 4, rec.snapshot_at
    for call, entries in rec.snapshot_at:
        expected = own_entry[str(call[0])]
        assert expected in entries, (
            f"{call[0]} mutated before {expected} was persisted; on disk: {entries}"
        )


def test_interrupt_after_step_two_still_leaves_a_revertable_snapshot(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """INV-SEC-3, the real test: kill apply during step 3.

    Steps 1 (power plan) and 2 (DRS) have mutated; step 3 (registry) dies.
    The on-disk snapshot must already carry before-values for ALL FOUR types,
    and `wgo revert` must restore all four from it.
    """
    snapshot_path = wgo_home / "last_apply_snapshot.json"
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _full_profile(n))
    rec = _wire_apply(
        monkeypatch,
        snapshot_path,
        answers="y,y,y,y",
        registry_error=KeyboardInterrupt(),
        rtss_before=None,
    )

    from wgo.optimization.apply import apply_optimizations

    with pytest.raises(KeyboardInterrupt):
        apply_optimizations("Fortnite", confirm=True, findings=[_wrong_gpu_finding()])

    # Steps 1 and 2 really did mutate; step 4 never ran.
    assert [c[0] for c in rec.mutations] == [
        "set_power_plan",
        "write_drs",
        "write_registry",
    ]

    # The snapshot covers exactly the three steps that were attempted. Step 4
    # was never reached, so it must NOT appear: recording it would make revert
    # delete a `.rtss` file wgo never wrote.
    data = json.loads(snapshot_path.read_text(encoding="utf-8"))
    types = [c["type"] for c in data["changes"]]
    assert types == ["power_plan", "drs", "gpu_preference"]
    assert data["changes"][0]["before"]["guid"] == "381b4222-f694-41f0-9685-ff5bb260df2e"

    # ...and that snapshot reverts everything that was actually applied. The
    # registry step is included even though it died mid-write: we cannot know
    # whether it partially landed, which is precisely why INV-SEC-3 records it
    # before mutating.
    rev = _wire_revert(monkeypatch)
    from wgo.optimization.revert import revert_last_apply

    result = revert_last_apply()
    assert result.success, result.message
    assert [c[0] for c in rev.calls] == [
        "delete_registry",
        "write_drs",
        "set_power_plan",
    ]
    assert "delete_rtss" not in [c[0] for c in rev.calls]


def test_apply_blast_radius_is_only_the_four_documented_targets(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """INV-SEC-4: nothing is written outside the four documented targets."""
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _full_profile(n))
    rec = _wire_apply(monkeypatch, wgo_home / "last_apply_snapshot.json", answers="y,y,y,y")

    from wgo.gpu.assignment import USER_GPU_PREFERENCES_SUBKEY
    from wgo.optimization.apply import apply_optimizations

    apply_optimizations(
        "Fortnite", confirm=True, findings=[_wrong_gpu_finding(), *_risky_findings()]
    )

    assert set(rec.mutation_kinds) == {
        "set_power_plan",
        "write_drs",
        "write_registry",
        "write_rtss",
    }
    # The DRS write is scoped to the game's own exe, never the Base Profile.
    drs = [c for c in rec.mutations if c[0] == "write_drs"]
    assert all(c[1] == EXE_NAME for c in drs)
    # The registry write names the game's exe under the documented HKCU subkey.
    reg = [c for c in rec.mutations if c[0] == "write_registry"]
    assert all(c[1] == EXE_PATH for c in reg)
    assert USER_GPU_PREFERENCES_SUBKEY.startswith("Software\\Microsoft\\DirectX")
    # The RTSS write targets the game's own profile file.
    rtss = [c for c in rec.mutations if c[0] == "write_rtss"]
    assert all(c[1] == EXE_NAME for c in rtss)


def test_risky_fixes_are_surfaced_but_never_executed(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """ADR 0006: risky recommendations are advice only — zero extra mutations."""
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _full_profile(n))
    rec = _wire_apply(monkeypatch, wgo_home / "last_apply_snapshot.json", answers="y,y,y,y")

    from wgo.optimization.apply import apply_optimizations

    apply_optimizations(
        "Fortnite", confirm=True, findings=[_wrong_gpu_finding(), *_risky_findings()]
    )

    out = capsys.readouterr().out
    assert "undervolt the CPU" in out
    assert "clean laptop fans / repaste" in out
    assert "close chrome.exe" in out
    # Surfaced as inert text: the batch is still exactly the four safe fixes.
    assert len(rec.mutations) == 4
    assert set(rec.mutation_kinds) == {
        "set_power_plan",
        "write_drs",
        "write_registry",
        "write_rtss",
    }


def test_rtss_write_failure_falls_back_to_nvidia_max_frame_rate(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """INV-FAIL-RTSS: a failed `.rtss` write becomes an NVIDIA Max Frame Rate write."""
    snapshot_path = wgo_home / "last_apply_snapshot.json"
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _full_profile(n))
    rec = _wire_apply(
        monkeypatch,
        snapshot_path,
        answers="y,y,y,y",
        rtss_error=PermissionError("Access is denied"),
    )

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations("Fortnite", confirm=True, findings=[_wrong_gpu_finding()])

    assert result.success, result.message
    assert ("write_drs", EXE_NAME, MAX_FRAME_RATE, 141) in rec.mutations
    # INV-SEC-3 holds for the fallback too: the Max Frame Rate before-value is
    # already ON DISK at the instant the fallback write fires. Checking file
    # existence here would prove nothing — step 1 created the file long before.
    entries = rec.snapshot_when(lambda c: c[0] == "write_drs" and c[2] == MAX_FRAME_RATE)
    assert ("drs", MAX_FRAME_RATE) in entries, (
        f"fallback mutated before its before-value was persisted; on disk: {entries}"
    )


@pytest.mark.parametrize("apply_gpu_preference", [False, True])
def test_failed_frame_cap_preserves_the_last_revertible_change(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch, apply_gpu_preference: bool
) -> None:
    from wgo.gpu.nvapi import DrsSettingState
    from wgo.optimization.apply import apply_optimizations
    from wgo.optimization.revert import revert_last_apply

    snapshot_path = wgo_home / "last_apply_snapshot.json"
    monkeypatch.setattr("wgo.optimization.apply.get_game", _fake_profile)
    _wire_apply(monkeypatch, snapshot_path)
    assert apply_optimizations("First game", confirm=False).success
    original = snapshot_path.read_bytes()

    profile = _full_profile("Second game", power_plan=None, nvidia_settings={})
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda name: profile)
    before = "GpuPreference=1;OtherSetting=7;"
    rec = _wire_apply(
        monkeypatch, snapshot_path, registry_before=before, rtss_error=PermissionError()
    )
    monkeypatch.setattr(
        "wgo.optimization.apply.read_drs_setting",
        lambda *_args: DrsSettingState(status="unavailable"),
    )
    findings = [_wrong_gpu_finding()] if apply_gpu_preference else []
    result = apply_optimizations(profile.name, confirm=False, findings=findings)

    assert result.success == apply_gpu_preference
    assert "frame_cap (nvidia fallback unsafe)" in result.skipped
    if apply_gpu_preference:
        assert rec.mutation_kinds == ["write_registry", "write_rtss"]
        assert result.snapshot_path == str(snapshot_path)
        expected_revert = [("write_registry", EXE_PATH, before)]
    else:
        assert rec.mutation_kinds == ["write_rtss"]
        assert snapshot_path.read_bytes() == original
        assert result.snapshot_path is None
        expected_revert = [("set_power_plan", "381b4222-f694-41f0-9685-ff5bb260df2e")]

    rev = _wire_revert(monkeypatch)
    assert revert_last_apply().success
    assert rev.mutations == expected_revert


def test_nvapi_missing_skips_drs_with_a_warning_and_keeps_going(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """INV-FAIL-NVAPI: no DLL ⇒ DRS skipped with a warning, no crash."""
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _full_profile(n))
    rec = _wire_apply(
        monkeypatch,
        wgo_home / "last_apply_snapshot.json",
        answers="y,y,y,y",
        drs_ok=False,
    )

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations("Fortnite", confirm=True, findings=[_wrong_gpu_finding()])

    assert result.success, result.message
    assert any("drs" in s for s in result.skipped)
    assert "NvAPIWrapper" in capsys.readouterr().err
    # The other three safe fixes still landed — a dead DRS step is not fatal.
    assert "power_plan" in result.applied
    assert "gpu_preference" in result.applied
    assert "rtss_frame_cap" in result.applied
    assert rec.mutation_kinds == [
        "set_power_plan",
        "write_drs",
        "write_registry",
        "write_rtss",
    ]


def test_apply_elevates_once_for_the_whole_batch(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """INV-SEC-2: one elevation check for four mutations, not one per step."""
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _full_profile(n))
    rec = _wire_apply(monkeypatch, wgo_home / "last_apply_snapshot.json", answers="y,y,y,y")

    from wgo.optimization.apply import apply_optimizations

    apply_optimizations("Fortnite", confirm=True, findings=[_wrong_gpu_finding()])

    assert rec.elevation_checks == 1
    assert len(rec.mutations) == 4


def test_declining_every_step_writes_nothing_and_leaves_no_snapshot(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The confirm gate is per-step and a full decline mutates nothing."""
    snapshot_path = wgo_home / "last_apply_snapshot.json"
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _full_profile(n))
    rec = _wire_apply(monkeypatch, snapshot_path, answers="n,n,n,n")

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations("Fortnite", confirm=True, findings=[_wrong_gpu_finding()])

    assert not result.success
    assert rec.mutations == []
    assert not snapshot_path.exists()


def test_declined_steps_are_never_snapshotted_and_never_reverted(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A declined step must stay untouched in BOTH directions.

    Accepting a later step must not drag the earlier declined ones into the
    snapshot. If it did, `wgo revert` would reset a power plan and delete a
    `.rtss` file that wgo never wrote — destroying settings the user made by
    hand, on steps they explicitly refused.
    """
    snapshot_path = wgo_home / "last_apply_snapshot.json"
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _full_profile(n))
    # Decline steps 1-3; accept only step 4 (the RTSS frame cap).
    rec = _wire_apply(monkeypatch, snapshot_path, answers="n,n,n,y")

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations("Fortnite", confirm=True, findings=[_wrong_gpu_finding()])

    assert result.success, result.message
    assert rec.mutation_kinds == ["write_rtss"]

    data = json.loads(snapshot_path.read_text(encoding="utf-8"))
    assert [c["type"] for c in data["changes"]] == ["rtss_frame_cap"]

    # Revert therefore touches the frame cap and nothing else.
    rev = _wire_revert(monkeypatch)
    from wgo.optimization.revert import revert_last_apply

    revert_result = revert_last_apply()
    assert revert_result.success, revert_result.message
    assert [c[0] for c in rev.calls] == ["delete_rtss"]
    assert "set_power_plan" not in [c[0] for c in rev.calls]
    assert "write_drs" not in [c[0] for c in rev.calls]
    assert "write_registry" not in [c[0] for c in rev.calls]


def test_declining_a_drs_step_does_not_warn_about_an_unrevertable_setting(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """No false alarm about a DRS setting wgo never wrote."""
    snapshot_path = wgo_home / "last_apply_snapshot.json"
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _full_profile(n))
    # Accept the power plan, decline the DRS step, decline the rest.
    rec = _wire_apply(monkeypatch, snapshot_path, answers="y,n,n,n")

    from wgo.optimization.apply import apply_optimizations

    apply_optimizations("Fortnite", confirm=True, findings=[_wrong_gpu_finding()])
    assert rec.mutation_kinds == ["set_power_plan"]

    _wire_revert(monkeypatch)
    capsys.readouterr()
    from wgo.optimization.revert import revert_last_apply

    revert_last_apply()
    assert "NVIDIA Control Panel" not in capsys.readouterr().err


def test_dry_run_over_the_full_set_writes_nothing(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    snapshot_path = wgo_home / "last_apply_snapshot.json"
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _full_profile(n))
    rec = _wire_apply(monkeypatch, snapshot_path)

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations(
        "Fortnite", confirm=False, dry_run=True, findings=[_wrong_gpu_finding()]
    )

    assert result.success
    assert rec.mutations == []
    assert not snapshot_path.exists()
    out = capsys.readouterr().out
    assert "WHY" in out


def test_gpu_preference_is_not_in_the_set_without_a_wrong_gpu_finding(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No diagnosis said the GPU is wrong ⇒ wgo does not touch the registry."""
    monkeypatch.setattr("wgo.optimization.apply.get_game", lambda n: _full_profile(n))
    rec = _wire_apply(monkeypatch, wgo_home / "last_apply_snapshot.json", answers="y,y,y")

    from wgo.optimization.apply import apply_optimizations

    apply_optimizations("Fortnite", confirm=True)

    assert "write_registry" not in rec.mutation_kinds
    assert "read_registry" not in [c[0] for c in rec.calls]


def test_malformed_nvidia_setting_is_skipped_not_crashed(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A non-scalar DRS value in the profile is dropped from the plan."""
    monkeypatch.setattr(
        "wgo.optimization.apply.get_game",
        lambda n: _full_profile(n, nvidia_settings={PMM_SETTING: ["not", "scalar"]}),
    )
    rec = _wire_apply(monkeypatch, wgo_home / "last_apply_snapshot.json", answers="y,y,y")

    from wgo.optimization.apply import apply_optimizations

    result = apply_optimizations("Fortnite", confirm=True)

    assert result.success, result.message
    assert "write_drs" not in rec.mutation_kinds
    assert "unsupported" in capsys.readouterr().err.lower()


def test_revert_restores_all_four_types_from_previous_values(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`wgo revert` restores power plan, DRS, registry preference and RTSS cap."""
    snapshot = {
        "timestamp": "2026-07-27T12:00:00",
        "game": "Fortnite",
        "changes": [
            {
                "type": "power_plan",
                "key": "active",
                "target": None,
                "before": {"guid": "balanced-guid", "name": "Balanced"},
                "after": {"guid": ULTIMATE, "name": "Ultimate Performance"},
            },
            {
                "type": "drs",
                "key": PMM_SETTING,
                "target": EXE_NAME,
                "before": {"state": "explicit", "value": 0},
                "after": {"value": 1},
            },
            {
                "type": "gpu_preference",
                "key": "preference",
                "target": EXE_PATH,
                "before": {"value": "GpuPreference=1;", "preference": "power-saving"},
                "after": {"value": "GpuPreference=2;", "preference": "high-performance"},
            },
            {
                "type": "rtss_frame_cap",
                "key": "framerate_limit",
                "target": EXE_NAME,
                "before": {
                    "exists": True,
                    "layout": "native",
                    "content_base64": "W0ZyYW1lcmF0ZV0KTGltaXQ9NjAK",
                },
                "after": {"exists": True, "framerate_limit": 141, "limit_enabled": True},
            },
        ],
    }
    (wgo_home / "last_apply_snapshot.json").write_text(json.dumps(snapshot), encoding="utf-8")
    rec = _wire_revert(monkeypatch)

    from wgo.optimization.revert import RTSS_PROFILES_DIR, revert_last_apply

    result = revert_last_apply()

    assert result.success, result.message
    assert rec.calls == [
        ("write_rtss_bytes", EXE_NAME, b"[Framerate]\nLimit=60\n", RTSS_PROFILES_DIR),
        ("write_registry", EXE_PATH, "GpuPreference=1;"),
        ("write_drs", EXE_NAME, PMM_SETTING, 0),
        ("set_power_plan", "balanced-guid"),
    ]
    assert len(result.restored) == 4


def test_revert_elevates_once(wgo_home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """INV-SEC-2: revert elevates once for the whole restore batch."""
    snapshot = {
        "timestamp": "2026-07-27T12:00:00",
        "game": "Fortnite",
        "changes": [
            {
                "type": "power_plan",
                "key": "active",
                "before": {"guid": "balanced-guid", "name": "Balanced"},
                "after": {"guid": ULTIMATE, "name": "Ultimate"},
            },
            {
                "type": "drs",
                "key": PMM_SETTING,
                "target": EXE_NAME,
                "before": {"value": 0},
                "after": {"value": 1},
            },
        ],
    }
    (wgo_home / "last_apply_snapshot.json").write_text(json.dumps(snapshot), encoding="utf-8")
    rec = _wire_revert(monkeypatch)

    from wgo.optimization.revert import revert_last_apply

    revert_last_apply()
    assert rec.elevation_checks == 1


def test_revert_of_a_freshly_created_setting_removes_it(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Where nothing existed before, revert removes rather than invents a value."""
    snapshot = {
        "timestamp": "2026-07-27T12:00:00",
        "game": "Fortnite",
        "changes": [
            {
                "type": "gpu_preference",
                "key": "preference",
                "target": EXE_PATH,
                "before": {"value": None, "preference": None},
                "after": {"value": "GpuPreference=2;", "preference": "high-performance"},
            },
            {
                "type": "rtss_frame_cap",
                "key": "framerate_limit",
                "target": EXE_NAME,
                "before": {"exists": False, "layout": "native"},
                "after": {"exists": True, "framerate_limit": 141, "limit_enabled": True},
            },
        ],
    }
    (wgo_home / "last_apply_snapshot.json").write_text(json.dumps(snapshot), encoding="utf-8")
    rec = _wire_revert(monkeypatch)

    from wgo.optimization.revert import revert_last_apply

    result = revert_last_apply()

    assert result.success, result.message
    assert [c[0] for c in rec.calls] == ["delete_rtss", "delete_registry"]
    assert ("delete_registry", EXE_PATH) in rec.calls


def test_revert_tolerates_a_malformed_change_entry(
    wgo_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A garbage entry is warned about, not fatal — the rest still restores."""
    snapshot = {
        "timestamp": "2026-07-27T12:00:00",
        "game": "Fortnite",
        "changes": [
            {"type": "drs", "key": PMM_SETTING, "before": "not-a-dict", "after": {}},
            {"type": "wat", "key": "?", "before": {}, "after": {}},
            {
                "type": "power_plan",
                "key": "active",
                "before": {"guid": "balanced-guid", "name": "Balanced"},
                "after": {"guid": ULTIMATE, "name": "Ultimate"},
            },
        ],
    }
    (wgo_home / "last_apply_snapshot.json").write_text(json.dumps(snapshot), encoding="utf-8")
    rec = _wire_revert(monkeypatch)

    from wgo.optimization.revert import revert_last_apply

    result = revert_last_apply()

    assert not result.success
    assert len(result.failed) == 2
    assert [c[0] for c in rec.calls] == ["set_power_plan"]
