"""OVMS sensor entities."""

import logging
from typing import Any, Dict, Optional, List
from datetime import datetime

from homeassistant.components.sensor import (
    SensorEntity,
    SensorStateClass,
    SensorDeviceClass,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
    async_dispatcher_send,
)
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util
from ..const import (
    LOGGER_NAME,
    OVMS_TIMESTAMP_DISPLAY_FORMAT,
    SIGNAL_UPDATE_ENTITY,
    VECTOR_MIN_VALUES,
    VECTOR_MIN_VALUES_NUMERIC,
    get_add_entities_signal,
    truncate_state_value,
)
from .parsers import (
    parse_value,
    parse_labeled_vector,
    process_json_payload,
    requires_numeric_value,
    is_special_state_value,
    calculate_median,
)
from .factory import (
    determine_sensor_type,
    add_device_specific_attributes,
    create_cell_sensors,
)
from .duration_formatter import format_duration, parse_duration
from ..metrics.common.tire import TIRE_POSITIONS
from ..metrics.units import ATTR_REPORTED_UNIT

_LOGGER = logging.getLogger(LOGGER_NAME)

# Default setting for creating individual cell sensors
CREATE_INDIVIDUAL_CELL_SENSORS = False

# Attributes that must come from the metric definition on every start rather
# than from storage. "original_*" carry the device class a formatted sensor is
# parsed with, so a stale one keeps a sensor parsing as the type it had before
# an upgrade; the rest are either entity metadata or formatting leftovers.
NON_RESTORABLE_ATTRIBUTES = frozenset(
    (
        "device_class",
        "state_class",
        "unit_of_measurement",
        "unit",
        "last_updated",
        "full_topic",
        "formatted_duration",
        "original_device_class",
        "original_state_class",
        "original_unit",
        "timestamp_object",
    )
)


def restorable_attributes(attributes: Dict[str, Any]) -> Dict[str, Any]:
    """Return the stored attributes that may be carried over on restart."""
    return {
        key: value
        for key, value in attributes.items()
        if key not in NON_RESTORABLE_ATTRIBUTES
    }


def format_sensor_value(value, device_class, attributes):
    """Format sensor value based on device class, returns formatted value."""
    if value is None:
        return None

    if device_class == SensorDeviceClass.DURATION:
        # For duration, store raw value as attribute
        attributes["raw_value"] = value

        # Get the original unit directly from the metric definition in attributes
        original_unit = attributes.get("original_unit")

        # First format with short format (for main display)
        formatted_short = format_duration(value, original_unit, False)

        # Also format with full names for the attribute
        formatted_full = format_duration(value, original_unit, True)

        # Store both values in attributes
        attributes["formatted_value"] = formatted_full
        attributes["formatted_short"] = formatted_short

        # Remove any legacy or debug fields
        for field in [
            "determined_unit",
            "unit_uncertain",
            "unit_defaulted",
            "debug_unit_used",
            "use_full_names",
        ]:
            if field in attributes:
                del attributes[field]

        # Return the short format as the main value
        return formatted_short
    if device_class == SensorDeviceClass.TIMESTAMP:
        # For timestamp, store datetime object as attribute and return ISO string
        attributes["timestamp_object"] = value
        if isinstance(value, datetime):
            # Wall clock only: strftime drops the offset for every zone, where
            # splitting the ISO string on "+" left it behind west of Greenwich
            # ("2026-10-03 at 11:28:28-04:00").
            return value.strftime(OVMS_TIMESTAMP_DISPLAY_FORMAT)
        return str(value)
    # Normal handling - preserve numeric types for HA unit conversion
    # HA requires native_value to be int/float for device_class unit conversion
    # (e.g., suggested_unit_of_measurement) to work correctly
    if isinstance(value, (int, float)):
        return value
    return truncate_state_value(value)


class CellVoltageSensor(SensorEntity, RestoreEntity):
    """Representation of a cell voltage sensor."""

    _attr_has_entity_name = True

    def __init__(
        self,
        unique_id: str,
        name: str,
        topic: str,
        initial_state: Any,
        device_info: DeviceInfo,
        attributes: Dict[str, Any],
        friendly_name: Optional[str] = None,
        hass: Optional[HomeAssistant] = None,
    ):
        """Initialize the sensor."""
        self._attr_unique_id = unique_id
        self._internal_name = name
        self._attr_name = friendly_name or name.replace("_", " ").title()
        self._topic = topic
        self._attr_device_info = device_info or {}
        self._attr_extra_state_attributes = {
            **attributes,
            "topic": topic,
        }
        self.hass: Optional[HomeAssistant] = hass

        # Initialize device class and other attributes
        self._attr_device_class = attributes.get("device_class")
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_native_unit_of_measurement = (
            attributes.get("native_unit_of_measurement")
            or attributes.get("unit_of_measurement")
            or attributes.get("unit")
        )
        self._attr_suggested_unit_of_measurement = attributes.get(
            "suggested_unit_of_measurement"
        )
        self._attr_icon = attributes.get("icon")
        self._attr_suggested_display_precision = attributes.get(
            "suggested_display_precision"
        )

        # For timestamp sensors, set explicit metadata values
        if self._attr_device_class == SensorDeviceClass.TIMESTAMP:
            self._attr_state_class = None
            self._attr_native_unit_of_measurement = None

        # For certain sensors, we need special handling to display formatted values
        if self._attr_device_class in (
            SensorDeviceClass.DURATION,
            SensorDeviceClass.TIMESTAMP,
        ):
            # Store metadata in attributes but clear from entity properties
            self._attr_extra_state_attributes["original_device_class"] = (
                self._attr_device_class
            )

            if self._attr_device_class == SensorDeviceClass.TIMESTAMP:
                self._attr_extra_state_attributes["original_state_class"] = "timestamp"
                self._attr_extra_state_attributes["original_unit"] = "timestamp"
            else:
                self._attr_extra_state_attributes["original_state_class"] = (
                    self._attr_state_class
                )
                self._attr_extra_state_attributes["original_unit"] = (
                    self._attr_native_unit_of_measurement
                )

            # Clear properties so HA doesn't enforce type validation
            self._attr_device_class = None
            self._attr_state_class = None
            self._attr_native_unit_of_measurement = None

        # Parse the value
        if requires_numeric_value(
            self._attr_device_class, self._attr_state_class
        ) and is_special_state_value(initial_state):
            self._parsed_value = None
        else:
            try:
                if isinstance(initial_state, (int, float)) or (
                    isinstance(initial_state, str)
                    and initial_state.replace(".", "", 1).isdigit()
                ):
                    self._parsed_value = float(initial_state)
                else:
                    self._parsed_value = initial_state
            except (ValueError, TypeError):
                self._parsed_value = initial_state

        # Format the value based on original device class for formatted types
        device_class_for_formatting = (
            self._attr_extra_state_attributes.get("original_device_class")
            or self._attr_device_class
        )
        self._attr_native_value = format_sensor_value(
            self._parsed_value,
            device_class_for_formatting,
            self._attr_extra_state_attributes,
        )

    async def async_added_to_hass(self) -> None:
        """Subscribe to updates."""
        await super().async_added_to_hass()

        # Restore previous state if available
        if (state := await self.async_get_last_state()) is not None:
            if state.state not in ["unavailable", "unknown", None]:
                device_class_for_restoring = (
                    self._attr_extra_state_attributes.get("original_device_class")
                    or self._attr_device_class
                )

                if device_class_for_restoring == SensorDeviceClass.TIMESTAMP:
                    if state.attributes and "timestamp_object" in state.attributes:
                        self._parsed_value = state.attributes["timestamp_object"]
                    else:
                        # Try to parse the state if it's a timestamp string
                        self._parsed_value = parse_value(
                            state.state,
                            device_class_for_restoring,
                            SensorStateClass.MEASUREMENT,
                            False,
                        )
                    # Just use the formatted state directly
                    self._attr_native_value = state.state
                elif device_class_for_restoring == SensorDeviceClass.DURATION:
                    # For duration, try to extract raw value from attributes first
                    if state.attributes and "raw_value" in state.attributes:
                        self._parsed_value = state.attributes["raw_value"]
                        # Use the formatted string as the main value
                        device_class_for_formatting = (
                            self._attr_extra_state_attributes.get(
                                "original_device_class"
                            )
                            or self._attr_device_class
                        )
                        self._attr_native_value = format_sensor_value(
                            self._parsed_value,
                            device_class_for_formatting,
                            self._attr_extra_state_attributes,
                        )
                    else:
                        # Try to parse the state if it looks like a formatted duration
                        raw_value = parse_duration(state.state)
                        if raw_value is not None:
                            self._parsed_value = raw_value
                            self._attr_native_value = (
                                state.state
                            )  # Keep the formatted string
                            self._attr_extra_state_attributes["raw_value"] = raw_value
                            self._attr_extra_state_attributes["formatted_short"] = (
                                state.state
                            )

                            # Remove any debug or legacy attributes
                            for field in [
                                "formatted_duration",
                                "determined_unit",
                                "unit_uncertain",
                                "unit_defaulted",
                                "debug_unit_used",
                            ]:
                                if field in self._attr_extra_state_attributes:
                                    del self._attr_extra_state_attributes[field]
                        else:
                            # Just use the state value directly
                            self._attr_native_value = state.state
                else:
                    # For other sensors, use the state directly
                    self._attr_native_value = state.state

            # Restore attributes if available, but clean up inconsistent ones
            if state.attributes:
                self._attr_extra_state_attributes.update(
                    restorable_attributes(state.attributes)
                )

        @callback
        def update_state(payload: Any) -> None:
            """Update the sensor state."""
            # Parse the value
            if requires_numeric_value(
                self._attr_device_class, self._attr_state_class
            ) and is_special_state_value(payload):
                self._parsed_value = None
            else:
                try:
                    if isinstance(payload, (int, float)) or (
                        isinstance(payload, str)
                        and payload.replace(".", "", 1).isdigit()
                    ):
                        self._parsed_value = float(payload)
                    else:
                        self._parsed_value = payload
                except (ValueError, TypeError):
                    self._parsed_value = payload

            # Format the value using original device class for formatted types
            device_class_for_formatting = (
                self._attr_extra_state_attributes.get("original_device_class")
                or self._attr_device_class
            )
            self._attr_native_value = format_sensor_value(
                self._parsed_value,
                device_class_for_formatting,
                self._attr_extra_state_attributes,
            )

            self.async_write_ha_state()

        # Subscribe to updates
        if self.hass:
            self.async_on_remove(
                async_dispatcher_connect(
                    self.hass,
                    f"{SIGNAL_UPDATE_ENTITY}_{self.unique_id}",
                    update_state,
                )
            )


class OVMSSensor(SensorEntity, RestoreEntity):
    """Representation of an OVMS sensor."""

    _attr_has_entity_name = True

    def _is_tire_sensor(self) -> bool:
        """Check if this sensor is a tire-related sensor by topic pattern."""
        tire_patterns = [
            "v.t.pressure",
            "v.t.temp",
            "v.t.health",
            "v.t.alert",
            "v.t.diff",
            "v.t.emgcy",
            "/v/t/pressure",
            "/v/t/temp",
            "/v/t/health",
            "/v/t/alert",
            "/v/t/diff",
            "/v/t/emgcy",
        ]
        return any(pattern in self._topic.lower() for pattern in tire_patterns)

    def tire_sensors(self, payload: Any) -> List["TireSensor"]:
        """Return one sensor per tire for a TPMS pressure or temperature vector.

        Only these have a device class whose unit Home Assistant converts; the
        other tire metrics stay attributes of the vector sensor.
        """
        if not self._is_tire_sensor() or self._attr_device_class not in (
            SensorDeviceClass.PRESSURE,
            SensorDeviceClass.TEMPERATURE,
        ):
            return []
        count = min(len(str(payload).split(",")), len(TIRE_POSITIONS))
        return [TireSensor(self, index, payload) for index in range(count)]

    def __init__(
        self,
        unique_id: str,
        name: str,
        topic: str,
        initial_state: str,
        device_info: DeviceInfo,
        attributes: Dict[str, Any],
        friendly_name: Optional[str] = None,
        hass: Optional[HomeAssistant] = None,
        config_entry_id: Optional[str] = None,
    ) -> None:
        """Initialize the sensor."""
        self._attr_unique_id = unique_id
        self._internal_name = name
        self._attr_name = friendly_name or name.replace("_", " ").title()
        self._topic = topic
        self._config_entry_id = config_entry_id
        self._attr_device_info = device_info or {}
        self._attr_extra_state_attributes = {
            **attributes,
            "topic": topic,
        }
        # Consume the vector config keys (if the metric declares them) into
        # instance state so they drive _try_parse_vector without surfacing as
        # confusing user-facing attributes. See issue #224.
        self._vector_labels = self._attr_extra_state_attributes.pop(
            "vector_attributes", None
        )
        self._vector_state_label = self._attr_extra_state_attributes.pop(
            "vector_state", None
        )
        self.hass: Optional[HomeAssistant] = hass

        # Determine sensor type
        sensor_type = determine_sensor_type(
            self._internal_name, self._topic, self._attr_extra_state_attributes
        )
        # The firmware-reported unit has done its job in determine_sensor_type;
        # like the vector keys above it is wiring, not a user-facing attribute.
        self._attr_extra_state_attributes.pop(ATTR_REPORTED_UNIT, None)
        self._attr_device_class = sensor_type["device_class"]
        self._attr_state_class = sensor_type["state_class"]
        self._attr_native_unit_of_measurement = sensor_type[
            "native_unit_of_measurement"
        ]
        self._attr_entity_category = sensor_type["entity_category"]
        self._attr_icon = sensor_type["icon"]
        self._attr_suggested_display_precision = sensor_type[
            "suggested_display_precision"
        ]
        self._attr_suggested_unit_of_measurement = sensor_type.get(
            "suggested_unit_of_measurement"
        )

        # For timestamp sensors, set explicit metadata values
        if self._attr_device_class == SensorDeviceClass.TIMESTAMP:
            self._attr_state_class = None
            self._attr_native_unit_of_measurement = None

        # For certain sensors, we need special handling to display formatted values
        if self._attr_device_class in (
            SensorDeviceClass.DURATION,
            SensorDeviceClass.TIMESTAMP,
        ):
            # Store metadata in attributes but clear from entity properties
            self._attr_extra_state_attributes["original_device_class"] = (
                self._attr_device_class
            )

            if self._attr_device_class == SensorDeviceClass.TIMESTAMP:
                self._attr_extra_state_attributes["original_state_class"] = "timestamp"
                self._attr_extra_state_attributes["original_unit"] = "timestamp"
            else:
                self._attr_extra_state_attributes["original_state_class"] = (
                    self._attr_state_class
                )
                self._attr_extra_state_attributes["original_unit"] = (
                    self._attr_native_unit_of_measurement
                )

            # Clear properties so HA doesn't enforce type validation
            self._attr_device_class = None
            self._attr_state_class = None
            self._attr_native_unit_of_measurement = None

        # Cell sensor configuration - detect by topic patterns and known cell data metrics
        self._is_cell_sensor = (
            (
                (
                    "cell" in self._topic.lower()
                    or "voltage" in self._topic.lower()
                    or "temp" in self._topic.lower()
                )
                and self._attr_extra_state_attributes.get("category") == "battery"
            )
            or self._attr_extra_state_attributes.get("has_cell_data", False)
            or self._is_tire_sensor()  # All tire metrics have multiple values
        ) and not self._topic.lower().endswith((".no", ".det.min", ".det.max"))

        # Determine stat type based on topic content
        self._stat_type = "cell"  # Default fallback

        if self._is_tire_sensor():
            # For tire sensors, determine the metric type
            if (
                "pressure" in self._topic.lower()
                or "emgcy" in self._topic.lower()
                or "diff" in self._topic.lower()
            ):
                self._stat_type = "pressure"
            elif "temp" in self._topic.lower():
                self._stat_type = "temp"
            elif "health" in self._topic.lower():
                self._stat_type = "health"
            elif "alert" in self._topic.lower():
                self._stat_type = "alert"
            else:
                self._stat_type = "tire"  # fallback for unknown tire metrics
        elif "temp" in self._internal_name.lower():
            self._stat_type = "temp"
        elif "voltage" in self._internal_name.lower():
            self._stat_type = "voltage"

        # Initialize cell sensors tracking
        self._cell_sensors_created = False
        self._cell_sensors = []

        # Parse the value using original device class for formatted types
        device_class_for_parsing = (
            self._attr_extra_state_attributes.get("original_device_class")
            or self._attr_device_class
        )
        state_class_for_parsing = (
            self._attr_extra_state_attributes.get("original_state_class")
            or self._attr_state_class
        )
        handled_numeric_vector = False
        if not self._try_parse_vector(initial_state):
            if not self._is_cell_sensor:
                handled_numeric_vector = self._try_parse_numeric_vector(initial_state)
            if not handled_numeric_vector:
                self._parsed_value = parse_value(
                    initial_state,
                    device_class_for_parsing,
                    state_class_for_parsing,
                    self._is_cell_sensor,
                )

                # Format the value
                self._attr_native_value = format_sensor_value(
                    self._parsed_value,
                    device_class_for_parsing,
                    self._attr_extra_state_attributes,
                )

        # Extract additional attributes
        if (
            self._is_cell_sensor
            and isinstance(initial_state, str)
            and "," in initial_state
        ):
            self._handle_cell_values(initial_state)
        elif not handled_numeric_vector:
            updated_attrs = process_json_payload(
                initial_state,
                self._attr_extra_state_attributes,
                self._internal_name,
                self._is_cell_sensor,
                self._stat_type,
            )
            self._attr_extra_state_attributes.update(updated_attrs)

        # Add device-specific attributes
        updated_attrs = add_device_specific_attributes(
            self._attr_extra_state_attributes,
            device_class_for_parsing,
            self._parsed_value,
        )
        self._attr_extra_state_attributes.update(updated_attrs)

    async def async_added_to_hass(self) -> None:
        """Subscribe to updates."""
        await super().async_added_to_hass()

        # Restore previous state if available
        if (state := await self.async_get_last_state()) is not None:
            if state.state not in ["unavailable", "unknown", None]:
                device_class_for_restoring = (
                    self._attr_extra_state_attributes.get("original_device_class")
                    or self._attr_device_class
                )

                if device_class_for_restoring == SensorDeviceClass.TIMESTAMP:
                    if state.attributes and "timestamp_object" in state.attributes:
                        self._parsed_value = state.attributes["timestamp_object"]
                    else:
                        # Try to parse the state if it's a timestamp string
                        self._parsed_value = parse_value(
                            state.state,
                            device_class_for_restoring,
                            self._attr_state_class,
                            self._is_cell_sensor,
                        )
                    # Just use the formatted state directly
                    self._attr_native_value = state.state
                elif device_class_for_restoring == SensorDeviceClass.DURATION:
                    # For duration, try to extract raw value from attributes first
                    if state.attributes and "raw_value" in state.attributes:
                        self._parsed_value = state.attributes["raw_value"]
                        # Use the formatted string as the main value
                        device_class_for_formatting = (
                            self._attr_extra_state_attributes.get(
                                "original_device_class"
                            )
                            or self._attr_device_class
                        )
                        self._attr_native_value = format_sensor_value(
                            self._parsed_value,
                            device_class_for_formatting,
                            self._attr_extra_state_attributes,
                        )
                    else:
                        # Try to parse the state if it looks like a formatted duration
                        raw_value = parse_duration(state.state)
                        if raw_value is not None:
                            self._parsed_value = raw_value
                            self._attr_extra_state_attributes["raw_value"] = raw_value
                            self._attr_native_value = (
                                state.state
                            )  # Keep the formatted string
                            self._attr_extra_state_attributes["formatted_short"] = (
                                state.state
                            )

                            # Remove any debug or legacy attributes
                            for field in [
                                "formatted_duration",
                                "determined_unit",
                                "unit_uncertain",
                                "unit_defaulted",
                                "debug_unit_used",
                            ]:
                                if field in self._attr_extra_state_attributes:
                                    del self._attr_extra_state_attributes[field]
                        else:
                            # Just use the state value directly
                            self._attr_native_value = state.state
                # Any other sensor keeps the value of the live MQTT payload it
                # was created from; the stored state is never adopted. It is the
                # DISPLAYED state (°F or mi for a native °C or km, which Home
                # Assistant would then convert a second time), it may be text
                # from before the metric became numeric (Home Assistant then
                # rejects the entity), and it is older than what the module just
                # sent. When the module sent no value the state is unknown until
                # it does - retained topics and the startup metric refresh see
                # to that. Storing the native value instead (RestoreSensor) is no
                # way out: Home Assistant keeps the restore data of ALL entities
                # in one file, and a value it cannot store - a SIM's 20 digit
                # ICCID parsed as an integer - fails that whole file.

            # Restore attributes if available, but clean up inconsistent ones
            if state.attributes:
                self._attr_extra_state_attributes.update(
                    restorable_attributes(state.attributes)
                )

        @callback
        def update_state(payload: str) -> None:
            """Update the sensor state."""
            # Parse the value using original values
            device_class_for_parsing = (
                self._attr_extra_state_attributes.get("original_device_class")
                or self._attr_device_class
            )
            state_class_for_parsing = (
                self._attr_extra_state_attributes.get("original_state_class")
                or self._attr_state_class
            )

            # Fixed-position vector metrics (e.g. contactor cycles) carry a
            # distinct meaning per element; handle them before the generic
            # comma-averaging so the state is the chosen element, not a mean.
            if self._try_parse_vector(payload):
                self.async_write_ha_state()
                return

            handled_numeric_vector = False
            if not self._is_cell_sensor:
                handled_numeric_vector = self._try_parse_numeric_vector(payload)

            if not handled_numeric_vector:
                self._parsed_value = parse_value(
                    payload,
                    device_class_for_parsing,
                    state_class_for_parsing,
                    self._is_cell_sensor,
                )

                # Format the value
                self._attr_native_value = format_sensor_value(
                    self._parsed_value,
                    device_class_for_parsing,
                    self._attr_extra_state_attributes,
                )

            # Process the payload for attributes
            if self._is_cell_sensor and isinstance(payload, str) and "," in payload:
                self._handle_cell_values(payload)
            elif not handled_numeric_vector:
                updated_attrs = process_json_payload(
                    payload,
                    self._attr_extra_state_attributes,
                    self._internal_name,
                    self._is_cell_sensor,
                    self._stat_type,
                )
                self._attr_extra_state_attributes.update(updated_attrs)

            # Add device-specific attributes
            updated_attrs = add_device_specific_attributes(
                self._attr_extra_state_attributes,
                device_class_for_parsing,
                self._parsed_value,
            )
            self._attr_extra_state_attributes.update(updated_attrs)

            self.async_write_ha_state()

        # Subscribe to updates
        if self.hass:
            self.async_on_remove(
                async_dispatcher_connect(
                    self.hass,
                    f"{SIGNAL_UPDATE_ENTITY}_{self.unique_id}",
                    update_state,
                )
            )

    def _try_parse_vector(self, payload: Any) -> bool:
        """Apply config-driven vector handling if the metric declares it.

        A metric definition can declare ``vector_attributes`` (ordered labels,
        one per CSV position) and ``vector_state`` (the label whose value is the
        sensor state). When present and the payload is a usable CSV vector, the
        chosen element becomes the native value and every labelled element is
        exposed as an attribute. Returns True when it handled the payload, so
        the caller skips the default comma-averaging. No-op (returns False) for
        every metric that doesn't declare a vector, so existing sensors are
        unaffected. See OVMS metric xsq.bms.contactor.cycles and issue #224.
        """
        labels = self._vector_labels
        state_label = self._vector_state_label
        if not labels or not state_label:
            return False

        state_value, vector_attrs = parse_labeled_vector(payload, labels, state_label)
        if state_value is None:
            return False

        self._parsed_value = state_value
        self._attr_native_value = state_value
        self._attr_extra_state_attributes.update(vector_attrs)
        return True

    def _try_parse_numeric_vector(self, payload: Any) -> bool:
        """Render an undeclared comma-separated numeric vector cleanly.

        Some OVMS metrics publish a comma-separated list of numbers (e.g. the VW
        e-Up ``xvu.b.time.parked.state`` 6x8 park-time matrix) for which there is
        no single natural scalar and whose raw form exceeds Home Assistant's
        255-character state limit. Mirror the cell-sensor presentation: expose
        the median as the state and the full series plus min/max/mean/count as
        attributes. Only fires for a genuine numeric vector (>=
        VECTOR_MIN_VALUES all-numeric elements) that no other handler claimed,
        so scalars, short tuples and labelled vectors are unaffected. A sensor
        that must be numeric cannot show a short tuple as text - it used to
        end up unknown - so for those VECTOR_MIN_VALUES_NUMERIC applies.
        Returns True when it handled the payload.
        """
        if not isinstance(payload, str) or "," not in payload:
            return False
        parts = [p.strip() for p in payload.split(",") if p.strip()]
        min_values = (
            VECTOR_MIN_VALUES_NUMERIC
            if requires_numeric_value(self._attr_device_class, self._attr_state_class)
            else VECTOR_MIN_VALUES
        )
        if len(parts) < min_values:
            return False
        try:
            values = [float(p) for p in parts]
        except (ValueError, TypeError):
            return False

        median = round(calculate_median(values), 4)
        self._parsed_value = median
        self._attr_native_value = median
        self._attr_extra_state_attributes["values"] = values
        self._attr_extra_state_attributes["count"] = len(values)
        self._attr_extra_state_attributes["median"] = median
        self._attr_extra_state_attributes["min"] = min(values)
        self._attr_extra_state_attributes["max"] = max(values)
        self._attr_extra_state_attributes["mean"] = round(sum(values) / len(values), 4)
        return True

    def _handle_cell_values(self, payload: str) -> None:
        """Handle cell values in payload."""
        try:
            # Parse comma-separated values
            values = [
                float(part.strip()) for part in payload.split(",") if part.strip()
            ]
            if not values:
                return

            # Store values with consistent naming
            self._attr_extra_state_attributes[f"{self._stat_type}_values"] = values
            self._attr_extra_state_attributes["count"] = len(values)

            # Remove legacy names
            for old_key in ["cell_values", "values", "cell_count"]:
                if old_key in self._attr_extra_state_attributes and (
                    old_key != "cell_values" or self._stat_type != "cell"
                ):
                    del self._attr_extra_state_attributes[old_key]

            # Calculate statistics
            self._attr_extra_state_attributes["median"] = calculate_median(values)
            self._attr_extra_state_attributes["min"] = min(values)
            self._attr_extra_state_attributes["max"] = max(values)

            # Remove legacy stats
            for legacy_key in ["min_value", "max_value", "mean_value", "median_value"]:
                if legacy_key in self._attr_extra_state_attributes:
                    del self._attr_extra_state_attributes[legacy_key]

            # Update individual values
            # First clear existing attributes - be more aggressive for tire sensors
            keys_to_remove = []
            for key in self._attr_extra_state_attributes.keys():
                # Remove any numeric cell/pressure/temp/etc attributes
                if any(
                    key.startswith(prefix)
                    for prefix in [
                        "cell_",
                        "voltage_",
                        "temp_",
                        "value_",
                        "pressure_",
                        "health_",
                        "alert_",
                        "tire_",
                    ]
                ):
                    key_parts = key.split("_")
                    if len(key_parts) >= 2:
                        # Remove if second part is numeric or tire position
                        if key_parts[1].isdigit() or key_parts[1].lower() in [
                            "fl",
                            "fr",
                            "rl",
                            "rr",
                            "1",
                            "2",
                            "3",
                            "4",
                        ]:
                            keys_to_remove.append(key)
                # Also remove standalone "Cell X" or "Pressure X" attributes
                elif (
                    key.startswith("Cell ")
                    or key.startswith("Pressure ")
                    or key.startswith("Temperature ")
                ):
                    keys_to_remove.append(key)

            # Remove the identified keys
            for key in keys_to_remove:
                del self._attr_extra_state_attributes[key]

            # Add new values with appropriate naming
            for i, val in enumerate(values):
                if self._is_tire_sensor() and i < 4:
                    # Use tire position codes for any tire sensor
                    position_name, position_code = TIRE_POSITIONS[i]
                    self._attr_extra_state_attributes[
                        f"{self._stat_type}_{position_code}"
                    ] = val
                else:
                    # Use numeric naming for other sensors
                    self._attr_extra_state_attributes[f"{self._stat_type}_{i+1}"] = val

            # Tire vectors represent four separate measurements. Create their
            # entities after the first payload and update them on later ones.
            if self._is_tire_sensor():
                if not self._cell_sensors_created:
                    self._create_cell_sensors(values)
                else:
                    self._update_cell_sensor_values(values)

            # Update cell sensors if created
            if (
                hasattr(self, "_cell_sensors_created")
                and self._cell_sensors_created
                and CREATE_INDIVIDUAL_CELL_SENSORS
            ):
                self._update_cell_sensor_values(values)
        except Exception as ex:
            _LOGGER.exception("Error handling cell values: %s", ex)

    def _update_cell_sensor_values(self, cell_values: List[float]) -> None:
        """Update existing cell sensors."""
        if not self.hass or not hasattr(self, "_cell_sensors"):
            return

        for i, value in enumerate(cell_values):
            if i < len(self._cell_sensors):
                cell_id = self._cell_sensors[i]
                async_dispatcher_send(
                    self.hass,
                    f"{SIGNAL_UPDATE_ENTITY}_{cell_id}",
                    value,
                )

    def _create_cell_sensors(self, cell_values: List[float]) -> None:
        """Create individual sensors for each cell value."""
        if self._cell_sensors_created or not self.hass:
            return

        # Extract vehicle_id
        vehicle_id = (self.unique_id or "unknown").split("_")[0]

        # Create sensor configs
        device_info_dict: Dict[str, Any] = {}
        if self.device_info:
            if isinstance(self.device_info, dict):
                device_info_dict = self.device_info  # type: ignore
            else:
                # Extract relevant fields from DeviceInfo
                try:
                    device_info_dict = {
                        "identifiers": getattr(self.device_info, "identifiers", set()),
                        "name": getattr(self.device_info, "name", ""),
                        "manufacturer": getattr(self.device_info, "manufacturer", ""),
                        "model": getattr(self.device_info, "model", ""),
                    }
                except Exception:
                    device_info_dict = {}
        sensor_configs = create_cell_sensors(
            self._topic,
            cell_values,
            vehicle_id,
            self.unique_id or "unknown",
            self._config_entry_id,
            device_info_dict,
            {
                "name": self.name,
                "category": self._attr_extra_state_attributes.get(
                    "category", "battery"
                ),
                "device_class": self._attr_device_class,
                "unit_of_measurement": self._attr_native_unit_of_measurement,
            },
            self._is_tire_sensor() or CREATE_INDIVIDUAL_CELL_SENSORS,
        )

        # Store cell sensor IDs
        self._cell_sensors = [config["unique_id"] for config in sensor_configs]
        self._cell_sensors_created = True

        # Add entities
        if sensor_configs:
            async_dispatcher_send(
                self.hass,
                get_add_entities_signal(self._config_entry_id),
                {
                    "entity_type": "sensor",
                    "cell_sensors": sensor_configs,
                    "parent_entity": self.entity_id,
                },
            )


class TireSensor(SensorEntity):
    """One tire of a TPMS vector metric (v.t.pressure, v.t.temp).

    Home Assistant converts the unit of a state, never of an attribute, so the
    per-tire attributes of the vector sensor can only be shown in kPa and °C.
    Follows the vector's topic itself, so it keeps working when the vector
    sensor is disabled.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, vector: OVMSSensor, index: int, payload: Any) -> None:
        """Initialize the sensor for tire ``index`` of ``vector``."""
        position, code = TIRE_POSITIONS[index]
        self._index = index
        self._signal = f"{SIGNAL_UPDATE_ENTITY}_{vector.unique_id}"
        self._attr_unique_id = f"{vector.unique_id}_{code.lower()}"
        self._attr_name = f"{vector.name} {position.replace('_', ' ').title()}"
        self._attr_device_info = vector.device_info
        self._attr_device_class = vector.device_class
        self._attr_native_unit_of_measurement = vector.native_unit_of_measurement
        self._set_value(payload)

    def _set_value(self, payload: Any) -> None:
        """Take this tire's value from the comma-separated vector."""
        try:
            self._attr_native_value = float(str(payload).split(",")[self._index])
        except (IndexError, ValueError):
            self._attr_native_value = None

    async def async_added_to_hass(self) -> None:
        """Follow the updates of the vector's topic."""

        @callback
        def update_state(payload: Any) -> None:
            self._set_value(payload)
            self.async_write_ha_state()

        self.async_on_remove(
            async_dispatcher_connect(self.hass, self._signal, update_state)
        )
