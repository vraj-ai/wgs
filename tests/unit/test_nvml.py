"""Slice 6 + Slice 12 tests: NVIDIA GPU telemetry via NVML.

Mocks `pynvml` at the adapter boundary (we mock `wgo.gpu.nvml._pynvml`).
Never makes a real NVML call.

Slice 12 regression: the installed `nvidia-ml-py` exposes only the BARE NVML
names (`nvmlInit`, `nvmlDeviceGetCount`, `nvmlDeviceGetHandleByIndex`); the
`_v2` aliases do not exist. The stub below mirrors the real API surface so the
test fails if the adapter ever calls a `_v2` name again.
"""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest


def _stub_pynvml(
    monkeypatch: pytest.MonkeyPatch, *, util=42, temp=65, power_mw=85000
) -> SimpleNamespace:
    fake = SimpleNamespace()
    fake.NVML_TEMPERATURE_GPU = 0
    fake.NVMLError = type("NVMLError", (Exception,), {})
    fake.NVMLError_NotSupported = type("NVMLError_NotSupported", (fake.NVMLError,), {})
    fake.nvmlInit = lambda: None
    fake.nvmlShutdown = lambda: None
    fake.nvmlDeviceGetCount = lambda: 1
    fake.nvmlDeviceGetHandleByIndex = lambda i: SimpleNamespace()
    fake.nvmlDeviceGetName = lambda h: b"NVIDIA GeForce RTX 3070 Laptop GPU"
    fake.nvmlDeviceGetUtilizationRates = lambda h: SimpleNamespace(gpu=util, memory=20)
    fake.nvmlDeviceGetTemperature = lambda h, t: temp
    fake.nvmlDeviceGetPowerUsage = lambda h: power_mw
    fake.nvmlDeviceGetPowerManagementLimit = lambda h: 125000
    fake.nvmlDeviceGetClockInfo = lambda h, c: 1500
    fake.NVML_CLOCK_SM = 0
    fake.NVML_CLOCK_MEM = 1
    fake.nvmlDeviceGetMemoryInfo = lambda h: SimpleNamespace(
        total=8 * 1024 * 1024 * 1024,
        used=2 * 1024 * 1024 * 1024,
        free=6 * 1024 * 1024 * 1024,
    )
    monkeypatch.setattr("wgo.gpu.nvml._pynvml", fake)
    return fake


def test_get_gpu_state_returns_dataclass(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_pynvml(monkeypatch)
    from wgo.gpu.nvml import GpuState, get_gpu_state

    state = get_gpu_state()
    assert isinstance(state, GpuState)
    assert state.utilization_pct == 42
    assert state.temperature_c == 65
    assert state.power_w == 85.0
    assert state.vram_used_mb > 0
    assert state.vram_total_mb > state.vram_used_mb


def test_gpu_state_is_frozen(monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_pynvml(monkeypatch)
    from wgo.gpu.nvml import get_gpu_state

    state = get_gpu_state()
    with pytest.raises((AttributeError, TypeError)):
        state.utilization_pct = 99  # type: ignore[misc]


def test_gpu_telemetry_survives_unsupported_power_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    from wgo.gpu.nvml import format_gpu_report, get_gpu_state

    fake = _stub_pynvml(monkeypatch)

    def unsupported_limit(handle: object) -> int:
        raise fake.NVMLError_NotSupported()

    fake.nvmlDeviceGetPowerManagementLimit = unsupported_limit
    state = get_gpu_state()

    assert state.available
    assert state.utilization_pct == 42
    assert state.power_limit_w == -1
    assert "Power: 85.0 W (limit unavailable)" in format_gpu_report([state])


def test_get_gpu_state_returns_unavailable_when_nvml_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wgo.gpu.nvml._pynvml", None)
    monkeypatch.setitem(sys.modules, "pynvml", None)
    from wgo.gpu.nvml import get_gpu_state

    state = get_gpu_state()
    assert state.utilization_pct == -1
    assert state.temperature_c == -1


def test_get_gpu_state_returns_unavailable_on_init_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _stub_pynvml(monkeypatch)
    fake.nvmlInit = lambda: (_ for _ in ()).throw(fake.NVMLError("no driver"))
    from wgo.gpu.nvml import get_gpu_state

    state = get_gpu_state()
    assert state.utilization_pct == -1


def test_get_gpu_state_works_with_bare_nvml_names(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression (Slice 12): real nvidia-ml-py has NO `_v2` aliases.

    A stub exposing ONLY the bare names must yield available=True. If the
    adapter calls any `_v2` name, this test fails with AttributeError.
    """
    _stub_pynvml(monkeypatch)
    from wgo.gpu.nvml import get_gpu_state

    state = get_gpu_state()
    assert state.available is True
    assert state.name == "NVIDIA GeForce RTX 3070 Laptop GPU"


def test_coding_error_surfaces_not_swallowed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Slice 12: a coding error (AttributeError) must NOT be swallowed as
    'driver missing'. Only NVMLError/ImportError degrade to unavailable().
    """
    fake = _stub_pynvml(monkeypatch)

    def boom() -> None:
        raise AttributeError("nvmlDeviceGetTypo")

    fake.nvmlDeviceGetCount = boom
    from wgo.gpu.nvml import get_gpu_state

    with pytest.raises(AttributeError):
        get_gpu_state()


def test_get_gpu_state_or_unavailable_degrades_on_any_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Slice 12 red-team fix: user-facing commands must never crash on a
    partial / weird pynvml API. `get_gpu_state_or_unavailable()` is the
    caller-safe wrapper — any Exception degrades to `unavailable()`.
    """
    fake = _stub_pynvml(monkeypatch)
    fake.nvmlDeviceGetName = lambda h: (_ for _ in ()).throw(AttributeError("missing"))
    from wgo.gpu.nvml import GpuState, get_gpu_state_or_unavailable

    state = get_gpu_state_or_unavailable()
    assert isinstance(state, GpuState)
    assert state.available is False


def test_get_gpu_state_or_unavailable_passes_through_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Happy path: when get_gpu_state succeeds, the wrapper returns it unchanged."""
    _stub_pynvml(monkeypatch)
    from wgo.gpu.nvml import get_gpu_state_or_unavailable

    state = get_gpu_state_or_unavailable()
    assert state.available is True
    assert state.utilization_pct == 42
