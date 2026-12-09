"""The test for the Nord Pool forecast platform."""

from datetime import datetime, timedelta
from itertools import pairwise

from freezegun.api import FrozenDateTimeFactory
from pynordpool import NordPoolError
import pytest
from pytest_homeassistant.common import async_fire_time_changed, patch
from syrupy.assertion import SnapshotAssertion

from homeassistant.components.forecast import (
    NoForecastError,
    async_get_forecast,
    async_has_forecast,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

SENSOR_ENTITY_ID = "sensor.nord_pool_se3_current_price"
PROVIDER_ENTITY_ID = "forecast.nord_pool_se3_electricity_prices"


@pytest.mark.freeze_time("2025-10-01T18:00:00+00:00")
async def test_forecast_provider(
    hass: HomeAssistant,
    load_int: ConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Test the Nord Pool forecast provider entities."""

    entity_entries = [
        entity_entry
        for entity_entry in er.async_entries_for_config_entry(
            entity_registry, load_int.entry_id
        )
        if entity_entry.domain == Platform.FORECAST
    ]
    assert entity_entries
    for entity_entry in entity_entries:
        assert entity_entry == snapshot(name=f"{entity_entry.entity_id}-entry")
        assert hass.states.get(entity_entry.entity_id) == snapshot(
            name=f"{entity_entry.entity_id}-state"
        )


@pytest.mark.freeze_time("2025-10-01T18:00:00+00:00")
@pytest.mark.usefixtures("load_int")
async def test_forecast(hass: HomeAssistant, snapshot: SnapshotAssertion) -> None:
    """Test the forecast of the current price sensor."""

    assert async_has_forecast(hass, SENSOR_ENTITY_ID)
    assert not async_has_forecast(hass, "sensor.nord_pool_se3_next_price")
    assert not async_has_forecast(hass, "sensor.nord_pool_se4_next_price")

    assert hass.states.get(PROVIDER_ENTITY_ID).state == STATE_UNKNOWN

    forecast = await async_get_forecast(hass, SENSOR_ENTITY_ID)

    assert forecast.as_dict() == snapshot
    # The newest update of the prices by Nord Pool
    assert hass.states.get(PROVIDER_ENTITY_ID).state == forecast.created_at.isoformat()
    current = await async_get_forecast(
        hass, SENSOR_ENTITY_ID, start_time=dt_util.utcnow() - timedelta(minutes=1)
    )
    assert hass.states.get(SENSOR_ENTITY_ID).state == str(current.points[0].value)
    assert current.points[0].datetime == dt_util.utcnow()


@pytest.mark.freeze_time("2025-10-01T18:00:00+00:00")
@pytest.mark.usefixtures("load_int")
async def test_forecast_contract(hass: HomeAssistant) -> None:
    """Test the series is strictly increasing and ends without a value."""

    forecast = await async_get_forecast(
        hass, SENSOR_ENTITY_ID, start_time=datetime.min.replace(tzinfo=dt_util.UTC)
    )
    points = forecast.points

    assert all(earlier.datetime < later.datetime for earlier, later in pairwise(points))
    assert [point.value is None for point in points] == [
        *[False] * (len(points) - 1),
        True,
    ]
    assert points[-1].datetime == datetime(2025, 10, 2, 22, 0, tzinfo=dt_util.UTC)


@pytest.mark.freeze_time("2025-10-01T18:00:00+00:00")
@pytest.mark.usefixtures("load_int")
async def test_forecast_kept_when_unavailable(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test a failed update leaves the last prices as the forecast."""
    forecast = await async_get_forecast(hass, SENSOR_ENTITY_ID)

    with patch(
        "homeassistant.components.nordpool.coordinator.NordPoolClient.async_get_delivery_period",
        side_effect=NordPoolError("error"),
    ):
        freezer.tick(timedelta(days=2))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)

    assert hass.states.get(PROVIDER_ENTITY_ID).state == STATE_UNAVAILABLE
    assert (
        await async_get_forecast(
            hass, SENSOR_ENTITY_ID, start_time=forecast.points[0].datetime
        )
        == forecast
    )


@pytest.mark.freeze_time("2025-10-01T18:00:00+00:00")
async def test_forecast_gone_after_unload(
    hass: HomeAssistant, load_int: ConfigEntry
) -> None:
    """Test unloading the entry removes the forecast."""
    await hass.config_entries.async_unload(load_int.entry_id)

    with pytest.raises(NoForecastError):
        await async_get_forecast(hass, SENSOR_ENTITY_ID)
