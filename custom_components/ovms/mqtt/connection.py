"""MQTT connection manager for OVMS integration."""

import asyncio
import logging
import threading
from typing import Any, Dict, Optional, Callable, Set, Tuple

import paho.mqtt.client as mqtt

from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from ..const import (
    CONF_CLIENT_ID,
    CONF_MQTT_USERNAME,
    CONF_QOS,
    CONF_TOPIC_PREFIX,
    CONF_TOPIC_STRUCTURE,
    CONF_VEHICLE_ID,
    DEFAULT_QOS,
    DEFAULT_TOPIC_STRUCTURE,
    LOGGER_NAME,
    STATUS_OFFLINE_PAYLOAD,
    STATUS_ONLINE_PAYLOAD,
    TOPIC_TEMPLATE,
    UNLOAD_TIMEOUT,
)
from ..utils import (
    async_set_login_and_tls,
    generate_ovms_client_id,
    get_mqtt_client_args,
    get_subscription_topics,
    is_subscription_refused,
)

_LOGGER = logging.getLogger(LOGGER_NAME)


class MQTTConnectionManager:
    """Manages MQTT connection for OVMS integration."""

    def __init__(
        self,
        hass: HomeAssistant,
        config: Dict[str, Any],
        message_callback: Callable[[str, str, bool], None],
        connection_callback: Callable[[bool], None],
    ):
        """Initialize the MQTT connection manager."""
        self.hass = hass
        self.config = config
        self.client = None
        self.connected = False
        self._running = False  # from the end of the setup to the shutdown
        self._refusal: Optional[str] = None  # the last one since a connection
        self.message_callback = message_callback
        self.connection_callback = connection_callback

        # Format the structure prefix
        self.structure_prefix = self._format_structure_prefix()

        # Status tracking
        self._status_topic = None
        self._connected_payload = STATUS_ONLINE_PAYLOAD

        # Subscriptions waiting for the broker's answer (message ID -> filter,
        # and the filter to subscribe to instead if the broker refuses it), and
        # the filters a broker refused, which are not asked for again. paho
        # handles the answer in its own thread, hence the lock.
        self._subscription_lock = threading.Lock()
        self._pending_subscriptions: Dict[int, Tuple[str, Optional[str]]] = {}
        self._refused_topics: Set[str] = set()

    def _format_structure_prefix(self) -> str:
        """Format the topic structure prefix based on configuration."""
        try:
            structure = self.config.get(CONF_TOPIC_STRUCTURE, DEFAULT_TOPIC_STRUCTURE)
            prefix = self.config.get(CONF_TOPIC_PREFIX)
            vehicle_id = self.config.get(CONF_VEHICLE_ID)
            mqtt_username = self.config.get(CONF_MQTT_USERNAME, "")

            # Whitespace is stripped at config-entry load time
            # (see _sanitize_persisted_topic_structure in __init__.py).
            structure_prefix = structure.format(
                prefix=prefix,
                vehicle_id=vehicle_id,
                mqtt_username=mqtt_username,
            )

            _LOGGER.debug("Formatted structure prefix: %s", structure_prefix)
            return structure_prefix
        except Exception as ex:
            _LOGGER.exception("Error formatting structure prefix: %s", ex)
            # Fallback to a simple default
            return f"{prefix}/{vehicle_id}"

    async def async_setup(self) -> None:
        """Set up the MQTT client."""
        _LOGGER.debug("Setting up MQTT connection manager")
        self.client = await self._create_mqtt_client()
        self._setup_callbacks()

    async def _create_mqtt_client(self) -> mqtt.Client:
        """Create and configure the MQTT client."""
        client_id = self.config.get(CONF_CLIENT_ID)
        _LOGGER.debug("MQTT Connection: client_id from config: %s", client_id)

        # Fallback: generate stable client_id if missing (should not happen after migration)
        if not client_id:
            client_id = generate_ovms_client_id(self.config)
            _LOGGER.warning(
                "Client ID was missing, generated stable fallback: %s", client_id
            )

        _LOGGER.debug("Creating MQTT client with ID: %s", client_id)
        client = mqtt.Client(**get_mqtt_client_args(self.config, client_id))
        await async_set_login_and_tls(self.hass, client, self.config)

        # Add Last Will and Testament message
        self._status_topic = f"{self.structure_prefix}/status"
        will_payload = STATUS_OFFLINE_PAYLOAD
        will_qos = self.config.get(CONF_QOS, DEFAULT_QOS)
        will_retain = True

        client.will_set(self._status_topic, will_payload, will_qos, will_retain)

        return client

    def _setup_callbacks(self) -> None:
        """Set up the MQTT callbacks."""
        # pylint: disable=unused-argument

        def on_connect(client, userdata, flags, reason_code, properties=None):
            """Handle connection result."""
            self._on_connect_callback(client, reason_code)

        def on_disconnect(client, userdata, flags, reason_code, properties=None):
            """Handle disconnection, also after a refused connection."""
            # paho's network loop connects again by itself, waiting longer after
            # each try, unless disconnect() was called.
            if self.connected and self._running:
                _LOGGER.warning("Disconnected from MQTT broker: %s", reason_code)
            elif self.connected:
                self._refusal = f"closed again at once ({reason_code})"
            self.connected = False
            # Their answers will not come; the reconnection subscribes again.
            with self._subscription_lock:
                self._pending_subscriptions.clear()

            # Notify the client
            if self.connection_callback:
                self.connection_callback(False)

        def on_message(client, userdata, msg):
            """Handle incoming messages."""
            try:
                # Try to decode payload
                try:
                    payload = msg.payload.decode("utf-8")
                except UnicodeDecodeError:
                    payload = "<binary data>"

                # Process the message. The retain flag tells the broker's
                # stored copy, sent on subscribing, from a live message.
                if self.message_callback:
                    asyncio.run_coroutine_threadsafe(
                        self.message_callback(msg.topic, payload, msg.retain),
                        self.hass.loop,
                    )
            except Exception as ex:
                _LOGGER.exception("Error in message handler: %s", ex)

        def on_subscribe(client, userdata, mid, reason_codes, properties=None) -> None:
            """Handle the broker's answer to a subscription (SUBACK)."""
            # paho re-raises a callback's exception, which would end its
            # network loop, so nothing may escape from here.
            try:
                self._on_subscribe_result(mid, reason_codes)
            except Exception as ex:  # pylint: disable=broad-except
                _LOGGER.exception("Error handling a subscription answer: %s", ex)

        # Set the callbacks
        self.client.on_connect = on_connect
        self.client.on_disconnect = on_disconnect
        self.client.on_message = on_message
        self.client.on_subscribe = on_subscribe

    def _on_connect_callback(self, client, reason_code):
        """Handle the broker's answer to the connection."""
        try:
            if reason_code == 0:
                self.connected = True
                self._refusal = None
                _LOGGER.info("Connected to MQTT broker")

                # Notify the client
                if self.connection_callback:
                    self.connection_callback(True)

                # Re-subscribe if we get disconnected
                asyncio.run_coroutine_threadsafe(
                    self.async_subscribe_topics(),
                    self.hass.loop,
                )

                # Publish online status when connected
                if self._status_topic:
                    client.publish(
                        self._status_topic,
                        self._connected_payload,
                        qos=self.config.get(CONF_QOS, DEFAULT_QOS),
                        retain=True,
                    )
            else:
                self.connected = False
                refusal = str(reason_code)
                # Once, not for each try. At setup, the entry's card shows it.
                if self._running and refusal != self._refusal:
                    _LOGGER.error("The MQTT broker refused the connection: %s", refusal)
                self._refusal = refusal

                # Notify the client
                if self.connection_callback:
                    self.connection_callback(False)
        except Exception as ex:
            _LOGGER.exception("Error in connect callback: %s", ex)

    async def async_connect(self) -> None:
        """Connect to the MQTT broker.

        Raises:
            ConfigEntryNotReady: The broker cannot be reached or refuses the
                connection, so Home Assistant retries the setup later.
        """
        host = self.config.get(CONF_HOST)
        port = self.config.get(CONF_PORT)

        _LOGGER.debug("Connecting to MQTT broker at %s:%s", host, port)

        try:
            # Connect using the executor to avoid blocking
            await self.hass.async_add_executor_job(
                self.client.connect,
                host,
                port,
                60,  # Keep alive timeout
            )
        except (OSError, ValueError) as ex:
            raise ConfigEntryNotReady(
                f"Cannot reach the MQTT broker at {host}:{port}: {ex}"
            ) from ex

        # Start the loop in a separate thread
        self.client.loop_start()

        # Wait for the connection to establish
        for _ in range(10):  # Try for up to 5 seconds
            await asyncio.sleep(0.5)
            if self.connected:
                self._running = True
                return
            if self._refusal:
                break

        raise ConfigEntryNotReady(
            f"The MQTT broker at {host}:{port} did not accept the connection: "
            f"{self._refusal or 'no answer'}"
        )

    async def async_subscribe_topics(self) -> None:
        """Subscribe to the OVMS topics."""
        if not self.connected:
            return  # Lost again already: the next connection subscribes

        try:
            # Everything under the structure prefix plus the same vehicle under
            # any username level, without two overlapping filters: brokers such
            # as Mosquitto 2 deliver a message once per matching subscription.
            # A filter the broker refused before is replaced right away.
            for topic, replacement in get_subscription_topics(
                self.structure_prefix,
                self.config.get(CONF_TOPIC_PREFIX, ""),
                self.config.get(CONF_VEHICLE_ID, ""),
            ).items():
                if replacement and topic in self._refused_topics:
                    topic, replacement = replacement, None
                await self.hass.async_add_executor_job(
                    self._subscribe, topic, replacement
                )
        except Exception as ex:
            _LOGGER.exception("Error subscribing to topics: %s", ex)

    def _subscribe(self, topic: str, replacement: Optional[str]) -> None:
        """Subscribe to one filter and remember it until the broker answers.

        Args:
            topic: The filter to subscribe to.
            replacement: The filter to subscribe to instead if the broker
                refuses this one, or None.

        Blocking (paho), so it runs in the executor, or in paho's own thread
        for a replacement. The lock also covers subscribe() itself: a local
        broker can answer before it returns, and the answer must find the
        message ID. subscribe() never waits for paho's callback locks while
        paho's network thread runs (loop_start), so this cannot deadlock.
        """
        _LOGGER.info("Subscribing to OVMS topic: %s", topic)
        with self._subscription_lock:
            result, mid = self.client.subscribe(
                topic, self.config.get(CONF_QOS, DEFAULT_QOS)
            )
            if result == mqtt.MQTT_ERR_SUCCESS:
                self._pending_subscriptions[mid] = (topic, replacement)

    def _on_subscribe_result(self, mid: int, reason_codes: Any) -> None:
        """Subscribe to the replacement of a filter the broker refused.

        Runs in paho's thread. A broker that authorizes subscriptions per user
        (Mosquitto's dynamic security plugin, the OVMS server's own broker)
        refuses the filter for the vehicle under any username level; the
        structure prefix it replaced is then subscribed to instead, as before
        the two were merged, so the vehicle's data still arrives.
        """
        with self._subscription_lock:
            topic, replacement = self._pending_subscriptions.pop(mid, (None, None))
        if topic is None or not is_subscription_refused(reason_codes):
            return

        reasons = ", ".join(map(str, reason_codes))
        first_refusal = topic not in self._refused_topics
        self._refused_topics.add(topic)
        if replacement:
            log = _LOGGER.info if first_refusal else _LOGGER.debug
            log(
                "The MQTT broker refused a subscription to %s (%s), subscribing "
                "to %s instead",
                topic,
                reasons,
                replacement,
            )
            self._subscribe(replacement, None)
        elif topic == TOPIC_TEMPLATE.format(structure_prefix=self.structure_prefix):
            _LOGGER.warning(
                "The MQTT broker refused a subscription to %s (%s), so no data "
                "arrives from the vehicle. Check that this MQTT user may read it",
                topic,
                reasons,
            )
        else:
            _LOGGER.debug(
                "The MQTT broker refused a subscription to %s (%s)", topic, reasons
            )

    async def async_publish(
        self, topic: str, payload: str, qos: Optional[int] = None, retain: bool = False
    ) -> bool:
        """Publish a message to the MQTT broker."""
        if not self.connected:
            _LOGGER.warning("Cannot publish message, not connected")
            return False

        try:
            if qos is None:
                qos = self.config.get(CONF_QOS, DEFAULT_QOS)

            await self.hass.async_add_executor_job(
                self.client.publish, topic, payload, qos, retain
            )
            return True
        except Exception as ex:
            _LOGGER.exception("Error publishing message: %s", ex)
            return False

    async def async_shutdown(self) -> None:
        """Shutdown the MQTT client."""
        _LOGGER.info("Shutting down MQTT connection")

        self._running = False

        if self.client:
            _LOGGER.debug("Stopping MQTT client loop")
            try:
                # Try to publish offline status before disconnecting
                if self._status_topic and self.connected:
                    _LOGGER.debug("Publishing offline status")
                    await self.hass.async_add_executor_job(
                        self.client.publish,
                        self._status_topic,
                        STATUS_OFFLINE_PAYLOAD,
                        self.config.get(CONF_QOS, DEFAULT_QOS),
                        True,  # Retain
                    )

                # The loop stops when the broker has acknowledged every message,
                # or, if it has stalled, when the connection is closed
                limit = self.hass.loop.call_later(
                    UNLOAD_TIMEOUT, self.client.disconnect
                )
                await self.hass.async_add_executor_job(self.client.loop_stop)
                limit.cancel()
                await self.hass.async_add_executor_job(self.client.disconnect)
                _LOGGER.debug("MQTT client disconnected")
            except Exception as ex:
                _LOGGER.exception("Error stopping MQTT client: %s", ex)
