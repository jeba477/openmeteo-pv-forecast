"""PV physical model using pvlib — turns weather data into an AC power forecast."""
import logging
import math
from datetime import timedelta

import pandas as pd
import pvlib

_LOGGER = logging.getLogger(__name__)

class PVModel:
    def __init__(
        self,
        lat: float,
        lon: float,
        altitude: float,
        timezone: str,
        panel_kwp: float,
        tilt: float,
        azimuth: float,
        inverter_efficiency: float,
        wiring_loss: float = 0.02,
        soiling_loss: float = 0.015,
        shading_loss: float = 0.0,
        mismatch_loss: float = 0.01,
        temperature_coeff: float = -0.0035,
        stc_temp: float = 25.0,
        noct: float = 45.0,
    ):
        self.lat = lat
        self.lon = lon
        self.altitude = altitude
        self.timezone = timezone
        self.panel_kwp = panel_kwp
        self.tilt = tilt
        self.azimuth = azimuth
        self.inverter_efficiency = inverter_efficiency
        
        self.temperature_coeff = temperature_coeff
        self.stc_temp = stc_temp
        self.noct = noct

        self.location = pvlib.location.Location(
            latitude=lat,
            longitude=lon,
            altitude=altitude,
            tz=timezone,
        )

        self._system_loss = (
            (1 - wiring_loss)
            * (1 - soiling_loss)
            * (1 - shading_loss)
            * (1 - mismatch_loss)
        )

    def forecast(self, weather_df: pd.DataFrame, calibration_factor: float = 1.0) -> pd.DataFrame:
        """Calculate AC production from weather."""
        df = weather_df.copy()
        df.index = df.index.tz_convert(self.timezone)

        solar_pos = self.location.get_solarposition(df.index)

        poa = pvlib.irradiance.get_total_irradiance(
            surface_tilt=self.tilt,
            surface_azimuth=self.azimuth,
            solar_zenith=solar_pos["apparent_zenith"],
            solar_azimuth=solar_pos["azimuth"],
            dni=df["dni"],
            ghi=df["ghi"],
            dhi=df["dhi"],
            model="perez",
            airmass=pvlib.atmosphere.get_relative_airmass(solar_pos["apparent_zenith"]),
            dni_extra=pvlib.irradiance.get_extra_radiation(df.index),
        )
        poa_irr = poa["poa_global"].clip(lower=0)
        # Just after sunrise Perez can divide 0 by 0 while the hourly
        # irradiance is still zero. Require three explicit zeros so a
        # missing measurement can never be mistaken for darkness.
        dark = df[["ghi", "dni", "dhi"]].eq(0).fillna(False).all(axis=1)
        poa_irr = poa_irr.mask(poa_irr.isna() & dark, 0.0)

        # Tcell = T_air + (NOCT - 20) / 800 * POA
        cell_temp = df["temp_air"] + (self.noct - 20) / 800 * poa_irr

        # DC power
        temp_factor = (1 + self.temperature_coeff * (cell_temp - self.stc_temp)).clip(lower=0.5)
        p_dc_kw = self.panel_kwp * (poa_irr / 1000) * temp_factor

        # AC power
        p_ac_kw = p_dc_kw * self.inverter_efficiency

        # System loss & calibration
        p_ac_kw = (p_ac_kw * self._system_loss * calibration_factor).clip(lower=0, upper=self.panel_kwp * 1.05)

        return pd.DataFrame({
            "p_ac_kw":     p_ac_kw,
            "p_dc_kw":     p_dc_kw.clip(lower=0),
            "cell_temp":   cell_temp,
            "poa_irr":     poa_irr,
            "solar_elev":  solar_pos["elevation"],
            "ghi":         df["ghi"],
            "cloud_cover": df["cloud_cover"],
            "temp_air":    df["temp_air"],
        }, index=df.index)

    def daily_summary(self, forecast_df: pd.DataFrame) -> pd.DataFrame:
        """Daily totals."""
        return forecast_df.resample("D").agg(
            kwh_total=("p_ac_kw", "sum"),
            peak_kw=("p_ac_kw", "max"),
            peak_hour=("p_ac_kw", lambda x: x.idxmax().hour if x.max() > 0 else None),
            avg_cloud=("cloud_cover", "mean"),
        ).round(2)


def forecast_window(hourly_df: pd.DataFrame, now_exact: pd.Timestamp) -> tuple[float, pd.DataFrame]:
    """Return current kW and the hourly rows from local midnight onward."""
    # A whole UTC hour can land at :30 or :45 locally. Look up the block
    # containing the exact time, even if it started before local midnight.
    current_ts = hourly_df.index.asof(now_exact)
    if pd.isna(current_ts) or now_exact - current_ts >= pd.Timedelta(hours=1):
        raise ValueError("No forecast for the current hour")
    current_kw = float(hourly_df.loc[current_ts, "p_ac_kw"])
    if not math.isfinite(current_kw):
        raise ValueError("Non-finite p_ac_kw for the current hour")

    # A finite but shortened response would look like low production.
    # Require every hourly sample in both local days, including 23/25-hour
    # days and zones where UTC hours fall between local clock hours.
    today = now_exact.date()
    chart = hourly_df.loc[hourly_df.index.date >= today]
    hour = pd.Timedelta(hours=1)
    if (
        chart.empty
        or (chart.index[0] - hour).date() >= today
        or (chart.index[-1] + hour).date() < today + timedelta(days=2)
        or not ((chart.index[1:] - chart.index[:-1]) == hour).all()
    ):
        raise ValueError("Incomplete hourly forecast for today or tomorrow")

    # Check only published fields. An old gap outside this window should
    # not block recovery when Open-Meteo starts returning good data again.
    for column in ("p_ac_kw", "temp_air", "cloud_cover"):
        if not all(map(math.isfinite, chart[column])):
            raise ValueError(f"Non-finite {column} in the hourly forecast")
    return current_kw, chart
