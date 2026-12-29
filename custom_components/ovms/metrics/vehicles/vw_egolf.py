"""VW e-Golf specific metrics for OVMS integration.

Defined is what a driver looks at and what the topic name alone gets wrong. The
module's other xvg metrics, such as its raw status bytes, lifetime counters and
module history, need no definition: they are named by their topic, in the unit
the module reports.
"""

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorStateClass,
)
from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
)
from homeassistant.const import (
    PERCENTAGE,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)

# Vehicle metadata
VEHICLE_TYPE = "vw_egolf"
VEHICLE_NAME = "VW e-Golf"
METRIC_PREFIX = "xvg."

VW_EGOLF_METRICS = {
    # Car
    "xvg.v.state": {
        "name": "VW e-Golf Car State",
        "description": "off (asleep), awake, charging or on",
        "icon": "mdi:car-info",
        "category": "vw_egolf",
    },
    "xvg.v.recup": {
        "name": "VW e-Golf Regen Level",
        "description": "0 = D0 (coast), 1-3 = D1-D3, 4 = B, -1 = neither D nor B",
        "icon": "mdi:car-brake-retarder",
        "category": "vw_egolf",
    },
    "xvg.v.e.sidelights": {
        "name": "VW e-Golf Side Lights",
        "description": "Light switch in the side-light position",
        "device_class": BinarySensorDeviceClass.LIGHT,
        "category": "vw_egolf",
    },
    # The module reports yes for locked, Home Assistant's LOCK class reads on as
    # unlocked
    "xvg.v.d.lock.fl": {
        "name": "VW e-Golf Front Left Door Lock",
        "device_class": BinarySensorDeviceClass.LOCK,
        "invert_state": True,
        "category": "vw_egolf",
    },
    "xvg.v.d.lock.fr": {
        "name": "VW e-Golf Front Right Door Lock",
        "device_class": BinarySensorDeviceClass.LOCK,
        "invert_state": True,
        "category": "vw_egolf",
    },
    "xvg.v.d.lock.rl": {
        "name": "VW e-Golf Rear Left Door Lock",
        "device_class": BinarySensorDeviceClass.LOCK,
        "invert_state": True,
        "category": "vw_egolf",
    },
    "xvg.v.d.lock.rr": {
        "name": "VW e-Golf Rear Right Door Lock",
        "device_class": BinarySensorDeviceClass.LOCK,
        "invert_state": True,
        "category": "vw_egolf",
    },
    "xvg.v.d.window.fl": {
        "name": "VW e-Golf Front Left Window",
        "description": "0 = closed, 100 = open, -1 = not seen yet",
        "icon": "mdi:car-door",
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_egolf",
    },
    "xvg.v.d.window.fr": {
        "name": "VW e-Golf Front Right Window",
        "description": "0 = closed, 100 = open, -1 = not seen yet",
        "icon": "mdi:car-door",
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_egolf",
    },
    "xvg.v.d.window.rl": {
        "name": "VW e-Golf Rear Left Window",
        "description": "0 = closed, 100 = open, -1 = not seen yet",
        "icon": "mdi:car-door",
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_egolf",
    },
    "xvg.v.d.window.rr": {
        "name": "VW e-Golf Rear Right Window",
        "description": "0 = closed, 100 = open, -1 = not seen yet",
        "icon": "mdi:car-door",
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_egolf",
    },
    # Remote climate and heating
    "xvg.v.env.climate.state": {
        "name": "VW e-Golf Climate State",
        "description": "idle, running, completed or aborted: <reason>",
        "icon": "mdi:hvac",
        "category": "vw_egolf",
    },
    "xvg.v.env.climate.mode": {
        "name": "VW e-Golf Climate Mode",
        "description": "climating, heating, cooling, defrost, ventilation or none",
        "icon": "mdi:hvac",
        "category": "vw_egolf",
    },
    "xvg.v.env.climate.heaterstate": {
        "name": "VW e-Golf Heater State",
        "description": "Seat and window heating: idle, running, completed ...",
        "icon": "mdi:radiator",
        "category": "vw_egolf",
    },
    "xvg.v.env.climate.heaters": {
        "name": "VW e-Golf Heaters Running",
        "description": "Seat and window heaters, e.g. front window, or none",
        "icon": "mdi:radiator",
        "category": "vw_egolf",
    },
    "xvg.v.env.heated_front_window": {
        "name": "VW e-Golf Windscreen Heating",
        "device_class": BinarySensorDeviceClass.RUNNING,
        "category": "vw_egolf",
    },
    "xvg.v.env.heated_rear_window": {
        "name": "VW e-Golf Rear Window Heating",
        "device_class": BinarySensorDeviceClass.RUNNING,
        "category": "vw_egolf",
    },
    # Charging
    "xvg.v.c.bcu.mode": {
        "name": "VW e-Golf Charge Mode",
        "description": "off, AC, DC, conditioning ...",
        "icon": "mdi:ev-station",
        "category": "vw_egolf",
    },
    "xvg.v.c.bcu.state": {
        "name": "VW e-Golf Charge State",
        "description": "idle, running, completed or aborted: <reason>",
        "icon": "mdi:ev-station",
        "category": "vw_egolf",
    },
    "xvg.v.c.bcu.remaining": {
        "name": "VW e-Golf Charge Time Remaining",
        "description": "In 5-minute steps, -1 = none",
        "device_class": SensorDeviceClass.DURATION,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfTime.MINUTES,
        "category": "vw_egolf",
    },
    "xvg.v.c.plug.state": {
        "name": "VW e-Golf Plug State",
        "description": "plugged or unplugged",
        "icon": "mdi:ev-plug-ccs2",
        "category": "vw_egolf",
    },
    "xvg.v.c.plug.supply": {
        "name": "VW e-Golf Plug Power Supply",
        "description": "inactive, active or charging station connected",
        "icon": "mdi:ev-plug-ccs2",
        "category": "vw_egolf",
    },
    "xvg.v.c.plug.lock": {
        "name": "VW e-Golf Charge Port Lock",
        "description": "locked or unlocked",
        "icon": "mdi:ev-plug-ccs2",
        "category": "vw_egolf",
    },
    "xvg.v.c.plug.lockerror": {
        "name": "VW e-Golf Charge Port Lock Error",
        "description": "no error, auto-lock error or unlock error",
        "icon": "mdi:ev-plug-ccs2",
        "category": "vw_egolf",
    },
    "xvg.c.ac.u1": {
        "name": "VW e-Golf AC Charging Voltage L1",
        "device_class": SensorDeviceClass.VOLTAGE,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricPotential.VOLT,
        "category": "vw_egolf",
    },
    "xvg.c.ac.u2": {
        "name": "VW e-Golf AC Charging Voltage L2",
        "device_class": SensorDeviceClass.VOLTAGE,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricPotential.VOLT,
        "category": "vw_egolf",
    },
    "xvg.c.ac.i1": {
        "name": "VW e-Golf AC Charging Current L1",
        "device_class": SensorDeviceClass.CURRENT,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricCurrent.AMPERE,
        "category": "vw_egolf",
    },
    "xvg.c.ac.i2": {
        "name": "VW e-Golf AC Charging Current L2",
        "device_class": SensorDeviceClass.CURRENT,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricCurrent.AMPERE,
        "category": "vw_egolf",
    },
    "xvg.c.ac.p": {
        "name": "VW e-Golf AC Charging Power",
        "device_class": SensorDeviceClass.POWER,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfPower.KILO_WATT,
        "category": "vw_egolf",
    },
    "xvg.c.temp.socket.ac": {
        "name": "VW e-Golf AC Socket Temperature",
        "device_class": SensorDeviceClass.TEMPERATURE,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfTemperature.CELSIUS,
        "category": "vw_egolf",
    },
    "xvg.c.temp.socket.dc": {
        "name": "VW e-Golf DC Socket Temperature",
        "device_class": SensorDeviceClass.TEMPERATURE,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfTemperature.CELSIUS,
        "category": "vw_egolf",
    },
    # Battery
    "xvg.b.soh.vw": {
        "name": "VW e-Golf SOH Estimate",
        "description": "Capacity / capacity when new",
        "icon": "mdi:battery-heart-variant",
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_egolf",
    },
    "xvg.b.soh.precise": {
        "name": "VW e-Golf SOH Precise",
        "description": "From the last measurement of the battery management",
        "icon": "mdi:battery-heart-variant",
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_egolf",
    },
    "xvg.b.c.soh": {
        "name": "VW e-Golf Cell Group SOH",
        "description": "Capacity of each cell group / capacity when new",
        "icon": "mdi:battery-heart-variant",
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_egolf",
        "has_cell_data": True,
    },
    "xvg.b.cell.delta": {
        "name": "VW e-Golf Cell Voltage Delta",
        "description": "Difference between the highest and the lowest cell group",
        "device_class": SensorDeviceClass.VOLTAGE,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricPotential.VOLT,
        "suggested_display_precision": 3,
        "category": "vw_egolf",
    },
    # A unit here would break the long-term statistics of existing installs
    "xvg.b.insulation.min": {
        "name": "VW e-Golf Lowest Insulation Resistance",
        "description": "In kΩ, which the module publishes without a unit",
        "icon": "mdi:shield-check-outline",
        "state_class": SensorStateClass.MEASUREMENT,
        "category": "vw_egolf",
    },
}
