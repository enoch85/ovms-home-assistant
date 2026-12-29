#!/usr/bin/env python3
"""Regression test: a failed topic discovery in the setup can be tried again.

The form showed a raw translation error, because its text got none of the values
it needs, and "Retry discovery" went on to the vehicle step.

Run standalone:  python3 scripts/tests/test_discovery_failed.py
Exits non-zero on failure.
"""

# pylint: disable=wrong-import-position

import asyncio
import json
import os
import string
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import homeassistant  # noqa: F401  # pylint: disable=unused-import

from custom_components.ovms import config_flow
from custom_components.ovms.const import ERROR_CANNOT_CONNECT

TEXTS = Path(config_flow.__file__).parents[1] / "translations" / "en.json"


async def async_main() -> int:
    """Run the checks; return the exit code."""
    steps = json.loads(TEXTS.read_text(encoding="utf-8"))["config"]["step"]
    needed = {
        name
        for _, name, _, _ in string.Formatter().parse(
            steps["topic_discovery"]["description"]
        )
        if name
    }
    flow = config_flow.OVMSConfigFlow()
    flow.hass = SimpleNamespace(
        config_entries=SimpleNamespace(async_entries=lambda _: [])
    )
    failed = {"success": False, "error_type": ERROR_CANNOT_CONNECT, "message": "away"}
    found = {"success": True, "discovered_topics": {"ovms/user/car1/metric/v/b/soc"}}
    with patch.object(
        config_flow, "discover_topics", AsyncMock(side_effect=[failed, found])
    ):
        away = await flow.async_step_topic_discovery()
        back = await flow.async_step_topic_discovery({})
        vehicle = await flow.async_step_topic_discovery({})
    checks = {
        "shows the error": away["errors"] == {"base": ERROR_CANNOT_CONNECT},
        "gives the text every value": needed <= away["description_placeholders"].keys(),
        "searches again": (back["step_id"], back["errors"]) == ("topic_discovery", {}),
        "goes on to the vehicle after a search": vehicle["step_id"] == "vehicle",
    }
    for name, passed in checks.items():
        print(f"  {'PASS' if passed else 'FAIL'}  {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(async_main()))
