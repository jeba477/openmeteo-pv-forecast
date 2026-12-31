"""Contract test locking the seam between OpenMeteoClient and PVModel.

test_client.py and test_model.py each independently hardcode the weather
DataFrame's column names. Nothing else verifies that `_parse_response()`'s
output is actually shaped the way `PVModel.forecast()` expects, so a column
rename in client.py could break real consumers while both files stay green.
"""
from unittest.mock import patch

import pandas as pd
import pytest

from client import OpenMeteoClient, _parse_response
from model import PVModel, forecast_window
from test_client import _FakeHourly, _FakeResponse
from test_model import _model


def test_client_output_feeds_model_forecast_without_error():
    start_epoch = int(pd.Timestamp("2026-06-21 00:00", tz="UTC").timestamp())
    n_hours = 24

    # Plausible daytime irradiance: zero overnight, a midday-shaped bump
    # from 08:00 through 16:00 UTC (roughly local midday in Copenhagen).
    ghi = [800.0 if 8 <= h <= 16 else 0.0 for h in range(n_hours)]
    dni = [650.0 if 8 <= h <= 16 else 0.0 for h in range(n_hours)]
    dhi = [120.0 if 8 <= h <= 16 else 0.0 for h in range(n_hours)]
    temp_air = [18.0 + 0.3 * h for h in range(n_hours)]
    wind_speed = [2.5] * n_hours
    cloud_cover = [20.0] * n_hours
    precip = [0.0] * n_hours

    response = _FakeResponse(_FakeHourly(
        start_epoch, 3600, n_hours,
        [ghi, dni, dhi, temp_air, wind_speed, cloud_cover, precip],
    ))

    weather_df = _parse_response(response)

    model = PVModel(
        lat=55.6761,
        lon=12.5683,
        altitude=10.0,
        timezone="Europe/Copenhagen",
        panel_kwp=8.0,
        tilt=35.0,
        azimuth=180.0,
        inverter_efficiency=0.975,
    )

    forecast_df = model.forecast(weather_df)

    assert list(forecast_df.columns) == [
        "p_ac_kw", "p_dc_kw", "cell_temp", "poa_irr", "solar_elev",
        "ghi", "cloud_cover", "temp_air",
    ]
    assert len(forecast_df) == n_hours
    # Meaningful, not just non-crashing: production during the sunlit hours,
    # none overnight.
    assert forecast_df["p_ac_kw"].max() > 0.0
    assert forecast_df["p_ac_kw"].min() == 0.0


def test_forecast_recovers_after_a_failed_request_and_a_partial_response():
    hour = pd.Timestamp("2026-06-21 12:00", tz="UTC")
    now = hour.tz_convert("Europe/Copenhagen") + pd.Timedelta(minutes=20)
    client = OpenMeteoClient(lat=55.6761, lon=12.5683)
    model = _model()

    def response(temperature):
        start = hour - pd.Timedelta(hours=36)
        sun = [[level if 8 <= h % 24 <= 16 else 0.0 for h in range(96)]
               for level in (850.0, 700.0, 150.0)]
        temperatures = [22.0] * 96
        temperatures[36] = temperature
        variables = [*sun, temperatures, [2.0] * 96, [15.0] * 96, [0.0] * 96]
        return _FakeResponse(_FakeHourly(int(start.timestamp()), 3600, 96, variables))

    with patch("client.openmeteo_requests.Client") as upstream:
        upstream.return_value.weather_api.side_effect = [
            ConnectionError("offline"), [response(float("nan"))], [response(22.0)],
        ]
        with pytest.raises(ConnectionError):
            client.fetch()
        with pytest.raises(ValueError, match="p_ac_kw"):
            forecast_window(model.forecast(client.fetch()), now)
        current, chart = forecast_window(model.forecast(client.fetch()), now)

    assert 5.5 < current < 6.5
    assert chart.loc[now.floor("h"), "p_ac_kw"] == current
