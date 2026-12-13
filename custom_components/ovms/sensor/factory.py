"""OVMS sensor factory functions."""

import logging
from typing import Any, Dict, Union

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    PERCENTAGE,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfLength,
    UnitOfPower,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.const import EntityCategory

from ..const import DISTANCE_DISPLAY_PRECISION, LOGGER_NAME
from ..metrics import get_metric_by_path, get_metric_by_pattern
from ..metrics.patterns import TOPIC_PATTERNS
from ..metrics.units import ATTR_REPORTED_UNIT, describe_reported_unit

_LOGGER = logging.getLogger(LOGGER_NAME)


def determine_sensor_type(
    internal_name: str, topic: str, attributes: Dict[str, Any]
) -> Dict[str, Any]:
    """Determine the sensor type based on metrics definitions."""
    result: Dict[str, Any] = {
        "device_class": None,
        "state_class": None,
        "native_unit_of_measurement": None,
        "entity_category": None,
        "icon": None,
        "suggested_display_precision": None,
    }

    # Check if attributes specify a category
    if "category" in attributes:
        category = attributes["category"]
        # Apply diagnostic entity category to network and system sensors
        if category in ["diagnostic", "network", "system"]:
            result["entity_category"] = EntityCategory.DIAGNOSTIC
            if (
                category != "diagnostic"
            ):  # Don't return for network/system to allow further processing
                _LOGGER.debug(
                    "Setting EntityCategory.DIAGNOSTIC for %s category: %s",
                    category,
                    internal_name,
                )

    # Special check for timer mode sensors
    if "timermode" in internal_name.lower() or "timer_mode" in internal_name.lower():
        result["icon"] = "mdi:timer-outline"
        return result

    # Special handling for GPS coordinates. Match the coordinate abbreviations
    # ("lat"/"lon"/...) as whole underscore/dot tokens, not as bare substrings -
    # otherwise an unrelated metric like "isolation" (which contains "lat") is
    # given a latitude icon and has its real unit dropped by the early return.
    name_lower = internal_name.lower()
    name_tokens = name_lower.replace(".", "_").split("_")
    if "latitude" in name_lower or "lat" in name_tokens:
        result["icon"] = "mdi:latitude"
        result["state_class"] = SensorStateClass.MEASUREMENT
        return result
    if "longitude" in name_lower or any(
        tok in name_tokens for tok in ("lon", "lng", "long")
    ):
        result["icon"] = "mdi:longitude"
        result["state_class"] = SensorStateClass.MEASUREMENT
        return result

    # Extract metric path from topic
    topic_suffix = topic
    if topic.count("/") >= 3:  # Skip the prefix part
        parts = topic.split("/")
        # Find where the actual metric path starts
        for i, part in enumerate(parts):
            if part in ["metric", "status", "notify", "command", "m", "v", "s", "t"]:
                topic_suffix = "/".join(parts[i:])
                break

    # Create both standard and alternative metric paths for matching
    metric_path = topic_suffix.replace("/", ".")
    alt_metric_path = None

    # Handle "metric/" prefix - remove it for better matching with definitions
    if metric_path.startswith("metric."):
        alt_metric_path = metric_path[7:]  # Remove "metric."

    # Try exact match first
    metric_info = get_metric_by_path(metric_path)

    # If no match and we have an alternative path, try that
    if not metric_info and alt_metric_path:
        metric_info = get_metric_by_path(alt_metric_path)

    # If no exact match, try by pattern in name and topic
    if not metric_info:
        topic_parts = topic_suffix.split("/")
        name_parts = internal_name.split("_")
        metric_info = get_metric_by_pattern(topic_parts) or get_metric_by_pattern(
            name_parts
        )

        # The module reported this metric's real unit (or that its value is
        # text): that overrules typing which was only guessed from the topic
        # name ("*.power" -> W while the firmware publishes kW). A definition
        # is never overruled - exact matches never reach this point, and one
        # found by the vehicle lookups inside get_metric_by_pattern is not a
        # generic pattern.
        if ATTR_REPORTED_UNIT in attributes and (
            metric_info is None
            or any(metric_info is pattern for pattern in TOPIC_PATTERNS.values())
        ):
            metric_info = describe_reported_unit(
                metric_info, attributes[ATTR_REPORTED_UNIT]
            )

    # Apply metric info if found
    if metric_info:
        if "device_class" in metric_info:
            result["device_class"] = metric_info["device_class"]
        if "state_class" in metric_info:
            result["state_class"] = metric_info["state_class"]
        if "unit" in metric_info:
            result["native_unit_of_measurement"] = metric_info["unit"]
        if "suggested_unit" in metric_info:
            result["suggested_unit_of_measurement"] = metric_info["suggested_unit"]
        if "entity_category" in metric_info:
            result["entity_category"] = metric_info["entity_category"]
        if "icon" in metric_info:
            result["icon"] = metric_info["icon"]
        if "suggested_display_precision" in metric_info:
            result["suggested_display_precision"] = metric_info[
                "suggested_display_precision"
            ]
        return _with_default_precision(result)

    # If no metric info found, try matching by pattern from TOPIC_PATTERNS
    for pattern, pattern_info in TOPIC_PATTERNS.items():
        if pattern in internal_name.lower() or pattern in topic.lower():
            if "device_class" in pattern_info:
                result["device_class"] = pattern_info["device_class"]
            if "state_class" in pattern_info:
                result["state_class"] = pattern_info["state_class"]
            if "unit" in pattern_info:
                result["native_unit_of_measurement"] = pattern_info["unit"]
            if "entity_category" in pattern_info:
                result["entity_category"] = pattern_info["entity_category"]
            if "icon" in pattern_info:
                result["icon"] = pattern_info["icon"]
            if "suggested_display_precision" in pattern_info:
                result["suggested_display_precision"] = pattern_info[
                    "suggested_display_precision"
                ]
            break

    return _with_default_precision(result)


def _with_default_precision(result: Dict[str, Any]) -> Dict[str, Any]:
    """Show distances as whole numbers unless the metric asks for decimals."""
    if (
        result["device_class"] == SensorDeviceClass.DISTANCE
        and result["suggested_display_precision"] is None
    ):
        result["suggested_display_precision"] = DISTANCE_DISPLAY_PRECISION
    return result


def add_device_specific_attributes(
    attributes: Dict[str, Any], device_class: Any, native_value: Any
) -> Dict[str, Any]:
    """Add attributes based on device class and value."""
    updated_attrs = attributes.copy()

    # Add derived attributes based on entity type
    if device_class is not None:
        # Add specific attributes for different device classes
        if device_class == SensorDeviceClass.BATTERY:
            # Add battery-specific attributes
            if native_value is not None:
                try:
                    value = float(native_value)
                    if value <= 20:
                        updated_attrs["battery_level"] = "low"
                    elif value <= 50:
                        updated_attrs["battery_level"] = "medium"
                    else:
                        updated_attrs["battery_level"] = "high"
                except (ValueError, TypeError):
                    pass

        elif device_class == SensorDeviceClass.TEMPERATURE:
            # Add temperature-specific attributes
            if native_value is not None:
                try:
                    temp = float(native_value)
                    if (
                        "ambient" in updated_attrs.get("category", "").lower()
                        or "cabin" in updated_attrs.get("category", "").lower()
                    ):
                        if temp < 0:
                            updated_attrs["temperature_level"] = "freezing"
                        elif temp < 10:
                            updated_attrs["temperature_level"] = "cold"
                        elif temp < 20:
                            updated_attrs["temperature_level"] = "cool"
                        elif temp < 25:
                            updated_attrs["temperature_level"] = "comfortable"
                        elif temp < 30:
                            updated_attrs["temperature_level"] = "warm"
                        else:
                            updated_attrs["temperature_level"] = "hot"
                except (ValueError, TypeError):
                    pass

    return updated_attrs
