#!/usr/bin/env python3
"""One sensor per tire for TPMS pressure and temperature.

Home Assistant converts the unit of a state, never of an attribute, so the
per-tire attributes of ``v.t.pressure`` (pressure_FL ...) stay in kPa. Drives
the real OVMSSensor built from a parsed topic and the TireSensors it returns.
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.components.sensor import SensorDeviceClass

from custom_components.ovms.attribute_manager import AttributeManager
from custom_components.ovms.const import SIGNAL_UPDATE_ENTITY
from custom_components.ovms.mqtt.entity_registry import EntityRegistry
from custom_components.ovms.mqtt.topic_parser import TopicParser
from custom_components.ovms.sensor import entities

CONFIG = {
    "topic_prefix": "ovms",
    "mqtt_username": "u",
    "vehicle_id": "car",
    "topic_structure": "{prefix}/{mqtt_username}/{vehicle_id}",
}
PAYLOAD = "246,256.5,233.25,243"
RESULTS = []


def check(name, got, want):
    RESULTS.append(got == want)
    print(f"  {'PASS' if got == want else 'FAIL'}  {name}: {got!r}")


def tire_sensors(metric, payload=PAYLOAD):
    topic = "ovms/u/car/metric/" + metric.replace(".", "/")
    parsed = TopicParser(CONFIG, EntityRegistry()).parse_topic(topic, payload)
    attributes = AttributeManager(CONFIG).prepare_attributes(
        topic, "x", parsed["parts"], parsed["metric_info"]
    )
    vector = entities.OVMSSensor(
        "uid",
        parsed["name"],
        topic,
        payload,
        {},
        attributes,
        parsed["metric_info"]["name"],
    )
    return vector.tire_sensors(payload)


async def main():
    for metric, want in (
        ("v.t.pressure", 4),
        ("v.t.temp", 4),
        ("v.t.health", 0),
        ("v.t.alert", 0),
        ("v.b.c.voltage", 0),
    ):
        check(f"{metric} tire sensors", len(tire_sensors(metric)), want)

    tires = tire_sensors("v.t.pressure")
    check(
        "names",
        [t.name for t in tires][::3],
        ["Tire Pressure Front Left", "Tire Pressure Rear Right"],
    )
    check("unique IDs", len({t.unique_id for t in tires}), 4)
    front_left = tires[0]
    check(
        "device class, native unit, value",
        (
            front_left.device_class,
            front_left.native_unit_of_measurement,
            front_left.native_value,
        ),
        (SensorDeviceClass.PRESSURE, "kPa", 246.0),
    )
    front_left._sensor_option_unit_of_measurement = "bar"
    check("shown in bar", round(float(front_left.state), 4), 2.46)

    # Follows the vector's own topic signal, not the vector entity
    signals = {}
    entities.async_dispatcher_connect = lambda _hass, signal, target: signals.update(
        {signal: target}
    )
    front_left.async_on_remove = lambda _remove: None
    front_left.async_write_ha_state = lambda: None
    await front_left.async_added_to_hass()
    signals[f"{SIGNAL_UPDATE_ENTITY}_uid"]("250,256.5,233.25,243")
    check("updated from the vector topic", front_left.native_value, 250.0)

    print(f"{RESULTS.count(True)}/{len(RESULTS)} checks passed")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
