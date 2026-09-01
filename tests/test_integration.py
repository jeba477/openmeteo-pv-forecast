"""Contract test locking the seam between OpenMeteoClient and PVModel.

test_client.py and test_model.py each independently hardcode the weather
DataFrame's column names. Nothing else verifies that `_parse_response()`'s
output is actually shaped the way `PVModel.forecast()` expects, so a column
rename in client.py could break real consumers while both files stay green.
"""
import pandas as pd

from client import _parse_response
from model import PVModel
from test_client import _FakeHourly, _FakeResponse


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
