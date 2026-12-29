#!/usr/bin/env python3
"""Regression test for the BMW i3 (xi3) metrics.

Drives the real topic parser, naming service and entities. The plug and the
contactor report more than two states, so as on/off sensors they showed a
connected cable as unplugged and welded contacts as connected.

Run standalone:  python3 scripts/tests/test_bmw_i3.py
Exits non-zero on failure.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.components.binary_sensor import BinarySensorDeviceClass

from custom_components.ovms.config_flow.topic_discovery import detect_vehicle_type
from custom_components.ovms.const import CONF_MQTT_USERNAME, CONF_VEHICLE_ID
from custom_components.ovms.metrics import METRIC_DEFINITIONS
from custom_components.ovms.mqtt.topic_parser import TopicParser
from custom_components.ovms.naming_service import EntityNamingService
from custom_components.ovms.sensor.binary_sensor import OVMSBinarySensor
from custom_components.ovms.sensor.entities import OVMSSensor

_CONFIG = {CONF_VEHICLE_ID: "veh", CONF_MQTT_USERNAME: "u"}


def _entity(metric_path: str, payload: str) -> OVMSBinarySensor | OVMSSensor:
    """Create the entity the integration creates for a metric."""
    topic = "ovms/u/veh/metric/" + metric_path.replace(".", "/")
    parsed = TopicParser(dict(_CONFIG), None).parse_topic(topic, payload)
    name = EntityNamingService(_CONFIG).create_friendly_name(
        parsed["parts"],
        parsed["metric_info"],
        topic,
        parsed["raw_name"],
        parsed["metric_defined"],
    )
    binary = parsed["entity_type"] == "binary_sensor"
    return (OVMSBinarySensor if binary else OVMSSensor)(
        "uid", parsed["name"], topic, payload, {}, {}, friendly_name=name
    )


def main() -> int:
    """Run the checks; return the exit code."""
    print("OVMS BMW i3 regression test")
    print("-" * 55)
    checks = {}

    # Every text vehicle_bmwi3.cpp sets for the plug and the contactor
    texts = {
        "xi3.v.c.chargeplugstatus": (
            "Not connected",
            "Connected",
            "Connected, unlocked",
            "Invalid state",
        ),
        "xi3.v.c.dc.contactorstatus": (
            "open",
            "closed",
            "contacts welded",
            "diagnostics running",
            "invalid",
        ),
    }
    for metric_path, payload, state in (
        *((path, text, text) for path, values in texts.items() for text in values),
        ("xi3.s.age", "125", "2h 5m"),
        ("xi3.v.c.error", "64", 64),
        ("xi3.v.c.dc.inprogress", "yes", True),
        ("xi3.v.c.readytocharge", "yes", True),
        ("xi3.v.e.obdisalive", "no", False),
    ):
        entity = _entity(metric_path, payload)
        value = entity.is_on if hasattr(entity, "is_on") else entity.native_value
        checks[f"{metric_path} {payload!r} reads {state!r}"] = value == state
    checks["ready to charge doesn't read as charging"] = (
        _entity("xi3.v.c.readytocharge", "yes").device_class
        != BinarySensorDeviceClass.BATTERY_CHARGING
    )
    checks["the device's battery is the charge level the car shows"] = (
        _entity("xi3.v.b.soc.actual", "85").device_class is None
    )
    checks["the polling mode, a code, has no statistics"] = (
        _entity("xi3.s.pollermode", "3").state_class is None
    )

    metrics = {
        path: metric
        for path, metric in METRIC_DEFINITIONS.items()
        if path.startswith("xi3.")
    }
    names = {_entity(path, "0").name for path in metrics}
    checks["every metric has its own name"] = len(names) == len(metrics) > 0 and all(
        name.endswith(" (BMW i3)") for name in names
    )
    checks["no metric is expected of another vehicle"] = all(
        metric["category"] == "bmw_i3" for metric in metrics.values()
    )
    checks["xi3 topics identify the BMW i3"] = detect_vehicle_type(
        {"ovms/u/veh/metric/xi3/v/b/range/ecopro"}
    ) == ("bmw_i3", "BMW i3")

    for name, passed in checks.items():
        print(f"  {'PASS' if passed else 'FAIL'}  {name}")
    print("-" * 55)
    print(f"{sum(checks.values())} of {len(checks)} checks passed.")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
