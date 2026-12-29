"""Config flow for OVMS integration."""

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import SelectSelector, SelectSelectorConfig

from ..const import (
    DOMAIN,
    CONFIG_VERSION,
    DEFAULT_QOS,
    DEFAULT_EXPECTED_METRICS,
    DEFAULT_TOPIC_PREFIX,
    DEFAULT_TOPIC_STRUCTURE,
    GENERIC_VEHICLE_NAME,
    CONF_VEHICLE_ID,
    CONF_QOS,
    CONF_TOPIC_PREFIX,
    CONF_MQTT_USERNAME,
    CONF_TOPIC_STRUCTURE,
    CONF_VERIFY_SSL,
    CONF_ORIGINAL_VEHICLE_ID,
    CONF_CLIENT_ID,
    DEFAULT_VERIFY_SSL,
    TOPIC_STRUCTURE_CUSTOM,
    TOPIC_STRUCTURES,
    TOPIC_WILDCARDS,
    LOGGER_NAME,
    VERIFY_SSL_FIELD,
)
from ..utils import (
    generate_ovms_client_id,
    generate_ovms_config_entry_unique_id,
    get_ovms_topic_username,
)

from .mqtt_connection import (
    PORT_SELECTOR,
    QOS_SELECTOR,
    async_detect_broker,
)
from .topic_discovery import (
    discover_topics,
    test_topic_availability,
    extract_vehicle_ids,
    format_structure_prefix,
)
from .options_flow import OVMSOptionsFlow

_LOGGER = logging.getLogger(LOGGER_NAME)


class OVMSConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for OVMS."""

    VERSION = CONFIG_VERSION

    def __init__(self):
        """Initialize the OVMS config flow."""
        _LOGGER.debug("Initializing OVMS config flow")
        self.mqtt_config = {}
        self.debug_info = {}
        self.discovered_topics = set()
        self.discovery_failed = False

    def is_matching(self, _user_input):
        """Check if a host + vehicle_id combo is unique."""
        # Implement matching check
        return False

    def _find_existing_entry_by_identity(self, config: dict[str, Any]):
        """Find an existing OVMS config entry matching this topic identity."""
        host = str(config.get(CONF_HOST, "")).strip()
        topic_username = get_ovms_topic_username(config)
        vehicle_id = str(config.get(CONF_VEHICLE_ID, "")).strip()

        for entry in self.hass.config_entries.async_entries(DOMAIN):
            if str(entry.data.get(CONF_HOST, "")).strip() != host:
                continue

            if get_ovms_topic_username(entry.data) != topic_username:
                continue

            if str(entry.data.get(CONF_VEHICLE_ID, "")).strip() != vehicle_id:
                continue

            return entry

        return None

    async def async_step_user(self, user_input=None):
        """Handle the initial step."""
        errors = {}

        if user_input is not None:
            _LOGGER.debug(
                "Starting OVMS MQTT broker setup with input: %s",
                {k: v for k, v in user_input.items() if k != CONF_PASSWORD},
            )

            # The port, unless one was entered, and the protocol are found by
            # connecting.
            config = dict(user_input)
            config[CONF_VERIFY_SSL] = config.pop(VERIFY_SSL_FIELD, DEFAULT_VERIFY_SSL)
            result = await async_detect_broker(self.hass, config)
            if result["success"]:
                self.mqtt_config.update(config)
                return await self.async_step_topics()
            errors["base"] = result["error_type"]
            user_input[CONF_QOS] = str(user_input[CONF_QOS])

        data_schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                # An empty port is detected on the broker
                vol.Optional(CONF_PORT): PORT_SELECTOR,
                vol.Required(VERIFY_SSL_FIELD, default=DEFAULT_VERIFY_SSL): bool,
                vol.Optional(CONF_USERNAME): str,
                vol.Optional(CONF_PASSWORD): str,
                vol.Required(CONF_QOS, default=str(DEFAULT_QOS)): QOS_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(data_schema, user_input),
            errors=errors,
        )

    async def async_step_topics(self, user_input=None):
        """Configure topic structure."""
        errors = {}

        if user_input is not None:
            self.mqtt_config.update(user_input)

            _LOGGER.debug("Topic structure configured: %s", user_input)
            self.debug_info["topic_structure"] = user_input[CONF_TOPIC_STRUCTURE]

            # If custom structure was selected, go to custom topic step
            if user_input[CONF_TOPIC_STRUCTURE] == TOPIC_STRUCTURE_CUSTOM:
                _LOGGER.debug(
                    "Custom topic structure selected, moving to custom_topic step"
                )
                return await self.async_step_custom_topic()

            # Otherwise continue to topic discovery
            _LOGGER.debug(
                "Standard topic structure selected, moving to topic_discovery step"
            )
            return await self.async_step_topic_discovery()

        # Build the schema with default MQTT username set to broker username
        data_schema = vol.Schema(
            {
                vol.Required(CONF_TOPIC_PREFIX, default=DEFAULT_TOPIC_PREFIX): str,
                vol.Required(
                    CONF_TOPIC_STRUCTURE, default=DEFAULT_TOPIC_STRUCTURE
                ): vol.In([*TOPIC_STRUCTURES, TOPIC_STRUCTURE_CUSTOM]),
                vol.Optional(
                    CONF_MQTT_USERNAME, default=self.mqtt_config.get(CONF_USERNAME, "")
                ): str,
            }
        )

        return self.async_show_form(
            step_id="topics",
            data_schema=data_schema,
            errors=errors,
        )

    async def async_step_custom_topic(self, user_input=None):
        """Configure custom topic structure."""
        errors = {}
        placeholders = {
            "prefix": "{prefix}",
            "vehicle_id": "{vehicle_id}",
            "mqtt_username": "{mqtt_username}",
        }

        if user_input is not None:
            structure = user_input["custom_structure"].strip()
            text = structure  # around the placeholders
            for placeholder in placeholders.values():
                text = text.replace(placeholder, "-")

            if "{prefix}" not in structure:
                errors["custom_structure"] = "missing_prefix"
            elif "{vehicle_id}" not in structure:
                errors["custom_structure"] = "missing_vehicle_id"
            elif "{" in text or "}" in text:
                errors["custom_structure"] = "invalid_placeholder"
            elif any(wildcard in text for wildcard in TOPIC_WILDCARDS):
                # The broker refuses such a last will, and so the login
                errors["custom_structure"] = "invalid_format"
            else:
                self.mqtt_config[CONF_TOPIC_STRUCTURE] = structure
                return await self.async_step_topic_discovery()

        # Build the schema
        data_schema = vol.Schema(
            {
                vol.Required("custom_structure"): str,
            }
        )

        return self.async_show_form(
            step_id="custom_topic",
            data_schema=self.add_suggested_values_to_schema(data_schema, user_input),
            errors=errors,
            description_placeholders=placeholders,  # its texts name them
        )

    async def async_step_topic_discovery(self, user_input=None):
        """Discover available topics on the broker."""
        errors = {}

        # After a failed discovery, submitting the form searches again
        if user_input is not None and not self.discovery_failed:
            return await self.async_step_vehicle()

        discovery_result = await discover_topics(self.hass, self.mqtt_config)

        self.discovery_failed = not discovery_result["success"]
        self.discovered_topics = discovery_result.get("discovered_topics", set())

        topics_count = len(self.discovered_topics or [])
        metric_count = discovery_result.get("metric_count", topics_count)
        vehicle_type = discovery_result.get("vehicle_type", "generic")
        vehicle_name = discovery_result.get("vehicle_name", GENERIC_VEHICLE_NAME)
        expected_count = discovery_result.get(
            "expected_count", DEFAULT_EXPECTED_METRICS
        )
        discovery_percentage = discovery_result.get("discovery_percentage", 0)
        quality_indicator = discovery_result.get("quality_indicator", "❌")

        # The text has room for five sample topics
        sample_topics = [t for t in self.discovered_topics if "/metric/" in t][:5]
        sample_topics += [""] * (5 - len(sample_topics))

        _LOGGER.debug(
            "Discovered %d topics (%d metrics). Vehicle: %s. Coverage: %d%% (%d/%d)",
            topics_count,
            metric_count,
            vehicle_name,
            discovery_percentage,
            metric_count,
            expected_count,
        )

        # Extract potential vehicle IDs from discovered topics
        potential_vehicle_ids = extract_vehicle_ids(
            self.discovered_topics, self.mqtt_config
        )

        # Format vehicle IDs with newlines for bullet points
        formatted_vehicle_ids = (
            "\n• ".join(potential_vehicle_ids)
            if potential_vehicle_ids
            else "None found"
        )

        self.debug_info["potential_vehicle_ids"] = list(potential_vehicle_ids)
        self.debug_info["vehicle_type"] = vehicle_type
        self.debug_info["discovery_percentage"] = discovery_percentage
        _LOGGER.debug("Potential vehicle IDs: %s", potential_vehicle_ids)

        if self.discovery_failed:
            _LOGGER.error("Topic discovery failed: %s", discovery_result["message"])
            errors["base"] = discovery_result["error_type"]
        # Show warning if few topics found
        elif discovery_result.get("warning") == "few_topics":
            errors["base"] = "few_topics_warning"

        return self.async_show_form(
            step_id="topic_discovery",
            data_schema=vol.Schema({}),
            errors=errors,
            description_placeholders={
                "topic_count": str(topics_count),
                "metric_count": str(metric_count),
                "expected_count": str(expected_count),
                "vehicle_name": vehicle_name,
                "discovery_percentage": str(discovery_percentage),
                "quality_indicator": quality_indicator,
                "sample_topic1": sample_topics[0],
                "sample_topic2": sample_topics[1],
                "sample_topic3": sample_topics[2],
                "sample_topic4": sample_topics[3],
                "sample_topic5": sample_topics[4],
                "potential_vehicle_ids": formatted_vehicle_ids,
            },
        )

    async def async_step_vehicle(self, user_input=None):
        """Configure vehicle settings."""
        errors = {}

        # Each vehicle is its own entry. Offer the discovered vehicles that are
        # not set up yet, so the next "Add entry" offers the next vehicle.
        vehicle_ids = [
            vehicle_id
            for vehicle_id in sorted(
                extract_vehicle_ids(self.discovered_topics, self.mqtt_config)
            )
            if self._find_existing_entry_by_identity(
                {**self.mqtt_config, CONF_VEHICLE_ID: vehicle_id}
            )
            is None
        ]
        _LOGGER.debug("Vehicle IDs not set up yet: %s", vehicle_ids)

        if user_input is not None:
            self.mqtt_config.update(user_input)
            self.debug_info["structure_prefix"] = format_structure_prefix(
                self.mqtt_config
            )
            result = await test_topic_availability(self.hass, self.mqtt_config)
            _LOGGER.debug(
                "Topic test of vehicle %s: %s", user_input[CONF_VEHICLE_ID], result
            )

            if result["success"]:
                # Store original vehicle ID for maintaining entity ID consistency
                self.mqtt_config[CONF_ORIGINAL_VEHICLE_ID] = user_input[CONF_VEHICLE_ID]

                unique_id = generate_ovms_config_entry_unique_id(self.mqtt_config)
                _LOGGER.debug("Generated unique ID for config entry: %s", unique_id)

                existing_entry = self._find_existing_entry_by_identity(self.mqtt_config)
                if existing_entry is not None:
                    unique_entry = (
                        self.hass.config_entries.async_entry_for_domain_unique_id(
                            DOMAIN, unique_id
                        )
                    )
                    if existing_entry.unique_id != unique_id and (
                        unique_entry is None
                        or unique_entry.entry_id == existing_entry.entry_id
                    ):
                        self.hass.config_entries.async_update_entry(
                            existing_entry,
                            unique_id=unique_id,
                        )
                    return self.async_abort(reason="already_configured")

                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()

                # Generate a stable MQTT client ID for the OVMS topic namespace.
                # This avoids collisions when multiple entries share a broker but
                # use different topic usernames or vehicles.
                client_id = generate_ovms_client_id(self.mqtt_config)
                self.mqtt_config[CONF_CLIENT_ID] = client_id
                _LOGGER.debug("Generated stable MQTT client ID: %s", client_id)

                self.mqtt_config["debug_info"] = self.debug_info

                # Log complete final configuration
                _LOGGER.debug(
                    "Final config for entry creation: %s",
                    {k: v for k, v in self.mqtt_config.items() if k != CONF_PASSWORD},
                )

                title = f"OVMS - {self.mqtt_config[CONF_VEHICLE_ID]}"
                _LOGGER.info("Creating config entry with title: %s", title)
                return self.async_create_entry(title=title, data=self.mqtt_config)

            _LOGGER.error("Topic availability test failed: %s", result["message"])
            errors["base"] = result["error_type"]

        # Build the schema
        data_schema = vol.Schema(
            {
                vol.Required(
                    CONF_VEHICLE_ID, default=next(iter(vehicle_ids), vol.UNDEFINED)
                ): SelectSelector(
                    SelectSelectorConfig(options=vehicle_ids, custom_value=True)
                ),
            }
        )

        return self.async_show_form(
            step_id="vehicle",
            data_schema=self.add_suggested_values_to_schema(data_schema, user_input),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Get the options flow for this handler."""
        return OVMSOptionsFlow(config_entry)
