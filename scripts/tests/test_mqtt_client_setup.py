#!/usr/bin/env python3
"""Test the transport, login and encryption every MQTT client is set up with.

Run standalone:  python3 scripts/tests/test_mqtt_client_setup.py
Exits non-zero on failure.
"""

import asyncio
import os
import ssl
import sys
import warnings
from unittest.mock import MagicMock, call

import paho.mqtt.client as mqtt

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.const import CONF_PASSWORD, CONF_PROTOCOL, CONF_USERNAME

from custom_components.ovms.const import CONF_VERIFY_SSL
from custom_components.ovms.utils import async_set_login_and_tls, get_mqtt_client_args


class _Hass:
    """Runs executor jobs inline."""

    async def async_add_executor_job(self, func, *args):
        return func(*args)


async def _client(config: dict) -> MagicMock:
    """Return a client after its login and encryption are set."""
    client = MagicMock()
    await async_set_login_and_tls(_Hass(), client, config)
    return client


async def async_main() -> int:
    """Run the checks; return the exit code."""
    print("OVMS MQTT client setup test")
    print("-" * 55)
    checks = {}
    verified = [(ssl.CERT_REQUIRED, True)]
    for protocol, verify, transport, encryption in (
        ("mqtt", True, "tcp", []),
        ("ws", True, "websockets", []),
        ("mqtts", True, "tcp", verified),
        ("wss", True, "websockets", verified),
        ("mqtts", None, "tcp", verified),  # not stored: verify
        ("mqtts", False, "tcp", [(ssl.CERT_NONE, False)]),
    ):
        config = {CONF_PROTOCOL: protocol}
        if verify is not None:
            config[CONF_VERIFY_SSL] = verify
        client = await _client(config)
        contexts = [args[0] for args, _ in client.tls_set_context.call_args_list]
        checks[f"{protocol}, verify {verify}: {transport}, {encryption}"] = (
            get_mqtt_client_args(config, "x")["transport"] == transport
            and [(c.verify_mode, c.check_hostname) for c in contexts] == encryption
        )

    for login, expected in (
        ({}, []),
        ({CONF_USERNAME: "name"}, [call("name", None)]),
        ({CONF_USERNAME: "name", CONF_PASSWORD: "word"}, [call("name", "word")]),
    ):
        client = await _client(login)
        checks[f"login {login}"] = client.username_pw_set.call_args_list == expected

    with warnings.catch_warnings(record=True) as deprecated:
        warnings.simplefilter("always")
        mqtt.Client(**get_mqtt_client_args({}, "x"))
    checks["paho warns about nothing"] = not deprecated

    for name, passed in checks.items():
        print(f"  {'PASS' if passed else 'FAIL'}  {name}")
    print("-" * 55)
    print(f"{sum(checks.values())} of {len(checks)} checks passed.")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(async_main()))
