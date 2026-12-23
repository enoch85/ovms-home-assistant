#!/usr/bin/env python3
"""Test what the setup and the options show after an error.

Their forms came back empty or with the values in use, so one typo meant typing
everything again.

Run standalone:  python3 scripts/tests/test_setup_forms.py
Exits non-zero on failure.
"""

import asyncio
import os
import sys
from typing import Any
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import probatio
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_PROTOCOL,
    CONF_USERNAME,
)
from homeassistant.helpers import config_validation as cv

from custom_components.ovms import config_flow
from custom_components.ovms.config_flow import options_flow
from custom_components.ovms.const import (
    CONF_DELETE_STALE_HISTORY,
    CONF_ENTITY_STALENESS_MANAGEMENT,
    CONF_LOCK_PIN,
    CONF_QOS,
    CONF_TOPIC_BLACKLIST,
    CONF_TOPIC_PREFIX,
    CONF_TOPIC_STRUCTURE,
    CONF_VEHICLE_ID,
    CONF_VERIFY_SSL,
    ERROR_CANNOT_CONNECT,
    TOPIC_STRUCTURES,
    VERIFY_SSL_FIELD,
)


class _Entry:  # pylint: disable=too-few-public-methods
    entry_id = "test_entry"
    data = {CONF_PORT: 8883, CONF_PROTOCOL: "mqtts", CONF_VERIFY_SSL: False}
    options = {}


class _OptionsFlow(options_flow.OVMSOptionsFlow):
    config_entry = _Entry()
    hass = None


async def _async_no_broker(_hass: None, config: dict[str, Any]) -> dict[str, Any]:
    """Try a port and a protocol, as the search for the broker does."""
    config[CONF_PORT], config[CONF_PROTOCOL] = 1883, "mqtt"
    return {"success": False, "error_type": ERROR_CANNOT_CONNECT, "message": ""}


def _shown(form: dict[str, Any]) -> dict[str, Any]:
    """Return what the frontend fills the fields of the form with."""
    shown = {}
    for field in probatio.to_field_list(
        form["data_schema"], custom_serializer=cv.custom_serializer
    ):
        description = field.get("description", {})
        shown[field["name"]] = (
            description["suggested_value"]
            if "suggested_value" in description
            else field.get("default")
        )
    return shown


async def async_main() -> int:
    """Run the checks; return the exit code."""
    checks = {}

    typed = {
        CONF_HOST: "broker",
        VERIFY_SSL_FIELD: False,
        CONF_USERNAME: "user",
        CONF_PASSWORD: "typo",
        CONF_QOS: 0,
    }
    with mock.patch.object(config_flow, "async_detect_broker", _async_no_broker):
        form = await config_flow.OVMSConfigFlow().async_step_user(dict(typed))
    checks["setup: what was typed, and no port"] = _shown(form) == {
        **typed,
        CONF_PORT: None,
        CONF_QOS: "0",
    }

    typed = {"custom_structure": "cars/{vehicle_id}"}
    form = await config_flow.OVMSConfigFlow().async_step_custom_topic(dict(typed))
    checks["structure: what was typed"] = _shown(form) == typed

    flow = config_flow.OVMSConfigFlow()
    flow.discovered_topics = {"ovms/user/car1/metric/v/b/soc"}
    with (
        mock.patch.object(flow, "_find_existing_entry_by_identity", return_value=None),
        mock.patch.object(config_flow, "test_topic_availability", _async_no_broker),
    ):
        form = await flow.async_step_vehicle({CONF_VEHICLE_ID: "car9"})
    checks["vehicle: the ID typed, not the one found"] = _shown(form) == {
        CONF_VEHICLE_ID: "car9"
    }

    typed = {
        CONF_PORT: 8884,
        VERIFY_SSL_FIELD: True,
        CONF_QOS: 2,
        CONF_TOPIC_PREFIX: "cars",
        CONF_TOPIC_STRUCTURE: TOPIC_STRUCTURES[1],
        CONF_TOPIC_BLACKLIST: "log, gear",
        "lock_pin_mode": "custom",
        CONF_LOCK_PIN: "12 34",
        CONF_ENTITY_STALENESS_MANAGEMENT: "12",
        CONF_DELETE_STALE_HISTORY: True,
    }
    with mock.patch.object(options_flow, "async_detect_broker", _async_no_broker):
        form = await _OptionsFlow(_Entry()).async_step_init(dict(typed))
        checks["options: what was typed"] = _shown(form) == {**typed, CONF_QOS: "2"}
        del typed[CONF_PORT]
        form = await _OptionsFlow(_Entry()).async_step_init(typed)
        checks["options: a port that was cleared"] = _shown(form)[CONF_PORT] is None

    for name, passed in checks.items():
        print(f"  {'PASS' if passed else 'FAIL'}  {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(async_main()))
