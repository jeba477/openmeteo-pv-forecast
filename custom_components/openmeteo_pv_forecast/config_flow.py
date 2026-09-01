"""Config flow for the Open-Meteo PV Forecast integration."""
from typing import Any

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant import config_entries, core
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.helpers import selector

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
    DEFAULT_NAME,
    DEFAULT_PANEL_KWP,
    DEFAULT_SHADING_LOSS,
    DEFAULT_SOILING_LOSS,
    DEFAULT_TILT,
    DEFAULT_WEATHER_MODEL,
    DEFAULT_WIRING_LOSS,
    DOMAIN,
    WEATHER_MODELS,
)

_FRACTION = vol.All(vol.Coerce(float), vol.Range(min=0.0, max=1.0))

_WEATHER_MODEL_SELECTOR = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=WEATHER_MODELS,
        mode=selector.SelectSelectorMode.DROPDOWN,
        translation_key="weather_model",
    )
)


class OpenMeteoPVForecastConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Open-Meteo PV Forecast."""

    VERSION = 1

    def __init__(self):
        """Initialize."""
        self._user_data: dict[str, Any] = {}

    @staticmethod
    @core.callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Create the options flow.

        The handler takes no arguments: since HA 2024.11 the base class
        supplies `self.config_entry`, and passing it in stopped working
        entirely in HA 2025.12.
        """
        return OpenMeteoPVForecastOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        # All sensors share a hardcoded name prefix, so a second entry
        # would collide. One PV system per install, for now.
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")

        errors: dict[str, str] = {}

        if user_input is not None:
            self._user_data.update(user_input)

            if self.show_advanced_options:
                return await self.async_step_advanced()

            return self.async_create_entry(title=DEFAULT_NAME, data=self._user_data)

        data_schema = vol.Schema(
            {
                vol.Required(CONF_LATITUDE, default=self.hass.config.latitude): cv.latitude,
                vol.Required(CONF_LONGITUDE, default=self.hass.config.longitude): cv.longitude,
                vol.Required(CONF_ALTITUDE, default=self.hass.config.elevation): vol.Coerce(float),
                vol.Required(CONF_PANEL_KWP, default=DEFAULT_PANEL_KWP): vol.Coerce(float),
                vol.Required(CONF_TILT, default=DEFAULT_TILT): vol.Coerce(float),
                vol.Required(CONF_AZIMUTH, default=DEFAULT_AZIMUTH): vol.Coerce(float),
                vol.Required(
                    CONF_INVERTER_EFFICIENCY, default=DEFAULT_INVERTER_EFFICIENCY
                ): _FRACTION,
                vol.Optional(CONF_PRODUCTION_SENSOR): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
            }
        )

        return self.async_show_form(
            step_id="user", data_schema=data_schema, errors=errors
        )

    async def async_step_advanced(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the advanced weather-model and system-loss step."""
        if user_input is not None:
            self._user_data.update(user_input)
            return self.async_create_entry(title=DEFAULT_NAME, data=self._user_data)

        data_schema = vol.Schema(
            {
                vol.Required(
                    CONF_WEATHER_MODEL, default=DEFAULT_WEATHER_MODEL
                ): _WEATHER_MODEL_SELECTOR,
                vol.Required(CONF_WIRING_LOSS, default=DEFAULT_WIRING_LOSS): _FRACTION,
                vol.Required(CONF_SOILING_LOSS, default=DEFAULT_SOILING_LOSS): _FRACTION,
                vol.Required(CONF_SHADING_LOSS, default=DEFAULT_SHADING_LOSS): _FRACTION,
                vol.Required(CONF_MISMATCH_LOSS, default=DEFAULT_MISMATCH_LOSS): _FRACTION,
            }
        )

        return self.async_show_form(step_id="advanced", data_schema=data_schema)


class OpenMeteoPVForecastOptionsFlow(config_entries.OptionsFlow):
    """Handle reconfiguration after setup."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            # Settings live in entry.data (not entry.options) because the
            # coordinator reads them from there; write them back and let
            # the update listener in __init__.py reload the entry.
            data = {**self.config_entry.data, **user_input}
            # A cleared entity selector is omitted from user_input (or comes
            # back empty). Without this the merge above would silently
            # restore the previous sensor, making it impossible to stop
            # using one.
            if not user_input.get(CONF_PRODUCTION_SENSOR):
                data.pop(CONF_PRODUCTION_SENSOR, None)
            self.hass.config_entries.async_update_entry(self.config_entry, data=data)
            return self.async_create_entry(title="", data={})

        data = self.config_entry.data

        data_schema = vol.Schema(
            {
                vol.Required(
                    CONF_PANEL_KWP, default=data.get(CONF_PANEL_KWP, DEFAULT_PANEL_KWP)
                ): vol.Coerce(float),
                vol.Required(
                    CONF_TILT, default=data.get(CONF_TILT, DEFAULT_TILT)
                ): vol.Coerce(float),
                vol.Required(
                    CONF_AZIMUTH, default=data.get(CONF_AZIMUTH, DEFAULT_AZIMUTH)
                ): vol.Coerce(float),
                vol.Required(
                    CONF_INVERTER_EFFICIENCY,
                    default=data.get(CONF_INVERTER_EFFICIENCY, DEFAULT_INVERTER_EFFICIENCY),
                ): _FRACTION,
                vol.Optional(
                    CONF_PRODUCTION_SENSOR,
                    description={"suggested_value": data.get(CONF_PRODUCTION_SENSOR)},
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor")
                ),
                vol.Required(
                    CONF_WEATHER_MODEL,
                    default=data.get(CONF_WEATHER_MODEL, DEFAULT_WEATHER_MODEL),
                ): _WEATHER_MODEL_SELECTOR,
                vol.Required(
                    CONF_WIRING_LOSS, default=data.get(CONF_WIRING_LOSS, DEFAULT_WIRING_LOSS)
                ): _FRACTION,
                vol.Required(
                    CONF_SOILING_LOSS, default=data.get(CONF_SOILING_LOSS, DEFAULT_SOILING_LOSS)
                ): _FRACTION,
                vol.Required(
                    CONF_SHADING_LOSS, default=data.get(CONF_SHADING_LOSS, DEFAULT_SHADING_LOSS)
                ): _FRACTION,
                vol.Required(
                    CONF_MISMATCH_LOSS,
                    default=data.get(CONF_MISMATCH_LOSS, DEFAULT_MISMATCH_LOSS),
                ): _FRACTION,
            }
        )

        return self.async_show_form(step_id="init", data_schema=data_schema)
