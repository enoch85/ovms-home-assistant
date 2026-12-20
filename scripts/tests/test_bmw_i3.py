#!/usr/bin/env python3
"""Regression test for the BMW i3 (xi3) metric definitions.

Exercises vehicle discovery, entity naming, i3-specific metric counts, and
representative metric metadata against the real integration code.

Run standalone: python3 scripts/tests/test_bmw_i3.py
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfEnergyDistance, UnitOfTime

from custom_components.ovms.config_flow.topic_discovery import (
    detect_vehicle_type,
    get_expected_metric_count,
)
from custom_components.ovms.const import DEFAULT_EXPECTED_METRICS
from custom_components.ovms.metrics import METRIC_DEFINITIONS
from custom_components.ovms.mqtt.topic_parser import TopicParser
from custom_components.ovms.naming_service import EntityNamingService
from custom_components.ovms.sensor.binary_sensor import OVMSBinarySensor

_CONFIG = {
    "vehicle_id": "veh",
    "topic_prefix": "ovms",
    "mqtt_username": "u",
    "topic_structure": "{prefix}/{mqtt_username}/{vehicle_id}",
}


def _topic(metric_path):
    return "ovms/u/veh/metric/" + metric_path.replace(".", "/")


def _check(name, condition, results):
    results.append(condition)
    print(f"  {'PASS' if condition else 'FAIL'}  {name}")


def main():
    print("OVMS BMW i3 regression test")
    print("-" * 55)
    results = []
    parser = TopicParser(dict(_CONFIG), None)
    naming = EntityNamingService(_CONFIG)

    detected = detect_vehicle_type({_topic("xi3.v.b.range.ecopro")})
    _check("xi3 topics detect BMW i3", detected == ("bmw_i3", "BMW i3"), results)

    for metric_path in (
        "xi3.v.b.range.bc",
        "xi3.v.b.range.comfort",
        "xi3.v.b.range.ecopro",
        "xi3.v.b.range.ecoproplus",
        "xi3.v.p.wheel1_speed",
        "xi3.v.p.wheel2_speed",
        "xi3.v.p.wheel3_speed",
        "xi3.v.p.wheel4_speed",
        "xi3.v.p.wheel_speed",
    ):
        parsed = parser.parse_topic(_topic(metric_path), "1")
        friendly_name = naming.create_friendly_name(
            parsed["parts"],
            parsed["metric_info"],
            _topic(metric_path),
            parsed["raw_name"],
            parsed["metric_defined"],
        )
        _check(
            f"{metric_path} gets a distinct named entity ({friendly_name})",
            parsed["metric_defined"] and "BMW i3" in friendly_name,
            results,
        )

    for metric_path, payload, device_class, is_on in (
        (
            "xi3.v.c.dc.inprogress",
            "no",
            BinarySensorDeviceClass.BATTERY_CHARGING,
            False,
        ),
        ("xi3.v.c.dc.plugconnected", "yes", BinarySensorDeviceClass.CONNECTIVITY, True),
        ("xi3.v.d.chargeport.dc", "no", BinarySensorDeviceClass.DOOR, False),
        ("xi3.v.e.obdtraffic", "yes", BinarySensorDeviceClass.CONNECTIVITY, True),
        ("xi3.v.e.obdisalive", "no", BinarySensorDeviceClass.POWER, False),
    ):
        parsed = parser.parse_topic(_topic(metric_path), payload)
        sensor = OVMSBinarySensor(
            "uid", parsed["name"], _topic(metric_path), payload, {}, {}
        )
        _check(
            f"{metric_path} {payload!r} is a {device_class} binary sensor reading {is_on}",
            parsed["entity_type"] == "binary_sensor"
            and sensor.device_class == device_class
            and sensor.is_on is is_on,
            results,
        )

    i3_count = sum(1 for path in METRIC_DEFINITIONS if path.startswith("xi3."))
    _check(
        "other vehicles' expected metric count is unchanged",
        get_expected_metric_count("generic") == DEFAULT_EXPECTED_METRICS,
        results,
    )
    _check(
        f"BMW i3 expects its {i3_count} definitions on top of common metrics",
        i3_count > 0
        and get_expected_metric_count("bmw_i3") == DEFAULT_EXPECTED_METRICS + i3_count,
        results,
    )

    for metric_path, key, expected in (
        ("xi3.v.p.tripconsumption", "device_class", SensorDeviceClass.ENERGY_DISTANCE),
        ("xi3.v.p.tripconsumption", "unit", UnitOfEnergyDistance.WATT_HOUR_PER_KM),
        ("xi3.v.p.tripconsumption", "state_class", SensorStateClass.MEASUREMENT),
        ("xi3.v.c.pilotsignal", "device_class", SensorDeviceClass.CURRENT),
        ("xi3.v.c.pilotsignal", "state_class", SensorStateClass.MEASUREMENT),
        ("xi3.v.c.pilotsignal", "unit", "A"),
        ("xi3.v.c.pilotsignal", "name", "BMW i3 Charge Pilot Current"),
        ("xi3.v.b.p.ocv.avg", "suggested_display_precision", 4),
        ("xi3.v.b.p.ocv.max", "suggested_display_precision", 4),
        ("xi3.v.b.p.ocv.min", "suggested_display_precision", 4),
        ("xi3.s.age", "unit", UnitOfTime.MINUTES),
        ("xi3.v.b.range.ecopro", "unit", "km"),
        ("xi3.v.p.wheel_speed", "unit", "km/h"),
    ):
        actual = METRIC_DEFINITIONS.get(metric_path, {}).get(key)
        _check(f"{metric_path} {key} is {expected}", actual == expected, results)

    print("-" * 55)
    if all(results):
        print(f"All {len(results)} checks passed.")
        return 0
    print(f"{results.count(False)} of {len(results)} checks FAILED.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
