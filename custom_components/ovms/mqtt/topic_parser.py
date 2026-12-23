"""Topic parser for OVMS MQTT messages."""

import logging
import re

from .. import metrics
from ..const import (
    LOGGER_NAME,
    CONF_TOPIC_BLACKLIST,
    STATUS_ENTITY_NAME,
    LOCK_TYPES,
    SWITCH_TYPES,
    SYSTEM_TOPIC_BLACKLIST,
    LEGACY_TOPIC_BLACKLIST,
    COMBINED_TOPIC_BLACKLIST,
    USER_TOPIC_BLACKLIST,
    METRIC_ENTITY_TYPE_KEY,
)
from ..metrics import (
    BINARY_METRICS,
    TOPIC_PATTERNS,
    get_metric_by_path,
    get_metric_by_pattern,
)
from ..metrics.units import ATTR_REPORTED_UNIT

_LOGGER = logging.getLogger(LOGGER_NAME)

EntityData = dict[str, object]


class TopicParser:
    """Parser for OVMS MQTT topics."""

    def __init__(self, config: dict[str, object], entity_registry: object):
        """Initialize the topic parser."""
        self.config = config
        self.entity_registry = entity_registry
        self.structure_prefix = self._format_structure_prefix()
        self.coordinate_entities_created = (
            {}
        )  # Track which coordinate entities we've created
        # What the module reported for its metrics (metric path -> Home
        # Assistant unit, or None for a text value), filled in by the MQTT
        # client once known. Empty until then, and on firmware that cannot
        # report it.
        self.reported_units: dict[str, str | None] = {}

        # Initialize topic blacklist from user configuration (defaults to system patterns)
        configured_blacklist = config.get(CONF_TOPIC_BLACKLIST, SYSTEM_TOPIC_BLACKLIST)
        self.topic_blacklist = self._normalize_blacklist(configured_blacklist)

    def _format_structure_prefix(self) -> str:
        """Format the topic structure prefix based on configuration."""
        try:
            structure = self.config.get(
                "topic_structure", "{prefix}/{mqtt_username}/{vehicle_id}"
            )
            prefix = self.config.get("topic_prefix", "ovms")
            vehicle_id = self.config.get("vehicle_id", "")
            mqtt_username = self.config.get("mqtt_username", "")

            # Whitespace is stripped at config-entry load time
            # (see _sanitize_persisted_topic_structure in __init__.py).
            structure_prefix = structure.format(
                prefix=prefix,
                vehicle_id=vehicle_id,
                mqtt_username=mqtt_username,
            )

            return structure_prefix
        except Exception as ex:
            _LOGGER.exception("Error formatting structure prefix: %s", ex)
            # Fallback to a simple default
            prefix = self.config.get("topic_prefix", "ovms")
            vehicle_id = self.config.get("vehicle_id", "")
            return f"{prefix}/{vehicle_id}"

    def is_per_client_topic(self, topic: str) -> bool:
        """Return True if ``topic`` lives in the per-client subtree.

        Per OVMS MQTT conventions the path after the structure prefix uses
        ``client/`` for per-client state — commands, responses, requests, and
        config queries. Other OVMS clients (mobile apps, second HA instances,
        shared-vehicle users) publish under client/{their_client_id}/... and
        must be excluded from entity discovery, cache, and dispatch. See
        issue #216.
        """
        if topic.startswith(self.structure_prefix):
            suffix = topic[len(self.structure_prefix) :].lstrip("/")
        else:
            vehicle_id = self.config.get("vehicle_id", "")
            if not vehicle_id:
                return False
            marker = f"/{vehicle_id}/"
            if marker not in topic:
                return False
            suffix = topic.split(marker, 1)[1]
        return suffix.startswith("client/") or suffix == "client"

    def parse_topic(self, topic: str, payload: str) -> EntityData | None:
        """Parse a topic to determine the entity type and info."""
        try:
            _LOGGER.debug("Parsing topic: %s", topic)

            # The integration's own online status, not a metric such as
            # xrt.v.b.status
            if topic == f"{self.structure_prefix}/status":
                vehicle_id = self.config.get("vehicle_id", "")
                attributes = {"topic": topic, "category": "diagnostic"}
                friendly_name = STATUS_ENTITY_NAME
                return {
                    "entity_type": "binary_sensor",
                    "name": f"ovms_{vehicle_id}_status",
                    "friendly_name": friendly_name,
                    "attributes": attributes,
                }

            # Skip blacklisted topics
            if self.topic_blacklist:
                for pattern in self.topic_blacklist:
                    if pattern in topic:
                        _LOGGER.debug(
                            "Skipping blacklisted topic pattern '%s': %s",
                            pattern,
                            topic,
                        )
                        return None

            # Check if topic matches our structure prefix
            if not topic.startswith(self.structure_prefix):
                # Alternative check for different username pattern but same vehicle ID
                vehicle_id = self.config.get("vehicle_id", "")
                prefix = self.config.get("topic_prefix", "")
                if (
                    vehicle_id
                    and prefix
                    and f"/{vehicle_id}/" in topic
                    and topic.startswith(prefix)
                ):
                    # Extract parts after vehicle ID
                    parts = topic.split(f"/{vehicle_id}/", 1)
                    if len(parts) > 1:
                        topic_suffix = parts[1]
                    else:
                        return None
                else:
                    return None
            else:
                # Extract the normal way
                topic_suffix = topic[len(self.structure_prefix) :].lstrip("/")

            if not topic_suffix:
                return None

            # Split the remaining path into parts
            parts = topic_suffix.split("/")
            parts = [p for p in parts if p]

            # Log the topic and the derived parts only during initial setup
            # This prevents the "logging too frequently" warning
            if len(parts) < 5:  # Only log for shorter, likely important paths
                _LOGGER.debug(
                    f"Pre-categorization: Topic='{topic}', Suffix='{topic_suffix}', Derived Parts='{parts}'"
                )

            if len(parts) < 2:
                return None

            # Skip the entire /client/ subtree - per OVMS MQTT conventions it is
            # reserved for per-client state (commands at client/rr/command,
            # responses at client/rr/response, and per-client request/config
            # paths at client/{client_id}/...). Other OVMS clients (e.g. the
            # OVMS Connect mobile app, a second HA instance, shared-vehicle
            # users) publish under client/{their_client_id}/... and would
            # otherwise be discovered as bogus entities. See issue #216.
            if parts[0] == "client":
                return None

            # Convert the topic parts into a dotted metric-definition path
            metric_path = self._convert_to_metric_path(parts)

            # Determine entity type and category
            entity_type = self._determine_entity_type(parts, metric_path, topic)
            # Use centralized category determination from metrics module
            category = metrics.determine_category_from_topic(parts)

            # Additional logging for GPS location topics
            if any(
                keyword in topic.lower() for keyword in ["latitude", "longitude", "gps"]
            ) or (len(parts) >= 2 and parts[0] == "v" and parts[1] == "p"):
                _LOGGER.info(
                    f"GPS Location Topic Processing - Topic: {topic}, Parts: {parts}, Category: {category}"
                )

            # Create entity name and add extra attributes
            raw_name = "_".join(parts) if parts else "unknown"
            vehicle_id = self.config.get("vehicle_id", "")
            name = f"ovms_{vehicle_id}_{raw_name}"

            # Get metric info for later use
            metric_info = get_metric_by_path(metric_path)
            if not metric_info:
                metric_info = get_metric_by_pattern(parts)

            # A generic topic pattern ("power", "temp", ...) is a guess from the
            # topic name, not a definition of this metric: its unit may be wrong
            # and its name is shared by every topic it matches.
            metric_defined = metric_info is not None and not any(
                metric_info is pattern for pattern in TOPIC_PATTERNS.values()
            )

            # Hand the firmware-reported unit to the sensor, which resolves its
            # own typing from the topic. Definitions stay authoritative.
            if (
                metric_path in self.reported_units
                and not metric_defined
                and entity_type == "sensor"
            ):
                metric_info = {
                    **(metric_info or {}),
                    ATTR_REPORTED_UNIT: self.reported_units[metric_path],
                }

            # Prepare basic attributes
            attributes = {
                "topic": topic,
                "category": category,
                "parts": parts,
            }

            return {
                "entity_type": entity_type,
                "name": name,
                "raw_name": raw_name,
                "parts": parts,
                "metric_path": metric_path,
                "metric_info": metric_info,
                "metric_defined": metric_defined,
                "attributes": attributes,
                "priority": 5 if "version" in name.lower() else 0,
            }

        except Exception as ex:
            _LOGGER.exception("Error parsing topic: %s", ex)
            return None

    def get_related_entities(self, primary_entity: EntityData) -> list[EntityData]:
        """Get additional entities that should be created alongside the primary entity.

        For controllable metrics, this creates related control entities that allow
        the user to operate the feature via Home Assistant.

        Args:
            primary_entity: The primary entity data from parse_topic()

        Returns:
            List of related entity configurations (may be empty)
        """
        related_entities = []

        try:
            metric_path = primary_entity.get("metric_path")
            if not metric_path:
                return related_entities

            if metric_path in LOCK_TYPES:
                lock_entity = self._build_related_control_entity(
                    primary_entity,
                    "lock",
                    LOCK_TYPES[metric_path],
                )
                if lock_entity is not None:
                    related_entities.append(lock_entity)

            # Check if this metric has an associated switch control
            if metric_path in SWITCH_TYPES:
                switch_entity = self._build_related_control_entity(
                    primary_entity,
                    "switch",
                    SWITCH_TYPES[metric_path],
                )
                if switch_entity is not None:
                    related_entities.append(switch_entity)

        except Exception as ex:
            _LOGGER.exception("Error getting related entities: %s", ex)

        return related_entities

    def _build_related_control_entity(
        self,
        primary_entity: EntityData,
        entity_type: str,
        control_config: dict[str, object],
    ) -> EntityData | None:
        """Build a related control entity for a primary metric entity."""
        metric_path = primary_entity.get("metric_path", "")
        if entity_type == "switch":
            required_keys = ("on_command", "off_command")
            config_key = "switch_config"
        else:
            required_keys = ("lock_command", "unlock_command")
            config_key = "lock_config"

        missing_keys = [key for key in required_keys if not control_config.get(key)]
        if missing_keys:
            _LOGGER.warning(
                "%s configuration for %s is missing required keys %s, skipping entity creation",
                entity_type.title(),
                metric_path,
                ", ".join(missing_keys),
            )
            return None

        _LOGGER.info("Creating %s entity for metric %s", entity_type, metric_path)

        base_name = primary_entity.get("name", "")
        raw_name = primary_entity.get("raw_name", "")
        friendly_name = control_config.get("name")

        if entity_type == "switch":
            entity_name = f"{base_name}_switch"
            entity_raw_name = f"{raw_name}_switch"
        else:
            entity_name = base_name
            entity_raw_name = raw_name

        return {
            "entity_type": entity_type,
            "name": entity_name,
            "friendly_name": friendly_name,
            "raw_name": entity_raw_name,
            "parts": primary_entity.get("parts", []),
            "metric_path": metric_path,
            "metric_info": primary_entity.get("metric_info"),
            "attributes": primary_entity.get("attributes", {}).copy(),
            "priority": primary_entity.get("priority", 0),
            config_key: {
                **{key: control_config.get(key) for key in required_keys},
                "icon": control_config.get("icon"),
                "type": control_config.get("type"),
                "state_metric": metric_path,
            },
        }

    def _convert_to_metric_path(self, parts: list[str]) -> str:
        """Convert topic parts to a dotted metric-definition path.

        Strips the leading topic-type segment ("metric"/"status"/"notify") so
        the remainder matches the dotted keys in the metric definitions, e.g.
        ``["metric", "xvu", "b", "soc"]`` -> ``"xvu.b.soc"``. This is uniform for
        every vehicle prefix (xvu/xsq/xse/xmg/xnl/xrt) and the generic ``v.*``
        metrics - no per-prefix special-casing is needed. (The previous per-prefix
        branches just re-joined the same parts and left a spurious "metric."
        prefix on those five cars, which ``get_metric_by_path`` then had to
        tolerate; Smart ED never had a branch and resolved correctly here.)
        """
        if len(parts) >= 2 and parts[0] in ["metric", "status", "notify"]:
            return ".".join(parts[1:])

        return ".".join(parts)

    def _determine_entity_type(
        self, parts: list[str], metric_path: str, topic: str
    ) -> str:
        """Determine the entity type based on topic parts and metric info."""
        # Check if this should be a binary sensor
        if self._should_be_binary_sensor(parts, metric_path):
            return "binary_sensor"

        # Check for commands/switches.
        # Match parts exactly rather than as substrings; otherwise topic
        # names like "cabinsetpoint" or "reset" would falsely match "set"
        # and be created as switches instead of numeric sensors.
        switch_keywords = {"switch", "toggle", "set", "enable", "disable"}
        if "command" in parts or any(part.lower() in switch_keywords for part in parts):
            return "switch"

        # GPS metrics should be sensors
        if self._is_gps_metric_topic(parts, "_".join(parts), topic):
            return "sensor"

        # Default to sensor
        return "sensor"

    def _should_be_binary_sensor(self, parts: list[str], metric_path: str) -> bool:
        """Determine if topic should be a binary sensor."""
        try:
            # Check if this is a known binary metric
            if metric_path in BINARY_METRICS:
                return True

            # Check if the metric info defines it as a binary sensor
            metric_info = get_metric_by_path(metric_path)
            if not metric_info:
                metric_info = get_metric_by_pattern(parts)

            # A definition can pin the platform where neither its device class
            # nor its topic name tells: text whose topic contains a binary
            # keyword ("heat", "error"), or a yes/no metric that no binary
            # device class describes.
            if metric_info and metric_info.get(METRIC_ENTITY_TYPE_KEY):
                return metric_info[METRIC_ENTITY_TYPE_KEY] == "binary_sensor"

            if metric_info and "device_class" in metric_info:
                # Check if the device class is from binary_sensor
                if hasattr(metric_info["device_class"], "__module__"):
                    return "binary_sensor" in metric_info["device_class"].__module__

            # An explicit numeric sensor definition (a unit or a sensor
            # state_class) wins over the keyword heuristic below; otherwise a
            # metric whose topic merely contains a binary keyword (e.g. "cool"
            # inside "cooling", or "fan") would be wrongly forced to on/off.
            if metric_info and (
                metric_info.get("unit") is not None
                or metric_info.get("state_class") is not None
            ):
                return False

            # Check for binary patterns in name
            name_lower = "_".join(parts).lower()
            binary_keywords = [
                "active",
                "enabled",
                "running",
                "connected",
                "locked",
                "door",
                "charging",
                "fan",  # Added for MG ZS-EV radiator fan
                "relay",  # Added for MG ZS-EV relays
                "error",  # Added for MG ZS-EV battery error
                "auth",  # Added for MG ZS-EV auth
                "polling",  # Added for MG ZS-EV polling
                "heat",  # Added for Nissan Leaf remote heat
                "cool",  # Added for Nissan Leaf remote cool
                "granted",  # Added for Nissan Leaf heater granted
                "present",  # Added for Nissan Leaf heater present
                "requested",  # Added for Nissan Leaf heat requested
                "progress",  # Added for Nissan Leaf request in progress
                "quick",  # Added for Nissan Leaf quick charge status
                "auto",  # Added for Nissan Leaf auto HVAC
            ]

            # Special handling for "on" to avoid false matches
            has_on_word = bool(re.search(r"\bon\b", name_lower))

            # Check for any other binary keywords
            has_binary_keyword = any(
                keyword in name_lower for keyword in binary_keywords
            )

            if has_on_word or has_binary_keyword:
                # Exclude certain words that might contain binary keywords but are numeric
                exclusions = [
                    "power",
                    "energy",
                    "duration",
                    "consumption",
                    "acceleration",
                    "direction",
                    "monotonic",
                ]
                # Check if name contains any exclusions
                if not any(exclusion in name_lower for exclusion in exclusions):
                    return True

            return False
        except Exception as ex:
            _LOGGER.exception("Error determining if should be binary sensor: %s", ex)
            return False

    def _is_coordinate_topic(self, parts: list[str], name: str, topic: str) -> bool:
        """Check if topic is a latitude/longitude coordinate topic.

        These topics contain actual location coordinates.
        """
        # Define strict coordinate keywords - only these will create device trackers
        coordinate_keywords = ["latitude", "lat", "longitude", "long", "lon", "lng"]

        # Only match exact coordinate keywords, not any topic containing "gps"
        for keyword in coordinate_keywords:
            # Check in topic name
            if keyword == name.lower():
                return True

            # Check for exact match in parts
            if any(part.lower() == keyword for part in parts):
                return True

            # Check in full topic path for exact coordinate matches
            if f"/p/{keyword}" in topic.lower() or f".p.{keyword}" in topic.lower():
                return True

        # For multi-part words like "v_p_latitude", we need additional check
        if any(
            part.lower().endswith("_latitude") or part.lower().endswith("_longitude")
            for part in parts
        ):
            return True

        return False

    def _is_gps_metric_topic(self, parts: list[str], name: str, topic: str) -> bool:
        """Check if topic is a GPS-related metric that should be a sensor."""
        gps_keywords = ["gpshdop", "gpssq", "gpsmode", "gpsspeed", "gpstime", "gps"]

        # Distinctive GPS keywords are safe as substrings, but coordinate
        # keywords ("lat"/"lon"/...) must be matched precisely - otherwise an
        # unrelated metric like "isolation" (contains "lat") is misread as a GPS
        # coordinate and loses its unit/icon. Reuse the exact coordinate check.
        if any(keyword in topic.lower() for keyword in gps_keywords):
            return True

        return self._is_coordinate_topic(parts, name, topic)

    def _normalize_blacklist(self, blacklist: object) -> list[str]:
        """Normalize the blacklist format to always be a list of patterns."""
        if not blacklist:
            return []

        # If it's already a list, use it directly
        if isinstance(blacklist, list):
            return [str(item) for item in blacklist if item]

        # Convert string to list (handling comma-separated input from UI)
        if isinstance(blacklist, str):
            return [x.strip() for x in blacklist.split(",") if x.strip()]

        # Fallback to system defaults
        return SYSTEM_TOPIC_BLACKLIST
