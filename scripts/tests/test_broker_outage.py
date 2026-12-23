#!/usr/bin/env python3
"""Regression test: paho alone connects again after a lost connection.

The integration used to start a reconnect of its own next to paho's, which
logged a traceback about every 2 seconds while the broker was away.

Run standalone:  python3 scripts/tests/test_broker_outage.py
Exits non-zero on failure.
"""

import asyncio
import os
import socket
import sys
from types import SimpleNamespace

import paho.mqtt.client as mqtt

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from custom_components.ovms.const import CONF_CLIENT_ID
from custom_components.ovms.mqtt.connection import MQTTConnectionManager


async def async_main() -> int:
    """Lose a connection; return 0 if the integration starts nothing for it."""
    print("OVMS broker outage test")
    print("-" * 55)
    hass = SimpleNamespace(loop=asyncio.get_running_loop())
    manager = MQTTConnectionManager(hass, {CONF_CLIENT_ID: "x"}, None, None)
    await manager.async_setup()
    with socket.create_server(("127.0.0.1", 0)) as server:
        manager.client.connect(*server.getsockname())
        server.accept()[0].close()
    while manager.client.loop() == mqtt.MQTT_ERR_SUCCESS:
        pass  # until paho has reported the loss
    await asyncio.sleep(0)  # let a task the report has scheduled start

    started = asyncio.all_tasks() - {asyncio.current_task()}
    print(f"  {'FAIL' if started else 'PASS'}  tasks started: {started}")
    return 1 if started else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(async_main()))
