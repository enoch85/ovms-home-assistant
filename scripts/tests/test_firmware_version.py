#!/usr/bin/env python3
"""Regression test: the device shows the OVMS module's firmware version.

Only m.version is that version. A vehicle module may publish one of its own,
such as xiq.m.version, which must not replace it.

Run standalone:  python3 scripts/tests/test_firmware_version.py
Exits non-zero on failure.
"""

import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from custom_components.ovms.const import CONF_CLIENT_ID
from custom_components.ovms.mqtt.update_dispatcher import UpdateDispatcher


def main() -> int:
    """Send three version metrics and return 0 if only the module's are shown."""
    print("OVMS firmware version test")
    print("-" * 55)
    entities = SimpleNamespace(
        get_entities_for_topic=lambda topic: ["entity"],
        get_related_entities=lambda entity_id: [],
    )
    dispatcher = UpdateDispatcher(MagicMock(), entities, None, {CONF_CLIENT_ID: "x"})
    registry = MagicMock()
    with patch("homeassistant.helpers.device_registry.async_get", lambda _: registry):
        for metric, version in (("m", "3.3.005"), ("xiq/m", "1.0"), ("m", "3.3.006")):
            dispatcher.dispatch_update(f"ovms/u/car/metric/{metric}/version", version)

    shown = [
        call.kwargs["sw_version"] for call in registry.async_update_device.mock_calls
    ]
    ok = shown == ["3.3.005", "3.3.006"]
    print(f"  {'PASS' if ok else 'FAIL'}  only m.version is shown: {shown}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
