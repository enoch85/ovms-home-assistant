#!/usr/bin/env python3
"""Regression test: only battery levels are batteries, and their icons follow the state.

Home Assistant's device page shows the first sensor of device class battery
as the device's battery, so Battery Health (v.b.soh) showed there as the
battery level. A health, a limit or the Leaf's Hx is no battery level.

A fixed icon also hides the icon Home Assistant derives from the state: the
battery level (mdi:battery-60 ...) and the charging state (mdi:battery when a
battery_charging binary sensor is off). Charging Status always showed charging.

Run standalone:  python3 scripts/tests/test_battery_device_class.py
Exits non-zero on failure.
"""

import asyncio
import logging
import os
import re
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
logging.disable(logging.CRITICAL)

from custom_components.ovms.attribute_manager import AttributeManager
from custom_components.ovms.metrics import METRIC_DEFINITIONS
from custom_components.ovms.metrics.patterns import TOPIC_PATTERNS
from custom_components.ovms.mqtt.entity_registry import EntityRegistry
from custom_components.ovms.mqtt.topic_parser import TopicParser
from custom_components.ovms.sensor.binary_sensor import OVMSBinarySensor
from custom_components.ovms.sensor.entities import OVMSSensor

CONFIG = {
    "topic_prefix": "ovms",
    "mqtt_username": "u",
    "vehicle_id": "car",
    "topic_structure": "{prefix}/{mqtt_username}/{vehicle_id}",
}
DEFINITIONS = {**METRIC_DEFINITIONS, **TOPIC_PATTERNS}


def _topic(metric):
    return "ovms/u/car/metric/" + metric.replace(".", "/")


def _sensor(metric, payload):
    parsed = TopicParser(CONFIG, EntityRegistry()).parse_topic(_topic(metric), payload)
    attributes = AttributeManager(CONFIG).prepare_attributes(
        _topic(metric), "x", parsed["parts"], parsed["metric_info"]
    )
    return OVMSSensor("uid", parsed["name"], _topic(metric), payload, {}, attributes)


def _check(name, got, want, results):
    ok = got == want
    results.append(ok)
    print(
        f"  {'PASS' if ok else 'FAIL'}  {name}: {got!r}"
        + ("" if ok else f" != {want!r}")
    )


async def main():
    print("OVMS battery device class and icon regression test")
    print("-" * 55)
    results = []

    def _with(device_class, icon=None):
        return sorted(
            k
            for k, d in DEFINITIONS.items()
            if d.get("device_class") == device_class
            and (icon is None or d.get("icon") == icon)
        )

    _check(
        "no health, limit or Hx is a battery",
        [k for k in _with("battery") if re.search(r"soh|limit|\.hx$", k)],
        [],
        results,
    )
    _check(
        "no battery has a fixed mdi:battery",
        _with("battery", "mdi:battery"),
        [],
        results,
    )
    _check(
        "no battery_charging has a fixed mdi:battery-charging",
        _with("battery_charging", "mdi:battery-charging"),
        [],
        results,
    )

    soc = _sensor("v.b.soc", "80")
    _check(
        "v.b.soc: a battery with the state's icon and battery_level",
        (soc.device_class, soc.icon, soc.extra_state_attributes.get("battery_level")),
        ("battery", None, "high"),
        results,
    )
    soh = _sensor("v.b.soh", "93")
    _check(
        "v.b.soh: no battery",
        (soh.device_class, soh.icon, soh.native_unit_of_measurement),
        (None, "mdi:battery-heart", "%"),
        results,
    )
    charging = OVMSBinarySensor("uid", "x", _topic("v.c.charging"), "no", {}, {})
    _check(
        "v.c.charging: battery_charging with the state's icon",
        (charging.device_class, charging.icon, charging.is_on),
        ("battery_charging", None, False),
        results,
    )

    # Stored, they would stay for good: SOH's battery_level, and the fixed icon
    # Home Assistant writes into the state, which would hide the battery level
    for sensor, key, value in (
        (soh, "battery_level", "high"),
        (soc, "icon", "mdi:battery"),
    ):

        async def _stored(key=key, value=value):
            return type("State", (), {"attributes": {key: value}})()

        sensor.async_get_last_state = _stored
        await sensor.async_added_to_hass()
        _check(
            f"a stored {key} is not restored",
            key in sensor.extra_state_attributes,
            False,
            results,
        )

    print("-" * 55)
    if all(results):
        print(f"All {len(results)} checks passed.")
        return 0
    print(f"{results.count(False)} of {len(results)} checks FAILED.")
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
