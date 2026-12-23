#!/usr/bin/env python3
"""Regression test: a broker that is away when Home Assistant starts.

The setup used to fail for good then, so the vehicle stayed gone until someone
reloaded the entry. It must raise ConfigEntryNotReady, which Home Assistant
retries, and leave no MQTT client behind: each try creates a new one with the
same client ID.

Run standalone:  python3 scripts/tests/test_setup_retry.py
Exits non-zero on failure.
"""

import asyncio
import logging
import os
import socket
import sys
import threading
from types import SimpleNamespace

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.exceptions import ConfigEntryNotReady

from custom_components.ovms import async_setup_entry
from custom_components.ovms.const import CONFIG_VERSION, LOGGER_NAME
from custom_components.ovms.utils import generate_ovms_client_id

# What an MQTT 5 broker sends: CONNACK 135 "Not authorized", or CONNACK 0 and
# DISCONNECT 139 "Server shutting down" (paho skips the reason of a DISCONNECT
# without properties, hence the reason string "x")
NOT_AUTHORIZED = bytes.fromhex("20 03 00 87 00")
SHUTTING_DOWN = bytes.fromhex("20 03 00 00 00  e0 06 8b 04 1f 00 01 78")


def _listen() -> tuple[socket.socket, int]:
    """Return a socket listening on a free local port."""
    server = socket.create_server(("127.0.0.1", 0))
    return server, server.getsockname()[1]


def _answer(server: socket.socket, answer: bytes, logins: list[int]) -> None:
    """Send every connection this answer, then close it."""
    while True:
        try:
            client, _ = server.accept()
        except OSError:
            return
        logins.append(1)
        with client:
            client.recv(1024)
            client.sendall(answer)
            client.recv(1024)


async def _async_setup(port: int) -> bool | ConfigEntryNotReady:
    """Set up an entry for the broker on this port; return what it raised."""
    loop = asyncio.get_running_loop()
    hass = SimpleNamespace(
        data={},
        loop=loop,
        async_add_executor_job=lambda job, *args: loop.run_in_executor(
            None, job, *args
        ),
    )
    data = {"host": "127.0.0.1", "port": port, "vehicle_id": "car1"}
    data["client_id"] = generate_ovms_client_id(data)
    # No entry ID: nothing is looked up in the entity registry or storage then
    entry = SimpleNamespace(entry_id="", version=CONFIG_VERSION, data=data, options={})
    try:
        return await async_setup_entry(hass, entry)
    except ConfigEntryNotReady as ex:
        return ex


async def async_main() -> int:
    print("OVMS setup retry test")
    print("-" * 55)
    results = []

    def _check(name: str, ok: bool, actual: object) -> None:
        results.append(ok)
        print(f"  {'PASS' if ok else 'FAIL'}  {name}: {actual!r}")

    server, port = _listen()
    server.close()
    result = await _async_setup(port)
    _check(
        "no broker: Home Assistant is told to retry",
        isinstance(result, ConfigEntryNotReady) and "Cannot reach" in str(result),
        result,
    )

    logged = []
    handler = logging.Handler(logging.WARNING)
    handler.emit = lambda record: logged.append(record.getMessage())
    logging.getLogger(LOGGER_NAME).addHandler(handler)
    for name, answer, reason in (
        ("a refused login", NOT_AUTHORIZED, "Not authorized"),
        ("a connection closed again", SHUTTING_DOWN, "Server shutting down"),
    ):
        server, port = _listen()
        logins = []
        args = (server, answer, logins)
        threading.Thread(target=_answer, args=args, daemon=True).start()
        result = await _async_setup(port)
        _check(
            f"{name} is retried too, and the reason is given",
            isinstance(result, ConfigEntryNotReady) and reason in str(result),
            result,
        )
        _check("the log is left to Home Assistant", not logged, logged)
        threads = [t.name for t in threading.enumerate() if "paho-mqtt" in t.name]
        _check(
            "its client is stopped after one login",
            not threads and len(logins) == 1,
            (threads, len(logins)),
        )
        logged.clear()
        server.close()

    print("-" * 55)
    if all(results):
        print(f"All {len(results)} checks passed.")
        return 0
    print(f"{results.count(False)} of {len(results)} checks FAILED.")
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(async_main()))
