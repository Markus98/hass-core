"""Test the sensor group with energy price sensors."""

import pytest

from homeassistant.components.group import DOMAIN
from homeassistant.components.sensor import DOMAIN as SENSOR_DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component


@pytest.mark.parametrize(
    ("unit_2", "expected_state", "expected_unit"),
    [
        pytest.param("EUR/MWh", "0.05", "EUR/kWh", id="same_currency"),
        # Mixed currencies are handled as other incompatible units: no unit, and
        # a repair issue is created
        pytest.param("SEK/MWh", "0.1", None, id="other_currency"),
    ],
)
async def test_min_of_energy_prices(
    hass: HomeAssistant,
    unit_2: str,
    expected_state: str,
    expected_unit: str | None,
) -> None:
    """Test prices are only combined when they have the same currency."""
    attributes = {"device_class": "energy_price", "state_class": "measurement"}
    hass.states.async_set(
        "sensor.price_1", "0.1", {**attributes, "unit_of_measurement": "EUR/kWh"}
    )
    hass.states.async_set(
        "sensor.price_2", "50", {**attributes, "unit_of_measurement": unit_2}
    )

    config = {
        SENSOR_DOMAIN: {
            "platform": DOMAIN,
            "name": "test_min",
            "type": "min",
            "entities": ["sensor.price_1", "sensor.price_2"],
        }
    }
    assert await async_setup_component(hass, SENSOR_DOMAIN, config)
    await hass.async_block_till_done()

    state = hass.states.get("sensor.test_min")
    assert state.state == expected_state
    assert state.attributes.get("unit_of_measurement") == expected_unit
