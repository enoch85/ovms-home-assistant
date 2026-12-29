"""Topic discovery utilities for OVMS config flow."""

import asyncio
import logging
import re
import uuid
from typing import Any, Optional, Set

import paho.mqtt.client as mqtt

from homeassistant.core import HomeAssistant

from ..const import (
    CONF_MQTT_USERNAME,
    CONF_TOPIC_PREFIX,
    CONF_TOPIC_STRUCTURE,
    CONF_VEHICLE_ID,
    CONF_QOS,
    DEFAULT_QOS,
    DEFAULT_TOPIC_PREFIX,
    DEFAULT_TOPIC_STRUCTURE,
    DISCOVERY_TOPIC,
    COMMAND_TOPIC_TEMPLATE,
    RESPONSE_TOPIC_TEMPLATE,
    TOPIC_STRUCTURE_CUSTOM,
    ACTIVE_DISCOVERY_TIMEOUT,
    LEGACY_DISCOVERY_TIMEOUT,
    MINIMUM_DISCOVERY_PERCENT,
    GOOD_DISCOVERY_PERCENT,
    SETUP_COMMAND_TIMEOUT,
    SETUP_CONNECT_TIMEOUT,
    GENERIC_VEHICLE_TYPE,
    GENERIC_VEHICLE_NAME,
    LOGGER_NAME,
)
from ..metrics import METRIC_DEFINITIONS
from ..metrics.vehicles import VEHICLE_TYPE_PREFIXES, VEHICLE_TYPE_NAMES
from ..utils import (
    get_mqtt_client_args,
    get_subscription_topics,
    is_subscription_refused,
)
from .mqtt_connection import async_connection, async_wait_for, failed_check

_LOGGER = logging.getLogger(LOGGER_NAME)


def detect_vehicle_type(topics: Set[str]) -> tuple[str, str]:
    """Detect vehicle type from discovered topics.

    Looks for vehicle-specific metric prefixes (xvu., xsq., xse., xmg., xnl.,
    xrt., xiq., xvg., xi3.) in the topic paths to determine the vehicle type.

    Note: MQTT topics use slashes (xvu/b/c/soh) while metric definitions use
    dots (xvu.b.c.soh), so we convert the prefix dots to slashes for matching.

    Args:
        topics: Set of discovered MQTT topics

    Returns:
        Tuple of (vehicle_type_id, vehicle_type_name)
        e.g., ("vw_eup", "VW e-UP!") or ("generic", "OVMS Vehicle")
    """
    for topic in topics:
        # Extract metric path from topic (last part after /metric/)
        if "/metric/" in topic:
            metric_path = topic.split("/metric/")[-1]
            # Check for vehicle-specific prefixes
            # Convert dot to slash: "xvu." -> "xvu/" for MQTT topic matching
            for prefix, vehicle_type in VEHICLE_TYPE_PREFIXES.items():
                topic_prefix = prefix.replace(".", "/")
                if metric_path.startswith(topic_prefix):
                    vehicle_name = VEHICLE_TYPE_NAMES.get(vehicle_type, vehicle_type)
                    _LOGGER.debug(
                        "Detected vehicle type '%s' (%s) from topic: %s",
                        vehicle_type,
                        vehicle_name,
                        topic,
                    )
                    return vehicle_type, vehicle_name

    return GENERIC_VEHICLE_TYPE, GENERIC_VEHICLE_NAME


def get_expected_metric_count(vehicle_type: str) -> int:
    """Get the expected number of metrics for a vehicle type.

    Calculates expected metrics by counting defined metrics from the metrics module.
    This provides a dynamic count based on actual metric definitions.

    Args:
        vehicle_type: Vehicle type identifier (e.g., "vw_eup", "generic")

    Returns:
        Expected number of metrics for this vehicle type
    """
    # Common categories that apply to all vehicles
    common_categories = [
        "battery",
        "charging",
        "climate",
        "door",
        "location",
        "motor",
        "trip",
        "device",
        "diagnostic",
        "power",
        "network",
        "system",
        "tire",
    ]

    # Count common metrics
    common_count = sum(
        1 for v in METRIC_DEFINITIONS.values() if v.get("category") in common_categories
    )

    # Add vehicle-specific metrics if applicable
    if vehicle_type != "generic":
        vehicle_count = sum(
            1 for v in METRIC_DEFINITIONS.values() if v.get("category") == vehicle_type
        )
        total = common_count + vehicle_count
        _LOGGER.debug(
            "Expected metrics for %s: %d common + %d vehicle-specific = %d total",
            vehicle_type,
            common_count,
            vehicle_count,
            total,
        )
        return total

    _LOGGER.debug("Expected metrics for generic vehicle: %d common", common_count)
    return common_count


def calculate_discovery_percentage(
    metric_count: int, expected_count: int
) -> tuple[int, str]:
    """Calculate discovery percentage and quality indicator.

    Args:
        metric_count: Number of metrics actually discovered
        expected_count: Expected number of metrics for this vehicle type

    Returns:
        Tuple of (percentage, quality_indicator)
        Quality indicator is emoji: ✅ (>=70%), ⚠️ (>=30%), ❌ (<30%)
    """
    if expected_count <= 0:
        return 0, "❌"

    percentage = min(100, int((metric_count / expected_count) * 100))

    if percentage >= 70:
        quality = "✅"
    elif percentage >= 30:
        quality = "⚠️"
    else:
        quality = "❌"

    return percentage, quality


def format_structure_prefix(config):
    """Format the topic structure prefix based on configuration."""
    try:
        structure = config.get(CONF_TOPIC_STRUCTURE, DEFAULT_TOPIC_STRUCTURE)
        prefix = config.get(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX)
        vehicle_id = config.get(CONF_VEHICLE_ID, "")
        mqtt_username = config.get(CONF_MQTT_USERNAME, "")

        # Whitespace is stripped at config-entry load time
        # (see _sanitize_persisted_topic_structure in __init__.py).
        structure_prefix = structure.format(
            prefix=prefix, vehicle_id=vehicle_id, mqtt_username=mqtt_username
        )

        _LOGGER.debug("Formatted structure prefix: %s", structure_prefix)
        return structure_prefix
    except Exception as ex:
        _LOGGER.exception("Error formatting structure prefix: %s", ex)
        # Fallback to a simple default
        prefix = config.get(CONF_TOPIC_PREFIX, "ovms")
        vehicle_id = config.get(CONF_VEHICLE_ID, "")
        return f"{prefix}/{vehicle_id}"


def get_account_pattern(config) -> re.Pattern:
    """Return the pattern of the configured account's topics.

    Its group is the vehicle ID. Without a username, any account matches.
    """
    prefix = config.get(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX) or DEFAULT_TOPIC_PREFIX
    mqtt_username = config.get(CONF_MQTT_USERNAME, "")
    pattern = re.escape(config.get(CONF_TOPIC_STRUCTURE, DEFAULT_TOPIC_STRUCTURE))
    for placeholder, value in (
        ("{prefix}", re.escape(prefix)),
        ("{mqtt_username}", re.escape(mqtt_username) or "[^/]+"),
        ("{vehicle_id}", "([^/]+)"),
    ):
        pattern = pattern.replace(re.escape(placeholder), value)
    return re.compile(f"^{pattern}/.*")


def extract_vehicle_ids(topics, config):
    """Extract potential vehicle IDs from discovered topics."""
    _LOGGER.debug("Extracting potential vehicle IDs from %d topics", len(topics))
    potential_ids = set()
    discovered_username = None

    # Get the configured topic structure and components
    structure = config.get(CONF_TOPIC_STRUCTURE, DEFAULT_TOPIC_STRUCTURE)
    prefix = config.get(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX) or DEFAULT_TOPIC_PREFIX

    # Phase 1: Try exact structure matching first
    if structure != TOPIC_STRUCTURE_CUSTOM:
        exact_pattern = get_account_pattern(config)
        _LOGGER.debug("Using exact structure pattern: %s", exact_pattern.pattern)

        # Check topics against exact pattern
        for topic in topics:
            match = exact_pattern.match(topic)
            if match and len(match.groups()) > 0:
                vehicle_id = match.group(1)
                if vehicle_id not in ["client", "rr"]:
                    _LOGGER.debug(
                        "Found potential vehicle ID '%s' from exact structure match in topic '%s'",
                        vehicle_id,
                        topic,
                    )
                    potential_ids.add(vehicle_id)

    # Phase 2: Only if no IDs found with exact structure, use the generic pattern approach
    if not potential_ids:
        _LOGGER.debug(
            "No vehicle IDs found with exact structure, trying generic pattern"
        )

        # General pattern to match various username formats for OVMS
        general_pattern = rf"^{re.escape(prefix)}/([^/]+)/([^/]+)/"
        _LOGGER.debug(
            "Using general pattern to extract vehicle IDs: %s", general_pattern
        )

        for topic in topics:
            match = re.match(general_pattern, topic)
            if match and len(match.groups()) > 1:
                username = match.group(1)
                vehicle_id = match.group(2)
                if vehicle_id not in ["client", "rr"]:
                    _LOGGER.debug(
                        "Found potential vehicle ID '%s' with username '%s' from topic '%s'",
                        vehicle_id,
                        username,
                        topic,
                    )
                    # Save the discovered username for future use
                    discovered_username = username
                    potential_ids.add(vehicle_id)

    # Update the MQTT username in config if discovered
    if discovered_username:
        current_username = config.get(CONF_MQTT_USERNAME, "")
        if current_username != discovered_username:
            _LOGGER.debug(
                "Updating MQTT username from '%s' to discovered '%s'",
                current_username,
                discovered_username,
            )
            config[CONF_MQTT_USERNAME] = discovered_username

    _LOGGER.debug(
        "Extracted %d potential vehicle IDs: %s", len(potential_ids), potential_ids
    )
    return potential_ids


async def discover_topics(hass: HomeAssistant, config) -> dict[str, Any]:
    """Discover the OVMS topics on the broker and the vehicle they tell of."""
    topic_prefix = config.get(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX)
    discovery_topic = DISCOVERY_TOPIC.format(prefix=topic_prefix)
    qos = config.get(CONF_QOS, DEFAULT_QOS)

    client = mqtt.Client(
        **get_mqtt_client_args(config, f"ha_ovms_discovery_{uuid.uuid4().hex[:8]}")
    )
    account_pattern = get_account_pattern(config)
    discovered_topics = set()
    retained_topics = set()

    def on_message(_client, _userdata, msg):
        """Keep the topic."""
        discovered_topics.add(msg.topic)
        if msg.retain:
            retained_topics.add(msg.topic)

    def count_metrics(topics) -> int:
        """Count the metrics among topics: not the commands and their answers."""
        # A copy, as paho's thread may add a topic meanwhile
        return sum("/metric/" in topic for topic in topics.copy())

    client.on_message = on_message
    try:
        async with async_connection(
            hass, client, config, lambda: client.subscribe(discovery_topic, qos)
        ):
            expected_count = get_expected_metric_count(
                detect_vehicle_type(discovered_topics.copy())[0]
            )
            retained_percentage, _ = calculate_discovery_percentage(
                count_metrics(retained_topics), expected_count
            )
            # Few metrics: wait for more, and longer if there is still none of
            # the configured account, whose module may not have published yet
            if retained_percentage < GOOD_DISCOVERY_PERCENT:
                await asyncio.sleep(ACTIVE_DISCOVERY_TIMEOUT)
                if not any(
                    "/metric/" in topic and account_pattern.match(topic)
                    for topic in discovered_topics.copy()
                ):
                    await asyncio.sleep(
                        LEGACY_DISCOVERY_TIMEOUT - ACTIVE_DISCOVERY_TIMEOUT
                    )
    except (OSError, ValueError) as ex:
        return failed_check(ex)

    vehicle_type, vehicle_name = detect_vehicle_type(discovered_topics)
    expected_count = get_expected_metric_count(vehicle_type)
    metric_count = count_metrics(discovered_topics)
    discovery_percentage, quality_indicator = calculate_discovery_percentage(
        metric_count, expected_count
    )
    result = {
        "success": True,
        "discovered_topics": discovered_topics,
        "metric_count": metric_count,
        "vehicle_type": vehicle_type,
        "vehicle_name": vehicle_name,
        "expected_count": expected_count,
        "discovery_percentage": discovery_percentage,
        "quality_indicator": quality_indicator,
    }
    if discovery_percentage < MINIMUM_DISCOVERY_PERCENT:
        result["warning"] = "few_topics"
        _LOGGER.warning(
            "Only %d metric topics found under %s (%d%%, minimum recommended: %d%%). "
            "Check that your OVMS module is online and publishing metrics.",
            metric_count,
            topic_prefix,
            discovery_percentage,
            MINIMUM_DISCOVERY_PERCENT,
        )
    return result


async def test_topic_availability(hass: HomeAssistant, config) -> dict[str, Any]:
    """Read the vehicle's topics and send its module a command.

    Only a failed connection is an error: the module may just be away.
    """
    structure_prefix = format_structure_prefix(config)
    qos = config.get(CONF_QOS, DEFAULT_QOS)
    # The filters the integration subscribes to at runtime, each with the one
    # that replaces it if the broker refuses it. They also cover the response
    # topic below, so it needs no subscription of its own: overlapping filters
    # would deliver every message more than once.
    subscription_topics = get_subscription_topics(
        structure_prefix,
        config.get(CONF_TOPIC_PREFIX, DEFAULT_TOPIC_PREFIX),
        config[CONF_VEHICLE_ID],
    )
    topics = {"structure_prefix": structure_prefix, "command_id": uuid.uuid4().hex[:8]}
    response_topic = RESPONSE_TOPIC_TEMPLATE.format(**topics)

    client_id = f"ha_ovms_topic_test_{uuid.uuid4().hex[:8]}"
    client = mqtt.Client(**get_mqtt_client_args(config, client_id))
    received = []  # the topic of each message
    sent = []  # the command, once the broker has answered every subscription
    debug_info = {}
    # Subscriptions waiting for the broker's answer: message ID -> filter and
    # its replacement. Only paho's thread touches it.
    pending_subscriptions = {}

    def subscribe(topic: str, replacement: Optional[str]) -> None:
        """Subscribe to one filter and remember it until the broker answers."""
        _, mid = client.subscribe(topic, qos=qos)
        pending_subscriptions[mid] = (topic, replacement)

    def subscribe_all() -> None:
        """Subscribe to every filter, again after a connection that was lost."""
        pending_subscriptions.clear()
        sent.clear()
        for topic, replacement in subscription_topics.items():
            subscribe(topic, replacement)

    def on_subscribe(_client, _userdata, mid, reason_codes, _properties=None) -> None:
        """Replace a refused filter; send the command after the last answer."""
        topic, replacement = pending_subscriptions.pop(mid)
        if replacement and is_subscription_refused(reason_codes):
            debug_info["refused_subscription"] = topic
            subscribe(replacement, None)
        if not pending_subscriptions:
            # A command every firmware answers
            sent.append(
                client.publish(COMMAND_TOPIC_TEMPLATE.format(**topics), "stat", qos=qos)
            )

    client.on_subscribe = on_subscribe
    client.on_message = lambda _client, _userdata, msg: received.append(msg.topic)
    try:
        async with async_connection(hass, client, config, subscribe_all):
            if await async_wait_for(lambda: sent, SETUP_CONNECT_TIMEOUT):
                await async_wait_for(
                    lambda: response_topic in received, SETUP_COMMAND_TIMEOUT
                )
    except (OSError, ValueError) as ex:
        return failed_check(ex)

    debug_info["messages_received"] = len(received)
    debug_info["responses_received"] = received.count(response_topic)
    return {"success": True, "debug_info": debug_info}
