"""Forecast platform for Nord Pool integration."""

from typing import override

from homeassistant.components.forecast import (
    ForecastPoint,
    ForecastProviderEntity,
    ForecastSeries,
    NoForecastError,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import NordPoolConfigEntry
from .const import DOMAIN
from .coordinator import NordPoolDataUpdateCoordinator
from .entity import NordpoolBaseEntity

PARALLEL_UPDATES = 0

ELECTRICITY_PRICES = EntityDescription(
    key="electricity_prices", translation_key="electricity_prices"
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NordPoolConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Nord Pool forecast platform."""
    coordinator = entry.runtime_data
    async_add_entities(
        NordpoolPriceForecastProvider(coordinator, area)
        for area in coordinator.get_data_current_day().area_average
    )


class NordpoolPriceForecastProvider(NordpoolBaseEntity, ForecastProviderEntity):
    """Provider of the published prices of an area for its current price sensor."""

    def __init__(self, coordinator: NordPoolDataUpdateCoordinator, area: str) -> None:
        """Initiate the provider for the current price sensor of an area."""
        super().__init__(coordinator, ELECTRICITY_PRICES, area)
        self._target_unique_id = f"{area}-current_price"
        self._series = self._create_series()

    @callback
    @override
    def _handle_coordinator_update(self) -> None:
        self._series = self._create_series()
        super()._handle_coordinator_update()

    @callback
    @override
    def has_forecast(self, target: er.RegistryEntry) -> bool:
        """Return if the sensor is the current price sensor of the area."""
        return target.platform == DOMAIN and target.unique_id == self._target_unique_id

    @override
    async def async_get_forecast(self, target: er.RegistryEntry) -> ForecastSeries:
        """Return the prices of the area."""
        if not self.has_forecast(target):
            raise NoForecastError(target.entity_id)
        return self._series

    def _create_series(self) -> ForecastSeries:
        """Create the series of the prices of the area per kWh.

        A point without a value ends each run of consecutive price periods. The
        series is as old as the newest update of the prices by Nord Pool.
        """
        points: list[ForecastPoint] = []
        end = None
        for entry in self.coordinator.merge_price_entries():
            if end is not None and end != entry.start:
                points.append(ForecastPoint(end, None))
            price = entry.entry.get(self.area)
            points.append(
                ForecastPoint(entry.start, None if price is None else price / 1000)
            )
            end = entry.end
        if end is not None:
            points.append(ForecastPoint(end, None))
        return ForecastSeries(
            tuple(points),
            dt_util.as_utc(
                max(
                    period.updated_at
                    for period in self.coordinator.data.entries.values()
                )
            ),
        )
