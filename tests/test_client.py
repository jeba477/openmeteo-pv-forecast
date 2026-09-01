"""Tests for the Open-Meteo client."""
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest
import requests_cache

from client import (
    OpenMeteoClient,
    _parse_response,
    _TimeoutCachedSession,
)


class _FakeVariable:
    def __init__(self, values):
        self._values = np.array(values, dtype=float)

    def ValuesAsNumpy(self):
        return self._values


class _FakeHourly:
    """Mimics the subset of openmeteo_requests' FlatBuffers Hourly() API we use."""

    def __init__(self, start, interval_seconds, n_hours, variables):
        self._start = start
        self._interval = interval_seconds
        self._end = start + interval_seconds * n_hours
        self._variables = [_FakeVariable(v) for v in variables]

    def Time(self):
        return self._start

    def TimeEnd(self):
        return self._end

    def Interval(self):
        return self._interval

    def Variables(self, i):
        return self._variables[i]


class _FakeResponse:
    def __init__(self, hourly):
        self._hourly = hourly

    def Hourly(self):
        return self._hourly


def _fake_response(n_hours=3, start_epoch=1_800_000_000):
    variables = [
        [100.0, 200.0, -5.0],   # ghi (negative to test clipping)
        [50.0, 60.0, -7.0],     # dni (negative to test clipping)
        [10.0, 20.0, -9.0],     # dhi (negative to test clipping)
        [15.0, 16.0, 17.0],     # temp_air
        [2.0, 3.0, 4.0],        # wind_speed
        [10.0, 20.0, 30.0],     # cloud_cover
        [0.0, 0.1, 0.0],        # precip
    ]
    return _FakeResponse(_FakeHourly(start_epoch, 3600, n_hours, variables))


def test_parse_response_builds_expected_columns():
    df = _parse_response(_fake_response())

    assert list(df.columns) == [
        "ghi", "dni", "dhi", "temp_air", "wind_speed", "cloud_cover", "precip",
    ]
    assert len(df) == 3
    assert str(df.index.tz) == "UTC"


def test_parse_response_builds_expected_index():
    start_epoch = 1_800_000_000
    df = _parse_response(_fake_response(start_epoch=start_epoch))

    assert df.index[0] == pd.Timestamp(start_epoch, unit="s", tz="UTC")
    assert list(df.index.to_series().diff().dropna().unique()) == [pd.Timedelta(hours=1)]


def test_parse_response_clips_negative_irradiance_to_zero():
    df = _parse_response(_fake_response())

    assert df["ghi"].min() >= 0.0
    assert df["dni"].min() >= 0.0
    assert df["dhi"].min() >= 0.0
    assert df["ghi"].iloc[2] == 0.0  # was -5.0 before clipping
    assert df["dni"].iloc[2] == 0.0  # was -7.0 before clipping
    assert df["dhi"].iloc[2] == 0.0  # was -9.0 before clipping


def test_fetch_wires_params_and_returns_parsed_frame():
    client = OpenMeteoClient(lat=55.6761, lon=12.5683)
    fake_client = MagicMock()
    fake_client.weather_api.return_value = [_fake_response()]

    with patch(
        "client.openmeteo_requests.Client",
        return_value=fake_client,
    ):
        df = client.fetch(days_ahead=2)

    assert len(df) == 3
    call_args = fake_client.weather_api.call_args
    params = call_args.kwargs["params"]
    assert call_args.args[0] == "https://api.open-meteo.com/v1/forecast"
    assert params["latitude"] == 55.6761
    assert params["longitude"] == 12.5683
    assert params["hourly"] == [
        "shortwave_radiation", "direct_normal_irradiance", "diffuse_radiation",
        "temperature_2m", "windspeed_10m", "cloudcover", "precipitation",
    ]
    assert params["timezone"] == "UTC"
    assert params["models"] == "best_match"
    assert params["windspeed_unit"] == "ms"
    assert params["past_days"] == 1
    assert params["forecast_days"] == 3


def test_fetch_honours_weather_model_override():
    client = OpenMeteoClient(lat=55.6761, lon=12.5683, weather_model="icon_eu")
    fake_client = MagicMock()
    fake_client.weather_api.return_value = [_fake_response()]

    with patch(
        "client.openmeteo_requests.Client",
        return_value=fake_client,
    ):
        client.fetch()

    assert fake_client.weather_api.call_args.kwargs["params"]["models"] == "icon_eu"


def test_fetch_wraps_api_errors_in_connection_error():
    client = OpenMeteoClient(lat=55.6761, lon=12.5683)
    fake_client = MagicMock()
    fake_client.weather_api.side_effect = RuntimeError("boom")

    with patch(
        "client.openmeteo_requests.Client",
        return_value=fake_client,
    ):
        with pytest.raises(ConnectionError):
            client.fetch()


def test_fetch_raises_connection_error_on_empty_response():
    client = OpenMeteoClient(lat=55.6761, lon=12.5683)
    fake_client = MagicMock()
    fake_client.weather_api.return_value = []

    with patch(
        "client.openmeteo_requests.Client",
        return_value=fake_client,
    ):
        with pytest.raises(ConnectionError):
            client.fetch()


def test_timeout_cached_session_applies_default_timeout():
    """F7: prove the timeout actually reaches requests, not just that the
    constructor accepts one. `retry_requests.retry()` silently drops any
    timeout when handed an existing session, which is what made this a bug
    in the first place — see the comment on `_TimeoutCachedSession`."""
    session = _TimeoutCachedSession(backend="memory", timeout=7.5)

    with patch.object(requests_cache.CachedSession, "request") as base_request:
        session.request("GET", "https://example.invalid/")

    assert base_request.call_args.kwargs["timeout"] == 7.5


def test_timeout_cached_session_does_not_override_explicit_timeout():
    session = _TimeoutCachedSession(backend="memory", timeout=7.5)

    with patch.object(requests_cache.CachedSession, "request") as base_request:
        session.request("GET", "https://example.invalid/", timeout=2.0)

    assert base_request.call_args.kwargs["timeout"] == 2.0
