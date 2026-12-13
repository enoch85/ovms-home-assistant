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
from .entities import OVMSSensor, CellVoltageSensor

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

        # Handle cell sensors differently
        if "cell_sensors" in data:
            _LOGGER.debug(
                "Adding cell sensors from parent entity: %s", data.get("parent_entity")
            )
            try:
                sensors = []
                for cell_config in data["cell_sensors"]:
                    sensor = CellVoltageSensor(
                        cell_config["unique_id"],
                        cell_config["name"],
                        cell_config.get("topic", ""),
                        cell_config.get("state"),
                        cell_config.get("device_info", {}),
                        cell_config.get("attributes", {}),
                        cell_config.get("friendly_name"),
                        hass,
                    )
                    sensors.append(sensor)

                async_add_entities(sensors)
            except Exception as ex:
                _LOGGER.error("Error creating cell sensors: %s", ex)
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
                entry.entry_id,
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
