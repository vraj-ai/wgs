"""NVIDIA GPU telemetry via NVML (Slice 6).

Wraps `nvidia-ml-py` (the `pynvml` package). NVML lifecycle (init/shutdown)
is encapsulated here — callers see a frozen `GpuState` dataclass.

Degrades gracefully if the driver is missing: returns `GpuState.unavailable()`
with all values set to -1, so the caller can print a warning without crashing.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Sequence


_pynvml: Any = None


def _load_pynvml() -> Any | None:
    global _pynvml
    if _pynvml is not None:
        return _pynvml
    try:
        import pynvml
    except ImportError:
        return None
    _pynvml = pynvml
    return _pynvml


@dataclass(frozen=True)
class GpuState:
    """Snapshot of NVIDIA GPU state."""

    name: str
    utilization_pct: float
    temperature_c: float
    power_w: float
    power_limit_w: float
    clock_mhz: float
    memory_clock_mhz: float
    vram_used_mb: float
    vram_total_mb: float
    available: bool

    @staticmethod
    def unavailable() -> GpuState:
        return GpuState(
            name="unavailable",
            utilization_pct=-1,
            temperature_c=-1,
            power_w=-1,
            power_limit_w=-1,
            clock_mhz=-1,
            memory_clock_mhz=-1,
            vram_used_mb=-1,
            vram_total_mb=-1,
            available=False,
        )


def get_gpu_state() -> GpuState:
    """Return the current NVIDIA GPU state, or `unavailable()` if no driver."""
    pynvml = _load_pynvml()
    if pynvml is None:
        return GpuState.unavailable()

    try:
        pynvml.nvmlInit()
        try:
            count = pynvml.nvmlDeviceGetCount()
            if count < 1:
                return GpuState.unavailable()
            handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            name_raw = pynvml.nvmlDeviceGetName(handle)
            if isinstance(name_raw, bytes):
                name = name_raw.decode("utf-8", errors="replace")
            else:
                name = str(name_raw)
            util = pynvml.nvmlDeviceGetUtilizationRates(handle)
            temp = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
            power_mw = pynvml.nvmlDeviceGetPowerUsage(handle)
            try:
                power_limit_w = pynvml.nvmlDeviceGetPowerManagementLimit(handle) / 1000.0
            except pynvml.NVMLError_NotSupported:
                power_limit_w = -1.0
            clock = pynvml.nvmlDeviceGetClockInfo(handle, pynvml.NVML_CLOCK_SM)
            mem_clock = pynvml.nvmlDeviceGetClockInfo(handle, pynvml.NVML_CLOCK_MEM)
            mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
            return GpuState(
                name=name,
                utilization_pct=float(util.gpu),
                temperature_c=float(temp),
                power_w=power_mw / 1000.0,
                power_limit_w=power_limit_w,
                clock_mhz=float(clock),
                memory_clock_mhz=float(mem_clock),
                vram_used_mb=mem.used / (1024 * 1024),
                vram_total_mb=mem.total / (1024 * 1024),
                available=True,
            )
        finally:
            pynvml.nvmlShutdown()
    except (pynvml.NVMLError, ImportError):
        return GpuState.unavailable()


def get_gpu_state_or_unavailable() -> GpuState:
    """Caller-safe wrapper around `get_gpu_state()`.

    `get_gpu_state()` lets coding errors (AttributeError) surface so unit
    tests catch them. User-facing commands (`wgo profile`, `wgo diagnose`,
    the menu) use this wrapper instead — any failure degrades to
    `unavailable()` so a partial/odd pynvml API never crashes the command
    (INV-FAIL-NVML: never crashes).
    """
    try:
        return get_gpu_state()
    except Exception:
        return GpuState.unavailable()


def format_gpu_report(states: Sequence[GpuState]) -> str:
    """Format one or more GPU states for the `wgo profile` output."""
    if not states:
        return "GPU: unavailable — is the NVIDIA driver installed?\n"
    lines: list[str] = []
    for s in states:
        if not s.available:
            lines.append(
                f"GPU {s.name}: unavailable\n"
                "  — is the NVIDIA driver installed? `wgo setup` can check.\n"
            )
            continue
        power_limit = (
            f" / {s.power_limit_w:.1f} W limit" if s.power_limit_w >= 0 else " (limit unavailable)"
        )
        lines.append(
            f"GPU: {s.name}\n"
            f"  Utilization: {s.utilization_pct:.0f}%\n"
            f"  Temperature: {s.temperature_c:.0f}°C\n"
            f"  Power: {s.power_w:.1f} W{power_limit}\n"
            f"  Clock: {s.clock_mhz:.0f} MHz (memory {s.memory_clock_mhz:.0f} MHz)\n"
            f"  VRAM: {s.vram_used_mb:.0f} / {s.vram_total_mb:.0f} MB\n"
            "  — utilization < 70% with high CPU usage suggests CPU bottleneck; "
            "power near limit with low util suggests thermal throttling.\n"
        )
    return "\n".join(lines) + "\n"
