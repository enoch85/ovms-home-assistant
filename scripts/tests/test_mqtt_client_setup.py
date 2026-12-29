#!/usr/bin/env python3
"""Test the transport, login and encryption every MQTT client is set up with.

Run standalone:  python3 scripts/tests/test_mqtt_client_setup.py
Exits non-zero on failure.
"""

import asyncio
import logging
import os
import ssl
import sys
import tempfile
import warnings
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, call

import certifi
import paho.mqtt.client as mqtt

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.components.mqtt import const as ha_mqtt_const
from homeassistant.const import CONF_PASSWORD, CONF_PROTOCOL, CONF_USERNAME

from custom_components.ovms.const import (
    CONF_VERIFY_SSL,
    HA_MQTT_CA_FILE,
    HA_MQTT_CA_PUBLIC,
    HA_MQTT_CA_TEXT,
    HA_MQTT_DOMAIN,
    LOGGER_NAME,
)
from custom_components.ovms.utils import async_set_login_and_tls, get_mqtt_client_args


class _Hass:
    """Runs executor jobs inline, and has Home Assistant's own MQTT set up."""

    def __init__(self, ha_mqtt: dict) -> None:
        entries = {HA_MQTT_DOMAIN: [SimpleNamespace(data=ha_mqtt)]}
        self.config_entries = SimpleNamespace(async_entries=entries.get)

    async def async_add_executor_job(self, func, *args):
        return func(*args)


async def _client(config: dict, ha_mqtt: dict | None = None) -> MagicMock:
    """Return a client after its login and encryption are set."""
    client = MagicMock()
    await async_set_login_and_tls(_Hass(ha_mqtt or {}), client, config)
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

    checks["the names are those of Home Assistant's MQTT"] = (
        HA_MQTT_DOMAIN == ha_mqtt_const.DOMAIN
        and HA_MQTT_CA_TEXT == ha_mqtt_const.CONF_CERTIFICATE
        # Not in the oldest supported Home Assistant
        and HA_MQTT_CA_FILE
        == getattr(ha_mqtt_const, "CONF_CERTIFICATE_FILE", HA_MQTT_CA_FILE)
    )

    logged = []
    logging.getLogger(LOGGER_NAME).setLevel(logging.DEBUG)
    logging.getLogger(LOGGER_NAME).addFilter(logged.append)
    public_cas = ssl.create_default_context(cafile=certifi.where()).get_ca_certs(True)
    system_ca, own_ca = map(ssl.DER_cert_to_PEM_cert, public_cas[:2])
    with tempfile.TemporaryDirectory() as folder:
        store, file = Path(folder, "store"), Path(folder, "own")
        store.write_text(system_ca)
        file.write_text(own_ca)
        os.environ["SSL_CERT_FILE"] = str(store)
        for label, ha_mqtt, used, lines in (
            ("none", {}, False, 0),
            ("the public ones", {HA_MQTT_CA_TEXT: HA_MQTT_CA_PUBLIC}, False, 0),
            ("a file", {HA_MQTT_CA_FILE: str(file)}, True, 0),
            ("an upload", {HA_MQTT_CA_TEXT: f"# \u00e5\n{own_ca}"}, True, 0),
            (
                "a file that is gone",
                {HA_MQTT_CA_FILE: str(Path(folder, "gone"))},
                False,
                1,
            ),
        ):
            logged.clear()
            config = {CONF_PROTOCOL: "mqtts", CONF_VERIFY_SSL: True}
            client = await _client(config, ha_mqtt)
            context = client.tls_set_context.call_args.args[0]
            checks[f"CA of Home Assistant's MQTT, {label}: used {used}"] = (
                len(context.get_ca_certs()) == (2 if used else 1)
                and [(context.verify_mode, context.check_hostname)] == verified
                and bool(context.verify_flags & ssl.VERIFY_X509_STRICT) != used
                and len(logged) == lines
            )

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
