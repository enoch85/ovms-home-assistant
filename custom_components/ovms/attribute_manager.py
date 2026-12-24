"""Attribute manager for OVMS integration."""

import logging
from typing import Dict, Any, Optional, List

from .const import (
    LOGGER_NAME,
    GPS_ACCURACY_MIN_METERS,
    GPS_ACCURACY_MAX_METERS,
    METRIC_ENTITY_TYPE_KEY,
)
from .metrics import get_metric_by_path, get_metric_by_pattern

_LOGGER = logging.getLogger(LOGGER_NAME)


class AttributeManager:
    """Manager for entity attributes."""

    def __init__(self, config: Dict[str, Any]):
        """Initialize the attribute manager."""
        self.config = config

    def prepare_attributes(
        self,
        topic: str,
        category: str,
        parts: List[str],
        metric_info: Optional[Dict] = None,
    ) -> Dict[str, Any]:
        """Prepare entity attributes."""
        try:
            attributes = {
                "topic": topic,
                "category": category,
                "parts": parts,
            }

            # Add additional attributes from metric definition
            if metric_info:
                # Only add attributes that are useful context for the user;
                # filter out entity-level properties handled by HA natively
                for key, value in metric_info.items():
                    if key not in [
                        "name",
                        "device_class",
                        "state_class",
                        "unit",
                        METRIC_ENTITY_TYPE_KEY,
                    ]:
                        attributes[key] = value

            return attributes
        except Exception as ex:
            _LOGGER.exception("Error preparing attributes: %s", ex)
            return {"topic": topic, "category": category}

    def get_gps_attributes(self, topic: str, payload: Any) -> Dict[str, Any]:
        """Extract and prepare GPS-related attributes.

        Handles GPS quality metrics and calculates accuracy in meters.
        Uses v.p.gpssq (signal quality 0-100%) as the primary GPS quality metric.

        Args:
            topic: The MQTT topic containing the GPS data
            payload: The payload value from the topic

        Returns:
            Dictionary of GPS-related attributes including accuracy when calculable

        Note:
            v.p.gpssq: 0-100% where <30 is unusable, >50 is good, >80 is excellent
            See OVMS firmware changes.txt for metric details.
        """
        attributes = {}

        try:
            # Handle GPS Signal Quality (v.p.gpssq)
            # 0-100% where <30 unusable, >50 good, >80 excellent
            if "gpssq" in topic.lower():
                try:
                    value = float(payload) if payload else None
                    attributes["gps_signal_quality"] = value
                    # Signal quality 0-100% maps inversely to accuracy in meters
                    if value is not None:
                        accuracy = max(
                            GPS_ACCURACY_MIN_METERS,
                            GPS_ACCURACY_MAX_METERS - value,
                        )
                        attributes["gps_accuracy"] = accuracy
                        attributes["gps_accuracy_unit"] = "m"
                except (ValueError, TypeError):
                    pass

            elif "gpsspeed" in topic.lower():
                try:
                    value = float(payload) if payload else None
                    attributes["gps_speed"] = value
                except (ValueError, TypeError):
                    pass

        except Exception as ex:
            _LOGGER.exception("Error processing GPS attributes: %s", ex)

        return attributes
