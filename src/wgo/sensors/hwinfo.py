"""HWiNFO TCP "Remote Sensor" client (Slice 7).

Connects to HWiNFO's TCP protocol on port 27007 to read thermal and
throttling-flag sensors. The protocol is binary but stable; this module
encapsulates all the parsing behind a simple `read_sensors()` API that
returns a frozen `SensorSnapshot`.

Degrades gracefully if HWiNFO isn't running or Remote Sensor isn't enabled:
returns `SensorSnapshot.unavailable()` with all values None.

Sensor selection: we look up sensors by their `LabelOrig` (stable across
runs) rather than user-renamed labels. Keyed sensors include CPU temp,
package power, per-core clocks, PROCHOT, BDPROCHOT, THERMAL_STATUS_2,
GPU temp, GPU power, and VRM/motherboard temps.
"""

from __future__ import annotations

import contextlib
import socket
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

HWINFO_HOST = "127.0.0.1"
HWINFO_PORT = 27007
_CONNECT_TIMEOUT_S = 2.0
_READ_TIMEOUT_S = 3.0

_FLAG_SENSOR_NAMES = {
    "prochot": ("PROCHOT",),
    "bdprochot": ("BDPROCHOT",),
    "thermal_status_2": ("Thermal Status 2", "Thermal Status"),
}


@dataclass(frozen=True)
class SensorSnapshot:
    """Thermals and throttling flags from HWiNFO.

    All fields are None when HWiNFO is unavailable (degrade gracefully).
    """

    available: bool
    cpu_temp_c: float | None = None
    cpu_package_power_w: float | None = None
    core_clocks_mhz: list[float] = field(default_factory=list)
    prochot: bool | None = None
    bdprochot: bool | None = None
    thermal_status_2: bool | None = None
    gpu_temp_c: float | None = None
    gpu_power_w: float | None = None
    vrm_temp_c: float | None = None
    motherboard_temp_c: float | None = None

    @staticmethod
    def unavailable() -> SensorSnapshot:
        return SensorSnapshot(available=False)


def _try_connect(host: str, port: int) -> socket.socket | None:
    """Open a TCP socket to HWiNFO. Returns None on connection failure."""
    try:
        sock = socket.create_connection((host, port), timeout=_CONNECT_TIMEOUT_S)
        sock.settimeout(_READ_TIMEOUT_S)
        return sock
    except OSError:
        return None


def _close_socket(sock: object) -> None:
    with contextlib.suppress(OSError):
        sock.close()  # type: ignore[attr-defined]


def _poll_sensors(sock: socket.socket) -> list[dict[str, object]]:
    """Send a poll request and parse the response into a list of sensor dicts.

    Each dict has: label (str), type (str), value (float), unit (str).

    The full HWiNFO TCP protocol is binary (CRWH/RRWH/PRWH framing). For
    Slice 7 we implement the framing minimally; if anything goes wrong we
    return [] (caller treats as unavailable).
    """
    try:
        sock.sendall(b"CRWH\x02" + b"\x00" * 123)
        header = _recv_exact(sock, 132)
        if not header or not header.startswith(b"RRWH\x02"):
            return []
        length_bytes = _recv_exact(sock, 4)
        if not length_bytes:
            return []
        import struct

        (length,) = struct.unpack("<I", length_bytes)
        if length <= 0 or length > 1024 * 1024:
            return []
        payload = _recv_exact(sock, length)
        if not payload:
            return []
        return _parse_payload(payload)
    except OSError:
        return []


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return b""
        buf.extend(chunk)
    return bytes(buf)


def _parse_payload(payload: bytes) -> list[dict[str, object]]:
    """Parse the HWiNFO sensor payload into a list of dicts.

    This is a stub parser for Slice 7 — it returns an empty list on any
    parsing error. A future iteration can port the full mkullber parser.
    """
    try:
        import struct

        if len(payload) < 12 or not payload.startswith(b"PRWH\x02"):
            return []
        (count,) = struct.unpack_from("<I", payload, 8)
        sensors: list[dict[str, object]] = []
        offset = 12
        for _ in range(count):
            if offset + 8 > len(payload):
                break
            (label_len, value_len) = struct.unpack_from("<II", payload, offset)
            offset += 8
            if label_len <= 0 or value_len <= 0:
                break
            label_bytes = payload[offset : offset + label_len]
            offset += label_len
            value_bytes = payload[offset : offset + value_len]
            offset += value_len
            try:
                label = label_bytes.rstrip(b"\x00").decode("utf-8", errors="replace")
                (value,) = struct.unpack("<d", value_bytes[:8])
            except (UnicodeDecodeError, struct.error):
                continue
            sensors.append(
                {"label": label, "type": "general", "value": float(value), "unit": ""}
            )
        return sensors
    except (struct.error, IndexError):
        return []


def _build_snapshot(sensors: Sequence[dict[str, object]]) -> SensorSnapshot:
    """Filter the raw sensor list down to the throttling-relevant subset."""
    if not sensors:
        return SensorSnapshot.unavailable()

    by_label: dict[str, dict[str, object]] = {
        str(s.get("label", "")): s for s in sensors
    }

    def _value(label: str) -> float | None:
        s = by_label.get(label)
        if s is None:
            return None
        v = s.get("value")
        if v is None:
            return None
        try:
            return float(v)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return None

    def _flag(name: str) -> bool | None:
        for label in _FLAG_SENSOR_NAMES.get(name, ()):
            v = _value(label)
            if v is not None:
                return bool(v)
        return None

    cpu_temp = _value("CPU Temperature") or _value("CPU (Tctl/Tdie)")
    pkg_power = _value("CPU Package Power")
    gpu_temp = _value("GPU Temperature")
    gpu_power = _value("GPU Power") or _value("GPU Chip Power Draw")
    vrm_temp = _value("VRM") or _value("Motherboard VRM")
    mobo_temp = _value("Motherboard")

    core_clocks: list[float] = []
    i = 0
    while True:
        v = _value(f"Core #{i} Clock") or _value(f"Core {i} Clock")
        if v is None:
            break
        core_clocks.append(v)
        i += 1

    return SensorSnapshot(
        available=True,
        cpu_temp_c=cpu_temp,
        cpu_package_power_w=pkg_power,
        core_clocks_mhz=core_clocks,
        prochot=_flag("prochot"),
        bdprochot=_flag("bdprochot"),
        thermal_status_2=_flag("thermal_status_2"),
        gpu_temp_c=gpu_temp,
        gpu_power_w=gpu_power,
        vrm_temp_c=vrm_temp,
        motherboard_temp_c=mobo_temp,
    )


def read_sensors() -> SensorSnapshot:
    """Connect to HWiNFO, poll sensors, and return the relevant subset.

    Returns `SensorSnapshot.unavailable()` if HWiNFO isn't reachable.
    """
    sock = _try_connect(HWINFO_HOST, HWINFO_PORT)
    if sock is None:
        return SensorSnapshot.unavailable()
    try:
        raw = _poll_sensors(sock)
    finally:
        _close_socket(sock)
    return _build_snapshot(raw)


def format_sensor_report(snapshot: SensorSnapshot) -> str:
    if not snapshot.available:
        return (
            "Thermals & Throttling: HWiNFO Remote Sensor not reachable on port "
            f"{HWINFO_PORT} — run `wgo setup` for guidance.\n"
        )
    lines = ["Thermals & Throttling:"]
    if snapshot.cpu_temp_c is not None:
        lines.append(f"  CPU temp: {snapshot.cpu_temp_c:.1f}°C")
    if snapshot.cpu_package_power_w is not None:
        lines.append(f"  CPU package power: {snapshot.cpu_package_power_w:.1f} W")
    if snapshot.core_clocks_mhz:
        clocks_str = ", ".join(f"{c:.0f}" for c in snapshot.core_clocks_mhz[:4])
        lines.append(f"  Core clocks (first 4): {clocks_str} MHz")
    if snapshot.prochot is not None:
        flag_str = "ACTIVE" if snapshot.prochot else "clear"
        lines.append(f"  PROCHOT: {flag_str}")
    if snapshot.bdprochot is not None:
        flag_str = "ACTIVE" if snapshot.bdprochot else "clear"
        lines.append(f"  BDPROCHOT: {flag_str}")
    if snapshot.thermal_status_2 is not None:
        flag_str = "ACTIVE" if snapshot.thermal_status_2 else "clear"
        lines.append(f"  THERMAL_STATUS_2: {flag_str}")
    if snapshot.gpu_temp_c is not None:
        lines.append(f"  GPU temp: {snapshot.gpu_temp_c:.1f}°C")
    if snapshot.gpu_power_w is not None:
        lines.append(f"  GPU power: {snapshot.gpu_power_w:.1f} W")
    if snapshot.vrm_temp_c is not None:
        lines.append(f"  VRM temp: {snapshot.vrm_temp_c:.1f}°C")
    lines.append(
        "  — PROCHOT=ACTIVE means CPU is requesting throttling due to thermal limit. "
        "BDPROCHOT=ACTIVE means an external sensor (often VRM) is forcing throttling.\n"
    )
    return "\n".join(lines) + "\n"
