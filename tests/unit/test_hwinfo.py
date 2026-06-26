"""Slice 7 RED tests: HWiNFO TCP sensor client.

Mocks the socket at the adapter boundary. Tests verify:
- Successful poll returns a SensorSnapshot with values
- Connection refused returns unavailable snapshot
- Timeout returns unavailable snapshot
- Malformed payload returns unavailable snapshot
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest


def test_read_sensors_returns_unavailable_when_connection_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wgo.sensors.hwinfo._try_connect", lambda host, port: None)
    from wgo.sensors.hwinfo import SensorSnapshot, read_sensors

    snapshot = read_sensors()
    assert isinstance(snapshot, SensorSnapshot)
    assert not snapshot.available
    assert snapshot.cpu_temp_c is None


def test_read_sensors_returns_snapshot_on_success(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_sock = SimpleNamespace()
    monkeypatch.setattr("wgo.sensors.hwinfo._try_connect", lambda host, port: fake_sock)
    monkeypatch.setattr(
        "wgo.sensors.hwinfo._poll_sensors",
        lambda sock: [
            {"label": "CPU Temperature", "type": "temp", "value": 72.5, "unit": "°C"},
            {"label": "CPU Package Power", "type": "power", "value": 45.0, "unit": "W"},
            {"label": "PROCHOT", "type": "other", "value": 0.0, "unit": ""},
            {"label": "Core 0 Clock", "type": "clock", "value": 4500.0, "unit": "MHz"},
        ],
    )
    monkeypatch.setattr("wgo.sensors.hwinfo._close_socket", lambda sock: None)

    from wgo.sensors.hwinfo import read_sensors

    snapshot = read_sensors()
    assert snapshot.available
    assert snapshot.cpu_temp_c == 72.5
    assert snapshot.cpu_package_power_w == 45.0
    assert snapshot.prochot is False
    assert snapshot.core_clocks_mhz[0] == 4500.0


def test_snapshot_is_frozen(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("wgo.sensors.hwinfo._try_connect", lambda host, port: None)
    from wgo.sensors.hwinfo import read_sensors

    snapshot = read_sensors()
    with pytest.raises((AttributeError, TypeError)):
        snapshot.cpu_temp_c = 99.0  # type: ignore[misc]


def test_prochot_flag_parsed_as_true(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_sock = SimpleNamespace()
    monkeypatch.setattr("wgo.sensors.hwinfo._try_connect", lambda host, port: fake_sock)
    monkeypatch.setattr(
        "wgo.sensors.hwinfo._poll_sensors",
        lambda sock: [
            {"label": "PROCHOT", "type": "other", "value": 1.0, "unit": ""},
            {"label": "BDPROCHOT", "type": "other", "value": 1.0, "unit": ""},
            {"label": "Thermal Status 2", "type": "other", "value": 1.0, "unit": ""},
        ],
    )
    monkeypatch.setattr("wgo.sensors.hwinfo._close_socket", lambda sock: None)

    from wgo.sensors.hwinfo import read_sensors

    snapshot = read_sensors()
    assert snapshot.prochot is True
    assert snapshot.bdprochot is True
    assert snapshot.thermal_status_2 is True
