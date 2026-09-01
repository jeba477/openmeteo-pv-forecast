"""Sensor platform for Open-Meteo PV Forecast."""
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEFAULT_NAME, DOMAIN


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the sensor platform."""
    coordinator = hass.data[DOMAIN][entry.entry_id]

    sensors = [
        OpenMeteoPVSensor(
            coordinator, entry, "today_kwh", "Today Forecast", "kWh",
            SensorDeviceClass.ENERGY, None,
        ),
        OpenMeteoPVSensor(
            coordinator, entry, "tomorrow_kwh", "Tomorrow Forecast", "kWh",
            SensorDeviceClass.ENERGY, None,
        ),
        OpenMeteoPVSensor(
            coordinator, entry, "current_kw", "Current Forecast", "kW",
            SensorDeviceClass.POWER, SensorStateClass.MEASUREMENT,
        ),
        OpenMeteoPVHourlySensor(coordinator, entry),
        OpenMeteoPVCalibrationSensor(coordinator, entry),
    ]

    async_add_entities(sensors)


class OpenMeteoPVSensor(CoordinatorEntity, SensorEntity):
    """A single scalar value out of the coordinator's data dict."""

    def __init__(self, coordinator, entry, key, name, unit, device_class, state_class):
        """Initialize."""
        super().__init__(coordinator)
        self.entry = entry
        self._key = key
        self._attr_name = f"{DEFAULT_NAME} {name}"
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class
        self._attr_state_class = state_class

    @property
    def native_value(self):
        """Return the sensor value."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get(self._key)


class OpenMeteoPVHourlySensor(CoordinatorEntity, SensorEntity):
    """Current power, carrying the full hourly curve in its attributes.

    The `forecast` attribute is what charting cards read; see
    docs/dashboard-card.md.
    """

    def __init__(self, coordinator, entry):
        """Initialize."""
        super().__init__(coordinator)
        self.entry = entry
        self._attr_name = f"{DEFAULT_NAME} Hourly"
        self._attr_unique_id = f"{entry.entry_id}_hourly"
        self._attr_native_unit_of_measurement = "kW"
        self._attr_device_class = SensorDeviceClass.POWER

    @property
    def native_value(self):
        """Return the current forecast power."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("current_kw")

    @property
    def extra_state_attributes(self):
        """Expose the hourly forecast array."""
        if self.coordinator.data is None:
            return None
        return {"forecast": self.coordinator.data.get("hourly_forecast", [])}


class OpenMeteoPVCalibrationSensor(CoordinatorEntity, SensorEntity):
    """The active calibration multiplier, with its 30-day history."""

    def __init__(self, coordinator, entry):
        """Initialize."""
        super().__init__(coordinator)
        self.entry = entry
        self._attr_name = f"{DEFAULT_NAME} Calibration Factor"
        self._attr_unique_id = f"{entry.entry_id}_calibration"
        self._attr_native_unit_of_measurement = "x"
        self._attr_icon = "mdi:math-compass"

    @property
    def native_value(self):
        """Return the current calibration factor."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get("calibration_factor", 1.0)

    @property
    def extra_state_attributes(self):
        """Expose the raw 30-day history."""
        if self.coordinator.data is None:
            return None
        return {"daily_history": self.coordinator.data.get("calibration_history", {})}
