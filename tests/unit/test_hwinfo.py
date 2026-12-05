"""HWiNFO TCP sensor client tests.

Synthetic CRWH1/CRWH2 wire frames are served through a fake socket at the
adapter boundary. Tests cover handshake, poll framing, fragmented reads,
payload bounds, graceful degradation, and real throttling-label variants.
"""

from __future__ import annotations

import struct

import pytest

FRAME_ORIGIN = 12
GROUP_START = 68
GROUP_LEN = 264
VALUE_LEN = 316
REQUEST_LEN = 128
RESPONSE_HEADER_LEN = 132

TYPE_TEMPERATURE = 1
TYPE_POWER = 5
TYPE_CLOCK = 6
TYPE_GENERAL = 8


class FakeSocket:
    def __init__(
        self,
        response: bytes = b"",
        chunk_size: int = 65536,
        on_recv: object = None,
    ) -> None:
        self.buffer = bytearray(response)
        self.chunk_size = chunk_size
        self.on_recv = on_recv
        self.sent: list[bytes] = []
        self.timeouts: list[float] = []
        self.recv_calls = 0
        self.closed = False

    def settimeout(self, value: float) -> None:
        self.timeouts.append(value)

    def sendall(self, data: bytes) -> None:
        self.sent.append(bytes(data))

    def recv(self, size: int) -> bytes:
        self.recv_calls += 1
        if self.on_recv is not None:
            return self.on_recv(size)  # type: ignore[operator]
        if not self.buffer:
            return b""
        take = min(size, self.chunk_size, len(self.buffer))
        chunk = bytes(self.buffer[:take])
        del self.buffer[:take]
        return chunk

    def close(self) -> None:
        self.closed = True


def _response(command: bytes, body: bytes, length: int | None = None) -> bytes:
    header = bytearray(RESPONSE_HEADER_LEN)
    header[0:5] = b"RRWH" + command
    struct.pack_into("<I", header, 12, len(body) if length is None else length)
    return bytes(header) + body


def _handshake_body(name: bytes = b"ALIENWARE-M15-R6", version: bytes = b"HWiNFO64 v8.48") -> bytes:
    body = bytearray(72)
    body[0:5] = b"PRWH\x01"
    body[8 : 8 + len(name)] = name
    body[40 : 40 + len(version)] = version
    return bytes(body)


def _pack_group(name: str) -> bytes:
    return struct.pack("<BBBBI128s128s", 0, 0, 0, 0, 0, name.encode("latin-1"), b"")


def _pack_value(
    label: str,
    value: float,
    value_type: int = TYPE_GENERAL,
    unit: str = "",
    group_id: int = 0,
) -> bytes:
    head = struct.pack(
        "<IIBBBB128s128s16s",
        0,
        group_id,
        0,
        0,
        0,
        value_type,
        label.encode("latin-1"),
        b"",
        unit.encode("latin-1"),
    )
    return head + struct.pack("<dddd", value, value, value, value)


def _poll_frame(readings: list[tuple[str, float, int, str]], group: str = "CPU [#0]") -> bytes:
    groups = [_pack_group(group)]
    group_block = b"".join(groups)
    group_start = GROUP_START
    value_start = group_start + len(group_block)
    value_block = b"".join(
        _pack_value(label, value, value_type, unit) for label, value, value_type, unit in readings
    )
    total = value_start + len(value_block)
    frame = bytearray(total)
    frame[0:5] = b"PRWH\x02"
    struct.pack_into(
        "<I4sIIIIIIIIII",
        frame,
        8,
        total,
        b"SENS",
        0,
        0,
        0,
        0,
        group_start - FRAME_ORIGIN,
        GROUP_LEN,
        len(groups),
        value_start - FRAME_ORIGIN,
        VALUE_LEN,
        len(readings),
    )
    frame[group_start : group_start + len(group_block)] = group_block
    frame[value_start:] = value_block
    return bytes(frame)


def _wire(readings: list[tuple[str, float, int, str]]) -> bytes:
    return _response(b"\x01", _handshake_body()) + _response(b"\x02", _poll_frame(readings))


def _read(monkeypatch: pytest.MonkeyPatch, response: bytes, chunk_size: int = 65536):
    fake = FakeSocket(response, chunk_size=chunk_size)
    monkeypatch.setattr("wgo.sensors.hwinfo._try_connect", lambda host, port: fake)
    monkeypatch.setattr("wgo.sensors.hwinfo._close_socket", lambda sock: None)

    from wgo.sensors.hwinfo import read_sensors

    return fake, read_sensors()


def test_read_sensors_returns_unavailable_when_connection_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wgo.sensors.hwinfo._try_connect", lambda host, port: None)
    from wgo.sensors.hwinfo import SensorSnapshot, read_sensors

    snapshot = read_sensors()
    assert isinstance(snapshot, SensorSnapshot)
    assert not snapshot.available
    assert snapshot.cpu_temp_c is None


def test_handshake_then_poll_returns_current_values(monkeypatch: pytest.MonkeyPatch) -> None:
    fake, snapshot = _read(
        monkeypatch,
        _wire(
            [
                ("CPU Package", 72.5, TYPE_TEMPERATURE, "°C"),
                ("CPU Package Power", 45.0, TYPE_POWER, "W"),
                ("Core #0 Clock", 4500.0, TYPE_CLOCK, "MHz"),
                ("Core #1 Clock", 4400.0, TYPE_CLOCK, "MHz"),
                ("PROCHOT", 1.0, TYPE_GENERAL, "Yes/No"),
                ("BDPROCHOT", 0.0, TYPE_GENERAL, "Yes/No"),
                ("Thermal Status 2", 1.0, TYPE_GENERAL, "Yes/No"),
                ("GPU Temperature", 65.0, TYPE_TEMPERATURE, "°C"),
                ("GPU Power", 90.0, TYPE_POWER, "W"),
            ]
        ),
    )

    assert fake.sent[0] == b"CRWH\x01" + b"\x00" * (REQUEST_LEN - 5)
    assert fake.sent[1] == b"CRWH\x02" + b"\x00" * (REQUEST_LEN - 5)
    assert snapshot.available
    assert snapshot.cpu_temp_c == 72.5
    assert snapshot.cpu_package_power_w == 45.0
    assert snapshot.core_clocks_mhz == [4500.0, 4400.0]
    assert snapshot.prochot is True
    assert snapshot.bdprochot is False
    assert snapshot.thermal_status_2 is True
    assert snapshot.gpu_temp_c == 65.0
    assert snapshot.gpu_power_w == 90.0
    assert all(0 < timeout <= 3.0 for timeout in fake.timeouts)


@pytest.mark.parametrize("chunk_size", [1, 3, 131, 700, 4096])
def test_fragmented_receives_reassemble_wire_frames(
    monkeypatch: pytest.MonkeyPatch, chunk_size: int
) -> None:
    _, snapshot = _read(
        monkeypatch,
        _wire([("CPU Package", 71.0, TYPE_TEMPERATURE, "°C")]),
        chunk_size=chunk_size,
    )

    assert snapshot.available
    assert snapshot.cpu_temp_c == 71.0


def test_poll_length_comes_from_rrwh_header_offset_twelve(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wire = _wire([("CPU Package", 73.0, TYPE_TEMPERATURE, "°C")])
    _, snapshot = _read(monkeypatch, wire)

    assert snapshot.available
    assert snapshot.cpu_temp_c == 73.0


def test_invalid_handshake_degrades_without_polling(monkeypatch: pytest.MonkeyPatch) -> None:
    bad_handshake = _response(b"\x01", b"PRWH\x01" + b"\x00" * 67)
    bad_handshake = b"XXXX\x01" + bad_handshake[5:]
    fake, snapshot = _read(monkeypatch, bad_handshake)

    assert not snapshot.available
    assert fake.sent == [b"CRWH\x01" + b"\x00" * (REQUEST_LEN - 5)]


def test_invalid_poll_header_degrades(monkeypatch: pytest.MonkeyPatch) -> None:
    wire = _response(b"\x01", _handshake_body()) + _response(
        b"\x01", _poll_frame([("CPU Package", 70.0, TYPE_TEMPERATURE, "°C")])
    )
    _, snapshot = _read(monkeypatch, wire)

    assert not snapshot.available


def test_payload_over_bound_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    from wgo.sensors.hwinfo import _MAX_PAYLOAD_BYTES

    wire = _response(b"\x01", _handshake_body()) + _response(
        b"\x02", b"", length=_MAX_PAYLOAD_BYTES + 1
    )
    fake, snapshot = _read(monkeypatch, wire)

    assert not snapshot.available
    assert fake.recv_calls == 3


def test_truncated_payload_degrades(monkeypatch: pytest.MonkeyPatch) -> None:
    frame = _poll_frame([("CPU Package", 70.0, TYPE_TEMPERATURE, "°C")])
    wire = _response(b"\x01", _handshake_body()) + _response(b"\x02", frame[:-7])
    _, snapshot = _read(monkeypatch, wire)

    assert not snapshot.available


def test_wrong_payload_magic_degrades(monkeypatch: pytest.MonkeyPatch) -> None:
    body = b"NOPE\x02" + b"\x00" * 63
    wire = _response(b"\x01", _handshake_body()) + _response(b"\x02", body)
    _, snapshot = _read(monkeypatch, wire)

    assert not snapshot.available


def test_recv_timeout_degrades(monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(size: int) -> bytes:
        raise TimeoutError("timed out")

    fake = FakeSocket(on_recv=_boom)
    monkeypatch.setattr("wgo.sensors.hwinfo._try_connect", lambda host, port: fake)
    monkeypatch.setattr("wgo.sensors.hwinfo._close_socket", lambda sock: None)

    from wgo.sensors.hwinfo import read_sensors

    assert not read_sensors().available


def test_recv_deadline_stops_before_an_extra_read(monkeypatch: pytest.MonkeyPatch) -> None:
    from wgo.sensors import hwinfo

    clock = iter([0.0, 3.1])
    monkeypatch.setattr(hwinfo.time, "monotonic", lambda: next(clock))
    fake = FakeSocket(b"ab")

    with pytest.raises(TimeoutError):
        hwinfo._recv_exact(fake, 4, deadline=3.0)

    assert fake.recv_calls == 1


def test_parse_payload_reads_label_type_value_and_unit() -> None:
    from wgo.sensors.hwinfo import _parse_payload

    sensors = _parse_payload(
        _poll_frame(
            [
                ("CPU Package", 72.5, TYPE_TEMPERATURE, "°C"),
                ("CPU Package Power", 45.0, TYPE_POWER, "W"),
                ("Core #0 Clock", 4500.0, TYPE_CLOCK, "MHz"),
            ]
        )
    )

    assert sensors == [
        {"label": "CPU Package", "type": "temperature", "value": 72.5, "unit": "°C"},
        {"label": "CPU Package Power", "type": "power", "value": 45.0, "unit": "W"},
        {"label": "Core #0 Clock", "type": "clock", "value": 4500.0, "unit": "MHz"},
    ]


def test_parse_payload_rejects_out_of_bounds_value_array() -> None:
    from wgo.sensors.hwinfo import _parse_payload

    frame = bytearray(_poll_frame([("CPU Package", 70.0, TYPE_TEMPERATURE, "°C")]))
    struct.pack_into("<I", frame, 44, 10**9)

    assert _parse_payload(bytes(frame)) == []


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"PRWH\x02" + b"\x00" * 10,
        b"NOPE\x02" + b"\x00" * 100,
    ],
)
def test_parse_payload_rejects_invalid_frames(payload: bytes) -> None:
    from wgo.sensors.hwinfo import _parse_payload

    assert _parse_payload(payload) == []


def test_missing_readings_leave_fields_none(monkeypatch: pytest.MonkeyPatch) -> None:
    _, snapshot = _read(monkeypatch, _wire([("CPU Temperature", 61.0, TYPE_TEMPERATURE, "°C")]))

    assert snapshot.available
    assert snapshot.cpu_temp_c == 61.0
    assert snapshot.cpu_package_power_w is None
    assert snapshot.core_clocks_mhz == []
    assert snapshot.prochot is None
    assert snapshot.bdprochot is None
    assert snapshot.thermal_status_2 is None
    assert snapshot.gpu_temp_c is None
    assert snapshot.gpu_power_w is None


@pytest.mark.parametrize("alias", ["IA: PROCHOT", "PROCHOT"])
@pytest.mark.parametrize("asserted_first", [False, True])
def test_throttling_preserves_each_observed_assertion(monkeypatch, alias, asserted_first) -> None:
    readings = [
        ("PROCHOT", 0.0, TYPE_GENERAL, "Yes/No"),
        (alias, 1.0, TYPE_GENERAL, "Yes/No"),
    ]
    if asserted_first:
        readings.reverse()
    _, snapshot = _read(monkeypatch, _wire(readings), chunk_size=7)
    assert snapshot.prochot is True


def test_unrelated_thermal_flags_are_not_guessed(monkeypatch: pytest.MonkeyPatch) -> None:
    _, snapshot = _read(
        monkeypatch,
        _wire(
            [
                ("CPU Package", 75.0, TYPE_TEMPERATURE, "°C"),
                ("Core Thermal Throttling", 1.0, TYPE_GENERAL, "Yes/No"),
                ("Package/Ring Thermal Throttling", 1.0, TYPE_GENERAL, "Yes/No"),
                ("Thermal Throttling (HTC)", 1.0, TYPE_GENERAL, "Yes/No"),
                ("Thermal Throttling", 1.0, TYPE_GENERAL, "Yes/No"),
            ]
        ),
    )

    assert snapshot.available
    assert snapshot.prochot is None
    assert snapshot.bdprochot is None
    assert snapshot.thermal_status_2 is None


@pytest.mark.parametrize(
    ("label", "attribute"),
    [
        ("CPU PROCHOT", "prochot"),
        ("PROCHOT CPU", "prochot"),
        ("IA: PROCHOT", "prochot"),
        ("Thermal Throttling (PROCHOT CPU)", "prochot"),
        ("BD PROCHOT", "bdprochot"),
        ("BD-PROCHOT", "bdprochot"),
        ("PROCHOT EXT", "bdprochot"),
        ("Thermal Throttling (PROCHOT EXT)", "bdprochot"),
        ("XPRO", "bdprochot"),
        ("THERMAL_STATUS_2", "thermal_status_2"),
        ("CPU Thermal Status 2", "thermal_status_2"),
    ],
)
def test_real_throttling_label_variants(
    monkeypatch: pytest.MonkeyPatch, label: str, attribute: str
) -> None:
    _, snapshot = _read(monkeypatch, _wire([(label, 1.0, TYPE_GENERAL, "Yes/No")]))

    assert snapshot.available
    assert getattr(snapshot, attribute) is True
    for other in ("prochot", "bdprochot", "thermal_status_2"):
        if other != attribute:
            assert getattr(snapshot, other) is None


def test_real_intel_sensor_labels(monkeypatch: pytest.MonkeyPatch) -> None:
    _, snapshot = _read(
        monkeypatch,
        _wire(
            [
                ("CPU Package", 68.0, TYPE_TEMPERATURE, "°C"),
                ("CPU Package Power", 38.5, TYPE_POWER, "W"),
                ("Core #0 Clock", 4300.0, TYPE_CLOCK, "MHz"),
                ("GPU Temperature", 60.0, TYPE_TEMPERATURE, "°C"),
                ("GPU Power", 80.0, TYPE_POWER, "W"),
                ("VRM", 55.0, TYPE_TEMPERATURE, "°C"),
                ("Motherboard", 40.0, TYPE_TEMPERATURE, "°C"),
            ]
        ),
    )

    assert snapshot.cpu_temp_c == 68.0
    assert snapshot.cpu_package_power_w == 38.5
    assert snapshot.core_clocks_mhz == [4300.0]
    assert snapshot.gpu_temp_c == 60.0
    assert snapshot.gpu_power_w == 80.0
    assert snapshot.vrm_temp_c == 55.0
    assert snapshot.motherboard_temp_c == 40.0


def test_snapshot_is_frozen(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("wgo.sensors.hwinfo._try_connect", lambda host, port: None)
    from wgo.sensors.hwinfo import read_sensors

    snapshot = read_sensors()
    with pytest.raises((AttributeError, TypeError)):
        snapshot.cpu_temp_c = 99.0  # type: ignore[misc]
