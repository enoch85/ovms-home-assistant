#!/usr/bin/env python3
"""Regression test for topic -> platform classification heuristics.

Two heuristics in ``TopicParser`` historically used loose substring matches
that misclassified metrics whose topic merely *contained* a keyword:

- ``_should_be_binary_sensor`` matched binary keywords like "cool"/"fan", so a
  numeric "cooling pump SPEED" (a percentage) became an on/off binary sensor.
- ``_is_gps_metric_topic`` matched coordinate keywords like "lat" as a
  substring, so "isolation" (contains "lat") was treated as a GPS coordinate
  and lost its unit/icon.

Both now defer to the explicit metric definition / exact coordinate matching.
This test pins that behaviour while proving real binary and GPS metrics still
classify correctly.

Run standalone:  python3 scripts/tests/test_topic_classification.py
Exits non-zero on failure.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.components.binary_sensor import BinarySensorDeviceClass

from custom_components.ovms.const import STATUS_OFFLINE_PAYLOAD, STATUS_ONLINE_PAYLOAD
from custom_components.ovms.mqtt.topic_parser import TopicParser
from custom_components.ovms.sensor.binary_sensor import OVMSBinarySensor

_CONFIG = {
    "vehicle_id": "veh",
    "topic_prefix": "ovms",
    "mqtt_username": "u",
    "topic_structure": "{prefix}/{mqtt_username}/{vehicle_id}",
}


def _parts(metric_path):
    return ["metric"] + metric_path.split(".")


def _topic(metric_path):
    return "ovms/u/veh/metric/" + metric_path.replace(".", "/")


def _check(name, cond, results):
    results.append(cond)
    print(f"  {'PASS' if cond else 'FAIL'}  {name}")


def main():
    print("OVMS topic-classification regression test")
    print("-" * 55)
    results = []
    tp = TopicParser(dict(_CONFIG), None)

    # Numeric sensors whose topic contains a binary/coordinate keyword must NOT
    # be misclassified - they carry an explicit unit/state_class.
    for mp in (
        "xse.cepc.cooling.pump.rpm",
        "xse.cepc.cooling.fan.rpm",
        "xse.mybms.isolation",
    ):
        _check(
            f"{mp} is not a binary sensor",
            not tp._should_be_binary_sensor(_parts(mp), mp),
            results,
        )
        _check(
            f"{mp} is not a GPS/coordinate topic",
            not tp._is_gps_metric_topic(_parts(mp), mp.split(".")[-1], _topic(mp)),
            results,
        )

    # Genuine binary metrics must stay binary.
    for mp in ("xse.v.c.active", "xse.cepc.battery.heater.on"):
        _check(
            f"{mp} is still a binary sensor",
            tp._should_be_binary_sensor(_parts(mp), mp),
            results,
        )

    # Genuine coordinate metrics must stay GPS.
    _check(
        "v.p.latitude is still a GPS/coordinate topic",
        tp._is_gps_metric_topic(
            _parts("v.p.latitude"), "latitude", _topic("v.p.latitude")
        ),
        results,
    )

    # A topic naming both a door and a lock is a lock, and a lock reads the way
    # Home Assistant means it: off is locked (issue #276). The Kia Niro / Kona
    # per-door locks have no definition, so they come through the patterns.
    for metric_path, device_class, locked_is_on in (
        ("xkn.v.door.lock.front.left", BinarySensorDeviceClass.LOCK, False),
        ("xkn.v.door.lock.rear.right", BinarySensorDeviceClass.LOCK, False),
        ("v.e.locked", BinarySensorDeviceClass.LOCK, False),  # defined, unchanged
        ("v.d.fl", BinarySensorDeviceClass.DOOR, True),  # a door is still a door
    ):
        parsed = tp.parse_topic(_topic(metric_path), "yes")
        sensor = OVMSBinarySensor(
            "uid",
            parsed["name"],
            _topic(metric_path),
            "yes",  # OvmsMetricBool::AsString - true, i.e. locked or open
            {},
            dict(parsed.get("attributes") or {}),
        )
        _check(
            f"{metric_path} is a {device_class} reading {locked_is_on}",
            sensor.device_class == device_class and sensor.is_on is locked_is_on,
            results,
        )

    # Alert vectors hold one level per tire or cell (0 normal, 1 warning,
    # 2 alert), published as "0,0,0,1": they read on when any element is set,
    # also past MAX_STATE_LENGTH (192 cells on an Ioniq 5).
    for metric_path, payload, is_on in (
        ("v.t.alert", "0,0,0,0", False),
        ("v.t.alert", "0,0,0,1", True),
        ("v.t.alert", "2,0,0,0", True),
        ("v.b.c.voltage.alert", ",".join(["0"] * 191 + ["2"]), True),
    ):
        parsed = tp.parse_topic(_topic(metric_path), payload)
        sensor = OVMSBinarySensor(
            "uid", parsed["name"], _topic(metric_path), payload, {}, {}
        )
        _check(
            f"{metric_path} {payload[-7:]!r} is a binary sensor reading {is_on}",
            parsed["entity_type"] == "binary_sensor" and sensor.is_on is is_on,
            results,
        )

    # The integration's own status topic reads on while it is connected.
    for payload, is_on in (
        (STATUS_ONLINE_PAYLOAD, True),
        (STATUS_OFFLINE_PAYLOAD, False),
    ):
        parsed = tp.parse_topic("ovms/u/veh/status", payload)
        sensor = OVMSBinarySensor(
            "uid", parsed["name"], "ovms/u/veh/status", payload, {}, {}
        )
        _check(f"status {payload!r} reads {is_on}", sensor.is_on is is_on, results)

    # A vehicle metric named "status" is not that topic: this one is a code. So
    # are an error code, a time and a text with a word of an on/off sensor or a
    # switch in the topic.
    for metric_path, payload in (
        ("xrt.v.b.status", "3"),
        ("xmg.v.bat.error", "7"),
        ("xnl.v.c.quick", "83"),
        ("xnl.v.c.lock.switch", "auto"),
    ):
        parsed = tp.parse_topic(_topic(metric_path), payload)
        _check(f"{metric_path} is a sensor", parsed["entity_type"] == "sensor", results)

    print("-" * 55)
    if all(results):
        print(f"All {len(results)} checks passed.")
        return 0
    print(f"{results.count(False)} of {len(results)} checks FAILED.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
