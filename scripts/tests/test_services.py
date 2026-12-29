#!/usr/bin/env python3
"""Regression tests: the answers and the log of the OVMS services.

ovms.refresh_metrics used to answer "success": true whatever happened to the
command. A PIN given as part of a command, or a password being set, used to be
logged, even as a warning when the module did not answer.

Run standalone:  python3 scripts/tests/test_services.py
Exits non-zero on failure.
"""

import asyncio
import logging
import os
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from custom_components.ovms.const import (
    COMMAND_TIMEOUT_ERROR,
    CONF_VEHICLE_ID,
    DOMAIN,
    LOGGER_NAME,
    SENSITIVE_LOG_REDACTION,
)
from custom_components.ovms.mqtt.command_handler import CommandHandler
from custom_components.ovms.services import (
    SERVICE_REFRESH_METRICS,
    SERVICE_SEND_COMMAND,
    SERVICE_SET_FEATURE,
    async_setup_services,
)


async def async_main() -> int:
    """Call the services and return 0 if every check passes."""
    print("OVMS services test")
    print("-" * 55)
    client = SimpleNamespace(async_send_command=AsyncMock())
    entry = SimpleNamespace(data={CONF_VEHICLE_ID: "car1"}, options={})
    handlers = {}
    hass = SimpleNamespace(
        data={DOMAIN: {"entry": {"mqtt_client": client}}},
        config_entries=SimpleNamespace(async_get_entry=lambda _: entry),
        services=SimpleNamespace(
            async_register=lambda _, name, handler, **__: handlers.update(
                {name: handler}
            )
        ),
    )
    await async_setup_services(hass)
    call = SimpleNamespace(data={CONF_VEHICLE_ID: "car1"})

    results = []
    for answer in (
        {"success": False, "error": COMMAND_TIMEOUT_ERROR},
        {"success": True, "response": "Updated 80 metrics"},
    ):
        client.async_send_command.return_value = answer
        result = await handlers[SERVICE_REFRESH_METRICS](call)
        results.append(answer.items() <= result.items())
        print(f"  {'PASS' if results[-1] else 'FAIL'}  {answer}: {result}")

    records = []
    log = logging.Handler()
    log.emit = lambda record: records.append(record.getMessage())
    logging.getLogger(LOGGER_NAME).addHandler(log)
    logging.getLogger(LOGGER_NAME).setLevel(logging.DEBUG)
    logging.getLogger(LOGGER_NAME).propagate = False
    handler = CommandHandler(hass, {CONF_VEHICLE_ID: "car1"})
    client.config = {CONF_VEHICLE_ID: "car1"}
    client.async_send_command = handler.async_send_command
    for service, data, payload, logged in (
        (
            SERVICE_SEND_COMMAND,
            {"command": "metrics list", "parameters": 'v.b.soc "lock"'},
            'metrics list v.b.soc "lock"',
            'metrics list v.b.soc "lock"',
        ),
        (
            SERVICE_SEND_COMMAND,
            {"command": '"Unlock"', "parameters": ";;;;"},
            '"Unlock" ;;;;',
            f"Unlock {SENSITIVE_LOG_REDACTION}",
        ),
        (
            SERVICE_SEND_COMMAND,
            {"command": "stat\nvalet\tsecret"},
            "stat\nvalet\tsecret",
            f"stat {SENSITIVE_LOG_REDACTION}",
        ),
        (
            SERVICE_SEND_COMMAND,
            {"command": "run", "parameters": "stat;unl secret"},
            "run stat;unl secret",
            f"run {SENSITIVE_LOG_REDACTION}",
        ),
        (
            SERVICE_SET_FEATURE,
            {"feature": "password module", "value": "secret "},
            "config set password module secret ",
            f"config {SENSITIVE_LOG_REDACTION}",
        ),
    ):
        records.clear()
        publish = AsyncMock(return_value=True)
        client.connection_manager = SimpleNamespace(
            connected=True, async_publish=publish
        )
        call.data = {CONF_VEHICLE_ID: "car1", **data}
        with patch.object(asyncio, "wait_for", side_effect=asyncio.TimeoutError):
            result = await handlers[service](call)
        text = "\n".join((*records, str(result)))
        results.append(
            publish.await_args.args[1] == payload
            and f"Command '{logged}' " in text
            and not any(secret in text for secret in ("secret", ";;;;"))
        )
        print(f"  {'PASS' if results[-1] else 'FAIL ' + text}  {payload!r}: {logged!r}")
    await handler.async_shutdown()
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(async_main()))
