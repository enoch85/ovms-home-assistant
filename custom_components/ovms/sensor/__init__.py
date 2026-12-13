"""Support for OVMS sensors."""

import logging
from typing import Any, Dict

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
)
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ..const import LOGGER_NAME, get_add_entities_signal
from ..utils import async_remove_replaced_entity
from .entities import OVMSSensor

_LOGGER = logging.getLogger(LOGGER_NAME)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up OVMS sensors based on a config entry."""

    @callback
    def async_add_sensor(data: Dict[str, Any]) -> None:
        """Add sensor based on discovery data."""
        if not data or not isinstance(data, dict):
            _LOGGER.warning("Invalid entity data received: %s", data)
            return

        # Skip if it's not a sensor
        if data.get("entity_type") != "sensor":
            return

        _LOGGER.info("Adding sensor: %s", data.get("name", "unknown"))

        # Handle diagnostic sensor specially
        if "diagnostic_sensor" in data:
            _LOGGER.debug("Adding diagnostic sensor: %s", data.get("name", "unknown"))
            try:
                async_add_entities([data["diagnostic_sensor"]])
            except Exception as ex:
                _LOGGER.error("Error adding diagnostic sensor: %s", ex)
            return

        try:
            payload = data.get("payload", "")
            sensor = OVMSSensor(
                data.get("unique_id", ""),
                data.get("name", "unknown"),
                data.get("topic", ""),
                payload,
                data.get("device_info", {}),
                data.get("attributes", {}),
                data.get("friendly_name"),
                hass,
            )

            async_remove_replaced_entity(hass, Platform.BINARY_SENSOR, sensor.unique_id)
            async_add_entities([sensor, *sensor.tire_sensors(payload)])
        except Exception as ex:
            _LOGGER.error("Error creating sensor: %s", ex)

    # Subscribe to discovery events
    entry.async_on_unload(
        async_dispatcher_connect(
            hass, get_add_entities_signal(entry.entry_id), async_add_sensor
        )
    )
