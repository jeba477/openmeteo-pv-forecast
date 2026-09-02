# Putting the forecast on your dashboard

Three examples, from simplest to fanciest. Paste any of them into a dashboard
card: open your dashboard, click **✏️ Edit**, then **+ Add Card**, scroll to
the bottom and pick **Manual**, then replace the contents with the YAML below.

All of them assume the default sensor names. If yours differ, adjust the
`entity:` lines.

---

## 1. Just the numbers (no extra installs)

Uses only cards built into Home Assistant. Good enough if you just want to
know today's and tomorrow's totals.

![The three forecast sensors — today, tomorrow and right now — listed in a plain Home Assistant entities card](images/card-entities.png)

```yaml
type: entities
title: Solar Forecast
entities:
  - entity: sensor.solar_forecast_today_forecast
    name: Today
  - entity: sensor.solar_forecast_tomorrow_forecast
    name: Tomorrow
  - entity: sensor.solar_forecast_current_forecast
    name: Right now
```

---

## 2. Hourly chart (recommended)

This is the one worth having — the shape of the day tells you far more than a
daily total does.

![The hourly forecast drawn as an amber bar chart, with a marker on the current hour and the day's total in the card header](images/forecast-card.png)

**Requires** the [apexcharts-card](https://github.com/RomRider/apexcharts-card)
custom card. Install it through HACS: **HACS → Frontend → search
"apexcharts-card" → Download**, then reload your browser with Ctrl-F5.

```yaml
type: custom:apexcharts-card
header:
  show: true
  title: Solar Forecast
  show_states: true
  colorize_states: true
hours_12: false
graph_span: 24h
span:
  start: day
now:
  show: true
  label: Now
apex_config:
  chart:
    height: 200
  legend:
    show: false
series:
  - entity: sensor.solar_forecast_hourly
    name: Forecast (kW)
    type: column
    color: "#ff9800"
    opacity: 0.8
    show:
      in_header: false
    # The whole hourly curve lives in this sensor's `forecast` attribute.
    # `span: start: day` above is what trims it to the day being shown.
    data_generator: |
      return (entity.attributes.forecast || []).map(
        (e) => [new Date(e.datetime).getTime(), e.forecast]
      );
  - entity: sensor.solar_forecast_today_forecast
    name: Today
    show:
      in_chart: false
      in_header: raw
  - entity: sensor.solar_forecast_tomorrow_forecast
    name: Tomorrow
    show:
      in_chart: false
      in_header: raw
```

---

## 3. Hourly chart with a today / tomorrow toggle

Same chart, plus two buttons to flip between today and tomorrow. This is what
I actually run.

![The same hourly bar chart with Today and Tomorrow selector chips above it, the Today chip selected](images/card-toggle.png)

**Requires** three custom cards from HACS → Frontend:
[apexcharts-card](https://github.com/RomRider/apexcharts-card),
[config-template-card](https://github.com/iantrich/config-template-card), and
[mushroom](https://github.com/piitaya/lovelace-mushroom).

### Step 1: create the toggle helper

Go to **Settings → Devices & Services → Helpers → + Create Helper → Toggle**,
name it `Dash solar show tomorrow`, and confirm it ends up as
`input_boolean.dash_solar_show_tomorrow`.

<details>
<summary>Or add it to <code>configuration.yaml</code> instead</summary>

```yaml
input_boolean:
  dash_solar_show_tomorrow:
    name: Dash solar show tomorrow
    icon: mdi:weather-sunny
```

Then restart Home Assistant.
</details>

### Step 2: add the cards

```yaml
type: vertical-stack
cards:
  - type: custom:mushroom-chips-card
    alignment: start
    chips:
      - type: template
        content: Today
        icon: >-
          {{ 'mdi:radiobox-marked' if is_state('input_boolean.dash_solar_show_tomorrow', 'off')
             else 'mdi:radiobox-blank' }}
        icon_color: >-
          {{ 'blue' if is_state('input_boolean.dash_solar_show_tomorrow', 'off')
             else 'disabled' }}
        tap_action:
          action: call-service
          service: input_boolean.turn_off
          target:
            entity_id: input_boolean.dash_solar_show_tomorrow
      - type: template
        content: Tomorrow
        icon: >-
          {{ 'mdi:radiobox-marked' if is_state('input_boolean.dash_solar_show_tomorrow', 'on')
             else 'mdi:radiobox-blank' }}
        icon_color: >-
          {{ 'blue' if is_state('input_boolean.dash_solar_show_tomorrow', 'on')
             else 'disabled' }}
        tap_action:
          action: call-service
          service: input_boolean.turn_on
          target:
            entity_id: input_boolean.dash_solar_show_tomorrow

  - type: custom:config-template-card
    entities:
      - input_boolean.dash_solar_show_tomorrow
    card:
      type: custom:apexcharts-card
      header:
        show: true
        title: Solar Forecast
        show_states: true
        colorize_states: true
      hours_12: false
      graph_span: 24h
      span:
        start: day
        # This offset is the whole trick: the forecast attribute already
        # holds today and tomorrow, so shifting the window by a day is
        # all that's needed to show tomorrow.
        offset: >-
          ${ states['input_boolean.dash_solar_show_tomorrow'].state === 'on' ? '+1d' : '+0d' }
      now:
        show: true
        label: Now
      apex_config:
        chart:
          height: 200
        legend:
          show: false
      series:
        - entity: sensor.solar_forecast_hourly
          name: Forecast (kW)
          type: column
          color: "#ff9800"
          opacity: 0.8
          show:
            in_header: false
          data_generator: |
            return (entity.attributes.forecast || []).map(
              (e) => [new Date(e.datetime).getTime(), e.forecast]
            );
        - entity: >-
            ${ states['input_boolean.dash_solar_show_tomorrow'].state === 'on' ?
            'sensor.solar_forecast_tomorrow_forecast' :
            'sensor.solar_forecast_today_forecast' }
          name: >-
            ${ states['input_boolean.dash_solar_show_tomorrow'].state === 'on' ?
            'Tomorrow' : 'Today' }
          show:
            in_chart: false
            in_header: raw
```

---

## Comparing against what you actually produced

If your inverter integration gives you a live power sensor, adding it as a
second series turns the chart into a forecast-versus-reality view — which is
the best way to see whether your tilt and azimuth settings are right.

Add this to the `series:` list of example 2 or 3, replacing the entity with
your own inverter's power sensor:

```yaml
  - entity: sensor.YOUR_INVERTER_POWER   # <- your inverter's live power sensor
    name: Actual (kW)
    type: line
    color: "#00e5ff"
    stroke_width: 3
    group_by:
      func: avg
      duration: 1h
    # Delete this line if your sensor already reports kW rather than W.
    transform: "return x / 1000;"
    show:
      in_header: false
```

Two things that catch people out:

- **Units.** Most inverter sensors report **watts**, while this forecast is in
  **kilowatts**. That's what `transform` is fixing. If your line is 1000×
  too tall, you left it in; if it's flat at zero, you need it.
- **Averaging.** The forecast is one value per hour, so averaging the actual
  power over the same hour (`group_by`) is what makes the two comparable.

---

## Tips

- **The chart is empty.** Check **Developer Tools → States**, find
  `sensor.solar_forecast_hourly`, and confirm it has a `forecast` attribute
  with a list in it. If the sensor is `unavailable`, the integration hasn't
  fetched yet.
- **A custom card doesn't render** and shows a red "Custom element doesn't
  exist" box — it's installed but the browser hasn't picked it up. Hard-reload
  with Ctrl-F5 (Cmd-Shift-R on Mac).
- **Want temperature or cloud cover too?** They're in the same attribute.
  Change the `data_generator` to `e.temperature` or `e.cloud_cover` in a new
  series.
- **Database size.** `sensor.solar_forecast_hourly` carries a ~72-entry
  forecast array in its attributes, written to the recorder database on
  every hourly update. If you care about database size, exclude it from
  the recorder:
  ```yaml
  recorder:
    exclude:
      entities:
        - sensor.solar_forecast_hourly
  ```
  This only affects history/statistics storage — the dashboard cards keep
  working, because they read the live state.
