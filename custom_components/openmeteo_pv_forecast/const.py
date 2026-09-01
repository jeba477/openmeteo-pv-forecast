"""Constants for the Open-Meteo PV Forecast integration."""
from datetime import timedelta

DOMAIN = "openmeteo_pv_forecast"

# Entity IDs derive from this name, not from DOMAIN. Changing it renames
# every sensor and breaks existing dashboards — don't.
DEFAULT_NAME = "Solar Forecast"
DEFAULT_UPDATE_INTERVAL = timedelta(hours=1)

# Location keys. The config flow collects these three explicitly, pre-filled
# from the HA location. Note "altitude", not HA's CONF_ELEVATION.
CONF_LATITUDE = "latitude"
CONF_LONGITUDE = "longitude"
CONF_ALTITUDE = "altitude"

# Basic configuration keys
CONF_PANEL_KWP = "panel_kwp"
CONF_TILT = "tilt"
CONF_AZIMUTH = "azimuth"
CONF_INVERTER_EFFICIENCY = "inverter_efficiency"
CONF_PRODUCTION_SENSOR = "production_sensor"

# Advanced configuration keys
CONF_WEATHER_MODEL = "weather_model"
CONF_WIRING_LOSS = "wiring_loss"
CONF_SOILING_LOSS = "soiling_loss"
CONF_SHADING_LOSS = "shading_loss"
CONF_MISMATCH_LOSS = "mismatch_loss"

# Defaults
DEFAULT_PANEL_KWP = 8.0
DEFAULT_TILT = 35.0
DEFAULT_AZIMUTH = 180.0
DEFAULT_INVERTER_EFFICIENCY = 0.975

# "best_match" lets Open-Meteo choose per location and is the only sane
# global default. icon_eu is DWD's higher-resolution European nest and is
# what this integration used before it was made configurable.
DEFAULT_WEATHER_MODEL = "best_match"
WEATHER_MODELS = [
    "best_match",
    "icon_eu",
    "icon_global",
    "gfs_global",
    "ecmwf_ifs04",
    "meteofrance_seamless",
]

DEFAULT_WIRING_LOSS = 0.02
DEFAULT_SOILING_LOSS = 0.015
DEFAULT_SHADING_LOSS = 0.0
DEFAULT_MISMATCH_LOSS = 0.01
