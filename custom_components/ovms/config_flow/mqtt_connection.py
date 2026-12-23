"""MQTT connection handling for OVMS configuration."""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
import logging
import socket
import ssl
import uuid
from typing import Dict, Any

import paho.mqtt.client as mqtt
import voluptuous as vol

from homeassistant.const import CONF_HOST, CONF_PORT, CONF_PROTOCOL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from ..const import (
    CONF_VERIFY_SSL,
    DEFAULT_VERIFY_SSL,
    ENTERED_PORT_PROTOCOLS,
    LOGGER_NAME,
    ERROR_CANNOT_CONNECT,
    ERROR_INVALID_AUTH,
    ERROR_TIMEOUT,
    ERROR_TLS_ERROR,
    MAX_PORT,
    MIN_PORT,
    MQTT_LOGIN_REFUSED,
    PORT_PROBE_TIMEOUT,
    SETUP_CONNECT_TIMEOUT,
    SETUP_POLL_INTERVAL,
    STANDARD_BROKER_PORTS,
)
from ..utils import (
    async_set_login_and_tls,
    get_mqtt_client_args,
    uses_tls_transport,
)

_LOGGER = logging.getLogger(LOGGER_NAME)

# The broker port in the setup and options forms: empty means "detect it".
PORT_SELECTOR = vol.All(
    NumberSelector(
        NumberSelectorConfig(mode=NumberSelectorMode.BOX, min=MIN_PORT, max=MAX_PORT)
    ),
    vol.Coerce(int),
)

# Text options: the frontend marks no radio button for numeric ones.
QOS_SELECTOR = vol.All(
    SelectSelector(
        SelectSelectorConfig(options=["0", "1", "2"], mode=SelectSelectorMode.LIST)
    ),
    vol.Coerce(int),
)


def _probe_tcp_port(host: str, port: int, timeout: float) -> bool:
    """Return True if a TCP connection to host:port succeeds within timeout.

    This opens a blocking socket, so it must run in an executor thread - never
    call it directly on the event loop.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        return sock.connect_ex((host, port)) == 0
    except socket.error:
        return False
    finally:
        sock.close()


async def async_detect_broker(
    hass: HomeAssistant, config: Dict[str, Any]
) -> Dict[str, Any]:
    """Find the broker's port and protocol by connecting; return the test result.

    An entered port is tried with each of ENTERED_PORT_PROTOCOLS. Without one,
    the first open port of STANDARD_BROKER_PORTS is tried with its protocol.
    Stops at the first connection or at an error another protocol would not
    fix, and leaves the port, protocol and certificate check last tried in config.
    """
    verify_ssl = config.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL)
    if entered := config.get(CONF_PORT):
        tries = [(entered, protocol) for protocol in ENTERED_PORT_PROTOCOLS]
    else:
        tries = []
        for port, protocol in STANDARD_BROKER_PORTS.items():
            if await hass.async_add_executor_job(
                _probe_tcp_port, config[CONF_HOST], port, PORT_PROBE_TIMEOUT
            ):
                tries = [(port, protocol)]
                break
    result = {
        "success": False,
        "error_type": ERROR_CANNOT_CONNECT,
        "message": f"none of the ports {list(STANDARD_BROKER_PORTS)} is open",
    }
    for port, protocol in tries:
        config[CONF_PORT], config[CONF_PROTOCOL] = port, protocol
        config[CONF_VERIFY_SSL] = verify_ssl and uses_tls_transport(config)
        result = await test_mqtt_connection(hass, config)
        if result["success"] or result["error_type"] not in (
            ERROR_CANNOT_CONNECT,
            ERROR_TIMEOUT,
        ):
            break
    if not result["success"]:
        _LOGGER.error(
            "No connection to the MQTT broker at %s: %s",
            config[CONF_HOST],
            result.get("message"),
        )
    return result


async def async_wait_for(condition: Callable[[], Any], timeout: float) -> bool:
    """Wait until the condition is met; return False if the time ran out.

    Waits before it looks: right after its answer, the broker sends the metrics
    it holds, or closes the connection again.
    """
    while timeout > 0:
        await asyncio.sleep(SETUP_POLL_INTERVAL)
        if condition():
            return True
        timeout -= SETUP_POLL_INTERVAL
    return False


class LoginRefused(ConnectionError):
    """The broker refused the login."""


@asynccontextmanager
async def async_connection(
    hass: HomeAssistant,
    client: mqtt.Client,
    config: Dict[str, Any],
    on_connected: Callable[[], None] = lambda: None,
) -> AsyncIterator[None]:
    """Connect a client for one check of the setup, and disconnect it after.

    on_connected runs in paho's thread each time the broker accepts. Without a
    connection, raises an OSError, or a ValueError for an impossible host name.
    """
    answer = None  # the broker's last one, unless the connection is lost again

    def on_connect(_client, _userdata, _flags, reason_code, _properties=None):
        """Keep the broker's answer."""
        nonlocal answer
        answer = reason_code
        if reason_code == 0:
            on_connected()

    def on_disconnect(*_args):
        """Forget an accepted connection; this follows a refused one too."""
        nonlocal answer
        if answer == 0:
            answer = None

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    try:
        await async_set_login_and_tls(hass, client, config)
        await hass.async_add_executor_job(
            client.connect, config[CONF_HOST], config[CONF_PORT]
        )
        client.loop_start()
        await async_wait_for(lambda: answer is not None, SETUP_CONNECT_TIMEOUT)
        if answer not in (None, 0):
            login = answer in MQTT_LOGIN_REFUSED
            raise (LoginRefused if login else ConnectionError)(
                f"the broker refused the connection: {answer}"
            )
        if answer is None:
            raise ConnectionError("no answer, or the broker closed it again at once")
        yield
    finally:
        client.disconnect()
        # Waits for paho's thread, so never on the event loop
        await hass.async_add_executor_job(client.loop_stop)


def failed_check(ex: Exception) -> Dict[str, Any]:
    """Return the result of a check that this exception ended."""
    if isinstance(ex, ssl.SSLCertVerificationError):
        error_type = ERROR_TLS_ERROR
    elif isinstance(ex, TimeoutError):
        error_type = ERROR_TIMEOUT
    elif isinstance(ex, LoginRefused):
        error_type = ERROR_INVALID_AUTH
    else:
        error_type = ERROR_CANNOT_CONNECT
    return {"success": False, "error_type": error_type, "message": str(ex)}


async def test_mqtt_connection(
    hass: HomeAssistant, config: Dict[str, Any]
) -> Dict[str, Any]:
    """Connect to the MQTT broker once; return if that worked, or why not."""
    host, port = config[CONF_HOST], config[CONF_PORT]
    client = mqtt.Client(
        **get_mqtt_client_args(config, f"ha_ovms_{uuid.uuid4().hex[:8]}")
    )
    try:
        # The port check only says that something is wrong, not that it is the name
        await hass.async_add_executor_job(socket.gethostbyname, host)
        if not await hass.async_add_executor_job(
            _probe_tcp_port, host, port, PORT_PROBE_TIMEOUT
        ):
            raise ConnectionError(f"port {port} is closed")
        async with async_connection(hass, client, config):
            return {"success": True}
    except (OSError, ValueError) as ex:
        _LOGGER.debug(
            "No connection to %s:%s over %s: %s", host, port, config[CONF_PROTOCOL], ex
        )
        return failed_check(ex)
