"""PV physical model using pvlib — turns weather data into an AC power forecast."""
import logging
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
