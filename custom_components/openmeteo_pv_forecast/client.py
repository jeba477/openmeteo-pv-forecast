"""Open-Meteo weather client — thin fetch wrapper + pure response parsing."""
import logging

import openmeteo_requests
import pandas as pd
import requests_cache
from retry_requests import retry

_LOGGER = logging.getLogger(__name__)

_HOURLY_VARS = [
    "shortwave_radiation",       # GHI (W/m2)
    "direct_normal_irradiance",  # DNI (W/m2)
    "diffuse_radiation",         # DHI (W/m2)
    "temperature_2m",            # Air temp (C)
    "windspeed_10m",             # Wind speed (m/s)
    "cloudcover",                # Cloud cover (%)
    "precipitation",             # Precip (mm)
]

_API_URL = "https://api.open-meteo.com/v1/forecast"


class _TimeoutCachedSession(requests_cache.CachedSession):
    """A `CachedSession` that always applies a default request timeout.

    `retry_requests.retry()` only sets a timeout when it constructs the
    session itself (`session=None`); handing it an existing session — as we
    do here, to get caching — leaves every request with no timeout at all.
    Overriding `request()` to backfill `timeout` via `setdefault` keeps that
    guarantee regardless of what wraps this session afterwards.
    """

    def __init__(self, *args, timeout: float, **kwargs):
        super().__init__(*args, **kwargs)
        self._default_timeout = timeout

    def request(self, method, url, **kwargs):
        kwargs.setdefault("timeout", self._default_timeout)
        return super().request(method, url, **kwargs)


def _parse_response(response) -> pd.DataFrame:
    """Turn one Open-Meteo API response object into an hourly weather DataFrame.

    Pure function: takes whatever `openmeteo_requests.Client.weather_api(...)[0]`
    returns (or a fake with the same `.Hourly()` shape in tests) and produces
    the DataFrame `PVModel.forecast()` expects.
    """
    hourly = response.Hourly()

    times = pd.date_range(
        start=pd.Timestamp(hourly.Time(), unit="s", tz="UTC"),
        end=pd.Timestamp(hourly.TimeEnd(), unit="s", tz="UTC"),
        freq=pd.Timedelta(seconds=hourly.Interval()),
        inclusive="left",
    )

    df = pd.DataFrame({
        "ghi":         hourly.Variables(0).ValuesAsNumpy(),
        "dni":         hourly.Variables(1).ValuesAsNumpy(),
        "dhi":         hourly.Variables(2).ValuesAsNumpy(),
        "temp_air":    hourly.Variables(3).ValuesAsNumpy(),
        "wind_speed":  hourly.Variables(4).ValuesAsNumpy(),
        "cloud_cover": hourly.Variables(5).ValuesAsNumpy(),
        "precip":      hourly.Variables(6).ValuesAsNumpy(),
    }, index=times)

    for col in ("ghi", "dni", "dhi"):
        df[col] = df[col].clip(lower=0)

    return df


class OpenMeteoClient:
    """Fetches hourly weather/irradiance forecasts from Open-Meteo."""

    def __init__(
        self,
        lat: float,
        lon: float,
        weather_model: str = "best_match",
        timeout: float = 15.0,
    ):
        self.lat = lat
        self.lon = lon
        # "best_match" lets Open-Meteo pick the best weather model for the
        # given location. European users can pass weather_model="icon_eu"
        # for DWD's higher-resolution regional nest — which is what the Home
        # Assistant integration this package was extracted from uses.
        self.weather_model = weather_model
        self.timeout = timeout
        self._client = None

    def fetch(self, days_ahead: int = 2) -> pd.DataFrame:
        """Fetch hourly weather data for the next `days_ahead` days."""
        if self._client is None:
            # Memory cache avoids disk IO; callers are expected to rate-limit
            # their own polling (e.g. HA's DataUpdateCoordinator) anyway.
            cache_session = _TimeoutCachedSession(
                backend="memory", expire_after=900, timeout=self.timeout,
            )
            retry_session = retry(cache_session, retries=3, backoff_factor=0.5)
            self._client = openmeteo_requests.Client(session=retry_session)

        params = {
            "latitude":       self.lat,
            "longitude":      self.lon,
            "hourly":         _HOURLY_VARS,
            "models":         self.weather_model,
            # Open-Meteo defaults to km/h; pin m/s explicitly so a future
            # reader diffing this against the original open_meteo.py does
            # not "restore" the 3.6x unit bug.
            "windspeed_unit": "ms",
            # Open-Meteo returns whole UTC days, but the coordinator slices
            # local calendar days out of the result. Without a day of history
            # the local day is truncated everywhere outside a narrow band
            # around UTC — Auckland loses every morning, New York loses all
            # of its daylight hours by 22:00 local.
            "past_days":      1,
            "forecast_days":  days_ahead + 1,
            "timezone":       "UTC",
        }

        try:
            responses = self._client.weather_api(_API_URL, params=params)
            if not responses:
                raise ConnectionError("Open-Meteo returned an empty response")
        except Exception as e:
            _LOGGER.warning("Open-Meteo fetch failed: %s", e)
            raise ConnectionError(f"Open-Meteo fetch failed: {e}") from e

        df = _parse_response(responses[0])
        _LOGGER.debug("Open-Meteo: %s hours fetched", len(df))
        return df
