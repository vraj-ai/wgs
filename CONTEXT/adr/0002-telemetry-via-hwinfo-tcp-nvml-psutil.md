# ADR 0002: Telemetry via HWiNFO TCP + NVML + psutil

- **Status**: Accepted
- **Date**: 2026-06-26
- **Tags**: telemetry, sensors, hardware

## Context

The diagnosis engine needs CPU per-core clocks, CPU package power, thermal throttling flags (PROCHOT, BDPROCHOT, THERMAL_STATUS_2), GPU temp/util/power, VRM/motherboard temps, plus process info, battery state, and power plan. Three sources compete: HWiNFO shared memory (SM2), HWiNFO TCP protocol, and LibreHardwareMonitor (LHM) WMI/HTTP.

## Decision

**Read HWiNFO via its TCP "Remote Sensor" protocol on port 27007** for CPU/thermal/throttling sensors, **NVML (`nvidia-ml-py`)** for NVIDIA GPU telemetry, and **psutil** for processes/battery. Avoid HWiNFO shared memory; do not introduce LibreHardwareMonitor.

## Alternatives considered

- **HWiNFO Shared Memory (SM2)** — Fully documented C struct, ~100-line ctypes reader. But: gated by HWiNFO Pro's **12-hour trial limit**; after 12h the mapping freezes. Would require either a Pro license or a watchdog that force-restarts HWiNFO every 12h. Unacceptable for an always-on optimizer.
- **LibreHardwareMonitor (LHM) WMI/HTTP** — Free, open-source, programmatic (WMI namespace `root/LibreHardwareMonitor` or HTTP JSON on port 8085). But: **does not expose PROCHOT / BDPROCHOT / THERMAL_STATUS_2** — the three signals that are most diagnostic for the Forza low-GPU-usage mystery. Would force us to ship and run LHM as admin alongside HWiNFO. We lose HWiNFO's Alienware EC decoding.
- **Pure WMI / Win32** — `MSAcpi_ThermalZoneTemperature` is unreliable on laptops; throttling flags require kernel MSR access; no path exists without a third-party driver.

## Consequences

- Positive: HWiNFO v8.48 is already installed; TCP protocol runs indefinitely without trial. All 11 required sensors are exposed on the Alienware m15 R6 (Martin maintains Alienware EC decoding). One telemetry process (HWiNFO). NVML is a pure-Python wheel. psutil is stdlib-adjacent.
- Negative: User must enable HWiNFO's "Remote Sensor" in Settings (one-time setup). `mkullber/HWiNFO-RTSS/HWiNFO.py` (the only Python TCP client) was last updated in 2019 — we may need to port/maintain it ourselves against the stable protocol.
- Neutral: We keep MSI Afterburner + RTSS installed for their overlay duties; the optimizer reads sensors via HWiNFO TCP, not via Afterburner's nonexistent API.
