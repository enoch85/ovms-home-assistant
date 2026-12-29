#!/usr/bin/env python3
"""Regression test: the options of an entry with a custom topic structure.

They could not be saved, because only the standard structures were accepted.
Those included "custom", the choice in the setup to enter one, which the options
stored as the structure itself.

Run standalone:  python3 scripts/tests/test_options_topic_structure.py
Exits non-zero on failure.
"""

# pylint: disable=wrong-import-position

import asyncio
import os
import sys
from typing import Any

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import homeassistant  # noqa: F401  # pylint: disable=unused-import
import voluptuous as vol

from custom_components.ovms.config_flow import OVMSConfigFlow
from custom_components.ovms.config_flow.options_flow import OVMSOptionsFlow
from custom_components.ovms.const import CONF_TOPIC_STRUCTURE, TOPIC_STRUCTURE_CUSTOM

STRUCTURE = "{prefix}/cars/{vehicle_id}"


class _Entry:  # pylint: disable=too-few-public-methods
    entry_id = "test_entry"
    data = {CONF_TOPIC_STRUCTURE: STRUCTURE}
    options = {}


class _Flow(OVMSOptionsFlow):
    config_entry = _Entry()


def _accepts(form: dict[str, Any], structure: str) -> bool:
    """Return whether the form can be submitted with this topic structure."""
    try:
        form["data_schema"]({CONF_TOPIC_STRUCTURE: structure})
    except vol.Invalid:
        return False
    return True


async def async_main() -> int:
    """Run the checks; return the exit code."""
    options = await _Flow(_Entry()).async_step_init()
    checks = {
        "the options accept the structure in use": _accepts(options, STRUCTURE),
        "the options do not store the setup's choice to enter one": not _accepts(
            options, TOPIC_STRUCTURE_CUSTOM
        ),
        "the setup offers to enter one": _accepts(
            await OVMSConfigFlow().async_step_topics(), TOPIC_STRUCTURE_CUSTOM
        ),
    }
    for name, passed in checks.items():
        print(f"  {'PASS' if passed else 'FAIL'}  {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(async_main()))
