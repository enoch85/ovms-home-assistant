# Dashboard

A dashboard for any car with an OVMS module: the car with its battery, range and tire pressures, its status, the last day's trail on a map, and charts of the battery, charging, tire pressures and cells.

![Dashboard](dashboard/dashboard.jpg)

## Before you start

- The charts use [ApexCharts Card](https://github.com/RomRider/apexcharts-card): install it from **Settings → Marketplace**, or from HACS before Home Assistant 2026.11. The other cards come with Home Assistant.
- The examples are for the vehicle ID `mycar`. Replace `mycar` with yours in every entity ID, or use your own ID for an entity you renamed.
- Add each card to a view of the Sections type: edit the dashboard, add a card, choose **Manual** and paste the card's YAML.
- The layout above: edit the view and set **Max sections side by side** to 3; edit the Location section and set its **Width** to Double, and the Cell voltages section to Triple.
- Leave out a card or a line for a metric your car does not report.

## Car

<img src="dashboard/car.png" width="448" alt="Car">

Save [ev_above.png](ev_above.png) as `/config/www/ovms/ev_above.png` (restart Home Assistant if you had to create the `www` folder). The bolt shows while the car charges, and the four corners show the tire pressures, the front of the car to the left.

```yaml
type: picture-elements
image: /local/ovms/ev_above.png
elements:
  - type: conditional
    conditions:
      - entity: binary_sensor.mycar_charging_status
        state: "on"
    elements:
      - type: icon
        icon: mdi:lightning-bolt
        style:
          top: 37.5%
          left: 60%
          color: "#0aac23"
          "--mdc-icon-size": 30px
  - type: state-label
    entity: sensor.mycar_battery_level
    style:
      top: 51.5%
      left: 60%
      font-size: 34px
      font-weight: bold
      color: "#191919"
  - type: state-label
    entity: sensor.mycar_estimated_range
    style:
      top: 63.5%
      left: 60%
      font-size: 18px
      color: "#191919"
  - type: state-label
    entity: sensor.mycar_tire_pressure_front_right
    style:
      top: 4%
      left: 20%
      font-weight: bold
      color: var(--primary-text-color)
  - type: state-label
    entity: sensor.mycar_tire_pressure_rear_right
    style:
      top: 4%
      left: 80%
      font-weight: bold
      color: var(--primary-text-color)
  - type: state-label
    entity: sensor.mycar_tire_pressure_front_left
    style:
      top: 96%
      left: 20%
      font-weight: bold
      color: var(--primary-text-color)
  - type: state-label
    entity: sensor.mycar_tire_pressure_rear_left
    style:
      top: 96%
      left: 80%
      font-weight: bold
      color: var(--primary-text-color)
```

## Status

<img src="dashboard/status.png" width="448" alt="Status">

```yaml
type: grid
columns: 2
square: false
cards:
  - type: tile
    entity: sensor.mycar_battery_level
    name: Battery
  - type: tile
    entity: sensor.mycar_estimated_range
    name: Range
  - type: tile
    entity: sensor.mycar_charge_power
    name: Charge power
  - type: tile
    entity: sensor.mycar_time_to_full_charge
    name: Time to full
  - type: tile
    entity: lock.mycar_vehicle_lock
    name: Doors
  - type: tile
    entity: sensor.mycar_ambient_temperature
    name: Outside
  - type: tile
    entity: sensor.mycar_12v_battery_voltage
    name: 12 V battery
    icon: mdi:car-battery
  - type: tile
    entity: sensor.mycar_odometer
    name: Odometer
```

## Location

<img src="dashboard/map.jpg" width="700" alt="Location">

The car's trail over the last 24 hours.

```yaml
type: map
entities:
  - entity: device_tracker.mycar_location
    label_mode: icon
  - zone.home
hours_to_show: 24
fit_zones: true
grid_options:
  rows: 9
```

## Battery

<img src="dashboard/battery.png" width="448" alt="Battery">

Battery level (left axis) and estimated range (right axis) over two days, from the hourly long-term statistics.

```yaml
type: custom:apexcharts-card
graph_span: 48h
span:
  end: hour
header:
  show: true
  show_states: true
apex_config:
  chart:
    height: 280
yaxis:
  - id: soc
    min: 0
    max: 100
    decimals: 0
  - id: range
    opposite: true
    min: 0
    decimals: 0
    apex_config:
      forceNiceScale: true
series:
  - entity: sensor.mycar_battery_level
    name: Battery
    yaxis_id: soc
    color: "#338ced"
    type: area
    opacity: 0.2
    stroke_width: 2
    curve: smooth
    show:
      in_header: raw
    statistics:
      type: mean
      period: hour
  - entity: sensor.mycar_estimated_range
    name: Range
    yaxis_id: range
    color: "#e76624"
    stroke_width: 2
    curve: smooth
    show:
      in_header: raw
    statistics:
      type: mean
      period: hour
grid_options:
  rows: auto
```

## Charging

<img src="dashboard/charging.png" width="448" alt="Charging">

Charge power (left axis) and the electricity price (right axis) over two days. Replace `sensor.electricity_price` with your own price sensor, from Nord Pool or Tibber for example. The chart reads its long-term statistics, which Home Assistant keeps for a sensor with a state class.

```yaml
type: custom:apexcharts-card
graph_span: 48h
span:
  end: hour
header:
  show: true
  show_states: true
apex_config:
  chart:
    height: 280
yaxis:
  - id: power
    min: 0
    decimals: 0
    apex_config:
      forceNiceScale: true
  - id: price
    opposite: true
    min: "~0"
    decimals: 2
series:
  - entity: sensor.mycar_charge_power
    name: Charge power
    yaxis_id: power
    color: "#338ced"
    type: column
    float_precision: 1
    show:
      in_header: raw
    statistics:
      type: mean
      period: hour
  - entity: sensor.electricity_price
    name: Price
    yaxis_id: price
    color: "#e76624"
    curve: stepline
    stroke_width: 2
    float_precision: 2
    show:
      in_header: raw
    statistics:
      type: mean
      period: hour
      align: start
grid_options:
  rows: auto
```

## Tire pressure

<img src="dashboard/tires.png" width="448" alt="Tire pressure">

The four tires over a week. The axis runs from 2.2 to 2.7 bar: set `min`, `max` and `decimals` for your car and unit, such as 220 to 270 kPa or 32 to 39 psi with `decimals: 0`.

```yaml
type: custom:apexcharts-card
graph_span: 7d
span:
  end: hour
header:
  show: true
  show_states: true
apex_config:
  chart:
    height: 280
yaxis:
  - min: 2.2
    max: 2.7
    decimals: 1
all_series_config:
  stroke_width: 2
  curve: smooth
  float_precision: 2
  show:
    in_header: raw
  statistics:
    type: mean
    period: hour
series:
  - entity: sensor.mycar_tire_pressure_front_left
    name: FL
    color: "#338ced"
  - entity: sensor.mycar_tire_pressure_front_right
    name: FR
    color: "#e76624"
  - entity: sensor.mycar_tire_pressure_rear_left
    name: RL
    color: "#00a888"
  - entity: sensor.mycar_tire_pressure_rear_right
    name: RR
    color: "#d28e05"
grid_options:
  rows: auto
```

## Cell voltages

<img src="dashboard/cells.png" alt="Cell voltages">

One bar per cell, with lines at the lowest and the highest cell, for any number of cells. The chart shows the latest values from the cell voltage sensor's attributes, so its time axis is hidden.

```yaml
type: custom:apexcharts-card
graph_span: 1h
header:
  show: true
  show_states: true
apex_config:
  chart:
    height: 220
  xaxis:
    labels:
      show: false
    axisTicks:
      show: false
  tooltip:
    x:
      show: false
yaxis:
  - min: "|-0.002|"
    max: "|+0.001|"
    decimals: 3
series:
  - entity: sensor.mycar_cell_voltages
    name: Cell
    color: "#338ced"
    type: column
    float_precision: 3
    show:
      in_header: false
      legend_value: false
    data_generator: |
      const v = entity.attributes.voltage_values;
      const step = (end - start) / v.length;
      return v.map((y, i) => [+start + (i + 0.5) * step, y]);
  - entity: sensor.mycar_cell_voltages
    name: Min
    attribute: min
    color: "#00a888"
    stroke_width: 2
    float_precision: 3
    show:
      in_header: raw
    data_generator: |
      return [[+start, entity.attributes.min], [+end, entity.attributes.min]];
  - entity: sensor.mycar_cell_voltages
    name: Max
    attribute: max
    color: "#e76624"
    stroke_width: 2
    float_precision: 3
    show:
      in_header: raw
    data_generator: |
      return [[+start, entity.attributes.max], [+end, entity.attributes.max]];
grid_options:
  columns: full
  rows: auto
```
