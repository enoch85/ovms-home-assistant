#!/usr/bin/env python3
"""Regression test for the VW e-Golf (xvg) metric definitions.

Drives the real topic parser, naming service, attribute manager and entities:
- xvg entities carry the make/model once, as a suffix, and no two share a name;
- text metrics whose topic holds a binary keyword ("heat", "error") stay text
  sensors, the yes/no steering side is a binary sensor, and a definition's
  entity_type is wiring, not an attribute;
- door locks read the way Home Assistant means them (a locked door reads off);
- the definitions count for this vehicle only, and xvg topics identify it;
- every unit is the firmware's native unit (vehicle_vwegolf*.cpp), lifetime
  counters are numeric TOTALs, not durations;
- nothing that has long-term statistics on main loses them on upgrade: the
  windows keep MEASUREMENT, the unitless insulation values gain no unit, the
  charge countdown stays a DURATION like v.c.duration.*;
- the per-module capacity history (.01 to .27) resolves to one definition
  and is a diagnostic entity.

Run standalone:  python3 scripts/tests/test_vw_egolf.py
Exits non-zero on failure.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    EntityCategory,
    PERCENTAGE,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergyDistance,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)

import custom_components.ovms.sensor.entities as entities_mod

from custom_components.ovms.attribute_manager import AttributeManager
from custom_components.ovms.config_flow.topic_discovery import (
    detect_vehicle_type,
    get_expected_metric_count,
)
from custom_components.ovms.const import (
    DEFAULT_EXPECTED_METRICS,
    METRIC_ENTITY_TYPE_KEY,
    UNIT_AMPERE_HOUR,
)
from custom_components.ovms.metrics import METRIC_DEFINITIONS, get_metric_by_path
from custom_components.ovms.mqtt.topic_parser import TopicParser
from custom_components.ovms.naming_service import EntityNamingService
from custom_components.ovms.sensor.binary_sensor import OVMSBinarySensor
from custom_components.ovms.sensor.entities import OVMSSensor

entities_mod.async_dispatcher_connect = lambda *a, **k: (lambda: None)

_CONFIG = {
    "vehicle_id": "veh",
    "topic_prefix": "ovms",
    "mqtt_username": "u",
    "topic_structure": "{prefix}/{mqtt_username}/{vehicle_id}",
}

# Native units of the firmware's metric declarations (MyMetrics.Init* /
# ObdMetric in vehicle_vwegolf.cpp, _bat_ctrl.cpp and _obd.cpp).
_FIRMWARE_UNITS = {
    "xvg.v.d.window.fl": PERCENTAGE,
    "xvg.v.c.bcu.remaining": UnitOfTime.MINUTES,
    "xvg.c.ac.u1": UnitOfElectricPotential.VOLT,
    "xvg.c.ac.u2": UnitOfElectricPotential.VOLT,
    "xvg.c.ac.i1": UnitOfElectricCurrent.AMPERE,
    "xvg.c.ac.i2": UnitOfElectricCurrent.AMPERE,
    "xvg.c.ac.p": UnitOfPower.KILO_WATT,
    "xvg.c.temp.socket.ac": UnitOfTemperature.CELSIUS,
    "xvg.c.temp.socket.dc": UnitOfTemperature.CELSIUS,
    "xvg.b.soh.vw": PERCENTAGE,
    "xvg.b.soh.precise": PERCENTAGE,
    "xvg.b.c.cap": UNIT_AMPERE_HOUR,
    "xvg.b.c.soh": PERCENTAGE,
    "xvg.b.consumption.avg": UnitOfEnergyDistance.KILO_WATT_HOUR_PER_100_KM,
    "xvg.b.energy.share.regen": PERCENTAGE,
    "xvg.b.time.charged.ac": UnitOfTime.HOURS,
    "xvg.b.time.charged.dc": UnitOfTime.HOURS,
    "xvg.b.time.parked": UnitOfTime.DAYS,
    "xvg.b.time.parked.full.share": PERCENTAGE,
    "xvg.b.time.parked.cold": UnitOfTime.DAYS,
    "xvg.b.time.parked.state": UnitOfTime.DAYS,
    "xvg.b.cell.delta": UnitOfElectricPotential.VOLT,
    "xvg.b.hist.cap.mod": UNIT_AMPERE_HOUR,
    "xvg.b.hist.soh.mod": PERCENTAGE,
    "xvg.b.hist.cap.min": UNIT_AMPERE_HOUR,
    "xvg.b.limit.charge": UnitOfElectricCurrent.AMPERE,
    "xvg.b.limit.discharge.pred": UnitOfElectricCurrent.AMPERE,
}

_LIFETIME_COUNTERS = (
    "xvg.b.cycles",
    "xvg.b.time.charged.ac",
    "xvg.b.time.charged.dc",
    "xvg.b.contactor.hv",
    "xvg.b.contactor.ccs",
    "xvg.b.time.parked",
    "xvg.b.time.parked.full",
    "xvg.b.time.parked.empty",
    "xvg.b.time.parked.cold",
    "xvg.b.time.parked.hot",
)


def _topic(metric_path):
    return "ovms/u/veh/metric/" + metric_path.replace(".", "/")


def _check(name, cond, results):
    results.append(cond)
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")


def _entity(parser, naming, metric_path, payload):
    """Create the entity the integration would create for one topic."""
    topic = _topic(metric_path)
    parsed = parser.parse_topic(topic, payload)
    name = naming.create_friendly_name(
        parsed["parts"],
        parsed["metric_info"],
        topic,
        parsed["raw_name"],
        parsed["metric_defined"],
    )
    attributes = AttributeManager({}).prepare_attributes(
        topic,
        parsed["attributes"]["category"],
        parsed["parts"],
        parsed["metric_info"],
    )
    if parsed["entity_type"] == "binary_sensor":
        entity = OVMSBinarySensor(
            "uid", parsed["name"], topic, payload, {}, attributes, None, name
        )
    else:
        entity = OVMSSensor(
            "uid", parsed["name"], topic, payload, {}, attributes, name, None
        )
    return parsed["entity_type"], name, entity


def main():
    print("OVMS VW e-Golf regression test")
    print("-" * 55)
    results = []
    parser = TopicParser(dict(_CONFIG), None)
    naming = EntityNamingService(_CONFIG)
    xvg = {k: v for k, v in METRIC_DEFINITIONS.items() if k.startswith("xvg.")}

    for metric_path, name in (
        ("xvg.v.env.climate.state", "Climate State (VW e-Golf)"),
        ("xvg.b.hist.cap.mod.07", "Module Capacity History 07 (VW e-Golf)"),
        ("xvg.v.new.thing", "V New Thing (VW e-Golf)"),  # no definition
    ):
        _, got, _ = _entity(parser, naming, metric_path, "1")
        _check(f"{metric_path} is named {got!r}", got == name, results)

    names = [_entity(parser, naming, path, "1")[1] for path in xvg]
    _check(
        f"the {len(xvg)} definitions have {len(xvg)} different names",
        len(set(names)) == len(xvg),
        results,
    )

    for metric_path, payload in (
        ("xvg.v.env.climate.heaterstate", "running"),
        ("xvg.v.env.climate.heaters", "front window"),
        ("xvg.v.c.plug.lockerror", "auto-lock error"),
        ("xvg.v.c.plug.lock", "locked"),
    ):
        entity_type, _, entity = _entity(parser, naming, metric_path, payload)
        _check(
            f"{metric_path} {payload!r} is a text sensor",
            entity_type == "sensor" and entity.native_value == payload,
            results,
        )
        _check(
            f"{metric_path} has no {METRIC_ENTITY_TYPE_KEY} attribute",
            METRIC_ENTITY_TYPE_KEY not in entity.extra_state_attributes,
            results,
        )

    for metric_path, payload, device_class, is_on in (
        ("xvg.v.d.lock.fl", "yes", BinarySensorDeviceClass.LOCK, False),
        ("xvg.v.d.lock.rr", "no", BinarySensorDeviceClass.LOCK, True),
        ("xvg.v.env.heated_front_window", "yes", BinarySensorDeviceClass.POWER, True),
        ("xvg.v.e.sidelights", "no", BinarySensorDeviceClass.LIGHT, False),
        ("xvg.v.rhd", "yes", None, True),
    ):
        entity_type, _, entity = _entity(parser, naming, metric_path, payload)
        _check(
            f"{metric_path} {payload!r} is a {device_class} binary sensor "
            f"reading {is_on}",
            entity_type == "binary_sensor"
            and entity.device_class == device_class
            and entity.is_on is is_on,
            results,
        )

    # entity_type only pins a platform where a definition asks for it: a
    # defined metric that relies on its topic keyword is still on/off.
    _check(
        "xnl.v.b.heaterpresent is still a binary sensor",
        parser.parse_topic(_topic("xnl.v.b.heaterpresent"), "yes")["entity_type"]
        == "binary_sensor",
        results,
    )

    _, _, socket = _entity(parser, naming, "xvg.c.temp.socket.ac", "21")
    _check(
        "AC socket temperature is 21 °C, not a state of charge",
        socket.native_value == 21
        and socket.device_class == SensorDeviceClass.TEMPERATURE
        and socket.native_unit_of_measurement == UnitOfTemperature.CELSIUS,
        results,
    )

    _check(
        "xvg topics identify the VW e-Golf",
        detect_vehicle_type({"ovms/u/veh/metric/xvg/v/state"})
        == ("vw_egolf", "VW e-Golf"),
        results,
    )
    _check(
        "other vehicles' expected metric count is unchanged",
        get_expected_metric_count("generic") == DEFAULT_EXPECTED_METRICS,
        results,
    )
    _check(
        f"VW e-Golf expects its {len(xvg)} definitions on top",
        get_expected_metric_count("vw_egolf") == DEFAULT_EXPECTED_METRICS + len(xvg),
        results,
    )
    _check(
        "every xvg definition is filed under vw_egolf",
        all(v.get("category") == "vw_egolf" for v in xvg.values()),
        results,
    )

    for metric_path, unit in _FIRMWARE_UNITS.items():
        got = METRIC_DEFINITIONS.get(metric_path, {}).get("unit")
        _check(f"{metric_path} unit is the firmware's {unit}", got == unit, results)

    for metric_path in _LIFETIME_COUNTERS:
        definition = METRIC_DEFINITIONS.get(metric_path, {})
        _check(
            f"{metric_path} is a numeric TOTAL without DURATION",
            definition.get("state_class") == SensorStateClass.TOTAL
            and definition.get("device_class") is None,
            results,
        )

    for side in ("fl", "fr", "rl", "rr"):
        definition = METRIC_DEFINITIONS[f"xvg.v.d.window.{side}"]
        _check(
            f"window {side} keeps the MEASUREMENT state class",
            definition.get("state_class") == SensorStateClass.MEASUREMENT,
            results,
        )
    for part in ("sys.pos", "sys.neg", "bat.pos", "bat.neg", "min"):
        definition = METRIC_DEFINITIONS[f"xvg.b.insulation.{part}"]
        _check(
            f"insulation {part} stays unitless (the firmware publishes none)",
            "unit" not in definition
            and definition.get("state_class") == SensorStateClass.MEASUREMENT,
            results,
        )
    # Same typing and display as the other countdowns (v.c.duration.*).
    _, _, remaining = _entity(parser, naming, "xvg.v.c.bcu.remaining", "125")
    _, _, duration_full = _entity(parser, naming, "v.c.duration.full", "125")
    _check(
        "charge time remaining is a DURATION like v.c.duration.full",
        METRIC_DEFINITIONS["xvg.v.c.bcu.remaining"].get("device_class")
        == SensorDeviceClass.DURATION
        and remaining.native_value == duration_full.native_value
        and remaining.native_unit_of_measurement
        == duration_full.native_unit_of_measurement,
        results,
    )

    _check(
        "module history .27 resolves to the module history definition",
        get_metric_by_path("xvg.b.hist.soh.mod.27")
        is METRIC_DEFINITIONS["xvg.b.hist.soh.mod"],
        results,
    )
    _, _, history = _entity(parser, naming, "xvg.b.hist.cap.mod.01", "79.0,78.2,77.5")
    _check(
        "module history keeps every quarter as attributes",
        history.extra_state_attributes.get("count") == 3
        and history.native_unit_of_measurement == UNIT_AMPERE_HOUR,
        results,
    )
    _check(
        "module history is a diagnostic entity",
        history.entity_category == EntityCategory.DIAGNOSTIC,
        results,
    )

    print("-" * 55)
    if all(results):
        print(f"All {len(results)} checks passed.")
        return 0
    print(f"{results.count(False)} of {len(results)} checks FAILED.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
