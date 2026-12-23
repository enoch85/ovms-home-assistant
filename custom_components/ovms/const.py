"""Constants for the OVMS integration."""

# Re-exported constants from Home Assistant for convenience
from homeassistant.const import (  # noqa: W0611
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_PROTOCOL,
)
from homeassistant.const import (
    DEGREE,
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfEnergyDistance,
    UnitOfLength,
    UnitOfPower,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
    UnitOfTime,
)

DOMAIN = "ovms"
CONFIG_VERSION = 6

OVMS_DEVICE_MANUFACTURER = "Open Vehicles"
OVMS_DEVICE_MODEL = "OVMS Module"

# Where users are asked to report problems (same as manifest.json issue_tracker).
ISSUE_TRACKER_URL = "https://github.com/enoch85/ovms-home-assistant/issues"

# Custom measurement units without a Home Assistant constant.
UNIT_AMPERE_HOUR = "Ah"

# Metric definition key that pins the entity platform ("sensor" or
# "binary_sensor") where neither the device class nor the topic name tells
# (TopicParser._should_be_binary_sensor). Wiring only, never an attribute.
METRIC_ENTITY_TYPE_KEY = "entity_type"


# Configuration
CONF_VEHICLE_ID = "vehicle_id"
CONF_QOS = "qos"
CONF_TOPIC_PREFIX = "topic_prefix"
CONF_CLIENT_ID = "client_id"
CONF_UNIT_SYSTEM = "unit_system"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_MQTT_USERNAME = "mqtt_username"
CONF_TOPIC_STRUCTURE = "topic_structure"
CONF_VERIFY_SSL = "verify_ssl"
CONF_ORIGINAL_VEHICLE_ID = "original_vehicle_id"
CONF_CONFIG_ENTRY_ID = "config_entry_id"
CONF_LOCK_PIN = "lock_pin"
CONF_TOPIC_BLACKLIST = "topic_blacklist"  # Option to blacklist topics
CONF_ENTITY_STALENESS_MANAGEMENT = "entity_staleness_management"  # Hours after which unavailable entities are hidden from UI to reduce clutter (history preserved)
CONF_DELETE_STALE_HISTORY = (
    "delete_stale_history"  # Delete history when hiding stale entities
)

# Defaults
DEFAULT_PORT = 1883
DEFAULT_QOS = 1
DEFAULT_PROTOCOL = "mqtt"
DEFAULT_TOPIC_PREFIX = "ovms"
DEFAULT_SCAN_INTERVAL = 60
DEFAULT_UNIT_SYSTEM = "metric"
DEFAULT_TOPIC_STRUCTURE = "{prefix}/{mqtt_username}/{vehicle_id}"
DEFAULT_VERIFY_SSL = True
DEFAULT_LOCK_PIN = ""

# Where Home Assistant's own MQTT integration keeps the CA certificate it uses: the
# path of a file, or the text of an uploaded one ("auto" stands for the public CAs)
HA_MQTT_DOMAIN = "mqtt"
HA_MQTT_CA_FILE = "certificate_file"
HA_MQTT_CA_TEXT = "certificate"
HA_MQTT_CA_PUBLIC = "auto"

# PIN-based lock commands are only allowed on verified secure transports.
PIN_SECURE_PROTOCOLS = ("mqtts", "wss")
PIN_SENSITIVE_COMMANDS = ("lock", "unlock", "valet", "unvalet")
# Commands whose arguments are kept out of the log: a PIN, or a configuration
# value, which may be a password
SENSITIVE_COMMANDS = (*PIN_SENSITIVE_COMMANDS, "config")
SENSITIVE_LOG_REDACTION = "***"

# OVMS firmware registers lock/unlock/valet/unvalet with min=max=1 argument
# (RegisterCommand("...", ..., "<pin>", 1, 1) in vehicle.cpp). The shell
# rejects the command with "Usage: ..." if no argument is supplied, even on
# vehicle modules that ignore the PIN value (e.g. Fiat 500e, where the
# valet command is repurposed as a climate-control trigger). Switch entities
# cannot prompt for a PIN per toggle, so when no stored PIN is configured we
# send this neutral placeholder to satisfy the shell. Vehicle modules that
# validate the PIN will reject it cleanly (logged as a warning); modules
# that ignore the PIN will execute the command. README documents "nopin" as
# the recommended user-supplied placeholder for the lock entity — reusing
# the same string keeps the convention consistent.
OVMS_PIN_PLACEHOLDER = "nopin"

# Lock command response parsing constants.
# OVMS returns simple textual confirmations for lock/unlock commands.
LOCK_COMMAND_ERROR_PREFIX = "Error: "
LOCK_COMMAND_USAGE_PREFIX = "Usage:"
LOCK_COMMAND_SUCCESS_RESPONSES = {
    True: "vehicle locked",
    False: "vehicle unlocked",
}

# Regex patterns for the HA lock code_format property.
# Optional: user may leave the HA PIN dialog blank when a default PIN is stored.
# Required: user must enter a non-empty PIN every time.
LOCK_CODE_FORMAT_OPTIONAL = r"^\S*$"
LOCK_CODE_FORMAT_REQUIRED = r"^\S+$"

# User-facing error messages for lock PIN validation.
LOCK_PIN_SECURITY_ERROR = (
    "PIN codes require a verified secure MQTT connection (mqtts:// or wss://)."
)
LOCK_PIN_FORMAT_ERROR = "PIN codes cannot contain spaces or other whitespace."
LOCK_PIN_REQUIRED_ERROR = "A PIN code is required for lock and unlock commands."

# Switch types configuration - maps metrics to their control commands.
# These metrics automatically create switch entities alongside their sensors.
# The dictionary key is the metric path (e.g., "v.e.hvac").
# Source: OVMS command documentation for controllable vehicle features.
# Each entry's "name" is the control switch's own display name. It MUST differ
# from the status sensor created for the same metric (e.g. the "Charging Status"
# binary sensor for v.c.charging) or both entities render the identical name on
# the device page. TopicParser._build_related_control_entity passes this through
# as the switch's friendly_name; without it the switch fell back to the status
# sensor's name and collided with it.
SWITCH_TYPES = {
    "v.e.hvac": {
        "name": "Climate Control",
        "type": "climate",
        "icon": "mdi:thermometer",
        "category": None,
        "on_command": "climatecontrol on",
        "off_command": "climatecontrol off",
    },
    "v.c.charging": {
        "name": "Charge Control",
        "type": "charge",
        "icon": "mdi:battery-charging",
        "category": None,
        "on_command": "charge start",
        "off_command": "charge stop",
    },
    "v.e.valet": {
        "name": "Valet Control",
        "type": "valet",
        "icon": "mdi:key",
        "category": None,
        "on_command": "valet",
        "off_command": "unvalet",
    },
}

# Lock types configuration - maps metrics to Home Assistant lock entities.
# These metrics automatically create native lock entities alongside their sensors.
LOCK_TYPES = {
    "v.e.locked": {
        "type": "lock",
        "name": "Vehicle Lock",
        "icon": "mdi:lock",
        "category": None,
        # WARNING: Lock/unlock commands may require a PIN for security.
        # The PIN is not included here - users must configure vehicle-side PIN settings.
        "lock_command": "lock",
        "unlock_command": "unlock",
    }
}

# System topic blacklist patterns used as defaults for new users and migrations.
# Users can still edit or remove these patterns from the saved blacklist.
SYSTEM_TOPIC_BLACKLIST = [
    "event",
    "log",
    "gear",
    "notify",
    "net/good/sq",
    "net/ip",
    "gps/sq/bad",
    "gps/sq/good",
    "aux/12v/blip",
    "modem/muxstart",
    "modem/netwait",
    "modem/netstart",
    "modem/netmode",
    "modem/gotip",
    "server/web/socket",
    "egpio/output",
    "power/can1",
]

# Legacy topic blacklist patterns - kept for migration compatibility
LEGACY_TOPIC_BLACKLIST = [
    ".log",
    "battery.log",
    "power.log",
    "gps.log",
    "xrt.log",
    "event.system.modem.muxstart",
    "event.system.modem.netwait",
    "event.system.modem.netstart",
    "event.system.modem.netmode",
    "event.system.modem.gotip",
]

# All system topic blacklist patterns combined (current + legacy)
COMBINED_TOPIC_BLACKLIST = SYSTEM_TOPIC_BLACKLIST + LEGACY_TOPIC_BLACKLIST

# Default user topic blacklist patterns - these can be customized by users
USER_TOPIC_BLACKLIST = []

# Combined default for initial setup - new users get system patterns as starting point
DEFAULT_TOPIC_BLACKLIST = SYSTEM_TOPIC_BLACKLIST

DEFAULT_ENTITY_STALENESS_MANAGEMENT = None  # Disabled by default - None means disabled, any number means enabled with that many hours
DEFAULT_DELETE_STALE_HISTORY = False  # Preserve history by default

# Entity staleness manager timing constants (seconds)
STALENESS_INITIAL_CACHE_DELAY = 5
STALENESS_DIAGNOSTIC_SENSOR_DELAY = 30
STALENESS_CLEANUP_START_DELAY = 120
STALENESS_CLEANUP_INTERVAL = 1800  # 30 minutes
STALENESS_FIRST_RUN_EXTRA_WAIT = 180  # 3 minutes

# Staleness diagnostic sensor identity marker (used to skip itself during scans)
STALENESS_UNIQUE_ID_MARKER = "staleness_status"

# Standard names used with Home Assistant's has_entity_name model.
STATUS_ENTITY_NAME = "Status"
LOCATION_ENTITY_NAME = "Location"
STALENESS_STATUS_ENTITY_NAME = "Staleness Status"

# Vehicle make/model labels keyed by OVMS topic prefix.
# Used to move the make/model to the end of entity names so the
# important metric name is visible first on narrow screens.
# These labels must match the name prefixes in the metric definitions
# at metrics/vehicles/*.py (e.g. "VW eUP! Absolute Battery Capacity").
VEHICLE_TOPIC_PREFIXES = {
    "xvu": "VW eUP!",
    "xsq": "Smart ForTwo",
    "xse": "Smart ED",
    "xmg": "MG ZS-EV",
    "xnl": "Nissan Leaf",
    "xrt": "Renault Twizy",
    "xiq": "Ioniq 5 / EV6",
    "xvg": "VW e-Golf",
}

# Maximum stale entities shown in the diagnostic sensor attributes.
# Keeps the state machine payload manageable for the HA frontend.
STALENESS_MAX_DISPLAY_ENTITIES = 40

# Options
PROTOCOLS = ["mqtt", "mqtts", "ws", "wss"]
UNIT_SYSTEMS = ["metric", "imperial"]

# Topic structure templates
TOPIC_STRUCTURES = [
    "{prefix}/{mqtt_username}/{vehicle_id}",  # ovms/username/vehicleid
    "{prefix}/client/{vehicle_id}",  # Traditional structure
    "{prefix}/{vehicle_id}",  # Simple structure
]
# The choice in the setup to enter a structure of your own
TOPIC_STRUCTURE_CUSTOM = "custom"

# MQTT Topics
TOPIC_WILDCARDS = "+#"  # allowed in a subscription, but not in a topic
# Main subscription topic with structure variables
TOPIC_TEMPLATE = "{structure_prefix}/#"
# The same vehicle under any username level, which TopicParser accepts too.
# It covers TOPIC_TEMPLATE for the "{prefix}/{mqtt_username}/{vehicle_id}" and
# "{prefix}/client/{vehicle_id}" structures, and brokers such as Mosquitto 2
# deliver a message once per matching subscription, so it is then subscribed
# instead of TOPIC_TEMPLATE, never next to it (utils.get_subscription_topics).
# A broker that authorizes subscriptions per user refuses it, though: Mosquitto
# with its dynamic security plugin, or the OVMS server's own broker, whose ACL
# check (/mqapi/acl) only permits topics starting with "ovms/<username>/". It
# is then replaced by TOPIC_TEMPLATE.
ALTERNATIVE_TOPIC_TEMPLATE = "{prefix}/+/{vehicle_id}/#"
# A SUBACK reason code from this value on means the subscription was refused:
# MQTT 3.1.1 section 3.9.3 (return code 0x80 = Failure) and MQTT 5 section
# 3.9.3 (0x80 and above), the same test as paho's ReasonCode.is_failure.
MQTT_SUBACK_FAILURE = 0x80
# The reason codes of a CONNACK (MQTT 5) that refuses the login: "Bad user name
# or password" and "Not authorized".
MQTT_LOGIN_REFUSED = (134, 135)
# Discovery topic to find all OVMS topics
DISCOVERY_TOPIC = "{prefix}/#"
# Command topic template for request-response pattern
COMMAND_TOPIC_TEMPLATE = "{structure_prefix}/client/rr/command/{command_id}"
RESPONSE_TOPIC_TEMPLATE = "{structure_prefix}/client/rr/response/{command_id}"
# Payloads of the integration's own "{structure_prefix}/status" topic: retained
# on connecting and on shutting down, and its will.
STATUS_ONLINE_PAYLOAD = "online"
STATUS_OFFLINE_PAYLOAD = "offline"

# On-demand metric request topics (OVMS edge firmware)
# These allow requesting specific metrics or all metrics with wildcard patterns
# Source: OVMS firmware changes.txt - MQTT client on-demand requests
# Example: Publishing "*" to the metric request topic returns all valid metrics
# Example: Publishing "v.b.*" returns all metrics starting with "v.b."
METRIC_REQUEST_TOPIC_TEMPLATE = "{structure_prefix}/client/{client_id}/request/metric"
CONFIG_REQUEST_TOPIC_TEMPLATE = "{structure_prefix}/client/{client_id}/request/config"
CONFIG_RESPONSE_TOPIC_TEMPLATE = (
    "{structure_prefix}/client/{client_id}/config/{param}/{instance}"
)

# Discovery timing constants
# ACTIVE_DISCOVERY_TIMEOUT: for the answer to a metric request (OVMS edge firmware),
# and in the setup for more metrics, if the broker holds few
# LEGACY_DISCOVERY_TIMEOUT: in the setup, if there is none of the configured account
ACTIVE_DISCOVERY_TIMEOUT = 10  # seconds
LEGACY_DISCOVERY_TIMEOUT = 60  # seconds
# Delay before requesting metrics after reconnection to ensure subscriptions are established
RECONNECT_METRIC_REQUEST_DELAY = ACTIVE_DISCOVERY_TIMEOUT / 2  # 5 seconds

# Universal metric refresh command. Marks every metric as modified so server v3
# retransmits them all. Works on all MQTT-capable firmware, unlike the
# on-demand request/metric feature above (edge firmware only). Shared by the
# ovms.refresh_metrics service and the automatic startup refresh (issue #261).
METRIC_REFRESH_COMMAND = "server v3 update all"

# Delay after platform setup before checking for still-missing entities and
# falling back to METRIC_REFRESH_COMMAND. OVMS publishes retained, but the
# broker does not always still hold those messages (restarted without
# persistence, a bridged or cloud broker, cleared topics), and the module only
# re-publishes a metric when its value changes. After a Home Assistant restart
# the entities for metrics that are static while the vehicle is parked (e.g.
# v.c.* charge metrics) then stay restored-unavailable until data arrives.
# The delay covers the on-demand metric request sent
# RECONNECT_METRIC_REQUEST_DELAY (5 s) after connect plus the
# ACTIVE_DISCOVERY_TIMEOUT (10 s) window in which edge firmware answers it,
# with margin - so the command is only sent when that request went unanswered.
STARTUP_METRIC_REFRESH_DELAY = ACTIVE_DISCOVERY_TIMEOUT * 2  # 20 seconds

# Whether the module itself can be reached, as opposed to the broker. OVMS
# publishes its metrics retained under "<prefix>/metric/" (ovms_server_v3.cpp,
# TransmitMetric), so after a restart the broker hands over the module's last
# state whether the module is still there or not; only a metric the broker
# forwards live shows that it is. Its MQTT will - "no", retained, on
# s.v3.connected (OvmsServerV3::Connect and its MG_EV_CONNECT handler) - shows
# that it is gone.
MODULE_METRIC_TOPIC_MARKER = "/metric/"
MODULE_CONNECTED_TOPIC_SUFFIX = "/metric/s/v3/connected"
MODULE_WILL_PAYLOAD = "no"
# A command the integration sends by itself (time zone, metric units) that the
# module could not take while it was away is sent again this long after the
# module is seen again. A module that has just connected first publishes a
# burst of metrics (OvmsServerV3::Ticker1, up to queue.sendall = 100 per call
# on firmware 3.3.006+), and an answer queued behind that could time out.
DEFERRED_COMMAND_DELAY = ACTIVE_DISCOVERY_TIMEOUT  # 10 seconds

# Firmware-reported metric units
# MQTT carries bare values only - no unit, type or label - so the unit of a
# metric without a definition had to be guessed from its topic name, and the
# guess is often wrong (every "*.power" is assumed to be W although OVMS
# registers most power metrics in kW). The module can describe itself instead:
# this shell command prints every metric as "<name> <value><unit label>" in its
# native unit, which is exactly what Server V3 publishes (metric->AsString()).
# "-n" (native units) exists since firmware 3.3.004; older firmware rejects the
# option, no units are learned and the topic-name guess remains the fallback.
METRIC_UNITS_COMMAND = "metrics list -n"
# What the module reported is kept per config entry (Home Assistant's storage
# helper), so an entity keeps its unit when the module cannot be asked at the
# next start - the car is away or asleep while its retained topics still arrive.
# Falling back to the guess there would flip the unit between starts, and Home
# Assistant would convert the value from the guessed unit into the entity's
# stored display unit (42.5 kW shown as 0.0425 kW). A fresh answer always wins.
METRIC_UNITS_STORAGE_VERSION = 1
METRIC_UNITS_STORAGE_KEY = "ovms.metric_units.{entry_id}"
# Every unit label the firmware appends to a value (unit_info table in
# main/ovms_metrics.cpp) mapped to the Home Assistant unit, or to None where
# Home Assistant has no equivalent. The None entries matter: they let "20sq" be
# recognised as a number in an unknown unit rather than mistaken for text.
OVMS_UNIT_LABELS = {
    "km": UnitOfLength.KILOMETERS,
    "M": UnitOfLength.MILES,
    "m": UnitOfLength.METERS,
    "ft": UnitOfLength.FEET,
    "°C": UnitOfTemperature.CELSIUS,
    "°F": UnitOfTemperature.FAHRENHEIT,
    "kPa": UnitOfPressure.KPA,
    "Pa": UnitOfPressure.PA,
    "psi": UnitOfPressure.PSI,
    "bar": UnitOfPressure.BAR,
    "V": UnitOfElectricPotential.VOLT,
    "A": UnitOfElectricCurrent.AMPERE,
    "Ah": UNIT_AMPERE_HOUR,
    "kW": UnitOfPower.KILO_WATT,
    "W": UnitOfPower.WATT,
    "kWh": UnitOfEnergy.KILO_WATT_HOUR,
    "Wh": UnitOfEnergy.WATT_HOUR,
    "Sec": UnitOfTime.SECONDS,
    "Min": UnitOfTime.MINUTES,
    "Hour": UnitOfTime.HOURS,
    "Day": UnitOfTime.DAYS,
    "°": DEGREE,
    "km/h": UnitOfSpeed.KILOMETERS_PER_HOUR,
    "Mph": UnitOfSpeed.MILES_PER_HOUR,
    "m/s": UnitOfSpeed.METERS_PER_SECOND,
    "ft/s": UnitOfSpeed.FEET_PER_SECOND,
    "dBm": SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    "%": PERCENTAGE,
    "Wh/km": UnitOfEnergyDistance.WATT_HOUR_PER_KM,
    "kWh/100km": UnitOfEnergyDistance.KILO_WATT_HOUR_PER_100_KM,
    "km/kWh": UnitOfEnergyDistance.KM_PER_KILO_WATT_HOUR,
    "mi/kWh": UnitOfEnergyDistance.MILES_PER_KILO_WATT_HOUR,
    "Nm": "Nm",
    "m/s²": "m/s²",
    "ft/s²": None,
    "km/h/s": None,
    "Mph/s": None,
    "Wh/mi": None,
    "kC": None,
    "MJ": None,
    "sq": None,
    "Mon": None,
    "Year": None,
    "epoch": None,
    "\u2030": None,
}

# A date/time metric is published as text by OvmsMetric::AsString
# (components/ovms_server_v3/src/ovms_server_v3.cpp, TransmitMetric): a DateUTC
# metric as strftime "%F %T UTC" (gmtime), a DateLocal metric as "%F %T %Z" in
# the MODULE's own time zone (main/ovms_metrics.cpp). The zone is therefore only
# ever an abbreviation, which no library can resolve to an offset - only the two
# below are unambiguous. "GMT" is what %Z prints for a module on a British POSIX
# time zone ("GMT0BST,...") outside summer time. See issue #277.
OVMS_TIMESTAMP_PATTERN = r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})(?:\s+(\S+))?$"
OVMS_TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
OVMS_TIMESTAMP_DISPLAY_FORMAT = "%Y-%m-%d at %H:%M:%S"
OVMS_UTC_ZONE_TOKENS = frozenset(("UTC", "GMT"))
# Keeping the module on Home Assistant's time zone is what makes a DateLocal
# metric line up: the module labels it with an abbreviation only, so its zone
# has to be the one Home Assistant reads it in. The module feeds this config
# value straight to setenv("TZ")/tzset(), so it takes a POSIX TZ string
# (utils.get_posix_time_zone). "config set" is idempotent - it only writes when
# the value actually changes (main/ovms_config.cpp, ConfigParamMap::SetValue).
MODULE_TIMEZONE_COMMAND = "config set vehicle timezone {timezone}"
# The module's libc is newlib (the ESP32 toolchain OVMS builds against). Its
# tzset reads a zone name with sscanf "%10[^0-9,+-]" and every offset and rule
# time with "%hu" (newlib/libc/time/tzset_r.c, _tzset_r), which is less than
# the POSIX syntax tzdata writes for. Two constructs it would silently misread,
# so a string containing either is never sent:
#   "<+0545>-5:45"  the quoted numeric name POSIX allows and newlib does not -
#                   its scan stops at the "+" and takes 0545 as the hour
#   ",M3.5.0/-1"    a negative rule hour - "%hu" fails and the rest of the
#                   string is then read at the wrong offset
# 231 of the 599 zones in tzdata 2026b carry such a name, so those modules are
# left on the zone they have rather than given something they would misread.
MODULE_TIME_ZONE_REJECTED = ("<", "/-")
MODULE_TIME_ZONE_DIGITS = "0123456789"
MODULE_TIME_ZONE_SUMMER_TIME_MARKER = ","
# A year of weekly samples shows both the standard and the summer offset of
# every zone, which is what a POSIX TZ string has to agree with.
MODULE_TIME_ZONE_SAMPLE_DAYS = 366
MODULE_TIME_ZONE_SAMPLE_STEP_DAYS = 7


# Discovery thresholds (percentage-based)
# These are percentages of expected metrics for the detected vehicle type
MINIMUM_DISCOVERY_PERCENT = 5  # Below this, show warning to user
GOOD_DISCOVERY_PERCENT = 25  # From this on, the setup does not wait for more

# Generic vehicle fallback (vehicle-specific values are in metrics/vehicles/)
GENERIC_VEHICLE_TYPE = "generic"
GENERIC_VEHICLE_NAME = "OVMS Vehicle"
# Expected metric count for generic OVMS vehicles (baseline for discovery percentage)
# This is dynamically calculated from common metric categories (battery, charging,
# climate, door, location, motor, trip, device, diagnostic, power, network, system, tire)
# Used as fallback when vehicle type detection fails during discovery
DEFAULT_EXPECTED_METRICS = 196

# Logger
LOGGER_NAME = "custom_components.ovms"

# Category labels for grouping entities
CATEGORY_BATTERY = "battery"
CATEGORY_CHARGING = "charging"
CATEGORY_CLIMATE = "climate"
CATEGORY_DOOR = "door"
CATEGORY_LOCATION = "location"
CATEGORY_MOTOR = "motor"
CATEGORY_TRIP = "trip"
CATEGORY_DEVICE = "device"
CATEGORY_DIAGNOSTIC = "diagnostic"
CATEGORY_POWER = "power"
CATEGORY_NETWORK = "network"
CATEGORY_SYSTEM = "system"
CATEGORY_TIRE = "tire"
CATEGORY_VW_EUP = "vw_eup"
CATEGORY_SMART_FORTWO = "smart_fortwo"
CATEGORY_SMART_ED = "smart_ed"
CATEGORY_MG_ZS_EV = "mg_zs_ev"
CATEGORY_NISSAN_LEAF = "nissan_leaf"
CATEGORY_RENAULT_TWIZY = "renault_twizy"

# Base dispatcher signals.
# Multi-entry flows derive config-entry-scoped names from these helpers so
# separate OVMS config entries do not receive each other's discovery events.
SIGNAL_ENTITY_DISCOVERY = f"{DOMAIN}_entity_discovery"
SIGNAL_TOPIC_UPDATE = f"{DOMAIN}_topic_update"
SIGNAL_ADD_ENTITIES = f"{DOMAIN}_add_entities"
SIGNAL_UPDATE_ENTITY = f"{DOMAIN}_update_entity"
SIGNAL_PLATFORMS_LOADED = f"{DOMAIN}_platforms_loaded"


def get_add_entities_signal(config_entry_id: str | None = None) -> str:
    """Return the add-entities signal.

    Falls back to the canonical base signal when no config entry is available.
    """
    if not config_entry_id:
        return SIGNAL_ADD_ENTITIES

    return f"{SIGNAL_ADD_ENTITIES}_{config_entry_id}"


def get_platforms_loaded_signal(config_entry_id: str | None = None) -> str:
    """Return the platforms-loaded signal.

    Falls back to the canonical base signal when no config entry is available.
    """
    if not config_entry_id:
        return SIGNAL_PLATFORMS_LOADED

    return f"{SIGNAL_PLATFORMS_LOADED}_{config_entry_id}"


# Error codes
ERROR_CANNOT_CONNECT = "cannot_connect"
ERROR_INVALID_AUTH = "invalid_auth"
ERROR_TIMEOUT = "timeout"
ERROR_INVALID_RESPONSE = "invalid_response"
ERROR_NO_TOPICS = "no_topics"
ERROR_TLS_ERROR = "tls_error"

# Command rate limiting
DEFAULT_COMMAND_RATE_LIMIT = 5  # commands per minute
DEFAULT_COMMAND_RATE_PERIOD = 60.0  # seconds
DEFAULT_COMMAND_TIMEOUT = 10  # seconds to wait for command response
# The error CommandHandler reports when no response arrived within the timeout.
COMMAND_TIMEOUT_ERROR = "Timeout waiting for response"
PORT_PROBE_TIMEOUT = 2  # seconds for the config-flow TCP port reachability probe
UNLOAD_TIMEOUT = 5  # seconds for the broker to acknowledge the last messages
# What the setup's checks wait for, in seconds, looking again after each interval
SETUP_POLL_INTERVAL = 0.5
SETUP_CONNECT_TIMEOUT = 5  # the broker's answers to the login and subscriptions
SETUP_COMMAND_TIMEOUT = 5  # the module's answer to a command
COMMAND_CLEANUP_INTERVAL = 60  # seconds between pending-command sweeps
COMMAND_PENDING_EXPIRY = 300  # seconds before a pending command is expired
COMMAND_CLEANUP_RETRY_DELAY = 5  # seconds to wait after a cleanup-loop error

# Broker ports tried, in this order, when no port is entered (issue #281), with
# the protocol each one is for. TLS first, so a broker that offers it is
# reached over it.
STANDARD_BROKER_PORTS = {8883: "mqtts", 8084: "wss", 1883: "mqtt", 8083: "ws"}
# Protocols tried on an entered port. WebSocket goes first: an MQTT listener
# refuses a WebSocket upgrade at once, while a WebSocket listener leaves an MQTT
# CONNECT unanswered until the timeout.
ENTERED_PORT_PROTOCOLS = ("wss", "mqtts", "ws", "mqtt")
# TCP port numbers (RFC 6335 section 6): 0 is reserved, 65535 is the highest.
MIN_PORT = 1
MAX_PORT = 65535
# The form field for certificate verification; stored as CONF_VERIFY_SSL.
VERIFY_SSL_FIELD = "verify_ssl_certificate"

# Maximum length for state values in Home Assistant
MAX_STATE_LENGTH = 255

# Minimum number of comma-separated numeric elements for a payload to be treated
# as a data vector (median shown as the state, the full series exposed as
# attributes) rather than a scalar string. 4+ avoids catching short tuples (GPS
# pairs are handled separately, version triples, etc.) while covering real series
# like the VW e-Up 48-value park-time matrix that would otherwise exceed
# MAX_STATE_LENGTH and render as a truncated raw string.
VECTOR_MIN_VALUES = 4
# A sensor that must be numeric (it has a device/state class) cannot show a
# short tuple as text: below VECTOR_MIN_VALUES the payload used to fall through
# to scalar parsing, fail, and leave the state unknown (e.g. a 3-phase voltage
# vector "229.5,0,0"). For those sensors any vector of 2+ numbers is a series.
VECTOR_MIN_VALUES_NUMERIC = 2

# Decimals shown for a distance sensor whose metric definition sets none. Home
# Assistant's own default for km is 2, which turns a service distance of 12900 km
# into "12,900.00" - easily misread, and the decimals are always zero. Ranges,
# odometers and service distances are whole numbers to their reader.
DISTANCE_DISPLAY_PRECISION = 0
# Trip-type distances are the exception: a 0.4 km trip must not read "0".
TRIP_DISTANCE_DISPLAY_PRECISION = 1

# GPS accuracy calculation constants
# Used to convert GPS signal quality (v.p.gpssq) to meters accuracy
# Source: OVMS firmware v.p.gpssq is 0-100% where <30 unusable, >50 good, >80 excellent
# See OVMS firmware changes.txt for metric details
GPS_ACCURACY_MIN_METERS = 5  # Minimum accuracy floor in meters
GPS_ACCURACY_MAX_METERS = 100  # Maximum accuracy value (poorest quality)

# GPS coordinate coalescing window (seconds)
# OVMS publishes v.p.latitude and v.p.longitude as two SEPARATE MQTT messages,
# emitted together within the same server transmission (typically <100 ms apart).
# The device tracker needs both halves of a fix before it writes a position,
# otherwise it either records a half-updated pair (new lat + stale lon = a
# right-angle "blocky" artifact, issue #203) or, when only one axis changes
# between fixes (e.g. driving due east only moves longitude), drops the update
# entirely (sparse points joined by straight lines, issue #223).
# We buffer incoming coordinates for this window and then emit the latest
# lat/lon pair once. The window must be longer than the inter-message gap of a
# single fix so the pair coalesces into one point, yet shorter than the GPS
# publish interval when moving so consecutive fixes stay distinct.
# 1.0 s sits comfortably above the ~100 ms intra-fix gap (with generous margin
# for slow cellular links that could split the pair) and below the typical
# >=1 s cellular MQTT location publish interval. Erring on the longer side is
# deliberate: a merged point is invisible on the map, whereas a half-updated
# pair is the exact right-angle artifact we are eliminating, and <=1 s of map
# latency is irrelevant for a vehicle tracker.
GPS_COALESCE_WINDOW = 1.0  # seconds

# Minimum coordinate delta (degrees) before a position counts as moved.
# 0.00001 deg ~= 1.1 m at the equator; smaller deltas are GPS jitter and would
# only add redundant history points that make the map track look noisy.
GPS_COORDINATE_DEADBAND = 0.00001


def truncate_state_value(
    value: object, max_length: int = MAX_STATE_LENGTH
) -> str | None:
    """Truncate state value to the maximum allowed length.

    Args:
        value: The state value to truncate
        max_length: Maximum allowed length (default: 255)

    Returns:
        Truncated value if needed, original value otherwise
    """
    if value is None:
        return None

    # Convert to string if not already
    if not isinstance(value, str):
        value = str(value)

    # Check length and truncate if needed
    if len(value) > max_length:
        return value[: max_length - 3] + "..."

    return value
