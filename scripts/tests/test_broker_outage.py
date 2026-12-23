#!/usr/bin/env python3
"""Regression test: paho alone connects again after a lost connection.

The integration used to start a reconnect of its own next to paho's, which
logged a traceback about every 2 seconds while the broker was away. The loss
itself is logged once, and so is the reason a broker refuses the next tries.
A broker that has stalled does not hold up the unload of the entry.

Run standalone:  python3 scripts/tests/test_broker_outage.py
Exits non-zero on failure.
"""

import asyncio
import logging
import os
import socket
import sys
import time
from types import SimpleNamespace

import paho.mqtt.client as mqtt

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.const import CONF_HOST, CONF_PORT

from custom_components.ovms.const import (
    CONF_CLIENT_ID,
    LOGGER_NAME,
    UNLOAD_TIMEOUT,
)
from custom_components.ovms.mqtt.connection import MQTTConnectionManager

LOST = "Disconnected from MQTT broker: Unspecified error"
REFUSED = "The MQTT broker refused the connection: "
# The broker's answer to a try, a reason code of MQTT 5 (None: it hangs up)
ACCEPTED, NOT_AUTHORIZED, UNAVAILABLE = 0, 135, 136


async def async_main() -> int:
    """Lose connections; return 0 if that starts nothing and is logged once."""
    print("OVMS broker outage test")
    print("-" * 55)
    logged = []
    handler = logging.Handler(logging.WARNING)
    handler.emit = lambda record: logged.append(record.getMessage())
    logging.getLogger(LOGGER_NAME).addHandler(handler)
    results = []

    with socket.create_server(("127.0.0.1", 0)) as server:
        host, port = server.getsockname()
        manager = MQTTConnectionManager(
            SimpleNamespace(
                loop=asyncio.get_running_loop(),
                async_add_executor_job=asyncio.to_thread,
            ),
            {CONF_CLIENT_ID: "x", CONF_HOST: host, CONF_PORT: port},
            None,
            None,
        )
        await manager.async_setup()

        def answer_try(answer: int | None) -> socket.socket:
            """Answer the next try to connect; return its connection."""
            connection = server.accept()[0]
            connection.recv(1024)
            if answer is not None:
                connection.sendall(bytes((0x20, 0x03, 0x00, answer, 0x00)))
            return connection

        async def check(name: str, answers: tuple, expected: list[str]) -> None:
            """Let the broker answer each try and hang up; compare the log."""
            for answer in answers:
                manager.client.connect(host, port)
                answer_try(answer).close()
                while manager.client.loop() == mqtt.MQTT_ERR_SUCCESS:
                    pass  # until paho has reported that the connection is gone
            for _ in range(3):  # let the tasks the reports have scheduled run
                await asyncio.sleep(0)
            results.append(logged == expected)
            print(f"  {'PASS' if results[-1] else 'FAIL'}  {name}: {logged}")
            logged.clear()

        async def async_connect() -> socket.socket:
            """Set up the connection; return the broker's end of it."""
            accepted = asyncio.create_task(asyncio.to_thread(answer_try, ACCEPTED))
            await manager.async_connect()
            return await accepted

        refused = (ACCEPTED, NOT_AUTHORIZED)
        await check("setup: nothing", refused, [])

        (await async_connect()).close()
        while manager.connected:
            await asyncio.sleep(0.01)
        manager.client.loop_stop()  # the checks run the loop themselves
        await check("the loss, not the tries after it", (None, None), [LOST])
        await check(
            "each reason of a refusal, once",
            (UNAVAILABLE, UNAVAILABLE, NOT_AUTHORIZED, NOT_AUTHORIZED),
            [REFUSED + "Server unavailable", REFUSED + "Not authorized"],
        )
        await check(
            "the same reason in the next outage",
            refused,
            [LOST, REFUSED + "Not authorized"],
        )

        stalled = await async_connect()  # it acknowledges nothing
        started = time.monotonic()
        await manager.async_shutdown()
        took = int(time.monotonic() - started)
        results.append(took == UNLOAD_TIMEOUT)
        print(f"  {'PASS' if results[-1] else 'FAIL'}  stalled broker: {took} s")
        stalled.close()
        await check("shutdown: nothing", refused, [])

    started = asyncio.all_tasks() - {asyncio.current_task()}
    results.append(not started)
    print(f"  {'FAIL' if started else 'PASS'}  tasks started: {started}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(async_main()))
