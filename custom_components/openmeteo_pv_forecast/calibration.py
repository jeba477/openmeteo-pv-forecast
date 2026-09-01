"""Self-calibration: compare forecast against measured production over time."""
import logging
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}.calibration"
MAX_DAYS = 30
MIN_FORECAST_KWH = 2.0


class PVCalibration:
    """Store daily actuals and derive a correction multiplier."""

    def __init__(self, hass: HomeAssistant, entry_id: str):
        """Initialize calibration manager."""
        self.hass = hass
        self.entry_id = entry_id
        # entry_id is in the store key so multiple instances don't clash.
        self._store = Store(hass, STORAGE_VERSION, f"{STORAGE_KEY}_{entry_id}")
        self._data = {"daily_logs": {}, "calibration_factor": 1.0}

    async def async_load(self):
        """Load data from storage."""
        stored_data = await self._store.async_load()
        if stored_data:
            self._data = stored_data
            await self._prune_and_recalculate()

    @property
    def factor(self) -> float:
        """Get the current calibration factor."""
        return self._data.get("calibration_factor", 1.0)

    @property
    def history(self) -> dict:
        """Get the raw 30-day history."""
        return self._data.get("daily_logs", {})

    async def async_add_day(self, date_str: str, actual_kwh: float, forecast_kwh: float):
        """Add a day's result to the history."""
        # Ignore near-zero days: dividing by a tiny forecast skews the ratio.
        if forecast_kwh < MIN_FORECAST_KWH:
            _LOGGER.debug(
                "Skipping calibration for %s: forecast %s kWh < threshold %s kWh",
                date_str, forecast_kwh, MIN_FORECAST_KWH,
            )
            return

        logs = self._data.setdefault("daily_logs", {})
        logs[date_str] = {"actual_kwh": actual_kwh, "forecast_kwh": forecast_kwh}

        await self._prune_and_recalculate()

    async def _prune_and_recalculate(self):
        """Drop entries older than MAX_DAYS and recalculate the factor."""
        logs = self._data.get("daily_logs", {})

        cutoff_date = (dt_util.now() - timedelta(days=MAX_DAYS)).strftime("%Y-%m-%d")
        pruned_logs = {
            date_str: data
            for date_str, data in logs.items()
            if date_str >= cutoff_date
        }
        self._data["daily_logs"] = pruned_logs

        sum_actual = sum(data.get("actual_kwh", 0) for data in pruned_logs.values())
        sum_forecast = sum(data.get("forecast_kwh", 0) for data in pruned_logs.values())

        new_factor = 1.0
        if sum_forecast > 0:
            # Clamp: a runaway multiplier is worse than an uncorrected forecast.
            new_factor = round(max(0.5, min(1.5, sum_actual / sum_forecast)), 3)

        self._data["calibration_factor"] = new_factor

        _LOGGER.debug(
            "New calibration factor: %s (actual: %s, forecast: %s)",
            new_factor, sum_actual, sum_forecast,
        )

        await self._store.async_save(self._data)
