#!/usr/bin/env python3
"""Test the setup's search for the broker, and for the topics on it.

Each protocol is tried on an entered port, so tries that fail are normal: they
used to fill the log with errors. And each try waited for paho's network thread
on the event loop, which stopped Home Assistant for up to a second. With few
metrics on the broker, the search for topics took another 50 seconds if they all
came at once; it still does if none of them is the configured account's.

Run standalone:  python3 scripts/tests/test_setup_connection.py
Exits non-zero on failure.
"""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
import logging
import os
import socket
import sys
import threading
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from homeassistant.const import CONF_HOST, CONF_PORT, CONF_PROTOCOL

from custom_components.ovms.config_flow import mqtt_connection
from custom_components.ovms.config_flow.topic_discovery import discover_topics
from custom_components.ovms.const import (
    ACTIVE_DISCOVERY_TIMEOUT,
    CONF_MQTT_USERNAME,
    CONF_QOS,
    CONF_TOPIC_STRUCTURE,
    ERROR_CANNOT_CONNECT,
    ERROR_INVALID_AUTH,
    LEGACY_DISCOVERY_TIMEOUT,
    LOGGER_NAME,
    SETUP_POLL_INTERVAL,
)

CONNECT = b"\x10"  # the first byte an MQTT client sends
# What a broker sends, in MQTT 5: its answer to a login, the end of a connection
ACCEPTED = bytes.fromhex("20 03 00 00 00")
NOT_AUTHORIZED = bytes.fromhex("20 03 00 87 00")
DISCONNECT = bytes.fromhex("E0 00")


def _message(topic: str, retained: bool) -> bytes:
    """Return the message in which a broker sends a topic, one it holds or a new one."""
    return (
        bytes((0x30 + retained, len(topic) + 5, 0, len(topic)))
        + topic.encode()
        + b"\x0055"
    )


class _Hass:
    """Runs jobs in a thread; counts the MQTT clients it connects and stops."""

    config_entries = SimpleNamespace(async_entries=lambda _domain: [])

    def __init__(self) -> None:
        self.connected = self.stopped = 0

    async def async_add_executor_job(self, job, *args):
        """Run a job in a thread."""
        if job.__name__ == "connect":
            self.connected += 1
        # A client that is not disconnected would wait for the broker's answers
        elif job.__name__ == "loop_stop" and not job.__self__.is_connected():
            self.stopped += 1
        return await asyncio.to_thread(job, *args)


def _serve(server: socket.socket, answer: bytes, message: bytes) -> None:
    """Answer MQTT clients, and send the message to those that subscribe to it.

    Hangs up on TLS and WebSocket clients.
    """
    while True:
        try:
            client = server.accept()[0]
        except OSError:
            return
        with client:
            if client.recv(1024)[:1] == CONNECT:
                client.sendall(answer)
                while packet := client.recv(1024):
                    if b"ovms/#" in packet:
                        client.sendall(message)


@contextmanager
def _broker(answer: bytes, message: bytes = b"") -> Iterator[dict]:
    """Run a broker with this answer to a login and message; yield host and port."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        threading.Thread(target=_serve, args=(server, answer, message)).start()
        try:
            yield {CONF_HOST: "127.0.0.1", CONF_PORT: server.getsockname()[1]}
        finally:
            server.shutdown(socket.SHUT_RDWR)


async def _discovery_waits(hass: _Hass, config: dict, username: str) -> list[float]:
    """Look for the topics on a broker; return the long waits, cut short here."""
    waits = []
    sleep = asyncio.sleep

    async def _sleep(seconds: float) -> None:
        waits.append(seconds)
        await sleep(min(seconds, 0.5))

    config |= {
        CONF_PROTOCOL: "mqtt",
        CONF_QOS: 0,  # as this broker acknowledges nothing
        CONF_MQTT_USERNAME: username,
        CONF_TOPIC_STRUCTURE: "{prefix}/{mqtt_username}/car{vehicle_id}/v(2)",
    }
    with mock.patch("asyncio.sleep", _sleep):
        await discover_topics(hass, config)
    return [wait for wait in waits if wait >= ACTIVE_DISCOVERY_TIMEOUT]


async def async_main() -> int:
    """Run the checks; return the exit code."""
    checks = {}
    logged = []
    handler = logging.Handler(logging.WARNING)
    handler.emit = lambda record: logged.append(record.getMessage())
    logging.getLogger(LOGGER_NAME).addHandler(handler)
    hass = _Hass()

    for name, answer, error, reasons in (
        ("a plain broker, the last of 4 tries", ACCEPTED, None, []),
        ("a refused login", NOT_AUTHORIZED, ERROR_INVALID_AUTH, ["Not authorized"]),
        ("closed again", ACCEPTED + DISCONNECT, ERROR_CANNOT_CONNECT, ["closed it"]),
    ):
        logged.clear()
        with _broker(answer) as config:
            result = await mqtt_connection.async_detect_broker(hass, config)
        checks[f"{name}: {result.get('error_type')}, logged {logged}"] = (
            config[CONF_PROTOCOL] == "mqtt"
            and result.get("error_type") == error
            and len(logged) == len(reasons)
            and all(reason in line for reason, line in zip(reasons, logged))
        )

    longer = LEGACY_DISCOVERY_TIMEOUT - ACTIVE_DISCOVERY_TIMEOUT
    vehicle = "ovms/ovmsuser/car1/v(2)"
    metric, status = f"{vehicle}/metric/v/b/soc", f"{vehicle}/status"
    for name, username, topic, retained, expected in (
        ("a metric it holds", "ovmsuser", metric, True, [ACTIVE_DISCOVERY_TIMEOUT]),
        ("a new metric", "ovmsuser", metric, False, [ACTIVE_DISCOVERY_TIMEOUT]),
        ("no account entered", "", metric, True, [ACTIVE_DISCOVERY_TIMEOUT]),
        ("another account's", "me", metric, True, [ACTIVE_DISCOVERY_TIMEOUT, longer]),
        ("no metric", "ovmsuser", status, True, [ACTIVE_DISCOVERY_TIMEOUT, longer]),
    ):
        with _broker(ACCEPTED, _message(topic, retained)) as config:
            waits = await _discovery_waits(hass, config, username)
        checks[f"{name}: waits {waits}"] = waits == expected

    look = iter((False, True)).__next__
    with mock.patch("asyncio.sleep") as sleep:
        await mqtt_connection.async_wait_for(look, LEGACY_DISCOVERY_TIMEOUT)
    checks["waits before each look, until it finds"] = sleep.await_count == 2

    stops = f"{hass.stopped} of {hass.connected} clients disconnected, then stopped"
    checks[f"{stops}, off the event loop"] = 0 < hass.connected == hass.stopped
    for name, passed in checks.items():
        print(f"  {'PASS' if passed else 'FAIL'}  {name}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    # One look for the broker's answer is enough here, and the last one must count
    mqtt_connection.SETUP_CONNECT_TIMEOUT = SETUP_POLL_INTERVAL
    sys.exit(asyncio.run(async_main()))
