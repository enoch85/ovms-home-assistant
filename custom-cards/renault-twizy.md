# Renault Twizy

This is a sample dashboard card for the Renault Twizy. You can customize it to your needs.

![image](https://github.com/user-attachments/assets/placeholder-for-image.png)

Replace `[car_name]` with your vehicle ID as configured in OVMS (e.g. `mycar123`), and place a Renault Twizy image at `/local/images/renault_twizy.png` in your Home Assistant configuration.

A car you added with v1.13 or older keeps its longer entity IDs, such as `sensor.[car_name]_available_energy_renault_twizy`. Look yours up under Settings → Devices & services → Entities.

```yaml
type: vertical-stack
cards:
  - type: picture-elements
    elements:
      - type: state-label
        entity: sensor.[car_name]_battery_level
        style:
          top: 45%
          left: 60%
          font-size: 36px
          font-weight: bold
          color: black
      - type: state-icon
        entity: sensor.[car_name]_battery_level
        style:
          top: 45%
          left: 47%
          "--mdc-icon-size": 24px
      - type: conditional
        conditions:
          - entity: binary_sensor.[car_name]_charging_status
            state: "on"
        elements:
          - type: icon
            icon: mdi:flash
            style:
              top: 45%
              left: 47%
              color: black
              "--mdc-icon-size": 16px
      - type: state-label
        entity: sensor.[car_name]_estimated_range
        suffix: " "
        style:
          top: 60%
          left: 60%
          font-size: 18px
          color: black
      - type: state-label
        entity: sensor.[car_name]_available_energy
        prefix: "Available: "
        suffix: " kWh"
        style:
          top: 70%
          left: 60%
          font-size: 14px
          color: black
      - type: state-label
        entity: sensor.[car_name]_total_energy
        prefix: "Total: "
        suffix: " kWh"
        style:
          top: 75%
          left: 60%
          font-size: 14px
          color: black
    image: /local/images/renault_twizy.png
    aspect_ratio: 16:9
  - type: glance
    entities:
      - entity: sensor.[car_name]_odometer
        name: Odometer
      - entity: sensor.[car_name]_estimated_range
        name: Range
      - entity: sensor.[car_name]_battery_consumption
        name: Consumption
  - type: entities
    entities:
      - entity: sensor.[car_name]_battery_level
        name: State of Charge
      - entity: sensor.[car_name]_battery_current
        name: Battery Current
      - entity: sensor.[car_name]_battery_voltage
        name: Battery Voltage
      - entity: sensor.[car_name]_battery_temperature
        name: Battery Temperature
      - entity: sensor.[car_name]_battery_power
        name: Battery Power
    title: Battery
  - type: entities
    entities:
      - entity: sensor.[car_name]_actual_torque
        name: Actual Torque
      - entity: sensor.[car_name]_inverter_power
        name: Inverter Power
      - entity: sensor.[car_name]_inverter_temperature
        name: Inverter Temperature
    title: Motor
```
