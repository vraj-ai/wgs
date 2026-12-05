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
import math
import socket
import struct
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

HWINFO_HOST = "127.0.0.1"
HWINFO_PORT = 27007
_CONNECT_TIMEOUT_S = 2.0
_READ_TIMEOUT_S = 3.0
_REQUEST_LEN = 128
_RESPONSE_HEADER_LEN = 132
_MIN_FRAME_LEN = 68
_FRAME_HEADER_LEN = 56
_FRAME_DATA_ORIGIN = 12
_MIN_GROUP_LEN = 136
_MIN_VALUE_LEN = 292
_MAX_PAYLOAD_BYTES = 8 * 1024 * 1024
_MAX_GROUPS = 4096
_MAX_VALUES = 65536
_REQUEST_MAGIC = b"CRWH"
_RESPONSE_MAGIC = b"RRWH"
_PAYLOAD_MAGIC = b"PRWH"
_HANDSHAKE_COMMAND = b"\x01"
_POLL_COMMAND = b"\x02"

_VALUE_TYPES = {
    0: "none",
    1: "temperature",
    2: "voltage",
    3: "rpm",
    4: "current",
    5: "power",
    6: "clock",
    7: "usage",
    8: "general",
}

_PROCHOT_LABELS = (
    "PROCHOT",
    "CPU PROCHOT",
    "PROCHOT CPU",
    "PROCHOT (CPU)",
    "IA: PROCHOT",
    "Thermal Throttling (PROCHOT CPU)",
    "Thermal Throttling PROCHOT CPU",
)
_BDPROCHOT_LABELS = (
    "BDPROCHOT",
    "BD PROCHOT",
    "BD-PROCHOT",
    "CPU BDPROCHOT",
    "BDPROCHOT CPU",
    "PROCHOT EXT",
    "PROCHOT (EXT)",
    "External PROCHOT",
    "CPU PROCHOT EXT",
    "Thermal Throttling (PROCHOT EXT)",
    "Thermal Throttling PROCHOT EXT",
    "XPRO",
)
_THERMAL_STATUS_2_LABELS = (
    "Thermal Status 2",
    "THERMAL_STATUS_2",
    "Thermal Status #2",
    "CPU Thermal Status 2",
    "Thermal Status 2 (CPU)",
)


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
    with contextlib.suppress(OSError, AttributeError):
        sock.close()  # type: ignore[attr-defined]


def _send_request(sock: socket.socket, command: bytes) -> None:
    sock.sendall(_REQUEST_MAGIC + command + bytes(_REQUEST_LEN - 5))


def _apply_timeout(sock: socket.socket, seconds: float) -> None:
    setter = getattr(sock, "settimeout", None)
    if setter is not None:
        setter(min(seconds, _READ_TIMEOUT_S))


def _recv_exact(sock: socket.socket, size: int, deadline: float | None = None) -> bytes:
    if deadline is None:
        deadline = time.monotonic() + _READ_TIMEOUT_S
    buf = bytearray()
    while len(buf) < size:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("HWiNFO response deadline exceeded")
        _apply_timeout(sock, remaining)
        chunk = sock.recv(size - len(buf))
        if not chunk:
            raise ConnectionError("HWiNFO closed the connection")
        buf.extend(chunk)
    return bytes(buf)


def _read_message(sock: socket.socket, command: bytes, deadline: float) -> bytes:
    _send_request(sock, command)
    header = _recv_exact(sock, _RESPONSE_HEADER_LEN, deadline)
    if header[:5] != _RESPONSE_MAGIC + command:
        raise ValueError("unexpected HWiNFO response header")
    (length,) = struct.unpack_from("<I", header, 12)
    if length <= 0 or length > _MAX_PAYLOAD_BYTES:
        raise ValueError("invalid HWiNFO payload length")
    body = _recv_exact(sock, length, deadline)
    if body[:5] != _PAYLOAD_MAGIC + command:
        raise ValueError("unexpected HWiNFO payload header")
    return body


def _handshake(sock: socket.socket, deadline: float) -> None:
    body = _read_message(sock, _HANDSHAKE_COMMAND, deadline)
    if len(body) < 72:
        raise ValueError("short HWiNFO handshake response")


def _poll_sensors(sock: socket.socket) -> list[dict[str, object]]:
    """Handshake, poll sensors, and parse the response into sensor dicts.

    Each dict has: label (str), type (str), value (float), unit (str).
    Returns [] for any protocol, timeout, or parsing failure.
    """
    deadline = time.monotonic() + _READ_TIMEOUT_S
    try:
        _handshake(sock, deadline)
        frame = _read_message(sock, _POLL_COMMAND, deadline)
        return _parse_payload(frame)
    except (OSError, ValueError, struct.error, IndexError):
        return []


def _range_fits(base: int, count: int, stride: int, size: int) -> bool:
    if count <= 0:
        return True
    if base < _FRAME_HEADER_LEN or stride <= 0:
        return False
    return base + count * stride <= size


def _decode_text(raw: bytes) -> str:
    return raw.split(b"\x00", 1)[0].decode("latin-1").strip()


def _parse_payload(payload: bytes) -> list[dict[str, object]]:
    """Parse a PRWH2 sensor frame into a list of sensor dicts."""
    try:
        if len(payload) < _MIN_FRAME_LEN or payload[:5] != _PAYLOAD_MAGIC + _POLL_COMMAND:
            return []
        (
            _data_len,
            _data_name,
            _x1,
            _x2,
            _timestamp,
            _x3,
            groups_offset,
            group_len,
            groups_count,
            values_offset,
            value_len,
            values_count,
        ) = struct.unpack_from("<I4sIIIIIIIIII", payload, 8)
        if group_len < _MIN_GROUP_LEN or value_len < _MIN_VALUE_LEN:
            return []
        if groups_count > _MAX_GROUPS or values_count > _MAX_VALUES:
            return []
        group_base = groups_offset + _FRAME_DATA_ORIGIN
        value_base = values_offset + _FRAME_DATA_ORIGIN
        if not _range_fits(group_base, groups_count, group_len, len(payload)):
            return []
        if not _range_fits(value_base, values_count, value_len, len(payload)):
            return []
        sensors: list[dict[str, object]] = []
        for index in range(values_count):
            offset = value_base + index * value_len
            (
                _leading,
                _group_id,
                _nr_in_group,
                _b2,
                _b3,
                value_type,
                raw_label,
                _raw_user_label,
                raw_unit,
            ) = struct.unpack_from("<IIBBBB128s128s16s", payload, offset)
            (current,) = struct.unpack_from("<d", payload, offset + 284)
            label = _decode_text(raw_label)
            if not label or not math.isfinite(current):
                continue
            sensors.append(
                {
                    "label": label,
                    "type": _VALUE_TYPES.get(value_type, "general"),
                    "value": float(current),
                    "unit": _decode_text(raw_unit),
                }
            )
        return sensors
    except (struct.error, IndexError, ValueError):
        return []


def _normalize_label(label: str) -> str:
    return " ".join(label.casefold().replace("_", " ").replace("-", " ").split())


def _finite_float(value: object) -> float | None:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _build_snapshot(sensors: Sequence[dict[str, object]]) -> SensorSnapshot:
    """Filter the raw sensor list down to the throttling-relevant subset."""
    if not sensors:
        return SensorSnapshot.unavailable()

    entries = [
        (_normalize_label(str(sensor.get("label", ""))), sensor.get("value")) for sensor in sensors
    ]

    def _value(*labels: str) -> float | None:
        for label in labels:
            target = _normalize_label(label)
            for normalized, raw_value in entries:
                if normalized == target:
                    value = _finite_float(raw_value)
                    if value is not None:
                        return value
        return None

    def _flag(labels: tuple[str, ...]) -> bool | None:
        aliases = {_normalize_label(label) for label in labels}
        observed = [bool(value) for label, value in entries if label in aliases and value in (0, 1)]
        return any(observed) if observed else None

    cpu_temp = _value(
        "CPU Temperature",
        "CPU Package",
        "Core Max",
        "CPU (Tctl/Tdie)",
    )
    pkg_power = _value("CPU Package Power")
    gpu_temp = _value("GPU Temperature")
    gpu_power = _value("GPU Power", "GPU Chip Power Draw", "GPU Power (Total)")
    vrm_temp = _value("VRM", "Motherboard VRM", "VRM Temperature")
    mobo_temp = _value("Motherboard", "Motherboard Temperature")

    core_clocks: list[float] = []
    i = 0
    while True:
        v = _value(f"Core #{i} Clock", f"Core {i} Clock")
        if v is None:
            break
        core_clocks.append(v)
        i += 1

    return SensorSnapshot(
        available=True,
        cpu_temp_c=cpu_temp,
        cpu_package_power_w=pkg_power,
        core_clocks_mhz=core_clocks,
        prochot=_flag(_PROCHOT_LABELS),
        bdprochot=_flag(_BDPROCHOT_LABELS),
        thermal_status_2=_flag(_THERMAL_STATUS_2_LABELS),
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
