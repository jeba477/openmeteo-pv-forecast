# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repository is

A Home Assistant custom integration, installable through HACS. It is **not** a
pip-installable Python package — there is no build backend, no `src/` layout,
and nothing is published to PyPI. `pyproject.toml` exists only to configure
pytest.

## Commands

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

pytest -v                   # full suite (what CI runs)
pytest tests/test_model.py                                    # one file
pytest tests/test_model.py::test_daily_summary_aggregates_hourly_forecast   # one test
pytest -k daily_summary                                       # by name

python3 scripts/make_icon.py   # regenerate custom_components/.../brand/icon.png
```

There is no linter or formatter configured. CI runs
[test.yml](.github/workflows/test.yml) (`pytest -v` on Python 3.11–3.14) and
[validate.yml](.github/workflows/validate.yml) (hassfest + the HACS action).

## Architecture

Everything lives in `custom_components/openmeteo_pv_forecast/`, split into two
halves with a deliberately narrow seam between them.

**The HA-free half** — these two files must never import `homeassistant`:

- [client.py](custom_components/openmeteo_pv_forecast/client.py) —
  `OpenMeteoClient.fetch()` does network IO; the parsing lives in the free
  function `_parse_response()`, which is pure and takes anything with the
  FlatBuffers `.Hourly()` shape. That split is what makes the client testable
  without HTTP: tests pass hand-built fakes (`_FakeResponse`/`_FakeHourly` in
  [tests/test_client.py](tests/test_client.py)) straight into
  `_parse_response()`.
- [model.py](custom_components/openmeteo_pv_forecast/model.py) —
  `PVModel.forecast()` is pure pvlib physics over a weather DataFrame. It
  never touches the network, so it works with any DataFrame carrying the right
  columns, not just Open-Meteo's.

**The HA half** — `__init__.py`, `coordinator.py`, `sensor.py`,
`config_flow.py`, `calibration.py`, `const.py`. The coordinator is the only
thing that touches both halves: it constructs `OpenMeteoClient` and `PVModel`
from config entry data and runs them in an executor.

The seam is the weather DataFrame: a tz-aware index plus columns `ghi`, `dni`,
`dhi`, `temp_air`, `wind_speed`, `cloud_cover`, `precip`. `client.py` and
`model.py` hardcode those names independently, so
[tests/test_integration.py](tests/test_integration.py) exists purely to lock
the contract — it feeds `_parse_response()` output into `forecast()` and
asserts the exact output column list. **A column rename in either file must be
made in both, and that test is the one that catches it.**

`forecast()` calls `df.index.tz_convert(self.timezone)`, so a tz-naive input
index raises `TypeError` — this is load-bearing, documented behaviour, not an
accident. Note the timezone conversion can shift a 24-hour UTC day across two
local calendar days, which changes `daily_summary()`'s row count.

`calibration_factor` on `forecast()` is a plain output multiplier. The
coordinator feeds it from `calibration.py`, which compares yesterday's
forecast against a user-selected production sensor. A bare physical forecast
passes `1.0`.

## How the tests import the code

`custom_components/openmeteo_pv_forecast/__init__.py` imports `homeassistant`,
so the tests must never import the package. Instead
[pyproject.toml](pyproject.toml) puts the component directory itself on
`pythonpath`, and the tests import the two HA-free modules as plain top-level
modules:

```python
from client import _parse_response      # not openmeteo_pv_forecast.client
from model import PVModel
```

This is why `pip install -r requirements-dev.txt` does not need
`homeassistant`, and why the suite runs in seconds.

## Non-obvious constraints

- **Entity IDs derive from `DEFAULT_NAME`, not `DOMAIN`.** `DEFAULT_NAME =
  "Solar Forecast"` in `const.py` produces `sensor.solar_forecast_*`. Changing
  it — or adding `_attr_has_entity_name` to `sensor.py` — renames every entity
  and silently breaks users' dashboards.
- **Version is single-sourced** from `"version"` in
  [manifest.json](custom_components/openmeteo_pv_forecast/manifest.json), and
  hassfest requires it for custom integrations.
- **manifest.json key order** is `domain`, `name`, then alphabetical. hassfest
  fails CI on any other order. [tests/test_manifest.py](tests/test_manifest.py)
  catches it before CI does.
- **Wind speed unit**: `fetch()` pins `"windspeed_unit": "ms"`. Open-Meteo
  defaults to km/h. Removing this reintroduces a 3.6x error.
- **Request timeouts**: `_TimeoutCachedSession` exists because
  `retry_requests.retry()` only applies a timeout when it builds the session
  itself. Passing it a pre-built `CachedSession` (needed for caching) would
  otherwise leave every request unbounded. Don't collapse this class away.
- **`brand/icon.png` is checked in on purpose, but it is not a HACS
  shortcut.** HACS's brands check queries the home-assistant/brands
  repository via its API and has no notion of an icon shipped inside the
  integration — this file is raw material for that upstream PR, not a
  substitute for it. Until the PR lands, `validate.yml` ignores the HACS
  brands check (`ignore: brands`). Regenerate the icon with
  `scripts/make_icon.py`, which is standard-library only.
- **OptionsFlow must not set `self.config_entry`.** That was deprecated in HA
  2024.11 and stopped working in 2025.12; the base class provides it, and
  `async_get_options_flow` returns the handler with no arguments. `hacs.json`
  declares `2024.11.0` as the floor because of this.
- **Only one config entry is allowed.** `async_step_user` aborts with
  `already_configured` because all sensors share the `DEFAULT_NAME` prefix and
  a second entry would collide. Supporting multi-array systems means giving
  entries user-supplied names first.
- `tests/` has no `__init__.py` or `conftest.py`; `test_integration.py` imports
  `from test_client import ...`, which resolves because `pyproject.toml` also
  puts `tests` on `pythonpath`.
- `test_model.py` pins expected AC power to a numeric range centred on the
  original Home Assistant integration's measured output under pvlib 0.15.2 —
  not just a clipping bound. A physics change that shifts that value should be
  a deliberate decision, not a silent test edit.
- **`current_kw` uses `hourly_df.index.asof(now_exact)`, not `now in hourly_df.index`.**
  The weather index is built on whole UTC hours and then converted to local
  time, so in any timezone with a half- or quarter-hour offset (India, Nepal,
  Newfoundland, parts of Australia) no entry ever lands on a whole local hour
  and an exact-match lookup silently returns 0.0 forever. The lookup must also
  use the *unfloored* `now_exact` — flooring first selects the previous hour
  block in those zones.
- **The options flow needs both `suggested_value` and the explicit `pop` to
  let a user clear the production sensor.** `default=` would be re-injected by
  voluptuous when the cleared field is omitted from the payload, and the
  `{**entry.data, **user_input}` merge would restore the old value even after
  that. Removing either half silently makes the sensor impossible to un-set.

## Origin

Started as a private Home Assistant custom integration (domain `pv_forecast`),
whose fetch-and-model core was extracted into a standalone library, then folded
back in when the integration itself became the shipped product. The library
layer survives as `client.py`/`model.py` and their HA-free test suite.
