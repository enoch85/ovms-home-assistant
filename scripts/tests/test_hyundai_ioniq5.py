#!/usr/bin/env python3
"""Regression test for the Ioniq 5 / EV6 (xiq) vehicle support.

Run standalone:  python3 scripts/tests/test_hyundai_ioniq5.py
Exits non-zero on failure.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass

from custom_components.ovms.const import (
    CATEGORY_HYUNDAI_IONIQ5,
    VEHICLE_TOPIC_PREFIXES,
)
from custom_components.ovms.metrics import (
    METRIC_DEFINITIONS,
    get_metric_by_path,
)
from custom_components.ovms.metrics.utils import determine_category_from_topic
from custom_components.ovms.metrics.vehicles import (
    HYUNDAI_IONIQ5_METRICS,
    VEHICLE_TYPE_NAMES,
    VEHICLE_TYPE_PREFIXES,
)
from custom_components.ovms.metrics.vehicles.hyundai_ioniq5 import (
    VEHICLE_NAME,
    VEHICLE_TYPE,
)
from custom_components.ovms.mqtt.topic_parser import TopicParser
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
    tp = TopicParser(dict(_CONFIG), None)

    _check(
        "xiq prefix maps to the Ioniq 5 / EV6 type",
        VEHICLE_TYPE_PREFIXES["xiq."] == VEHICLE_TYPE == "hyundai_ioniq5",
        results,
    )
    _check(
        "vehicle label matches the canonical const label",
        VEHICLE_NAME == VEHICLE_TOPIC_PREFIXES["xiq"] == "Ioniq 5 / EV6",
        results,
    )
    _check(
        "vehicle type maps to the canonical label",
        VEHICLE_TYPE_NAMES[VEHICLE_TYPE] == VEHICLE_NAME,
        results,
    )
    _check(
        "all xiq definitions are merged into the master dictionary",
        all(METRIC_DEFINITIONS.get(k) is v for k, v in HYUNDAI_IONIQ5_METRICS.items()),
        results,
    )
    _check(
        "xiq topics are categorized as Ioniq 5 / EV6",
        determine_category_from_topic(["metric", "xiq", "b", "bms", "soc"])
        == CATEGORY_HYUNDAI_IONIQ5,
        results,
    )

    # Firmware declares the cell deterioration minimum as percent but scales it
    # inconsistently, so it must stay unitless and clearly named as raw.
    det = get_metric_by_path("xiq.v.b.c.det.min")
    _check(
        "cell deterioration minimum drops the misleading percent unit",
        det is not None
        and "unit" not in det
        and "raw" in det["name"].lower()
        and det["state_class"] == SensorStateClass.MEASUREMENT,
        results,
    )

    # Cell number/index metrics are measurements without a unit.
    for metric_path in (
        "xiq.v.b.c.voltage.max.no",
        "xiq.v.b.c.voltage.min.no",
        "xiq.v.b.c.det.max.no",
        "xiq.v.b.c.det.min.no",
    ):
        info = get_metric_by_path(metric_path)
        _check(
            f"{metric_path} is a unitless measurement",
            info is not None
            and "unit" not in info
            and info["state_class"] == SensorStateClass.MEASUREMENT,
            results,
        )

    charge_speed = get_metric_by_path("xiq.c.speed")
    _check(
        "charge speed estimate is a speed sensor that says it is not road speed",
        charge_speed is not None
        and charge_speed["device_class"] == SensorDeviceClass.SPEED
        and charge_speed["unit"] == "km/h"
        and "not road speed" in charge_speed["description"].lower(),
        results,
    )

    # Locks use the HA convention: off is locked. Seat belts read on when the
    # belt is not fastened.
    for metric_path, device_class, is_on in (
        ("xiq.v.d.l.fl", BinarySensorDeviceClass.LOCK, False),
        ("xiq.v.sb.driver", BinarySensorDeviceClass.SAFETY, False),
    ):
        parsed = tp.parse_topic(_topic(metric_path), "yes")
        sensor = OVMSBinarySensor(
            "uid",
            parsed["name"],
            _topic(metric_path),
            "yes",
            {},
            dict(parsed.get("attributes") or {}),
        )
        _check(
            f"{metric_path} is a {device_class} reading {is_on} for a true payload",
            sensor.device_class == device_class and sensor.is_on is is_on,
            results,
        )
        _check(
            f"{metric_path} is discovered as a binary sensor",
            parsed["entity_type"] == "binary_sensor",
            results,
        )

    # Numeric and text xiq metrics must stay sensors.
    for metric_path, entity_type in (
        ("xiq.e.trip", "sensor"),
        ("xiq.v.trip.consumption", "sensor"),
        ("xiq.m.version", "sensor"),
    ):
        parsed = tp.parse_topic(_topic(metric_path), "12")
        _check(
            f"{metric_path} is discovered as a {entity_type}",
            parsed["entity_type"] == entity_type,
            results,
        )

    version = get_metric_by_path("xiq.m.version")
    _check(
        "module version is a diagnostic, not a vehicle metric",
        version is not None and version.get("entity_category") == "diagnostic",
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
