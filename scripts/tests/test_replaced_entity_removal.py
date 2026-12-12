#!/usr/bin/env python3
"""A topic that changed platform leaves no entity behind.

A topic's sensor and binary sensor share one unique ID. When a topic moved
from one to the other (a new metric definition, say), its entity on the old
platform stayed in the registry: unavailable for good, and counted as missing
at every start, which sent the startup metric refresh each time. Drives the
real platform callbacks against a registry holding each topic on both
platforms, as after such an upgrade.
"""

import asyncio
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.helpers import entity_registry as er

from custom_components.ovms import sensor
from custom_components.ovms.const import DOMAIN
from custom_components.ovms.sensor import binary_sensor

RESULTS = []


def check(name, got, want):
    RESULTS.append(got == want)
    print(f"  {'PASS' if got == want else 'FAIL'}  {name}: {got!r}")


class _Registry:
    """The registry's lookup and removal over (domain, platform, unique ID)."""

    def __init__(self, *keys):
        self.keys = set(keys)

    def async_get_entity_id(self, domain, platform, unique_id):
        if (domain, platform, unique_id) in self.keys:
            return f"{domain}.{unique_id}"
        return None

    def async_remove(self, entity_id):
        domain, unique_id = entity_id.split(".")
        self.keys.remove((domain, DOMAIN, unique_id))


async def main():
    registry = _Registry(
        ("sensor", DOMAIN, "now_binary"),
        ("binary_sensor", DOMAIN, "now_binary"),
        ("binary_sensor", DOMAIN, "now_sensor"),
        ("sensor", DOMAIN, "now_sensor"),
    )
    er.async_get = lambda _hass: registry
    entry = SimpleNamespace(entry_id="entry", async_on_unload=lambda _remove: None)
    handlers, added = [], []
    for platform in (sensor, binary_sensor):
        platform.async_dispatcher_connect = lambda _hass, _signal, handler: (
            handlers.append(handler)
        )
        await platform.async_setup_entry(None, entry, added.extend)

    for entity_type, unique_id in (
        ("binary_sensor", "now_binary"),
        ("sensor", "now_sensor"),
    ):
        data = {
            "entity_type": entity_type,
            "unique_id": unique_id,
            "name": unique_id,
            "topic": f"ovms/u/car/metric/{unique_id}",
            "payload": "1",
            "device_info": {},
            "attributes": {},
        }
        for handler in handlers:
            handler(data)

    check("entities added", len(added), 2)
    check(
        "left in the registry",
        sorted(registry.keys),
        [("binary_sensor", DOMAIN, "now_binary"), ("sensor", DOMAIN, "now_sensor")],
    )

    print(f"{RESULTS.count(True)}/{len(RESULTS)} checks passed")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
