#!/usr/bin/env python3
"""Regression test: ovms.refresh_metrics reports a failed command as failed.

It used to answer "success": true whatever happened to the command.

Run standalone:  python3 scripts/tests/test_services.py
Exits non-zero on failure.
"""

import asyncio
import os
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from custom_components.ovms.const import (
    COMMAND_TIMEOUT_ERROR,
    CONF_VEHICLE_ID,
    DOMAIN,
)
from custom_components.ovms.services import (
    SERVICE_REFRESH_METRICS,
    async_setup_services,
)


async def async_main() -> int:
    """Call the service for a silent and an answering module; 0 if both are right."""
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
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(async_main()))
