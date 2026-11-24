"""Test the energy price sensor device class."""

import pytest
from pytest_homeassistant.common import setup_test_component_platform
from pytest_homeassistant.typing import WebSocketGenerator

from homeassistant.components.sensor import (
    DOMAIN,
    SensorDeviceClass,
    SensorStateClass,
    async_rounded_state,
)
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from .common import MockSensor


async def _setup_sensor(
    hass: HomeAssistant, native_unit: str, native_value: str
) -> MockSensor:
    """Set up an energy price sensor."""
    entity = MockSensor(
        name="Test",
        device_class=SensorDeviceClass.ENERGY_PRICE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=native_unit,
        native_value=native_value,
        suggested_display_precision=2,
        unique_id="very_unique",
    )
    setup_test_component_platform(hass, DOMAIN, [entity])
    assert await async_setup_component(hass, DOMAIN, {DOMAIN: {"platform": "test"}})
    await hass.async_block_till_done()
    return entity


@pytest.mark.parametrize(
    ("native_unit", "custom_unit", "state_unit", "state", "rounded_state"),
    [
        pytest.param(
            "EUR/MWh", "EUR/kWh", "EUR/kWh", 0.05234, "0.05234", id="other_energy_unit"
        ),
        pytest.param("c/kWh", "c/MWh", "c/MWh", 52340, "52340", id="free_currency"),
        pytest.param(
            "EUR/MWh", "SEK/kWh", "EUR/MWh", 52.34, "52.34", id="other_currency"
        ),
        pytest.param("EUR/MWh", "kWh", "EUR/MWh", 52.34, "52.34", id="no_currency"),
    ],
)
async def test_custom_unit(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    native_unit: str,
    custom_unit: str,
    state_unit: str,
    state: float,
    rounded_state: str,
) -> None:
    """Test the display unit can only be changed within the same currency."""
    entry = entity_registry.async_get_or_create(DOMAIN, "test", "very_unique")
    entity_registry.async_update_entity_options(
        entry.entity_id, DOMAIN, {"unit_of_measurement": custom_unit}
    )
    entity = await _setup_sensor(hass, native_unit, "52.34")

    entity_state = hass.states.get(entity.entity_id)
    assert float(entity_state.state) == pytest.approx(state)
    assert entity_state.attributes[ATTR_UNIT_OF_MEASUREMENT] == state_unit
    assert async_rounded_state(hass, entity.entity_id, entity_state) == rounded_state


@pytest.mark.parametrize(
    ("native_unit", "warning"),
    [
        pytest.param("EUR/kWh", False, id="iso_currency"),
        pytest.param("€/kWh", False, id="currency_symbol"),
        pytest.param("öre/MWh", False, id="minor_unit"),
        pytest.param("kWh", True, id="no_currency"),
        pytest.param("EUR", True, id="no_energy_unit"),
        pytest.param("EUR/m³", True, id="volume_unit"),
    ],
)
async def test_unit_validation(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    native_unit: str,
    warning: bool,
) -> None:
    """Test the entity warns when the unit is not an energy price."""
    await _setup_sensor(hass, native_unit, "1")

    assert (
        f"is using native unit of measurement '{native_unit}' which is not a valid "
        "unit for the device class ('energy_price')" in caplog.text
    ) is warning


@pytest.mark.parametrize(
    ("unit", "expected"),
    [
        pytest.param("SEK/kWh", [f"SEK/{unit}" for unit in UnitOfEnergy], id="valid"),
        pytest.param(None, [], id="no_unit"),
        pytest.param("kWh", [], id="invalid"),
    ],
)
async def test_convertible_units(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    unit: str | None,
    expected: list[str],
) -> None:
    """Test the convertible units keep the currency of the given unit."""
    assert await async_setup_component(hass, DOMAIN, {})
    client = await hass_ws_client(hass)

    message = {
        "type": "sensor/device_class_convertible_units",
        "device_class": "energy_price",
    }
    await client.send_json_auto_id(
        message if unit is None else {**message, "unit": unit}
    )
    msg = await client.receive_json()

    assert msg["success"]
    assert sorted(msg["result"]["units"]) == sorted(expected)
