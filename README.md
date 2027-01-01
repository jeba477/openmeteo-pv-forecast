# Open-Meteo PV Forecast for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![Validate](https://github.com/jeba477/openmeteo-pv-forecast/actions/workflows/validate.yml/badge.svg)](https://github.com/jeba477/openmeteo-pv-forecast/actions/workflows/validate.yml)
[![Tests](https://github.com/jeba477/openmeteo-pv-forecast/actions/workflows/test.yml/badge.svg)](https://github.com/jeba477/openmeteo-pv-forecast/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Know how much electricity your solar panels will make today and tomorrow —
hour by hour, in Home Assistant, with **no API key, no account, and no
subscription**.

![The hourly solar forecast shown as a bar chart in Home Assistant, with a marker on the current hour and the day's total in the header](docs/images/forecast-card.png)

*The hourly forecast on a Home Assistant dashboard, drawn with
[apexcharts-card](https://github.com/RomRider/apexcharts-card). The YAML is in
[docs/dashboard-card.md](docs/dashboard-card.md) — along with a version that
needs no custom cards at all.*

---

## Why this exists

I built this for my own house. I have solar panels and Home Assistant, and I
wanted an hourly production forecast so I could decide when to run the
dishwasher, when to charge the car, and whether tomorrow was worth planning
around. The free forecast services all wanted an account, had a daily request
limit, or quietly got less useful over time.

So I wrote my own on top of [Open-Meteo](https://open-meteo.com/), which is
free weather data with no key required, and [pvlib](https://pvlib-python.readthedocs.io/),
which is the same solar physics library the research community uses.

It has been running in my house for a while now and it works well enough that
I thought — why not share it. So here it is. Use it, and **let me know if you
find it useful**. If you want to improve something, please open a pull
request; I would genuinely like the help.

---

## What you get

Five sensors, updated every hour:

| Sensor | What it tells you |
|---|---|
| `sensor.solar_forecast_today_forecast` | Total expected production today, in kWh |
| `sensor.solar_forecast_tomorrow_forecast` | Total expected production tomorrow, in kWh |
| `sensor.solar_forecast_current_forecast` | Expected output right now, in kW |
| `sensor.solar_forecast_hourly` | Current output, plus the whole hourly curve in its attributes — this is the one charts read |
| `sensor.solar_forecast_calibration_factor` | How much the forecast is being corrected based on your real production (optional, see below) |

## What you need

- Home Assistant **2024.11** or newer
- Solar panels, and three numbers about them: capacity in kWp, tilt, and which
  way they face
- That's it. No API key. No account. No cloud subscription.

---

## Installation

### Option 1: HACS (recommended)

1. Open **HACS** in Home Assistant.
2. Click the **⋮** menu in the top right → **Custom repositories**.
3. Paste `https://github.com/jeba477/openmeteo-pv-forecast` into the
   repository field, choose **Integration** as the type, and click **Add**.
4. Search HACS for **Open-Meteo PV Forecast** and click **Download**.
5. **Restart Home Assistant.** (Settings → System → top right ⋮ → Restart)

### Option 2: Manual

1. Download this repository (green **Code** button → **Download ZIP**).
2. Unzip it, and copy the folder
   `custom_components/openmeteo_pv_forecast` into your Home Assistant
   `config/custom_components/` folder. Create `custom_components` if it isn't
   there. You should end up with
   `config/custom_components/openmeteo_pv_forecast/manifest.json`.
3. **Restart Home Assistant.**

---

## Setup

After restarting:

1. Go to **Settings → Devices & Services → + Add Integration**.
2. Search for **Open-Meteo PV Forecast**.
3. Fill in the form.

| Field | What to enter |
|---|---|
| **Latitude / Longitude / Altitude** | Pre-filled from your Home Assistant location. Leave them unless your panels are somewhere else. |
| **Panel capacity (kWp)** | Total capacity of your array. On a 20-panel system with 400 W panels, that's 20 × 400 = 8000 W = **8** kWp. It's usually on your installation paperwork. |
| **Tilt (degrees)** | How steeply the panels lean. `0` is flat on the ground, `90` is a vertical wall. A typical pitched roof is around `35`. |
| **Azimuth (degrees)** | Which way they face. **180 = south**, 90 = east, 270 = west, 0 = north. |
| **Inverter efficiency** | A number between 0 and 1. `0.975` is typical; leave it unless your inverter's datasheet says otherwise. |
| **Actual production sensor** | Optional. See [Self-calibration](#self-calibration-optional). |

That's the whole setup. Your sensors appear within a minute or two.

### Advanced options

Home Assistant hides these unless **Advanced Mode** is on in your user profile
(click your name, bottom left → toggle **Advanced Mode**). The defaults are
fine for almost everyone.

| Field | Default | What it's for |
|---|---|---|
| **Weather model** | Best match | Which weather forecast to use. **Best match** lets Open-Meteo choose for your location. In Europe, **DWD ICON-EU** is often a bit sharper. |
| **Wiring loss** | 0.02 | Energy lost as heat in the cabling (2%). |
| **Soiling loss** | 0.015 | Dust, pollen, and bird mess on the glass (1.5%). |
| **Shading loss** | 0.0 | Raise this if a tree or chimney shades your panels. |
| **Mismatch loss** | 0.01 | Panels in a string never perform identically (1%). |

Panel, loss, and sensor settings can all be changed later via **Settings →
Devices & Services → Open-Meteo PV Forecast → Configure**. Location
(latitude, longitude, altitude) can't — changing where the panels are means
removing and re-adding the integration, which resets your calibration
history.

---

## Show it on your dashboard

There are copy-paste examples — from a two-line built-in card to a full chart
with a today/tomorrow toggle — in **[docs/dashboard-card.md](docs/dashboard-card.md)**.

---

## Self-calibration (optional)

A physics model doesn't know that your neighbour's tree grew, that your panels
are dusty, or that your roof isn't quite the angle you told it. So the
integration can learn.

If you already have a sensor reporting your **actual daily production in kWh**
— most inverter integrations provide one — select it during setup as the
**Actual production sensor**. Then every night after 22:00 the integration
compares what it predicted against what you actually made, and keeps a rolling
30-day record.

From that it derives a single multiplier, visible as
`sensor.solar_forecast_calibration_factor`. A value of `0.95` means "this
system consistently produces 5% less than the physics says, so shade future
forecasts down accordingly."

Some deliberate guardrails:

- Days where the forecast was under 2 kWh are ignored — dividing by a nearly
  zero forecast produces nonsense.
- The multiplier is clamped between **0.5 and 1.5**. A runaway correction is
  worse than no correction.
- The full 30-day record is on the sensor's `daily_history` attribute, so you
  can inspect it in **Developer Tools → States**.

You need roughly two weeks of data before the number means much. Leave the
production sensor blank if you don't have one — everything else works fine
without it.

---

## How it works

1. Every hour, it asks Open-Meteo for an hourly forecast at your location:
   solar irradiance (direct, diffuse, and total), air temperature, wind speed,
   cloud cover, and precipitation.
2. pvlib works out where the sun will be in your sky, hour by hour, and how
   much of that irradiance actually lands on panels at your tilt and azimuth.
3. It estimates how hot the panels will get — hot panels are less efficient,
   which is why a clear cool April day can beat a hot July one.
4. It subtracts your inverter, wiring, soiling, shading, and mismatch losses,
   applies the calibration multiplier if you have one, and gives you kW per
   hour.

No machine learning, no black box. It's the standard photovoltaic model, and
you can read every line of it in
[`model.py`](custom_components/openmeteo_pv_forecast/model.py).

---

## Known limitations

Honest list, and every one of these is a good first pull request:

- **One PV system per install.** If you have panels facing two directions
  (east and west, say), you can only model one of them right now. Adding a
  second entry is blocked because the sensor names would collide.
- **Snow is not modelled.** Snow-covered panels produce nothing; the forecast
  won't know.
- **Horizon shading is a single flat percentage.** Real shade moves across the
  day; this treats it as a constant loss.
- **Forecast quality is the weather's quality.** Two days out, cloud cover is
  genuinely hard to predict, and the forecast is only as good as its input.

---

## Troubleshooting

**The integration doesn't appear when I search for it.**
You almost certainly haven't restarted Home Assistant since installing. Do
that first. If it still doesn't appear, check
`config/custom_components/openmeteo_pv_forecast/manifest.json` exists.

**The sensors say `unavailable` or `unknown`.**
Give it a few minutes for the first fetch. If it persists, check
**Settings → System → Logs** for `openmeteo_pv_forecast`. The most common
cause is that Home Assistant can't reach `api.open-meteo.com`. A partial
response can also leave the sensors unavailable until the next complete
update. Before calibration, it checks that today and tomorrow have all
their hourly readings and the chart contains only finite values. Three
explicit zero irradiance readings give zero power even just after sunrise.

**The numbers are consistently too high or too low.**
That's exactly what [self-calibration](#self-calibration-optional) is for. If
you'd rather fix it by hand, check that your kWp, tilt, and azimuth are right
first — azimuth is the one people most often get wrong.

**It says "already configured" when I try to add it again.**
That's intentional; see [Known limitations](#known-limitations). To change
settings, use **Configure** on the existing entry.

---

## Contributing

Please do. This is a personal project shared in the hope it's useful to
somebody else, and I'd rather it grow than sit still.

- **Found a bug, or something is unclear?** [Open an issue](https://github.com/jeba477/openmeteo-pv-forecast/issues).
- **Want to fix or add something?** Fork it, make your change, and open a pull
  request. Small ones are very welcome.
- **Just want to say it worked for you?** That's genuinely useful to hear —
  open an issue and say so.

To run the test suite:

```bash
git clone https://github.com/jeba477/openmeteo-pv-forecast.git
cd openmeteo-pv-forecast
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -v
```

The tests cover the weather client and the physics model and need no Home
Assistant install. See [CLAUDE.md](CLAUDE.md) for how the pieces fit together.

---

## Credits

- [Open-Meteo](https://open-meteo.com/) for genuinely free, genuinely good
  weather data with no key required.
- [pvlib-python](https://pvlib-python.readthedocs.io/) for the solar physics.

## License

MIT — see [LICENSE](LICENSE). Use it however you like.
