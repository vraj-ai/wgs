"""Slice 6 RED tests: NVIDIA GPU telemetry via NVML.

Mocks `pynvml` at the adapter boundary (we mock `wgo.gpu.nvml._pynvml`).
Never makes a real NVML call.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest


def _stub_pynvml(monkeypatch: pytest.MonkeyPatch, *, util=42, temp=65, power_mw=85000):
    fake = SimpleNamespace()
    fake.NVML_TEMPERATURE_GPU = 0
    fake.NVMLError = type("NVMLError", (Exception,), {})
    fake.nvmlInit_v2 = lambda: None
    fake.nvmlShutdown = lambda: None
    fake.nvmlDeviceGetCount_v2 = lambda: 1
    fake.nvmlDeviceGetHandleByIndex_v2 = lambda i: SimpleNamespace()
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


def test_get_gpu_state_returns_unavailable_when_nvml_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("wgo.gpu.nvml._pynvml", None)
    from wgo.gpu.nvml import get_gpu_state

    state = get_gpu_state()
    assert state.utilization_pct == -1
    assert state.temperature_c == -1


def test_get_gpu_state_returns_unavailable_on_init_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _stub_pynvml(monkeypatch)
    fake.nvmlInit_v2 = lambda: (_ for _ in ()).throw(fake.NVMLError("no driver"))
    from wgo.gpu.nvml import get_gpu_state

    state = get_gpu_state()
    assert state.utilization_pct == -1
