# ADR 0001: Language is Python 3.11+

- **Status**: Accepted
- **Date**: 2026-06-26
- **Tags**: language, runtime

## Context

The optimizer needs to: read Windows system state (WMI, power plans, processes), read NVIDIA GPU state (NVML), control NVIDIA driver settings (NVAPI/DRS), read HWiNFO sensor data over TCP, present an interactive CLI wizard, run a native Windows file picker, trigger UAC elevation, and persist JSON profiles. The user leaned "PowerShell and/or Python."

## Decision

**Use Python 3.11+ exclusively.** No PowerShell.

## Alternatives considered

- **PowerShell** — Native to Windows, no runtime install, direct access to .NET and COM. But: weaker test ecosystem (Pester is fine but not as universal as pytest), poorer library support for HWiNFO TCP / NVML / pythonnet-style .NET bridging, harder to structure a maintainable multi-module tool, weaker typing, the user is less familiar with it.
- **C# / .NET** — Best NVIDIA integration (NvAPIWrapper is native C#), great Win32 bindings. But: heavier toolchain, slower iteration, the user leaned Python, overkill for a personal tool.
- **Rust / Go** — Great single-binary distribution. But: no first-class NVML/NVAPI/HWiNFO libraries; every binding would be DIY. Wrong trade-off for a single-user tool on one machine.

## Consequences

- Positive: One language across the whole tool. pytest, ruff, mypy ecosystem. `nvidia-ml-py`, `psutil`, `pythonnet` are all Python-native. tkinter file picker ships with CPython. Easy to extend.
- Negative: Requires Python 3.11+ on the laptop (one-time install). `pythonnet` requires .NET Framework 4.7.2+ runtime for the NVAPI bridge (standard on Win10/11). Distribution is `pip install -e .` rather than a single .exe — acceptable for a personal tool.
- Neutral: We bundle `NvAPIWrapper.Net.dll` as package data; we never redistribute NVIDIA's `nvapi64.dll` (it ships with the driver).
