#!/usr/bin/env python3
"""Test the setup's step for a topic structure of one's own.

Its text and two of its errors name placeholders that the form did not pass on,
so the frontend showed a translation error instead. It took wildcards, with which
no entry connects, and an empty placeholder ended it with an unknown error.

Run standalone:  python3 scripts/tests/test_custom_structure.py
Exits non-zero on failure.
"""

import asyncio
from collections import defaultdict
import json
import os
from pathlib import Path
import sys
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.fspath(ROOT))

from custom_components.ovms.config_flow import OVMSConfigFlow
from custom_components.ovms.const import CONF_TOPIC_STRUCTURE

TRANSLATIONS = [
    json.loads(path.read_text(encoding="utf-8"))["config"]
    for path in (ROOT / "custom_components/ovms/translations").glob("*.json")
]
STRUCTURES = {
    " {prefix}/{mqtt_username}/cars/{vehicle_id} ": None,
    "cars/{vehicle_id}": "missing_prefix",
    "{prefix}/cars": "missing_vehicle_id",
    "{prefix}/{user}/{vehicle_id}": "invalid_placeholder",
    "{prefix}/{}/{vehicle_id}": "invalid_placeholder",
    "{prefix}/{/{vehicle_id}": "invalid_placeholder",
    "{prefix}/}/{vehicle_id}": "invalid_placeholder",
    "{{prefix}}/{{vehicle_id}}": "invalid_placeholder",
    "{prefix}/{veh{prefix}icle_id}/{vehicle_id}": "invalid_placeholder",
    "{prefix}/+/{vehicle_id}": "invalid_format",
    "{prefix}/{vehicle_id}/#": "invalid_format",
}


def _shows_its_texts(form: dict[str, Any], error: str | None = None) -> bool:
    """Return if the form passes on what its texts name, in every language."""
    texts = [config["step"]["custom_topic"]["description"] for config in TRANSLATIONS]
    if error:
        texts += [config["error"][error] for config in TRANSLATIONS]
    given = defaultdict(str, form["description_placeholders"])
    return all(text.format_map(given) == text for text in texts)


async def async_main() -> int:
    """Run the checks; return the exit code."""
    checks = {}
    for structure, error in STRUCTURES.items():
        flow = OVMSConfigFlow()
        with mock.patch.object(flow, "async_step_topic_discovery") as next_step:
            form = await flow.async_step_custom_topic({"custom_structure": structure})
        checks[f"{structure}: {error or 'accepted'}"] = (
            form["errors"] == {"custom_structure": error}
            and _shows_its_texts(form, error)
            if error
            else next_step.await_count == 1
            and flow.mqtt_config == {CONF_TOPIC_STRUCTURE: structure.strip()}
        )

    form = await OVMSConfigFlow().async_step_custom_topic()
    checks["the text of the empty form"] = _shows_its_texts(form)

    for name, passed in checks.items():
        print(f"  {'PASS' if passed else 'FAIL'}  {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(async_main()))
