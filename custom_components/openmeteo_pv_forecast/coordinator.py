"""DataUpdateCoordinator for Open-Meteo PV Forecast."""
import logging
from datetime import timedelta

import pandas as pd
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .calibration import PVCalibration
from .client import OpenMeteoClient
from .const import (
    CONF_ALTITUDE,
    CONF_AZIMUTH,
    CONF_INVERTER_EFFICIENCY,
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_MISMATCH_LOSS,
    CONF_PANEL_KWP,
    CONF_PRODUCTION_SENSOR,
    CONF_SHADING_LOSS,
    CONF_SOILING_LOSS,
    CONF_TILT,
    CONF_WEATHER_MODEL,
    CONF_WIRING_LOSS,
    DEFAULT_AZIMUTH,
    DEFAULT_INVERTER_EFFICIENCY,
    DEFAULT_MISMATCH_LOSS,
    DEFAULT_PANEL_KWP,
    DEFAULT_SHADING_LOSS,
    DEFAULT_SOILING_LOSS,
    DEFAULT_TILT,
    DEFAULT_UPDATE_INTERVAL,
    DEFAULT_WEATHER_MODEL,
    DEFAULT_WIRING_LOSS,
    DOMAIN,
)
from .model import PVModel

_LOGGER = logging.getLogger(__name__)


class OpenMeteoPVCoordinator(DataUpdateCoordinator):
    """Fetch weather hourly and turn it into a PV forecast."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=DEFAULT_UPDATE_INTERVAL,
        )
        self.entry = entry

        # The config flow collects these three explicitly, pre-filled with
        # the HA location; fall back to that location for entries created
        # before the fields existed.
        lat = entry.data.get(CONF_LATITUDE, hass.config.latitude)
        lon = entry.data.get(CONF_LONGITUDE, hass.config.longitude)
        altitude = entry.data.get(CONF_ALTITUDE, hass.config.elevation)
        timezone = str(hass.config.time_zone)

        self.weather = OpenMeteoClient(
            lat=lat,
            lon=lon,
            weather_model=entry.data.get(CONF_WEATHER_MODEL, DEFAULT_WEATHER_MODEL),
        )

        self.pv_model = PVModel(
            lat=lat,
            lon=lon,
            altitude=altitude,
            timezone=timezone,
            panel_kwp=entry.data.get(CONF_PANEL_KWP, DEFAULT_PANEL_KWP),
            tilt=entry.data.get(CONF_TILT, DEFAULT_TILT),
            azimuth=entry.data.get(CONF_AZIMUTH, DEFAULT_AZIMUTH),
            inverter_efficiency=entry.data.get(
                CONF_INVERTER_EFFICIENCY, DEFAULT_INVERTER_EFFICIENCY
            ),
            wiring_loss=entry.data.get(CONF_WIRING_LOSS, DEFAULT_WIRING_LOSS),
            soiling_loss=entry.data.get(CONF_SOILING_LOSS, DEFAULT_SOILING_LOSS),
            shading_loss=entry.data.get(CONF_SHADING_LOSS, DEFAULT_SHADING_LOSS),
            mismatch_loss=entry.data.get(CONF_MISMATCH_LOSS, DEFAULT_MISMATCH_LOSS),
        )

        self.calibration = PVCalibration(hass, entry.entry_id)
        self._calibration_loaded = False

    async def _async_update_data(self):
        """Fetch weather and calculate the PV forecast."""
        try:
            if not self._calibration_loaded:
                await self.calibration.async_load()
                self._calibration_loaded = True

            # Both calls are synchronous and do real work (HTTP, then
            # pvlib number crunching), so keep them off the event loop.
            weather_df = await self.hass.async_add_executor_job(
                self.weather.fetch, 2
            )

            hourly_df = await self.hass.async_add_executor_job(
                self.pv_model.forecast, weather_df, self.calibration.factor
            )

            timezone = str(self.hass.config.time_zone)
            now_exact = pd.Timestamp.now(tz=timezone)

            today = now_exact.strftime("%Y-%m-%d")
            tomorrow_date = now_exact.date() + timedelta(days=1)

            today_kwh = float(
                hourly_df.loc[hourly_df.index.date == now_exact.date(), "p_ac_kw"].sum()
            )
            tomorrow_kwh = float(
                hourly_df.loc[hourly_df.index.date == tomorrow_date, "p_ac_kw"].sum()
            )

            # After 22:00 the solar day is over, so today's total is final
            # and can be compared against the measured production sensor.
            if now_exact.hour >= 22:
                prod_sensor_id = self.entry.data.get(CONF_PRODUCTION_SENSOR)
                if prod_sensor_id:
                    state = self.hass.states.get(prod_sensor_id)
                    if state and state.state not in ("unknown", "unavailable"):
                        try:
                            actual_kwh = float(state.state)
                            # today_kwh was summed from an ALREADY-CALIBRATED
                            # frame. Storing it would feed the factor back
                            # into its own input and the ratio would converge
                            # to sqrt(r) instead of r, under-correcting by
                            # half in log terms. Divide it back out.
                            factor = self.calibration.factor
                            physical_kwh = today_kwh / factor if factor else today_kwh
                            await self.calibration.async_add_day(
                                today, actual_kwh, physical_kwh
                            )
                        except ValueError:
                            _LOGGER.warning(
                                "Could not parse production sensor state: %s",
                                state.state,
                            )

            # Flat array for charting cards (ApexCharts data_generator).
            hourly_forecast = []
            # .normalize()/.floor("D") both raise on spring-forward-at-midnight
            # days (Santiago, Beirut, Havana); replace() sidesteps DST entirely
            # by only touching the wall-clock fields.
            today_start = now_exact.replace(hour=0, minute=0, second=0, microsecond=0)
            for ts, row in hourly_df.iterrows():
                if ts >= today_start:
                    hourly_forecast.append({
                        "datetime": ts.isoformat(),
                        "forecast": round(row["p_ac_kw"], 3),
                        "temperature": round(row["temp_air"], 1),
                        "cloud_cover": round(row["cloud_cover"], 0),
                    })

            # The index is built on whole UTC hours, so in a timezone with a
            # half- or quarter-hour offset (India, Nepal, Newfoundland, parts
            # of Australia) no entry ever lands on a whole local hour and an
            # exact-match lookup would leave this stuck at 0.0 forever.
            # asof() takes the most recent hour block at or before now.
            current_kw = 0.0
            current_ts = hourly_df.index.asof(now_exact)
            if pd.notna(current_ts):
                current_kw = float(hourly_df.loc[current_ts, "p_ac_kw"])

            return {
                "today_kwh": round(today_kwh, 2),
                "tomorrow_kwh": round(tomorrow_kwh, 2),
                "current_kw": round(current_kw, 2),
                "hourly_forecast": hourly_forecast,
                "calibration_factor": self.calibration.factor,
                "calibration_history": self.calibration.history,
            }

        except Exception as err:
            raise UpdateFailed(f"Error calculating PV forecast: {err}") from err
