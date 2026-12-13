#!/usr/bin/env python3
"""Regression test for the Ioniq 5 / EV6 (xiq) metric definitions.

Drives the real topic parser, naming service and binary sensor:
- xiq entities carry the make/model once, as a suffix, defined or not;
- the firmware's bools are binary sensors that read the way Home Assistant
  means them (a locked door reads off, a fastened belt reads safe);
- the definitions count for this vehicle only, not for every vehicle;
- the trip energy counters, which the module resets after a charge, are
  TOTAL_INCREASING, the trip distance keeps one decimal like every other trip,
  and det.min keeps the firmware's % (vehicle_hyundai_ioniq5.cpp).

Run standalone:  python3 scripts/tests/test_hyundai_ioniq5.py
Exits non-zero on failure.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorStateClass
from homeassistant.const import PERCENTAGE

from custom_components.ovms.config_flow.topic_discovery import (
    get_expected_metric_count,
)
from custom_components.ovms.const import (
    DEFAULT_EXPECTED_METRICS,
    TRIP_DISTANCE_DISPLAY_PRECISION,
)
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


def _check(name, cond, results):
    results.append(cond)
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")


def main():
    print("OVMS Ioniq 5 / EV6 regression test")
    print("-" * 55)
    results = []
    parser = TopicParser(dict(_CONFIG), None)
    naming = EntityNamingService(_CONFIG)

    for metric_path, name in (
        ("xiq.v.b.c.voltage.max", "Maximum Cell Voltage (Ioniq 5 / EV6)"),
        ("xiq.obc.mode", "Obc Mode (Ioniq 5 / EV6)"),  # no definition
    ):
        parsed = parser.parse_topic(_topic(metric_path), "1")
        got = naming.create_friendly_name(
            parsed["parts"],
            parsed["metric_info"],
            _topic(metric_path),
            parsed["raw_name"],
            parsed["metric_defined"],
        )
        _check(f"{metric_path} is named {got!r}", got == name, results)

    for metric_path, device_class, is_on in (
        ("xiq.e.rear.defogger", BinarySensorDeviceClass.POWER, True),
        ("xiq.v.d.l.fl", BinarySensorDeviceClass.LOCK, False),
        ("xiq.v.sb.driver", BinarySensorDeviceClass.SAFETY, False),
    ):
        parsed = parser.parse_topic(_topic(metric_path), "yes")
        sensor = OVMSBinarySensor(
            "uid", parsed["name"], _topic(metric_path), "yes", {}, {}
        )
        _check(
            f"{metric_path} 'yes' is a {device_class} binary sensor reading {is_on}",
            parsed["entity_type"] == "binary_sensor"
            and sensor.device_class == device_class
            and sensor.is_on is is_on,
            results,
        )

    xiq_count = sum(1 for path in METRIC_DEFINITIONS if path.startswith("xiq."))
    _check(
        "other vehicles' expected metric count is unchanged",
        get_expected_metric_count("generic") == DEFAULT_EXPECTED_METRICS,
        results,
    )
    _check(
        f"Ioniq 5 / EV6 expects its {xiq_count} definitions on top",
        xiq_count > 0
        and get_expected_metric_count("hyundai_ioniq5")
        == DEFAULT_EXPECTED_METRICS + xiq_count,
        results,
    )

    for metric_path, key, value in (
        ("xiq.e.trip.energy.used", "state_class", SensorStateClass.TOTAL_INCREASING),
        (
            "xiq.e.trip.energy.recuperated",
            "state_class",
            SensorStateClass.TOTAL_INCREASING,
        ),
        ("xiq.v.b.c.det.min", "unit", PERCENTAGE),
        (
            "xiq.e.trip",
            "suggested_display_precision",
            TRIP_DISTANCE_DISPLAY_PRECISION,
        ),
    ):
        got = METRIC_DEFINITIONS.get(metric_path, {}).get(key)
        _check(f"{metric_path} {key} is {value}", got == value, results)

    print("-" * 55)
    if all(results):
        print(f"All {len(results)} checks passed.")
        return 0
    print(f"{results.count(False)} of {len(results)} checks FAILED.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
