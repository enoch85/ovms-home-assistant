#!/usr/bin/env python3
"""Regression test for the VW e-Golf (xvg) metrics.

Drives the real topic parser, naming service and entities. Without them, the
text of the charge port lock was read as an unlocked lock, and many entities
had the same name.

Run standalone:  python3 scripts/tests/test_vw_egolf.py
Exits non-zero on failure.
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass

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
    print("OVMS VW e-Golf regression test")
    print("-" * 55)
    checks = {}

    for metric_path, payload, name, state in (
        ("xvg.v.env.climate.heaterstate", "running", "Heater State", "running"),
        ("xvg.v.c.plug.lock", "no data", "Charge Port Lock", "no data"),
        ("xvg.v.c.plug.lockerror", "no error", "Charge Port Lock Error", "no error"),
        ("xvg.v.c.bcu.remaining", "125", "Charge Time Remaining", "2h 5m"),
        ("xvg.b.variant", "300", "B Variant", 300),  # no definition
        # On/off; a lock that is on is unlocked
        ("xvg.v.d.lock.fl", "yes", "Front Left Door Lock", False),
        ("xvg.v.d.lock.fr", "yes", "Front Right Door Lock", False),
        ("xvg.v.d.lock.rl", "yes", "Rear Left Door Lock", False),
        ("xvg.v.d.lock.rr", "yes", "Rear Right Door Lock", False),
        ("xvg.v.e.sidelights", "yes", "Side Lights", True),
    ):
        entity = _entity(metric_path, payload)
        value = entity.is_on if hasattr(entity, "is_on") else entity.native_value
        checks[f"{metric_path} {payload!r}: {name} reads {state!r}"] = (
            entity.name == f"{name} (VW e-Golf)" and value == state
        )
    checks["the Leaf's heater present stays on/off"] = isinstance(
        _entity("xnl.v.b.heaterpresent", "yes"), OVMSBinarySensor
    )
    for metric_path in (
        *(f"xvg.v.d.window.{side}" for side in ("fl", "fr", "rl", "rr")),
        "xvg.b.insulation.min",
    ):
        entity = _entity(metric_path, "0")
        checks[f"{metric_path} has statistics"] = (
            entity.state_class == SensorStateClass.MEASUREMENT
        )
    checks["the insulation resistance has no unit, like the module's"] = (
        entity.native_unit_of_measurement is None
    )
    for metric_path in ("xvg.c.temp.socket.ac", "xvg.c.temp.socket.dc"):
        checks[f"{metric_path} is a temperature"] = (
            _entity(metric_path, "21").device_class == SensorDeviceClass.TEMPERATURE
        )
    checks["xvg topics identify the VW e-Golf"] = detect_vehicle_type(
        {"ovms/u/veh/metric/xvg/v/state"}
    ) == ("vw_egolf", "VW e-Golf")
    checks["no metric is expected of another vehicle"] = all(
        metric["category"] == "vw_egolf"
        for metric_path, metric in METRIC_DEFINITIONS.items()
        if metric_path.startswith("xvg.")
    )

    for name, passed in checks.items():
        print(f"  {'PASS' if passed else 'FAIL'}  {name}")
    print("-" * 55)
    print(f"{sum(checks.values())} of {len(checks)} checks passed.")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
