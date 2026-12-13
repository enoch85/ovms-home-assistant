#!/usr/bin/env python3
"""The diagnostics download shows the category each entity gets.

Its topic parsing examples showed the topic parser's first guess ("system" for
v.b.soc), while the entity takes the category of its metric definition
("battery").

Run standalone:  python3 scripts/tests/test_diagnostics_category.py
Exits non-zero on failure.
"""

import asyncio
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from custom_components.ovms.attribute_manager import AttributeManager
from custom_components.ovms.const import DOMAIN
from custom_components.ovms.diagnostics import async_get_config_entry_diagnostics
from custom_components.ovms.mqtt.topic_parser import TopicParser

_CONFIG = {
    "vehicle_id": "veh",
    "topic_prefix": "ovms",
    "mqtt_username": "u",
    "topic_structure": "{prefix}/{mqtt_username}/{vehicle_id}",
}


def _check(name, got, expected, results):
    results.append(got == expected)
    print(f"  {'PASS' if got == expected else 'FAIL'}  {name}: {got!r}")


async def _examples(topics):
    """The topic parsing examples of a diagnostics download."""
    client = SimpleNamespace(
        topic_parser=TopicParser(dict(_CONFIG), None),
        attribute_manager=AttributeManager(dict(_CONFIG)),
        topic_cache={t: {"payload": "1", "timestamp": 0} for t in topics},
        connected=True,
        discovered_topics=set(topics),
        structure_prefix="ovms/u/veh",
        message_count=0,
        reconnect_count=0,
        command_handler=SimpleNamespace(
            pending_commands={},
            command_limiter=SimpleNamespace(
                calls_remaining=lambda: 5, max_calls=5, period=60
            ),
        ),
        entity_registry=SimpleNamespace(
            get_all_entities=lambda: {}, get_entity_stats=lambda: {}
        ),
    )
    entry = SimpleNamespace(
        entry_id="e1", version=1, domain=DOMAIN, title="t", data={}, options={}
    )
    hass = SimpleNamespace(data={DOMAIN: {"e1": {"mqtt_client": client}}})
    data = await async_get_config_entry_diagnostics(hass, entry)
    return data["topic_parsing_examples"]


async def main():
    print("OVMS diagnostics category test")
    print("-" * 55)
    results = []

    examples = await _examples(
        [f"ovms/u/veh/metric/{m}" for m in ("v/type", "v/b/soc", "v/b/range/est")]
    )
    for metric, category in (
        ("v/type", "device"),
        ("v/b/soc", "battery"),
        ("v/b/range/est", "battery"),
    ):
        _check(
            f"{metric}: the category of its definition",
            examples[f"ovms/u/veh/metric/{metric}"]["category"],
            category,
            results,
        )

    examples = await _examples(["ovms/u/veh/status"])
    _check(
        "the module status topic",
        examples["ovms/u/veh/status"]["category"],
        "diagnostic",
        results,
    )

    print("-" * 55)
    failed = results.count(False)
    print(
        f"{failed} of {len(results)} checks FAILED."
        if failed
        else f"All {len(results)} checks passed."
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
