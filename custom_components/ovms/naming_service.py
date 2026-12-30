"""Naming service for OVMS integration."""

from typing import Dict, Any, Optional, List

from .const import (
    LOCATION_ENTITY_NAME,
    VEHICLE_TOPIC_PREFIXES,
)


class EntityNamingService:
    """Service for creating consistent entity names."""

    def __init__(self, config: Dict[str, Any]):
        """Initialize the naming service."""
        self.config = config
        self.vehicle_id = config.get("vehicle_id", "")

    def _vehicle_topic_descriptor(self, parts: List[str]) -> str:
        """Name a vehicle-specific topic from its segments after the prefix.

        Args:
            parts: Topic segments after the vehicle id

        Returns:
            e.g. "V Charge Bcb Power" for
            ["metric", "xsq", "v", "charge", "bcb", "power"], or "" when the
            topic carries no vehicle prefix or nothing follows it.
        """
        for index, part in enumerate(parts):
            if part in VEHICLE_TOPIC_PREFIXES:
                return " ".join(parts[index + 1 :]).replace("_", " ").title()
        return ""

    def create_friendly_name(
        self,
        parts: List[str],
        metric_info: Optional[Dict],
        topic: str,
        raw_name: str,
        metric_defined: bool = True,
    ) -> str:
        """Create an entity name based on topic parts and metric info.

        Args:
            parts: Topic segments after the vehicle id
            metric_info: Metric definition or generic topic pattern, if any
            topic: Full MQTT topic
            raw_name: Underscore-joined topic segments
            metric_defined: False when metric_info is only a generic topic
                pattern ("power", "temp", ...) rather than a definition of
                this metric

        Returns:
            The entity name, without the vehicle: the device carries that.
        """
        # A generic pattern names every topic it matches identically and knows
        # nothing about the vehicle, so an undefined vehicle-specific metric
        # such as xsq.v.charge.bcb.power would read a bare "Power". Describe it
        # by its topic instead, like any other undefined vehicle metric.
        if not metric_defined:
            descriptor = self._vehicle_topic_descriptor(parts)
            if descriptor:
                return descriptor

        if metric_info and "name" in metric_info:
            base_name = metric_info["name"]

            # If topic ends with a number (like /03), append it to the name
            if topic and topic.split("/")[-1].isdigit():
                module_number = topic.split("/")[-1]
                return f"{base_name} {module_number}"

            return base_name

        # Standard handling for other metrics - extract meaningful names from parts
        if parts and len(parts) > 0:
            last_part = parts[-1].replace("_", " ").title()

            return last_part

        # Fallback to cleaned raw name
        return raw_name.replace("_", " ").title() if raw_name else "Unknown"

    def create_device_tracker_name(self) -> str:
        """Create an entity name for the combined device tracker."""
        return LOCATION_ENTITY_NAME
