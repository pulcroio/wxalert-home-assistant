"""Cache DNS for the WxAlert client without affecting Home Assistant's other integrations."""

import aiohttp
from homeassistant.const import EVENT_HOMEASSISTANT_CLOSE

from .live import secure_transport

SESSION_KEY = "wxalert_transport_session"
CONNECTION_FAILURES = (
    aiohttp.ClientConnectorError,
    getattr(aiohttp, "ConnectionTimeoutError", aiohttp.ClientConnectorError),
)


def async_get_clientsession(hass):
    """Reuse one session for setup, discovery, and delivery until HA shuts down."""
    if session := hass.data.get(SESSION_KEY):
        return session

    connector = aiohttp.TCPConnector(ttl_dns_cache=None)
    tracing = secure_transport()

    async def refresh_on_connection_failure(session, context, request):
        # The connector has failed with its cached address set. Preserve the
        # cache for HTTP responses, read timeouts, and certificate failures.
        if isinstance(request.exception, CONNECTION_FAILURES) and not isinstance(
            request.exception, (aiohttp.ClientSSLError, aiohttp.ServerFingerprintMismatch)
        ):
            connector.clear_dns_cache(request.url.host, request.url.port)

    tracing.on_request_exception.append(refresh_on_connection_failure)
    session = aiohttp.ClientSession(
        connector=connector, cookie_jar=aiohttp.DummyCookieJar(), trace_configs=[tracing],
        timeout=aiohttp.ClientTimeout(total=15, sock_connect=3),
    )
    hass.data[SESSION_KEY] = session

    async def close_session(_event):
        await session.close()

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_CLOSE, close_session)
    return session
