import pandas as pd

from model import PVModel


def _weather_frame(index, ghi, dni, dhi, temp_air=15.0, cloud_cover=0.0):
    return pd.DataFrame(
        {
            "ghi": ghi,
            "dni": dni,
            "dhi": dhi,
            "temp_air": temp_air,
            "wind_speed": 2.0,
            "cloud_cover": cloud_cover,
            "precip": 0.0,
        },
        index=index,
    )


def _model():
    return PVModel(
        lat=55.6761,
        lon=12.5683,
        altitude=10.0,
        timezone="Europe/Copenhagen",
        panel_kwp=8.0,
        tilt=35.0,
        azimuth=180.0,
        inverter_efficiency=0.975,
    )


def test_forecast_is_zero_without_irradiance():
    index = pd.date_range("2026-06-21 00:00", periods=1, freq="h", tz="UTC")
    weather = _weather_frame(index, ghi=[0.0], dni=[0.0], dhi=[0.0])

    forecast = _model().forecast(weather)

    assert forecast["p_ac_kw"].iloc[0] == 0.0


def test_forecast_is_within_panel_bounds_at_midday():
    index = pd.date_range("2026-06-21 12:00", periods=1, freq="h", tz="UTC")
    weather = _weather_frame(index, ghi=[850.0], dni=[700.0], dhi=[150.0], temp_air=[22.0])

    forecast = _model().forecast(weather)
    p_ac = forecast["p_ac_kw"].iloc[0]

    # Pin the actual value, not just the clipping bound: forecast() already
    # clips to panel_kwp * 1.05, so `p_ac <= 8.4` holds even if the physics
    # is broken. This range is centred on the measured output (6.0135 kW)
    # of the production pv_model.py under pvlib 0.15.2.
    assert 5.5 < p_ac < 6.5


def test_daily_summary_aggregates_hourly_forecast():
    # Build the index in the model's own timezone. forecast() does
    # `index.tz_convert(self.timezone)`, so a UTC index starting at 00:00
    # lands at 02:00 local in June (UTC+2) and straddles two calendar days,
    # making daily_summary() return 2 rows instead of 1.
    index = pd.date_range("2026-06-21 00:00", periods=24, freq="h", tz="Europe/Copenhagen")
    ghi = [850.0 if 8 <= h <= 16 else 0.0 for h in range(24)]
    weather = _weather_frame(index, ghi=ghi, dni=ghi, dhi=[50.0] * 24, temp_air=[20.0] * 24)
    model = _model()

    forecast = model.forecast(weather)
    summary = model.daily_summary(forecast)

    assert len(summary) == 1
    assert summary["kwh_total"].iloc[0] > 0.0
    assert summary["peak_kw"].iloc[0] > 0.0
    # Peak production falls somewhere in the daylight window (hours 8-16)
    # built above, and is a plain integer hour, not None/NaN.
    assert 8 <= summary["peak_hour"].iloc[0] <= 16


def test_daily_summary_peak_hour_is_none_when_forecast_is_all_zero():
    index = pd.date_range("2026-06-21 00:00", periods=24, freq="h", tz="Europe/Copenhagen")
    weather = _weather_frame(
        index, ghi=[0.0] * 24, dni=[0.0] * 24, dhi=[0.0] * 24, temp_air=[10.0] * 24,
    )
    model = _model()

    forecast = model.forecast(weather)
    summary = model.daily_summary(forecast)

    # The lambda's "no production" branch returns None, which then flows
    # into the aggregate's `.round(2)` — this must not raise and must not
    # silently coerce None into 0 or NaN-as-a-number.
    assert len(summary) == 1
    assert summary["kwh_total"].iloc[0] == 0.0
    assert summary["peak_hour"].iloc[0] is None
