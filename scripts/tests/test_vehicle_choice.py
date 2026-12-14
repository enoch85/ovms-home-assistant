#!/usr/bin/env python3
"""Regression test (issue #324): the vehicle step offers the vehicles not set up yet."""

# pylint: disable=wrong-import-position

import asyncio
import os
import sys
from typing import Any
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import homeassistant  # noqa: F401  # pylint: disable=unused-import
import probatio
from homeassistant.const import CONF_HOST
from homeassistant.helpers import config_validation as cv

from custom_components.ovms import config_flow
from custom_components.ovms.const import (
    CONF_MQTT_USERNAME,
    CONF_TOPIC_PREFIX,
    CONF_VEHICLE_ID,
    DEFAULT_TOPIC_PREFIX,
)

CONFIG = {
    CONF_HOST: "broker",
    CONF_TOPIC_PREFIX: DEFAULT_TOPIC_PREFIX,
    CONF_MQTT_USERNAME: "user",
}


class _Entry:  # pylint: disable=too-few-public-methods
    def __init__(self, **data: Any) -> None:
        self.data = {**CONFIG, **data}


class _ConfigEntries:  # pylint: disable=too-few-public-methods
    @staticmethod
    def async_entries(_domain: str) -> list[_Entry]:
        """car2 is set up on this broker, car3 only on another one."""
        return [
            _Entry(**{CONF_VEHICLE_ID: "car2"}),
            _Entry(**{CONF_VEHICLE_ID: "car3", CONF_HOST: "other"}),
        ]


class _Hass:  # pylint: disable=too-few-public-methods
    config_entries = _ConfigEntries()


async def _vehicle_form(discovered: list[str]) -> dict[str, Any]:
    """Show the vehicle step for the vehicle IDs discovery found, in this order."""
    flow = config_flow.OVMSConfigFlow()
    flow.hass = _Hass()
    flow.mqtt_config = dict(CONFIG)
    with patch.object(config_flow, "extract_vehicle_ids", return_value=discovered):
        return await flow.async_step_vehicle()


def _field(form: dict[str, Any]) -> dict[str, Any]:
    """Return the vehicle ID field as the frontend receives it."""
    return probatio.to_field_list(
        form["data_schema"], custom_serializer=cv.custom_serializer
    )[0]


async def main() -> int:
    """Run the checks; return the exit code."""
    form = await _vehicle_form(["car3", "car2", "car1"])
    field = _field(form)
    typed = form["data_schema"]({CONF_VEHICLE_ID: "car9"})[CONF_VEHICLE_ID]
    checks = {
        "offers the vehicles not set up yet, sorted": (
            field["selector"]["select"]["options"] == ["car1", "car3"]
        ),
        "selects the first of them": field["default"] == "car1",
        "takes an ID that was not discovered": typed == "car9",
        "asks for an ID when every vehicle is set up": (
            "default" not in _field(await _vehicle_form(["car2"]))
        ),
    }
    for name, passed in checks.items():
        print(f"  {'PASS' if passed else 'FAIL'}  {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
