"""VW e-UP specific metrics for OVMS integration."""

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
    UnitOfEnergy,
    UnitOfLength,  # noqa: F401
    UnitOfPower,
    UnitOfTemperature,  # noqa: F401
    UnitOfTime,
    EntityCategory,
)

from ...const import UNIT_AMPERE_HOUR

# Vehicle metadata
VEHICLE_TYPE = "vw_eup"
VEHICLE_NAME = "VW eUP!"
METRIC_PREFIX = "xvu."

# VW e-UP specific metrics
VW_EUP_METRICS = {
    "xvu.b.cap.ah.abs": {
        "name": "VW eUP! Absolute Battery Capacity",
        "description": "Absolute battery capacity",
        "icon": "mdi:battery",
        # The firmware registers this metric in Ah (AmpHours); the kWh
        # capacities are the separate xvu.b.cap.kwh.* metrics. Home
        # Assistant has no device class for Ah, so like the generic
        # v.b.cac it is a plain measurement.
        "device_class": None,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UNIT_AMPERE_HOUR,
        "category": "vw_eup",
    },
    "xvu.b.cap.ah.norm": {
        "name": "VW eUP! Normalized Battery Capacity",
        "description": "Normalized battery capacity",
        "icon": "mdi:battery",
        # The firmware registers this metric in Ah (AmpHours); the kWh
        # capacities are the separate xvu.b.cap.kwh.* metrics. Home
        # Assistant has no device class for Ah, so like the generic
        # v.b.cac it is a plain measurement.
        "device_class": None,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UNIT_AMPERE_HOUR,
        "category": "vw_eup",
    },
    "xvu.b.cap.kwh.abs": {
        "name": "VW eUP! Absolute Battery Energy",
        "description": "Absolute battery capacity in kWh",
        "icon": "mdi:battery",
        "device_class": SensorDeviceClass.ENERGY_STORAGE,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfEnergy.KILO_WATT_HOUR,
        "category": "vw_eup",
    },
    "xvu.b.cap.kwh.norm": {
        "name": "VW eUP! Normalized Battery Energy",
        "description": "Normalized battery capacity in kWh",
        "icon": "mdi:battery",
        "device_class": SensorDeviceClass.ENERGY_STORAGE,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfEnergy.KILO_WATT_HOUR,
        "category": "vw_eup",
    },
    "xvu.b.cap.kwh.range": {
        "name": "VW eUP! Range Battery Energy",
        "description": "Battery capacity available for range in kWh",
        "icon": "mdi:battery",
        "device_class": SensorDeviceClass.ENERGY_STORAGE,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfEnergy.KILO_WATT_HOUR,
        "category": "vw_eup",
    },
    "xvu.b.cell.delta": {
        "name": "VW eUP! Cell Voltage Delta",
        "description": "Maximum voltage difference between cells",
        "icon": "mdi:flash",
        "device_class": SensorDeviceClass.VOLTAGE,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricPotential.VOLT,
        "suggested_display_precision": 3,
        "category": "vw_eup",
    },
    "xvu.b.energy.range": {
        "name": "VW eUP! Energy Available for Range",
        "description": "Energy available for driving range",
        "icon": "mdi:battery",
        "device_class": SensorDeviceClass.ENERGY_STORAGE,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfEnergy.KILO_WATT_HOUR,
        "category": "vw_eup",
    },
    "xvu.b.soc.abs": {
        "name": "VW eUP! Absolute SOC",
        "description": "Absolute state of charge",
        "device_class": SensorDeviceClass.BATTERY,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_eup",
    },
    "xvu.b.soh.charge": {
        "name": "VW eUP! SOH Charge",
        "description": "State of health based on charge capacity",
        "icon": "mdi:battery-heart",
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_eup",
    },
    "xvu.b.soh.range": {
        "name": "VW eUP! SOH Range",
        "description": "State of health based on range capacity",
        "icon": "mdi:battery-heart",
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_eup",
    },
    "xvu.b.soh.vw": {
        "name": "VW eUP! SOH VW",
        "description": "State of health reported by VW",
        "icon": "mdi:battery-heart",
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_eup",
    },
    # Battery health / aging counters, new in OVMS firmware 3.3.006. These are
    # cumulative lifetime totals that the BMS persists and never resets, so they
    # use state_class TOTAL with a time unit (per HA docs, TOTAL_INCREASING is
    # for meters that periodically restart from 0 - not the case here).
    # NOTE: we deliberately do NOT set device_class DURATION here. This
    # integration renders DURATION values as a human "Xd Yh Zm" string and
    # clears the state_class (see sensor/entities.py), which would break the
    # long-term statistics that make these accumulators useful. A plain numeric
    # sensor with unit d/h keeps them graphable.
    # The 6x8 SOC/temperature park-time matrix (xvu.b.time.parked.state) is a
    # 48-value vector with no single natural scalar. The sensor platform renders
    # any such numeric vector cleanly (median as the state, the full series as
    # attributes - see OVMSSensor._try_parse_numeric_vector), so it is surfaced
    # as a clean entity; its useful aggregates are also the scalars above.
    "xvu.b.time.charged.ac": {
        "name": "VW eUP! Battery Time Charged AC",
        "description": "Total lifetime time the battery has been AC charged",
        "icon": "mdi:current-ac",
        "state_class": SensorStateClass.TOTAL,
        "unit": UnitOfTime.HOURS,
        "suggested_display_precision": 2,
        "category": "vw_eup",
    },
    "xvu.b.time.charged.dc": {
        "name": "VW eUP! Battery Time Charged DC",
        "description": "Total lifetime time the battery has been DC charged",
        "icon": "mdi:current-dc",
        "state_class": SensorStateClass.TOTAL,
        "unit": UnitOfTime.HOURS,
        "suggested_display_precision": 2,
        "category": "vw_eup",
    },
    "xvu.b.time.parked": {
        "name": "VW eUP! Battery Time Parked",
        "description": "Total lifetime time the vehicle has been parked",
        "icon": "mdi:clock-outline",
        "state_class": SensorStateClass.TOTAL,
        "unit": UnitOfTime.DAYS,
        "suggested_display_precision": 2,
        "category": "vw_eup",
    },
    "xvu.b.time.parked.cold": {
        "name": "VW eUP! Battery Time Parked Cold",
        "description": "Total lifetime time parked with battery below 0 °C",
        "icon": "mdi:thermometer-low",
        "state_class": SensorStateClass.TOTAL,
        "unit": UnitOfTime.DAYS,
        "suggested_display_precision": 2,
        "category": "vw_eup",
    },
    "xvu.b.time.parked.empty": {
        "name": "VW eUP! Battery Time Parked Empty",
        "description": "Total lifetime time parked below 10% SOC",
        "icon": "mdi:battery-low",
        "state_class": SensorStateClass.TOTAL,
        "unit": UnitOfTime.DAYS,
        "suggested_display_precision": 2,
        "category": "vw_eup",
    },
    "xvu.b.time.parked.full": {
        "name": "VW eUP! Battery Time Parked Full",
        "description": "Total lifetime time parked above 90% SOC",
        "icon": "mdi:battery-high",
        "state_class": SensorStateClass.TOTAL,
        "unit": UnitOfTime.DAYS,
        "suggested_display_precision": 2,
        "category": "vw_eup",
    },
    "xvu.b.time.parked.hot": {
        "name": "VW eUP! Battery Time Parked Hot",
        "description": "Total lifetime time parked with battery above 30 °C",
        "icon": "mdi:thermometer-high",
        "state_class": SensorStateClass.TOTAL,
        "unit": UnitOfTime.DAYS,
        "suggested_display_precision": 2,
        "category": "vw_eup",
    },
    "xvu.b.time.total": {
        "name": "VW eUP! Battery Total Age",
        "description": "Total lifetime age of the high-voltage battery",
        "icon": "mdi:battery-clock",
        "state_class": SensorStateClass.TOTAL,
        "unit": UnitOfTime.DAYS,
        "suggested_display_precision": 2,
        "category": "vw_eup",
    },
    "xvu.c.ac.i1": {
        "name": "VW eUP! AC Charging Current L1",
        "description": "AC charging current phase 1",
        "icon": "mdi:current-ac",
        "device_class": SensorDeviceClass.CURRENT,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricCurrent.AMPERE,
        "category": "vw_eup",
    },
    "xvu.c.ac.i2": {
        "name": "VW eUP! AC Charging Current L2",
        "description": "AC charging current phase 2",
        "icon": "mdi:current-ac",
        "device_class": SensorDeviceClass.CURRENT,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricCurrent.AMPERE,
        "category": "vw_eup",
    },
    "xvu.c.ac.p": {
        "name": "VW eUP! AC Charging Power",
        "description": "AC charging power",
        "icon": "mdi:flash",
        "device_class": SensorDeviceClass.POWER,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfPower.KILO_WATT,
        "category": "vw_eup",
    },
    "xvu.c.ac.u1": {
        "name": "VW eUP! AC Charging Voltage L1",
        "description": "AC charging voltage phase 1",
        "icon": "mdi:flash",
        "device_class": SensorDeviceClass.VOLTAGE,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricPotential.VOLT,
        "suggested_display_precision": 1,
        "category": "vw_eup",
    },
    "xvu.c.ac.u2": {
        "name": "VW eUP! AC Charging Voltage L2",
        "description": "AC charging voltage phase 2",
        "icon": "mdi:flash",
        "device_class": SensorDeviceClass.VOLTAGE,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricPotential.VOLT,
        "suggested_display_precision": 1,
        "category": "vw_eup",
    },
    "xvu.c.ccs.i": {
        "name": "VW eUP! DC Charging Current",
        "description": "CCS DC charging current",
        "icon": "mdi:current-dc",
        "device_class": SensorDeviceClass.CURRENT,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricCurrent.AMPERE,
        "category": "vw_eup",
    },
    "xvu.c.ccs.p": {
        "name": "VW eUP! DC Charging Power",
        "description": "CCS DC charging power",
        "icon": "mdi:flash",
        "device_class": SensorDeviceClass.POWER,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfPower.KILO_WATT,
        "category": "vw_eup",
    },
    "xvu.c.ccs.u": {
        "name": "VW eUP! DC Charging Voltage",
        "description": "CCS DC charging voltage",
        "icon": "mdi:flash",
        "device_class": SensorDeviceClass.VOLTAGE,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricPotential.VOLT,
        "suggested_display_precision": 2,
        "category": "vw_eup",
    },
    "xvu.c.dc.i1": {
        "name": "VW eUP! DC-DC Input Current",
        "description": "DC-DC converter input current",
        "icon": "mdi:current-dc",
        "device_class": SensorDeviceClass.CURRENT,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricCurrent.AMPERE,
        "category": "vw_eup",
    },
    "xvu.c.dc.i2": {
        "name": "VW eUP! DC-DC Output Current",
        "description": "DC-DC converter output current",
        "icon": "mdi:current-dc",
        "device_class": SensorDeviceClass.CURRENT,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricCurrent.AMPERE,
        "category": "vw_eup",
    },
    "xvu.c.dc.p": {
        "name": "VW eUP! DC-DC Power",
        "description": "DC-DC converter power",
        "icon": "mdi:flash",
        "device_class": SensorDeviceClass.POWER,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfPower.KILO_WATT,
        "category": "vw_eup",
    },
    "xvu.c.dc.u1": {
        "name": "VW eUP! DC-DC Input Voltage",
        "description": "DC-DC converter input voltage",
        "icon": "mdi:flash",
        "device_class": SensorDeviceClass.VOLTAGE,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricPotential.VOLT,
        "suggested_display_precision": 2,
        "category": "vw_eup",
    },
    "xvu.c.dc.u2": {
        "name": "VW eUP! DC-DC Output Voltage",
        "description": "DC-DC converter output voltage",
        "icon": "mdi:flash",
        "device_class": SensorDeviceClass.VOLTAGE,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfElectricPotential.VOLT,
        "suggested_display_precision": 2,
        "category": "vw_eup",
    },
    "xvu.c.eff.calc": {
        "name": "VW eUP! Charging Efficiency Calculated",
        "description": "Calculated charging efficiency",
        "icon": "mdi:battery-charging",
        "device_class": SensorDeviceClass.POWER_FACTOR,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_eup",
    },
    "xvu.c.eff.ecu": {
        "name": "VW eUP! Charging Efficiency ECU",
        "description": "ECU reported charging efficiency",
        "icon": "mdi:battery-charging",
        "device_class": SensorDeviceClass.POWER_FACTOR,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_eup",
    },
    "xvu.c.limit.soc.max": {
        "name": "VW eUP! Max SOC Limit",
        "description": "Maximum SOC limit for charging",
        "icon": "mdi:battery",
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_eup",
    },
    "xvu.c.limit.soc.min": {
        "name": "VW eUP! Min SOC Limit",
        "description": "Minimum SOC limit for charging",
        "icon": "mdi:battery",
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_eup",
    },
    "xvu.c.loss.calc": {
        "name": "VW eUP! Calculated Charging Loss",
        "description": "Calculated power loss during charging",
        "icon": "mdi:flash-off",
        "device_class": SensorDeviceClass.POWER,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfPower.KILO_WATT,
        "category": "vw_eup",
    },
    "xvu.c.loss.ecu": {
        "name": "VW eUP! ECU Charging Loss",
        "description": "ECU reported power loss during charging",
        "icon": "mdi:flash-off",
        "device_class": SensorDeviceClass.POWER,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfPower.KILO_WATT,
        "category": "vw_eup",
    },
    "xvu.c.soc.norm": {
        "name": "VW eUP! Normalized SOC",
        "description": "Normalized state of charge",
        "device_class": SensorDeviceClass.BATTERY,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_eup",
    },
    "xvu.c.timermode.def": {
        "name": "VW eUP! Default Timer Mode",
        "description": "Default timer mode enabled state",
        "icon": "mdi:timer",
        "device_class": BinarySensorDeviceClass.RUNNING,
        "category": "vw_eup",
    },
    "xvu.e.hv.chgmode": {
        "name": "VW eUP! HV Charging Mode",
        "description": "High voltage charging mode",
        "icon": "mdi:battery-charging",
        "category": "vw_eup",
    },
    "xvu.e.lv.autochg": {
        "name": "VW eUP! 12V Auto Charging",
        "description": "12V automatic charging enabled",
        "device_class": BinarySensorDeviceClass.BATTERY_CHARGING,
        "category": "vw_eup",
    },
    "xvu.e.lv.pwrstate": {
        "name": "VW eUP! LV Power State",
        "description": "Low voltage power state",
        "icon": "mdi:power-settings",
        "category": "vw_eup",
    },
    "xvu.e.serv.days": {
        "name": "VW eUP! Service Days",
        "description": "Days until next service",
        "icon": "mdi:wrench-clock",
        "device_class": SensorDeviceClass.DURATION,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": UnitOfTime.DAYS,
        "category": "vw_eup",
    },
    "xvu.m.soc.abs": {
        "name": "VW eUP! Motor Controller Absolute SOC",
        "description": "Motor controller absolute state of charge",
        "device_class": SensorDeviceClass.BATTERY,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_eup",
    },
    "xvu.m.soc.norm": {
        "name": "VW eUP! Motor Controller Normalized SOC",
        "description": "Motor controller normalized state of charge",
        "device_class": SensorDeviceClass.BATTERY,
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_eup",
    },
    "xvu.m.version": {
        "name": "VW eUP! Module Version",
        "description": "eUP module software version",
        "icon": "mdi:tag-text",
        "category": "vw_eup",
        "entity_category": EntityCategory.DIAGNOSTIC,
    },
    # The e-Up measures no tire pressure: its brake unit reports two indicators
    # per tire, 0-255, and the firmware's tire health is the lower one / 2.55.
    "xvu.v.t.diff": {
        "name": "VW eUP! Tire Diffusion Indicator",
        "description": "Pressure diffusion indicator per tire, 0-255 (255 is healthy)",
        "icon": "mdi:car-tire-alert",
        "state_class": SensorStateClass.MEASUREMENT,
        "category": "vw_eup",
    },
    "xvu.v.t.emgcy": {
        "name": "VW eUP! Tire Emergency Indicator",
        "description": "Tire emergency indicator per tire, 0-255 (255 is healthy)",
        "icon": "mdi:car-tire-alert",
        "state_class": SensorStateClass.MEASUREMENT,
        "category": "vw_eup",
    },
    # SOH Module History Metrics (comma-separated values for 14 modules)
    "xvu.b.hist.soh.mod": {
        "name": "VW eUP! Module SOH",
        "description": "Historical State of Health data for battery modules",
        "icon": "mdi:battery-heart-variant",
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_eup",
        "has_cell_data": True,  # Indicates this contains comma-separated values
    },
    "xvu.b.c.soh": {
        "name": "VW eUP! Battery Cell SOH",
        "description": "State of Health data for individual battery cells",
        "icon": "mdi:battery-heart-variant",
        "state_class": SensorStateClass.MEASUREMENT,
        "unit": PERCENTAGE,
        "category": "vw_eup",
        "has_cell_data": True,  # Indicates this contains comma-separated values
    },
}
