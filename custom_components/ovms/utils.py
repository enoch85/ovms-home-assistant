"""Utility functions for OVMS integration."""

from collections.abc import Awaitable, Callable, Iterable
import logging
import hashlib
import ssl
from typing import Any, Dict, Mapping, Optional

import paho.mqtt.client as mqtt

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

from .const import (
    ALTERNATIVE_TOPIC_TEMPLATE,
    CONF_HOST,
    CONF_MQTT_USERNAME,
    CONF_PASSWORD,
    CONF_PROTOCOL,
    CONF_USERNAME,
    CONF_VEHICLE_ID,
    CONF_VERIFY_SSL,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
    HA_MQTT_CA_FILE,
    HA_MQTT_CA_PUBLIC,
    HA_MQTT_CA_TEXT,
    HA_MQTT_DOMAIN,
    LOGGER_NAME,
    METRIC_UNITS_STORAGE_KEY,
    METRIC_UNITS_STORAGE_VERSION,
    MQTT_SUBACK_FAILURE,
    OVMS_DEVICE_MANUFACTURER,
    OVMS_DEVICE_MODEL,
    PIN_SECURE_PROTOCOLS,
    TOPIC_TEMPLATE,
)

_LOGGER = logging.getLogger(LOGGER_NAME)

CommandResult = dict[str, object]
CommandFunction = Callable[..., Awaitable[CommandResult]]


def get_merged_config(entry: ConfigEntry) -> Dict[str, Any]:
    """Get merged configuration from entry.data and entry.options.

    Options take precedence over data.

    Args:
        entry: The config entry containing data and options

    Returns:
        Merged configuration dictionary
    """
    config = {**entry.data}
    if entry.options:
        config.update(entry.options)
    return config


def get_ovms_topic_username(config: Mapping[str, Any]) -> str:
    """Return the OVMS topic-namespace username for a config."""
    mqtt_username = config.get(CONF_MQTT_USERNAME)
    if isinstance(mqtt_username, str) and mqtt_username.strip():
        return mqtt_username.strip()

    username = config.get(CONF_USERNAME)
    if isinstance(username, str) and username.strip():
        return username.strip()

    return ""


def _get_ovms_identity_base(config: Mapping[str, Any]) -> str:
    """Build the stable identity tuple for an OVMS config entry."""
    host = str(config.get(CONF_HOST, "")).strip()
    topic_username = get_ovms_topic_username(config)
    vehicle_id = str(config.get(CONF_VEHICLE_ID, "")).strip()
    return "|".join((host, topic_username, vehicle_id))


def generate_ovms_config_entry_unique_id(config: Mapping[str, Any]) -> str:
    """Generate a stable Home Assistant config-entry unique ID for OVMS."""
    identity_base = _get_ovms_identity_base(config)
    return f"ovms_{hashlib.sha256(identity_base.encode()).hexdigest()[:16]}"


def generate_ovms_client_id(config: Mapping[str, Any]) -> str:
    """Generate a stable MQTT client ID for OVMS.

    MQTT 3.1/3.1.1 client identifiers must remain short for compatibility, so the
    derived hash is capped at 12 hex characters: `ha_ovms_` + 12 = 20 chars.
    """
    identity_base = _get_ovms_identity_base(config)
    return f"ha_ovms_{hashlib.sha256(identity_base.encode()).hexdigest()[:12]}"


def uses_tls_transport(config: Mapping[str, Any]) -> bool:
    """Return True when the configured MQTT transport uses TLS."""
    return config.get(CONF_PROTOCOL) in ("mqtts", "wss")


def get_mqtt_client_args(config: Mapping[str, Any], client_id: str) -> dict[str, Any]:
    """Return the arguments every MQTT client of the integration is created with."""
    return {
        "callback_api_version": mqtt.CallbackAPIVersion.VERSION2,
        "client_id": client_id,
        "protocol": mqtt.MQTTv5,
        "transport": (
            "websockets" if config.get(CONF_PROTOCOL) in ("ws", "wss") else "tcp"
        ),
    }


def _create_tls_context(mqtt_entries: Iterable[ConfigEntry]) -> ssl.SSLContext:
    """Return a TLS context that also trusts the CA Home Assistant's MQTT uses."""
    context = ssl.create_default_context()
    for entry in mqtt_entries:
        path, text = entry.data.get(HA_MQTT_CA_FILE), entry.data.get(HA_MQTT_CA_TEXT)
        if not path and text in (None, HA_MQTT_CA_PUBLIC):
            continue
        if text:  # cadata must be ASCII, comments in the file need not be
            text = text.encode("ascii", "ignore").decode()
        try:
            context.load_verify_locations(path, cadata=text)
        except OSError as ex:
            _LOGGER.debug("Cannot use the CA of Home Assistant's MQTT: %s", ex)
        else:
            # Not strict, as over there: a CA made with OpenSSL's defaults has no
            # key usage, and Python's strict check refuses it for that
            context.verify_flags &= ~ssl.VERIFY_X509_STRICT
    return context


async def async_set_login_and_tls(
    hass: HomeAssistant, client: mqtt.Client, config: Mapping[str, Any]
) -> None:
    """Set the configured login and encryption on an MQTT client."""
    if username := config.get(CONF_USERNAME):
        client.username_pw_set(username, config.get(CONF_PASSWORD))

    if uses_tls_transport(config):
        # Loading the trusted certificates blocks
        context = await hass.async_add_executor_job(
            _create_tls_context, hass.config_entries.async_entries(HA_MQTT_DOMAIN)
        )
        if not config.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL):
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        client.tls_set_context(context)


def get_subscription_topics(
    structure_prefix: str, prefix: Optional[str], vehicle_id: Optional[str]
) -> dict[str, Optional[str]]:
    """Return the MQTT topic filters to subscribe to for one vehicle.

    Args:
        structure_prefix: The formatted topic structure, e.g. "ovms/user/car1"
        prefix: The configured topic prefix, e.g. "ovms"
        vehicle_id: The configured vehicle ID, e.g. "car1"

    Returns:
        Each filter to subscribe to, mapped to the filter to subscribe to
        instead if the broker refuses it (None when there is none): everything
        under the structure prefix (TOPIC_TEMPLATE) and the same vehicle under
        any username level (ALTERNATIVE_TOPIC_TEMPLATE). When the latter
        already covers the structure prefix, it is returned alone, with the
        structure prefix as its replacement.

    Notes:
        Brokers such as Mosquitto 2 deliver a message once for every
        subscription it matches. Subscribing to both filters made every message
        of the default "{prefix}/{mqtt_username}/{vehicle_id}" structure
        arrive, and be processed, twice. A broker that authorizes subscriptions
        per user refuses the wider filter, so the structure prefix must still
        be subscribed to then: it carries the module's data and the responses
        to commands.
    """
    topic = TOPIC_TEMPLATE.format(structure_prefix=structure_prefix)
    if not prefix or not vehicle_id:
        return {topic: None}

    alternative = ALTERNATIVE_TOPIC_TEMPLATE.format(
        prefix=prefix, vehicle_id=vehicle_id
    )
    # A filter ending in "/#" that matches the structure prefix also matches
    # every topic under it.
    if mqtt.topic_matches_sub(alternative, structure_prefix):
        return {alternative: topic}
    return {topic: None, alternative: None}


def is_subscription_refused(reason_codes: Iterable[Any]) -> bool:
    """Return True if the broker refused a subscription (SUBACK).

    Args:
        reason_codes: What paho hands to on_subscribe: ReasonCode objects for
            MQTT 5, the plain integer return codes for MQTT 3.1.1.

    Returns:
        True if any of them is a failure (MQTT_SUBACK_FAILURE or above).
    """
    return any(
        getattr(code, "value", code) >= MQTT_SUBACK_FAILURE for code in reason_codes
    )


def get_entry_command_function(
    hass: HomeAssistant, entry: ConfigEntry
) -> CommandFunction:
    """Get the shared OVMS command function for a config entry."""
    return hass.data[DOMAIN][entry.entry_id]["mqtt_client"].async_send_command


def get_namespaced_ovms_unique_id(
    unique_id: str, config_entry_id: Optional[str]
) -> str:
    """Return an OVMS unique ID scoped to a config entry.

    Home Assistant allows the config entry ID as a last-resort unique identifier.
    We use it as a namespace so multiple OVMS entries can coexist even when they
    expose the same vehicle_id and metric paths.
    """
    if not config_entry_id or not unique_id:
        return unique_id

    scoped_prefix = f"ovms_{config_entry_id}_"
    if unique_id.startswith(scoped_prefix):
        return unique_id

    if unique_id.startswith("ovms_"):
        return f"{scoped_prefix}{unique_id[5:]}"

    return f"{scoped_prefix}{unique_id}"


def get_ovms_device_identifier(
    client_id: Optional[str], vehicle_id: Optional[str]
) -> str:
    """Return the stable device registry identifier for an OVMS vehicle."""
    if client_id:
        return str(client_id)

    if vehicle_id:
        return str(vehicle_id).lower()

    return "unknown"


def get_ovms_device_name(vehicle_id: Optional[str]) -> str:
    """Return the Home Assistant device name for an OVMS vehicle.

    The integration name ("OVMS") is already shown in the HA UI breadcrumb
    and integration card, so the device name uses only the vehicle identifier
    to avoid redundant "OVMS ▸ OVMS - …" display.
    """
    return vehicle_id or "unknown"


def get_metric_units_store(hass: HomeAssistant, config_entry_id: str) -> Store:
    """Return the store holding the metric units a config entry's module reported."""
    return Store(
        hass,
        METRIC_UNITS_STORAGE_VERSION,
        METRIC_UNITS_STORAGE_KEY.format(entry_id=config_entry_id),
    )


@callback
def async_remove_replaced_entity(
    hass: HomeAssistant, domain: str, unique_id: str
) -> None:
    """Remove the entity a topic had in ``domain`` before it changed platform.

    A topic's sensor and binary sensor share one unique ID. A topic that moved
    from one to the other (a new metric definition, say) left its old entity
    behind: unavailable for good, and counted as missing at every start, which
    sent the startup metric refresh each time.
    """
    registry = er.async_get(hass)
    if entity_id := registry.async_get_entity_id(domain, DOMAIN, unique_id):
        _LOGGER.info("Removing %s: its topic is now on another platform", entity_id)
        registry.async_remove(entity_id)


def get_ovms_device_info(
    client_id: Optional[str],
    vehicle_id: Optional[str],
    sw_version: Optional[str] = None,
) -> Dict[str, Any]:
    """Build consistent Home Assistant device info for an OVMS vehicle."""
    device_info: Dict[str, Any] = {
        "identifiers": {(DOMAIN, get_ovms_device_identifier(client_id, vehicle_id))},
        "name": get_ovms_device_name(vehicle_id),
        "manufacturer": OVMS_DEVICE_MANUFACTURER,
        "model": OVMS_DEVICE_MODEL,
    }

    if sw_version is not None:
        device_info["sw_version"] = sw_version

    return device_info


def is_secure_pin_connection(config: Dict[str, Any]) -> bool:
    """Return True when PINs may be sent over the configured MQTT transport."""
    protocol = config.get(CONF_PROTOCOL)
    verify_ssl = config.get(CONF_VERIFY_SSL, False)
    return protocol in PIN_SECURE_PROTOCOLS and bool(verify_ssl)


def normalize_lock_pin(pin: Any) -> Optional[str]:
    """Normalize a configured or user-supplied lock PIN."""
    if pin is None:
        return None

    normalized = str(pin).strip()
    return normalized or None


def lock_pin_contains_whitespace(pin: str | None) -> bool:
    """Return True when a lock PIN contains unsupported whitespace."""
    if pin is None:
        return False

    return any(character.isspace() for character in pin)


def sanitize_topic_structure(value: Any) -> Optional[str]:
    """Strip leading/trailing whitespace from a topic structure string.

    Returns the stripped value, or None if the input is not a non-empty string.
    Guards against config entries saved with accidental whitespace
    (observed in issue #199).
    """
    if not isinstance(value, str):
        return None

    stripped = value.strip()
    return stripped if stripped else None


def safe_float(value: Any) -> Optional[float]:
    """Safely convert a value to float."""
    if value is None:
        return None

    try:
        return float(value)
    except (ValueError, TypeError):
        return None
