"""PC sensors from HUD: the main ones start on, the rest start off, old HUD sends none."""

from __future__ import annotations

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rgbjunkie.const import CONF_HUD_TOKEN, CONF_TOKEN, DOMAIN

pytestmark = pytest.mark.asyncio

HUD = "http://127.0.0.1:14225"

STATUS = {
    "alive": True,
    "product": "hud",
    "pcName": "THE_BEAST",
    "sensors": True,
    "devicesOnline": 0,
    "devices": [],
}

SENSORS = [
    {
        "id": "amdcpu/0/temperature/2",
        "role": "cpu_temp",
        "name": "Core (Tctl/Tdie)",
        "hardware": "AMD Ryzen 9 7950X",
        "group": "cpu",
        "kind": "temperature",
        "unit": "°C",
        "value": 61.3,
    },
    {
        "id": "gpu-nvidia/0/load/0",
        "role": "gpu_load",
        "name": "GPU Core",
        "hardware": "NVIDIA GeForce RTX 4080",
        "group": "gpu",
        "kind": "load",
        "unit": "%",
        "value": 33,
    },
    {
        "id": "gpu-nvidia/0/temperature/0",
        "name": "GPU Core",
        "hardware": "NVIDIA GeForce RTX 4080",
        "group": "gpu",
        "kind": "temperature",
        "unit": "°C",
        "value": 55,
    },
    {
        "id": "lpc/nct6798d/0/fan/1",
        "name": "Fan #2",
        "hardware": "Nuvoton NCT6798D",
        "group": "motherboard",
        "kind": "fan",
        "unit": "RPM",
        "value": 900,
    },
    {
        "id": "lpc/nct6798d/0/temperature/0",
        "role": "motherboard_temp",
        "name": "Motherboard",
        "hardware": "Nuvoton NCT6798D",
        "group": "motherboard",
        "kind": "temperature",
        "unit": "°C",
        "value": 35,
    },
    {
        "id": "hud/network/download",
        "role": "network_download",
        "name": "Network download",
        "hardware": "",
        "group": "network",
        "kind": "throughput",
        "unit": "Mbps",
        "value": 20.25,
    },
    {
        "id": "hud/system/boot-time",
        "role": "boot_time",
        "name": "Last boot",
        "hardware": "",
        "group": "system",
        "kind": "timestamp",
        "unit": "",
        "value": "2026-12-29T08:00:00.000Z",
    },
]


def _mock_hud(mock, status=STATUS, sensors=SENSORS) -> None:
    mock.get(f"{HUD}/ha/status", json=status)
    mock.get(f"{HUD}/ha/catalog/themes", json={"themes": []})
    mock.get(f"{HUD}/ha/catalog/scenes", json={"scenes": []})
    mock.get(f"{HUD}/ha/sensors", json={"status": "ready", "sensors": sensors})


async def _setup(hass: HomeAssistant):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="THE_BEAST",
        data={
            CONF_HOST: "127.0.0.1",
            CONF_PORT: 14224,
            CONF_TOKEN: "",
            CONF_HUD_TOKEN: "hudsecret",
        },
        unique_id="127.0.0.1:14224",
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _entity_id(hass: HomeAssistant, entry, key: str) -> str | None:
    return er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_hud_sensor_{key}"
    )


async def test_main_sensors_start_on(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_hud(aioclient_mock)
    entry = await _setup(hass)

    cpu = hass.states.get("sensor.the_beast_hud_cpu_temperature")
    assert cpu.state == "61.3"
    assert cpu.attributes["device_class"] == SensorDeviceClass.TEMPERATURE
    assert cpu.attributes["unit_of_measurement"] == "°C"
    assert cpu.attributes["state_class"] == "measurement"

    gpu = hass.states.get("sensor.the_beast_hud_gpu_load")
    assert gpu.state == "33"
    assert gpu.attributes["unit_of_measurement"] == "%"
    assert "device_class" not in gpu.attributes

    net = hass.states.get("sensor.the_beast_hud_network_download")
    assert net.attributes["device_class"] == SensorDeviceClass.DATA_RATE
    assert net.attributes["unit_of_measurement"] == "Mbit/s"

    boot = hass.states.get("sensor.the_beast_hud_last_boot")
    assert boot.attributes["device_class"] == SensorDeviceClass.TIMESTAMP
    assert boot.state == "2026-12-29T08:00:00+00:00"

    # On the HUD device.
    registry = er.async_get(hass)
    device_id = registry.async_get(_entity_id(hass, entry, "cpu_temp")).device_id
    from homeassistant.helpers import device_registry as dr

    device = dr.async_get(hass).async_get(device_id)
    assert (DOMAIN, f"{entry.entry_id}:hud") in device.identifiers


async def test_other_sensors_start_off(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_hud(aioclient_mock)
    entry = await _setup(hass)
    registry = er.async_get(hass)

    for key, name in (
        ("lpc/nct6798d/0/fan/1", "Nuvoton NCT6798D Fan #2"),
        ("gpu-nvidia/0/temperature/0", "NVIDIA GeForce RTX 4080 GPU Core temperature"),
        ("motherboard_temp", "Motherboard temperature"),
    ):
        entity_id = _entity_id(hass, entry, key)
        assert entity_id is not None, key
        row = registry.async_get(entity_id)
        assert row.disabled_by is er.RegistryEntryDisabler.INTEGRATION
        assert row.original_name == name
        assert hass.states.get(entity_id) is None


async def test_old_hud_sends_no_sensors(hass: HomeAssistant, aioclient_mock) -> None:
    status = {key: value for key, value in STATUS.items() if key != "sensors"}
    _mock_hud(aioclient_mock, status=status)
    entry = await _setup(hass)
    assert _entity_id(hass, entry, "cpu_temp") is None
    assert not [url for _, url, _, _ in aioclient_mock.mock_calls if url.path == "/ha/sensors"]
    assert hass.states.get("light.the_beast_hud") is not None


async def test_sensors_go_unavailable_when_hud_stops_sending(
    hass: HomeAssistant, aioclient_mock
) -> None:
    _mock_hud(aioclient_mock)
    entry = await _setup(hass)
    assert hass.states.get("sensor.the_beast_hud_cpu_temperature").state == "61.3"

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{HUD}/ha/status", json=STATUS)
    aioclient_mock.get(f"{HUD}/ha/catalog/themes", json={"themes": []})
    aioclient_mock.get(f"{HUD}/ha/catalog/scenes", json={"scenes": []})
    aioclient_mock.get(f"{HUD}/ha/sensors", status=500, json={"error": "boom"})
    coordinator = entry.runtime_data
    for _ in range(3):
        await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get("sensor.the_beast_hud_cpu_temperature").state == "unavailable"
    # The panels still work.
    assert hass.states.get("light.the_beast_hud").state != "unavailable"


async def test_a_new_reading_gets_an_entity(hass: HomeAssistant, aioclient_mock) -> None:
    _mock_hud(aioclient_mock, sensors=SENSORS[:1])
    entry = await _setup(hass)
    assert _entity_id(hass, entry, "gpu_load") is None

    aioclient_mock.clear_requests()
    _mock_hud(aioclient_mock)
    coordinator = entry.runtime_data
    for _ in range(3):
        await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get("sensor.the_beast_hud_gpu_load").state == "33"
