# <img src="assets/logo.png" alt="OVMS logo" height="40" align="top"> OVMS Home Assistant

[![ovms-home-assistant_downloads](https://img.shields.io/github/downloads/enoch85/ovms-home-assistant/total)](https://github.com/enoch85/ovms-home-assistant)
[![ovms-home-assistant_downloads](https://img.shields.io/github/downloads/enoch85/ovms-home-assistant/latest/total)](https://github.com/enoch85/ovms-home-assistant)
[![Sponsor on GitHub](https://img.shields.io/badge/sponsor-GitHub%20Sponsors-1f425f?logo=github&style=for-the-badge)](https://github.com/sponsors/enoch85)

The [Open Vehicle Monitoring System (OVMS)](https://www.openvehicles.com/) integration for Home Assistant. Connect your electric vehicle with Home Assistant via MQTT, automatically creating sensors for all vehicle metrics.  The integration automatically:

- Identifies vehicle data and creates appropriate entity types (sensors, binary sensors, device trackers, switches)
- Categorizes entities by data type (battery, climate, location, etc.)
- Maintains entity state based on real-time MQTT updates
- Processes data for comprehensive metrics including statistics
- Provides services to send commands to your vehicle

![Dashboard](/custom-cards/dashboard/dashboard.jpg)

*A dashboard for this integration: [its cards and their YAML](/custom-cards/dashboard.md)*

## Table of Contents

| Section | Description |
|---------|-------------|
| [Overview](#overview) | What this integration does |
| [Features](#features) | Full feature list |
| [Requirements](#requirements) | Prerequisites and firmware versions |
| [Screenshots](#screenshots) | Visual examples |
| [Installation](#installation) | Marketplace, HACS and manual install |
| [MQTT Broker Configuration](#mqtt-broker-configuration) | MQTT broker setup and ACL |
| [OVMS Configuration](#ovms-configuration) | OVMS module setup |
| [Home Assistant Configuration](#home-assistant-configuration) | Integration setup in HA |
| [Using the Integration](#using-the-integration) | Entities and data formatting |
| [Services Reference](#services-reference) | All 8 available services with examples |
| [Communication Flow](#communication-flow) | How data moves |
| [Location Tracking & GPS](#location-tracking--gps) | GPS and geofencing |
| [Technical Details](#technical-details) | MQTT topics, entity classification |
| [Troubleshooting](#troubleshooting) | Common issues and solutions |
| [FAQ](#faq) | Frequently asked questions |

---

## Features

- **Automatic Discovery**: Detects all metrics published by your OVMS module without manual configuration
- **Entity Creation**: Creates appropriate Home Assistant entities based on data type with intelligent state parsing
- **Units from the Module**: MQTT carries bare values, so for metrics this integration has no definition for it asks the module (`metrics list -n`) which unit each metric is in, instead of guessing from the topic name. New metrics from a firmware update or an unsupported vehicle get the right unit without an integration update. What the module answered is remembered, so the units stay the same when Home Assistant restarts while the car is away
- **Smart Categorization**: Organizes entities into logical groups (battery, climate, location, etc.)
- **Real-time Updates**: Entities update as new data is published through MQTT
- **Complete Entity Set**: Shortly after setting a vehicle up, and after a Home Assistant restart where previously discovered entities are still unavailable, the integration asks the module for a full metric publish (`server v3 update all`), so metrics the vehicle only publishes on change (e.g. charge metrics while parked) are not missed
- **Command Interface**: Send commands to your vehicle through services with proper rate limiting
- **Vehicle Status**: Track online/offline status of your vehicle automatically
- **Secure Communication**: Supports TLS/SSL connections to MQTT brokers with certificate verification
- **Vehicle-Specific Metrics**: Special support for VW e-UP!, VW e-Golf, Smart ForTwo (453/EQ), Smart ED (451), Nissan Leaf, Renault Twizy, MG ZS-EV and Hyundai Ioniq 5 / Kia EV6 - with additional vehicle models planned
- **Diagnostics Support**: Provides detailed diagnostics for troubleshooting
- **Flexible Topic Structure**: Supports various MQTT topic structures including custom formats
- **Multi-language Support**: Includes translations for English, French, German, Spanish, and Swedish
- **GPS Tracking**: Advanced location tracking with accuracy estimation from signal quality
- **Cell-level Battery Data**: Processes and displays individual cell data with statistical analysis
- **Command Rate Limiting**: Prevents overwhelming the vehicle with too many commands
- **Intelligent Attribute Enrichment**: Automatically adds useful derived attributes to entities (battery level categorization, temperature comfort levels, etc.)
- **Advanced Formatting**: Intelligent formatting for duration values (minutes, hours, days) and timestamps
- **Dynamic Topic Discovery**: Sophisticated topic detection even with non-standard username patterns
- **Combined Location Tracking**: Automatically creates unified device tracker from separate latitude/longitude entities
- **Tire Pressure**: Keep track of your TPMS values

## Requirements

- Home Assistant (2026.8.0 or newer) according to HACS specification
- MQTT integration configured in Home Assistant
- MQTT broker supporting MQTT 3.1, 3.1.1, or 5.0 (client ID length limit: 23 characters for 3.1/3.1.1)
- OVMS module publishing to the same MQTT broker
- OVMS firmware 3.3.001 or newer required (3.3.004 or newer for module-reported units, 3.3.006 or newer for the climate schedule, the TPMS map and metric patterns)
- Python package: paho-mqtt>=2.0.0 (installed automatically)

### Reducing MQTT Traffic (Optional)

You can filter metrics at the OVMS side to reduce MQTT traffic:
```
# In OVMS shell - include only specific metrics
config set server.v3 metrics.include "v.b.*,v.c.*,v.p.*"

# Or exclude unwanted metrics
config set server.v3 metrics.exclude "v.e.*.log"
```

## Known "Issues" and Solutions

- If you have trouble with certain metrics not appearing, try the `server v3 update all` command. Please see [this section](https://github.com/enoch85/ovms-home-assistant?tab=readme-ov-file#ovmssend_command) for more information. This command will update all of your metrics at once in the OVMS module, and in turn send the updated metrics over to the broker which is then picked up by the integration.
- Some metrics may show as unavailable initially. This is normal until the vehicle provides data for these metrics. The integration requests a full metric publish automatically when a vehicle is first set up, and after a restart when previously discovered entities are still missing, so this resolves itself while the module is online. A metric the module holds no value for yet (trip metrics before the first drive, say) has no entity until the vehicle produces it - no command can bring that forward.
- For best results, ensure your OVMS module firmware is updated to at least version 3.3.004 or higher.
- Metrics without a definition in this integration get their unit from the module itself (`metrics list -n`, firmware 3.3.004+). The module is asked after each start, and again when a metric it had no value for yet (charge metrics while parked, for example) starts publishing. Its answers are remembered per vehicle, so a start while the module is offline keeps the known units. Only a metric the module has never described - older firmware, or offline since the integration was installed - gets a unit guessed from the topic name, as before.
- A log warning "The OVMS module reports other units than this integration defines for: ..." means a metric definition in this integration is out of date compared to your firmware. The entity keeps working; please report it so the definition can be corrected.
- The integration puts the module on Home Assistant's time zone at every start, or as soon as the module publishes again if it is away then (`config set vehicle timezone <POSIX TZ string>`, e.g. `NZST-12NZDT,M9.5.0,M4.1.0/3` for `Pacific/Auckland`). This is needed because `v.c.timestamp`, `v.g.timestamp`, `v.p.gpstime` and `v.e.serv.time` are published in the module's own time zone labelled with nothing but an abbreviation (`NZDT`, `CEST`, ...), which cannot be resolved to an offset - so they are only right when the two zones agree. It also moves the module's own clock: its logs, its charge and climate timers and the OVMS app all follow Home Assistant. The module stores the value only when it changes, and `m.time.utc` is always UTC either way.
- Some time zones cannot be sent, and the module is then left exactly as it is with a warning naming the zone. The module's C library only accepts a plain POSIX time zone, and the time zone database describes about a third of the world's zones with a numeric name instead (`<-03>3` for Bogotá, `<+0545>-5:45` for Kathmandu) that it would misread. Pick a name for it yourself on the OVMS shell if its date and time metrics look wrong, e.g. `config set vehicle timezone COT5` for Bogotá - the name is only what the module prints, the offset after it is what matters. A module left on the firmware default (UTC) needs none of this.


## Screenshots
![1](/assets/screenshot-overview1.png)

*Integration overview 1*

![2](/assets/screenshot-overview2.png)

*Integration overview 2*

## Cell Battery Data Analysis

The integration provides comprehensive analysis of cell-level battery data:

- **Statistical Processing**: Instead of creating dozens of individual sensors for each cell, the integration automatically calculates statistical measures (minimum, maximum, average, median) for cell voltages, temperatures, and health values
- **Attribute-Based Storage**: These statistics are stored as attributes on the main sensor, providing easy access while keeping your entities list clean
- **Cell Deviation Tracking**: The integration tracks and displays voltage and temperature deviations between cells, helping to identify potential battery pack issues
- **Historical Tracking**: Maximum deviation values are tracked over time to help identify battery degradation patterns

<img src="assets/screenshot-overview3.png" width="400" alt="3">

*Example of cell statistics in entity attributes - these values are automatically calculated*

<img src="custom-cards/dashboard/tires.png" width="448" alt="TPMS">

*Tire pressures over a week, from the [dashboard examples](/custom-cards/dashboard.md)*

## Data usage

Compared to using the OVMS V2 server, this integration will use more data since it's using the V3 server over MQTT. If you are concerned about data usage, this integration might not be for you. Below are real-life cellular data usage from a car with both V2 and V3 OVMS server activated.

**Specifications of the car in the example:**

- While parked at home: WIFI
- While parked at work: 4G
- Traveled to work: 22 times
- Duration of travel to work: 40 minutes per trip

![data-usage](/assets/screenshot-data-usage.png)
*The grah above are showing the usage over one month.*

## Installation

### Marketplace Installation (Recommended)

1. In Home Assistant 2026.11 and newer, go to Settings -> Marketplace and search for "OVMS Home Assistant", or use the button below, and download it. On older versions, search for it in HACS instead, download it and restart Home Assistant.

   [![OPEN MARKETPLACE REPOSITORY ON](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=enoch85&repository=ovms-home-assistant&category=integration)

2. In Home Assistant go to Settings -> Devices & Services -> Integrations. Click on "+ Add integration" and search for "OVMS".

   [![ADD INTEGRATION TO](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=ovms)

### Manual Installation

1. Download the repository as a ZIP file and extract it
2. Copy the `custom_components/ovms` folder to your Home Assistant's `custom_components` directory
3. Restart Home Assistant

## MQTT Broker Configuration

Before using this integration, you need to configure your MQTT broker with the correct permissions:

### Required ACL (Access Control List) Permissions

The OVMS integration needs the following MQTT permissions:

**Subscribe Permissions:**
- `ovms/#` - For all OVMS topics (replace `ovms` with your chosen prefix if different)
- `homeassistant/#` - For testing connection during setup

**Publish Permissions:**
- `ovms/+/+/client/rr/command/#` - For sending commands to the OVMS module
- `ovms/+/+/client/+/request/metric` - For asking the module for metrics
- `ovms/+/+/status` - For publishing online/offline status

If you're using a broker with restrictive ACLs (like Mosquitto, EMQX, etc.), ensure your MQTT user has these permissions.

A broker that only lets each user read its own `ovms/<username>/...` topics, such as the OVMS server's own broker, works too. The integration subscribes to the vehicle under any username level (`ovms/+/<vehicle id>/#`), and when the broker refuses that, to `ovms/<username>/<vehicle id>/#` instead.

### Example Mosquitto ACL Configuration:

```
user ovms_user
topic read ovms/#
topic write ovms/+/+/client/rr/command/#
topic write ovms/+/+/client/+/request/metric
topic write ovms/+/+/status
```

### Security Best Practices

When setting up your MQTT broker for OVMS:

- **Use Strong Credentials**: Create a dedicated user for OVMS with a strong password
- **Apply Minimal Permissions**: Follow the principle of least privilege with the ACL shown above
- **Enable TLS/SSL**: Use port 8883 with TLS encryption for all connections
- **Certificate Verification**: Enable certificate verification in production environments. If the broker's certificate comes from your own CA, select that CA in Home Assistant's own MQTT integration (Other settings → Broker certificate validation: Custom); OVMS trusts it too
- **Network Segregation**: If possible, keep your MQTT broker on a separate network segment

The integration supports secure connections with TLS, proper certificate validation, and username/password authentication to ensure your vehicle data remains protected.

## OVMS Configuration

Configure your OVMS module to publish data to your MQTT broker:

1. In the OVMS web UI, go to Config → Server V3 (MQTT)
2. Configure the following settings:
   - Server: Your MQTT broker address
   - Port: Your broker's port. Left empty, the module uses 1883, or 8883 with "Enable TLS"
   - Username/Password: If required by your broker
   - Topic Prefix: `ovms` (default, can be customized)
   - Enable Auto-Start: YES

![OVMS GUI](/assets/screenshot-ovms-gui.png)

## Home Assistant Configuration

### Basic Setup

1. Go to Settings → Devices & Services → Add Integration
2. Search for "OVMS" and select it
3. Enter the MQTT broker details:
   - MQTT Broker: Your broker address
   - Port: Leave it empty to have the port and protocol found: 8883 (MQTT over TLS), 8084 (WebSocket over TLS), 1883 (MQTT) and 8083 (WebSocket) are tried in this order. If your broker listens on another port, enter it; its protocol is still found. The port can be changed later under Configure, and cleared to be found again
   - Username/Password: If required by your broker
4. Configure topic structure:
   - Topic Prefix: Should match your OVMS setting (default: `ovms`)
   - MQTT Username: Username that OVMS uses in its topics
5. The integration will scan for available OVMS vehicles
6. Choose the vehicle to add. Each further vehicle is a new entry: Settings → Devices & Services → OVMS → Add entry

![Setup Flow](/assets/setup-flow.svg)

### Advanced Options

After initial setup, additional options can be configured via the integration options:

1. Go to Settings → Devices & Services → OVMS → Configure
2. Configure additional options:
   - **Topic Blacklist**: A comma-separated list of topics to exclude from creating entities (e.g., `.log,battery.log,power.log,gps.log`)
   - **Topic Structure**: Choose or customize your topic structure format
   - **Quality of Service (QoS)**: Choose the MQTT QoS level (0, 1, or 2)

The Topic Blacklist feature is particularly useful to prevent high-frequency log topics from creating hundreds of unwanted entities. The integration comes with default filters for common log topics, but you may need to add additional patterns based on your specific OVMS module and vehicle.

The default blacklist now also includes `event`, which blocks high-frequency event topics from creating entities unless you explicitly remove that pattern in the options flow.

**Common patterns to blacklist:**
- `event` - Blocks event topics published by OVMS
- `.log` - Blocks all log topics (matches any topic containing ".log")
- `battery.log` - Blocks battery log specific topics
- `power.log` - Blocks power log specific topics
- `gps.log` - Blocks GPS log specific topics
- `xrt.log` - Blocks Renault Twizy specific log topics

### PIN Behavior

The native Home Assistant lock entity supports OVMS lock and unlock commands. The same stored PIN is also automatically applied to the valet/unvalet switch when present.

OVMS firmware registers `lock`, `unlock`, `valet` and `unvalet` as commands that take **exactly one** PIN argument — the firmware shell rejects argument-less calls with `Usage: ...`. Some vehicle modules validate that argument as a real PIN, while others (notably Fiat 500e, where `valet` is repurposed as a climate-control trigger) ignore the value entirely.

**Lock entity:**
- The stored PIN option is only shown when using a verified secure MQTT connection (`mqtts://` or `wss://` with certificate verification enabled).
- If you save a stored PIN in the integration options, the Home Assistant lock dialog can be left blank and the stored value will be used as a fallback.
- If you do not save a stored PIN, Home Assistant will require you to enter one when using the lock entity.
- If your vehicle does not actually validate the PIN, you can configure a simple placeholder value (e.g. `nopin`) so the command has the required argument.

**Valet/unvalet switch:**
- Home Assistant switches cannot prompt for a code per toggle, so the integration uses the stored PIN automatically when one is configured (over verified TLS).
- If no stored PIN is configured, the integration sends the placeholder `nopin` so the OVMS shell accepts the command. This is enough for vehicles that ignore the PIN value (e.g. Fiat 500e — valet engages climate control). Vehicles that *validate* the PIN will reject the command; the integration logs a warning when OVMS replies with `Error: ...` or `Usage: ...` so the failure is visible in your Home Assistant log.

**General:**
- PIN values cannot contain spaces or other whitespace.
- The PIN is stored in Home Assistant's config entry storage (`.storage/core.config_entries`). Home Assistant does not encrypt config entries at rest. The PIN is masked in the UI and redacted in logs, but be aware it is stored in plaintext on disk, as is standard for all HA integration credentials.

### Testing Configuration

For testing purposes, you can:

1. Enable debug logging by adding to your `configuration.yaml`:
   ```yaml
   logger:
     default: info
     logs:
       custom_components.ovms: debug
   ```

2. Monitor MQTT messages using an external tool like MQTT Explorer to verify what your OVMS is publishing

3. Check the Home Assistant logs for detailed information about discovered topics and created entities

> ⚠️ **Warning**: Debug logging produces substantial output. It may fill your disk if left enabled - don't forget to turn it off!

## Using the Integration

### Available Entities

After setup, entities will be created for your vehicle metrics. These include:

- **Battery**: State of charge, range, power, voltage, etc.
- **Climate**: Temperature readings from various vehicle sensors
- **Location**: GPS position of the vehicle
- **Tires**: Pressure and temperature, one sensor per tire in the unit you choose, if your car reports them. To show bar or psi, open a tire sensor's settings and change its unit of measurement. The e-Up reports no tire pressure or temperature
- **Status**: Connection state, operational parameters
- **Vehicle-specific**: Other metrics specific to your vehicle model

Metrics the integration has no definition for (new firmware metrics, vehicles without dedicated support) still become entities: the name is derived from the topic, with the make/model as a suffix where the vehicle is known (e.g. `V Charge Bcb Power (Smart ForTwo)`), and the unit comes from the module.

Entities are grouped under a device representing your vehicle, identified by the vehicle ID.

### Data Presentation and Formatting

The integration intelligently formats data to enhance usability:

- **Duration Values**: Time values are automatically formatted in the most appropriate units (minutes, hours, days) with both short form (5h 30m) and full text variants available as attributes
- **Timestamps**: Dates and times are displayed in a human-readable format, converted to Home Assistant's time zone
- **Battery Levels**: Battery entities include a "battery_level" attribute categorizing the state as low/medium/high
- **Temperature Comfort**: Temperature entities include a "temperature_level" attribute (freezing/cold/cool/comfortable/warm/hot)
- **GPS Accuracy**: Location entities automatically include accuracy estimates derived from GPS signal quality

### Version Detection

The integration automatically detects your OVMS module's firmware version and displays it in the device info:

- The version is extracted from the MQTT messages
- Device info is updated in the Home Assistant device registry
- The integration recommends OVMS firmware 3.3.004 or higher for optimal operation

### Services

The integration provides several services to interact with your vehicle. **All services now return responses** that can be viewed in the Home Assistant UI or used in automations.

#### Service Response Feature

Starting with v1.5.1, all OVMS services return responses from your vehicle. This means you can:

- **See responses in Developer Tools**: When testing services, responses appear directly in the UI
- **Use responses in automations**: Capture command results using `response_variable`
- **Debug commands easily**: Immediately see if a command succeeded or failed

![Service Response](/assets/screenshot-service-response.png)

*Example: The `send_command` service with `metrics list` showing the response panel*

![Service Response Detail](/assets/screenshot-service-response-detail.png)

*Example: Detailed response showing all available metrics from the vehicle*

**Example automation using service response:**
```yaml
automation:
  - alias: "Check 12V battery status"
    triggers:
      - trigger: time
        at: "08:00:00"
    actions:
      - action: ovms.aux_monitor
        data:
          vehicle_id: your_vehicle_id
          action: status
        response_variable: aux_status
      - action: notify.mobile_app
        data:
          message: "12V Status: {{ aux_status }}"
```

---

## Services Reference

The integration provides **9 services** for vehicle control and monitoring:

| Service | Description | Returns Response |
|---------|-------------|------------------|
| `ovms.send_command` | Send any OVMS command | ✅ Yes |
| `ovms.set_feature` | Set OVMS configuration | ✅ Yes |
| `ovms.control_climate` | Control climate system | ✅ Yes |
| `ovms.control_charging` | Control charging | ✅ Yes |
| `ovms.homelink` | Trigger homelink buttons | ✅ Yes |
| `ovms.climate_schedule` | Manage climate schedules | ✅ Yes |
| `ovms.tpms_map` | TPMS sensor mapping | ✅ Yes |
| `ovms.aux_monitor` | 12V battery monitoring | ✅ Yes |
| `ovms.refresh_metrics` | Request metrics refresh | ✅ Yes |

**How commands work (MQTT protocol):**
1. Command is published to: `{prefix}/{username}/{vehicle_id}/client/rr/command/{command_id}`
2. Response is received on: `{prefix}/{username}/{vehicle_id}/client/rr/response/{command_id}`
3. Unique command IDs ensure responses are matched to requests
4. Commands are rate limited to **5 per minute** to prevent overwhelming the vehicle

---

### `ovms.send_command`
Send any command to the OVMS module. This is the most flexible service - you can send any command your vehicle supports.

```yaml
service: ovms.send_command
data:
  vehicle_id: your_vehicle_id
  command: stat
  parameters: range
  timeout: 10  # Optional timeout in seconds (default: 10, max: 60)
```

Could be done as a button in HA:

```yaml
show_name: true
show_icon: true
type: button
tap_action:
  action: perform-action
  perform_action: ovms.send_command
  target: {}
  data:
    timeout: 10
    vehicle_id: REG123
    command: server v3 update all
entity: input_button.ovms_update_all
hold_action:
  action: none
name: "REG123: update all"
```

![screenshot-command](/assets/screenshot-command.png)

*Example of how a command button could look like in the Lovelace UI*

#### Common OVMS Commands

Here are some useful OVMS commands you can send through the `send_command` service:

| Command | Description | Example Parameters |
|---------|-------------|-------------------|
| `stat` | Get general vehicle status | `range`, `charge` |
| `server v3 update all` | Force update of all metrics | |
| `charge` | Control charging | `start mode range`, `stop` |
| `climate` | Control climate system | `on temp 21`, `off` |
| `lock` | Lock/unlock vehicle | `on`, `off` |
| `location` | Get current location | |
| `valet` | Control valet mode | `on`, `off` |
| `config list` | List configuration parameters | `vehicle` |
| `metrics list` | List available metrics | `v.b.soc` |
| `feature` | Toggle features | `vehicle` |
| `notify raise` | Trigger notification | `alert.charge.stopped` |

---

### `ovms.set_feature`
Set an OVMS configuration feature.

```yaml
service: ovms.set_feature
data:
  vehicle_id: your_vehicle_id
  feature: feature_name
  value: feature_value
```

---

### `ovms.control_climate`
Control the vehicle's climate system.

```yaml
service: ovms.control_climate
data:
  vehicle_id: your_vehicle_id
  temperature: 21.5
  hvac_mode: heat  # Options: on, off, heat, cool, auto
  duration: 30  # Duration in minutes (1-60)
```

**Parameters:**
| Parameter | Required | Description |
|-----------|----------|-------------|
| `vehicle_id` | Yes | Your vehicle ID |
| `temperature` | No | Target temperature (15-30°C) |
| `hvac_mode` | No | Mode: `on`, `off`, `heat`, `cool`, `auto` |
| `duration` | No | Duration in minutes (1-60) |

---

### `ovms.control_charging`
Control the vehicle's charging functions.

```yaml
service: ovms.control_charging
data:
  vehicle_id: your_vehicle_id
  action: start  # Options: start, stop, status
  mode: range  # Options: standard, storage, range, performance
  limit: 80  # Percentage limit for charging
```

**Parameters:**
| Parameter | Required | Description |
|-----------|----------|-------------|
| `vehicle_id` | Yes | Your vehicle ID |
| `action` | Yes | Action: `start`, `stop`, `status` |
| `mode` | No | Mode: `standard`, `storage`, `range`, `performance` |
| `limit` | No | Charge limit percentage (1-100%) |

---

### `ovms.homelink`
Activate a Homelink button on the OVMS module.

```yaml
service: ovms.homelink
data:
  vehicle_id: your_vehicle_id
  button: 1  # Options: 1, 2, or 3
```

**Smart ForTwo-specific functionality:**
For Smart ForTwo vehicles, these buttons control climate functions:
- Button 1: 5 minute climate boost 
- Button 2: 10 minute climate boost
- Button 3: 15 minute climate boost or 12V battery charging

This feature requires a battery State of Charge (SoC) greater than 30%.

**Example Lovelace button configuration:**

```yaml
type: button
name: "5min Climate Boost"
icon: mdi:car-seat-heater
tap_action:
  action: call-service
  service: ovms.homelink
  service_data:
    vehicle_id: your_vehicle_id
    button: 1
```

---

### `ovms.climate_schedule`
Manage scheduled precondition times for the vehicle's climate system. Supports multiple times per day with individual durations.

```yaml
# Set a schedule
service: ovms.climate_schedule
data:
  vehicle_id: your_vehicle_id
  action: set
  day: mon
  times: "07:30/10,17:45/15"  # Format: HH:MM/duration_minutes

# List all schedules
service: ovms.climate_schedule
data:
  vehicle_id: your_vehicle_id
  action: list

# Copy schedule to other days
service: ovms.climate_schedule
data:
  vehicle_id: your_vehicle_id
  action: copy
  day: mon
  target_days: "tue-fri"  # Supports ranges and lists
```

**Parameters:**
| Parameter | Required | Description |
|-----------|----------|-------------|
| `vehicle_id` | Yes | Your vehicle ID |
| `action` | Yes | Action: `set`, `list`, `clear`, `copy`, `enable`, `disable`, `status` |
| `day` | For set/clear/copy | Day: `mon`, `tue`, `wed`, `thu`, `fri`, `sat`, `sun`, `all` |
| `times` | For set | Times: `HH:MM/duration` format, comma-separated |
| `target_days` | For copy | Target days: ranges like `tue-fri` or lists like `sat,sun` |

---

### `ovms.tpms_map`
Manage TPMS sensor-to-wheel mapping for wheel rotation/swap scenarios.

```yaml
# Show current mapping
service: ovms.tpms_map
data:
  vehicle_id: your_vehicle_id
  action: status

# Set new mapping after wheel rotation
service: ovms.tpms_map
data:
  vehicle_id: your_vehicle_id
  action: set
  mapping: "fl=rr fr=fl rl=fr rr=rl"

# Reset to default
service: ovms.tpms_map
data:
  vehicle_id: your_vehicle_id
  action: reset
```

**Parameters:**
| Parameter | Required | Description |
|-----------|----------|-------------|
| `vehicle_id` | Yes | Your vehicle ID |
| `action` | Yes | Action: `status`, `get`, `set`, `reset` |
| `mapping` | For set | Mapping using wheel positions: `fl`, `fr`, `rl`, `rr` |

---

### `ovms.aux_monitor`
Control the 12V auxiliary battery monitor for automatic shutdown/reboot based on voltage levels.

```yaml
# Check status
service: ovms.aux_monitor
data:
  vehicle_id: your_vehicle_id
  action: status

# Enable with custom thresholds
service: ovms.aux_monitor
data:
  vehicle_id: your_vehicle_id
  action: enable
  low_threshold: 11.5
  charging_threshold: 14.0

# Disable monitoring
service: ovms.aux_monitor
data:
  vehicle_id: your_vehicle_id
  action: disable
```

**Parameters:**
| Parameter | Required | Description |
|-----------|----------|-------------|
| `vehicle_id` | Yes | Your vehicle ID |
| `action` | Yes | Action: `status`, `enable`, `disable` |
| `low_threshold` | No | Low voltage threshold (10.0-14.0V) |
| `charging_threshold` | No | Charging voltage threshold (12.0-15.0V) |

**Example response from `status` action:**
```
low thresh=11.50
charge thresh=14.00
8s avg=15.58v
2s avg=15.59v
diff=0.01v
state=charging
```

---

### `ovms.refresh_metrics`
Ask the OVMS module to publish all its metrics again (`server v3 update all`). With a `pattern` such as `v.b.*`, firmware 3.3.006 or newer also publishes the matching metrics immediately.

```yaml
# Refresh all metrics
service: ovms.refresh_metrics
data:
  vehicle_id: your_vehicle_id

# The battery metrics immediately
service: ovms.refresh_metrics
data:
  vehicle_id: your_vehicle_id
  pattern: "v.b.*"

# The position immediately
service: ovms.refresh_metrics
data:
  vehicle_id: your_vehicle_id
  pattern: "v.p.*"
```

**Parameters:**
| Parameter | Required | Description |
|-----------|----------|-------------|
| `vehicle_id` | Yes | Your vehicle ID |
| `pattern` | No | Metrics to publish immediately: a metric, or the start of its name and `*`, such as `v.b.*`, `v.p.*` or `v.c.*` (firmware 3.3.006 or newer; older firmware ignores it). The default `*` asks for nothing more |

**Example response:**
```json
{
  "success": true,
  "method": "server-command",
  "pattern": "v.b.*",
  "message": "Requested all metrics via 'server v3 update all'",
  "response": "Server V3 data update for all metrics has been scheduled"
}
```

If the module does not answer, `success` is `false` and `error` says why.

## Communication Flow

The integration manages bidirectional communication between Home Assistant and your OVMS module:

### Data Flow: OVMS → Home Assistant
1. OVMS module publishes metrics to MQTT broker
2. Integration subscribes to all topics under the configured prefix
3. Messages are parsed to determine entity type and attributes
4. Entities are created or updated with the incoming data
5. Statistical processing is applied to relevant data (cell values, etc.)
6. Attributes are enriched with additional contextual information

![OVMS-Read-Flow](/assets/ovms-data-flow.svg)

### Command Flow: Home Assistant → OVMS
1. Service call is received with command parameters
2. Rate limiting is applied to prevent overwhelming the vehicle
3. Command is published to the appropriate MQTT topic
4. Integration subscribes to the corresponding response topic
5. Response is received and returned to the caller
6. Command state is updated based on the response

![OVMS-Write-Flow](/assets/ovms-command-flow.svg)

### Offline Detection and Recovery

The integration implements mechanisms for connection management:

- **Status Monitoring**: Vehicle online/offline status is tracked
- **Last Will and Testament**: MQTT "LWT" messages detect unexpected disconnections
- **Automatic Reconnection**: Reconnection with exponential backoff (increasing delays between attempts)
- **Connection Recovery**: When connection is restored, subscriptions are re-established
- **State Preservation**: Entity states are preserved during connection interruptions

## Location Tracking & GPS

The integration provides comprehensive location tracking:

### Combined Device Tracker

- Automatically creates a unified device tracker from separate latitude/longitude entities
- Maintains a single entity for location tracking that works with Home Assistant's map
- Updates latitude and longitude sensors when the tracker moves

### GPS Accuracy Estimation

- Calculates position accuracy based on GPS signal quality metrics
- Integrates HDOP (Horizontal Dilution of Precision) data when available
- Provides accuracy estimates in meters as an attribute
- Adjusts accuracy based on signal strength

*Example of the combined device tracker with accuracy information*

### Using OVMS Locations in Automations

OVMS supports geofenced locations defined in your vehicle module (e.g., "home", "work"). When your vehicle enters or leaves a defined location, the `v.p.location` sensor updates to show the current location name.

#### Location-Based Automations

Use [state triggers](https://www.home-assistant.io/docs/automation/trigger/#state-trigger) on the `v.p.location` sensor:

```yaml
automation:
  - alias: "Car arrived home"
    triggers:
      - trigger: state
        entity_id: sensor.ovms_v_p_location
        to: "home"
    actions:
      - action: light.turn_on
        target:
          entity_id: light.garage

  - alias: "Car left home"
    triggers:
      - trigger: state
        entity_id: sensor.ovms_v_p_location
        from: "home"
    actions:
      - action: notify.mobile_app
        data:
          message: "Your car has left home"
```

#### Defining Locations in OVMS

In the OVMS web UI, go to **Config → Locations** and add locations with name, coordinates, and radius. Or use the shell command:
```
location set home 51.5074,-0.1278 100
```

#### Using Home Assistant Zones (Optional)

If you want to use HA's [zone triggers](https://www.home-assistant.io/docs/automation/trigger/#zone-trigger) with the device tracker (instead of state triggers on the sensor), create matching [zones](https://www.home-assistant.io/integrations/zone/) in Home Assistant at **Settings → Areas & Zones → Zones** with the same coordinates as your OVMS locations.

### State Preservation for Notification Topics in Home Assistant

Notification topics in Home Assistant are inherently transient, representing momentary events rather than persistent states. As a result, the associated sensors typically remain active for a limited period before transitioning to an `unavailable` status—this behavior is by design.

### Formal Solution for State Preservation

To maintain the state of notification topics and their corresponding sensors permanently, you can implement a template-based solution in Home Assistant. The following approach allows you to preserve the most recent state information:

```yaml
template:
  - sensor:
      - name: "Preserved Notification State"
        state: >
          {% if is_state('sensor.original_notification_topic', 'unavailable') %}
            {{ states('sensor.preserved_notification_state') }}
          {% else %}
            {{ states('sensor.original_notification_topic') }}
          {% endif %}
        availability: true
```

This template creates a persistent sensor that:
1. Retains the previous value when the original notification sensor becomes unavailable
2. Updates with new information when the original notification sensor is active
3. Remains continuously available regardless of the source sensor's status

### Implementation Considerations

When implementing this solution, you should:

- Replace `sensor.original_notification_topic` with the actual entity ID of your notification sensor
- Consider adding appropriate attributes to preserve additional contextual information
- Potentially include timestamp information to track when the last valid notification occurred

This approach provides a robust mechanism for maintaining notification states beyond their typical lifecycle, enabling more consistent automation and reporting capabilities.

## Technical Details

### Topic Structure

The integration supports these MQTT topic structures:

- Default: `ovms/username/vehicle_id/metric/...`
- Alternative: `ovms/client/vehicle_id/...`
- Simple: `ovms/vehicle_id/...`
- Custom: Define your own structure with placeholders

### Dynamic Topic Discovery

The integration implements sophisticated topic discovery:

- **Wildcard Subscription**: Uses MQTT wildcards to discover all relevant topics
- **Pattern Recognition**: Identifies topic structures even with different username patterns
- **Vehicle ID Extraction**: Automatically extracts vehicle IDs from discovered topics
- **Structure Detection**: Detects the actual topic structure being used by the OVMS module
- **Adaptive Subscription**: Subscribes to identified pattern for ongoing communication

This allows the integration to work even when the exact topic structure isn't known in advance.

### MQTT Connection Management

The integration implements stable MQTT client ID management:

- **Stable Client IDs**: Generates unique, persistent client IDs based on broker host, OVMS topic username, and vehicle ID
- **Format**: `ha_ovms_xxxxxxxxxxxx` (20 characters total)
- **Compatibility**: Works with all MQTT versions (3.1, 3.1.1, and 5.0)
- **Collision Resistance**: Uses SHA-256 hash with 281 trillion possible combinations
- **Migration Support**: Automatically migrates existing installations to stable client IDs

This ensures reliable MQTT connections and prevents authentication issues caused by rapidly changing client identifiers.

### Entity Classification

The integration uses pattern matching and metric definitions to determine entity types:

- Metrics with temperature data become temperature sensors
- Location data becomes device trackers
- Binary states (on/off, connected/disconnected) become binary sensors
- Numeric values become standard sensors
- Array data (like cell voltages) is processed with statistical analysis

### Data Processing

The integration includes sophisticated data processing:
- Auto-detection of data types and units
- Extraction of statistics from array data (min, max, average, median)
- Conversion between different units based on user preferences
- JSON payload parsing for complex data structures
- GPS accuracy calculation from quality metrics

## Advanced Usage

### Custom Topic Structure

If your OVMS uses a non-standard topic structure, you can define a custom pattern during setup using these placeholders:

- `{prefix}`: The base MQTT topic prefix
- `{mqtt_username}`: The username portion of the topic
- `{vehicle_id}`: The vehicle identifier

### Dashboard Example

Here's an example card configuration for a vehicle dashboard:

```yaml
type: vertical-stack
cards:
  - type: entities
    title: Vehicle Status
    entities:
      - entity: sensor.ovms_v_b_soc
        name: Battery
      - entity: sensor.ovms_v_b_range_est
        name: Range
      - entity: sensor.ovms_v_c_charging
        name: Charging
      - entity: sensor.ovms_v_p_odometer
        name: Odometer
  - type: map
    entities:
      - entity: device_tracker.ovms_location
```

## Code Quality and Maintenance

The OVMS integration follows these development principles:

- **Modular Architecture**: Separation of concerns with dedicated modules for specific functions
- **Comprehensive Logging**: Detailed logging for troubleshooting at various levels
- **Consistent Formatting**: Code formatted with Black and checked with Pylint
- **Automated Testing**: CI/CD pipeline with GitHub Actions for validation
- **Release Management**: Structured release process with semantic versioning
- **Documentation**: Extensive inline documentation and comments

This integration undergoes regular validation through:
- HACS compatibility checking
- Hassfest validation for Home Assistant standards
- Python code validation and linting
- Version checking and dependency management

## Troubleshooting

> ⚠️ **Warning**: Debug logging produces substantial output. It may fill your disk if left enabled!

To enable debug logging, add to your `configuration.yaml`:
```yaml
logger:
  default: info
  logs:
    custom_components.ovms: debug
```

### Log Patterns to Look For

| Pattern | Meaning |
|---------|---------|
| `Topic discovery completed` | Successful MQTT topic scanning |
| `Adding sensor/binary_sensor/device_tracker` | Entity creation |
| `MQTT connection test completed` | Broker connection results |
| `Command response for...` | Command execution results |

### No Entities Created

1. Check if your OVMS module is publishing to the MQTT broker
2. Verify the topic structure matches what's configured in the integration
3. Enable debug logging and check for errors in the Home Assistant logs
4. Ensure your MQTT broker allows wildcard subscriptions (#)
5. Verify ACL permissions in your MQTT broker for the topics listed above

### Connection Issues

1. Verify MQTT broker credentials are correct
2. Check if TLS/SSL settings match between OVMS, Home Assistant, and the broker
3. Test connection using an external MQTT client
4. Check firewall rules if using different networks

### Command Failures

1. Ensure the OVMS module is online
2. Check if the command syntax is correct for your vehicle
3. Verify MQTT QoS settings allow reliable message delivery
4. Look for command responses in the logs
5. The module only takes commands under its own topic prefix (`ovms/<Server V3 user>/<vehicle ID>/` unless its topic prefix is set). Data is accepted from any username level, so a topic structure whose username differs from the module's still shows data while every command times out - the integration warns once when the module publishes but leaves its startup commands unanswered, naming the prefix its data arrives under and the one commands go to. The broker must also let the module read `<prefix>/client/+/command/+`.

### Entity Not Updating

1. Check if the OVMS module is still publishing data for that metric
2. Verify the topic hasn't changed
3. Try sending `server v3 update all` command to refresh all metrics
4. Check if there are any error messages in the logs

## FAQ

**Q: Can I use multiple vehicles with this integration?**  
A: Yes. Each vehicle is its own entry: Settings → Devices & Services → OVMS → Add entry, then choose the next vehicle. The vehicles that are already set up are not offered.

**Q: Does this work with all OVMS-supported vehicles?**  
A: Yes, the integration is vehicle-agnostic and works with any vehicle supported by OVMS. Vehicle-specific enhancements are provided for some models like VW e-UP!, VW e-Golf, Smart ForTwo (453/EQ), Smart ED (451), Nissan Leaf, Renault Twizy, MG ZS-EV, Hyundai Ioniq 5 / Kia EV6 and BMW i3.

**Q: Can I use this without internet access?**  
A: Yes, as long as your OVMS module, MQTT broker, and Home Assistant can communicate on the same network.

**Q: How frequent are the updates?**  
A: Updates happen in real-time as the OVMS module publishes new data, typically every few seconds while the vehicle is active.

**Q: How does the integration handle connectivity issues?**  
A: The integration includes automatic reconnection with exponential backoff, online/offline status tracking, and will resume normal operation when connection is restored.

**Q: Is my data secure?**  
A: The integration supports TLS/SSL encryption for MQTT connections and follows secure coding practices for handling sensitive data.

**Q: What happens if I lose connection to my vehicle?**  
A: The integration maintains the last known state of all entities and marks the vehicle as offline. When connection is restored, all entity states are updated with the latest data.

**Q: How can I see detailed information about cell voltages and temperatures?**  
A: This data is stored in entity attributes for the main battery sensors. Look at the attributes of your battery voltage and temperature entities to see detailed statistics.

**Q: Does the integration create separate sensors for each battery cell?**  
A: No, by default the integration calculates statistics (min, max, average, median) for cell data and stores these as attributes on a single sensor. This prevents cluttering your entities list with dozens of individual cell sensors.

## Contributing

Contributions to the OVMS Home Assistant integration are welcome! Whether it's bug reports, feature requests, documentation improvements, or code contributions.

To contribute:
1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Submit a pull request

Please ensure your code follows the existing style conventions and includes appropriate tests and documentation.

## License

MIT License - see LICENSE file
