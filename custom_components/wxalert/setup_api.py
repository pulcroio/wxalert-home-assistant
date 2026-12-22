"""Client for WxAlert installation setup."""

import logging
import re
from dataclasses import dataclass, field
from socket import gaierror
from typing import Any

from aiohttp import (
    ClientConnectorError,
    ClientError,
    ClientSession,
    ClientSSLError,
    ClientTimeout,
    ContentTypeError,
    ServerFingerprintMismatch,
)

DOMAIN = "wxalert"
USER_AGENT = "WxAlert/0.1.1+automation-modes (Home Assistant)"
API_ORIGIN = "https://api.wxalert.pulcro.io"
ACTIVATION_URL = f"{API_ORIGIN}/home-assistant/activate"
SETUP_PATH = "/api/v1/home-assistant"
SESSION_PATH = "/api/v1/subscriber/session"
SUBSCRIBER_KEY = re.compile(r"wxa_[a-f0-9]{32}\.[A-Za-z0-9_-]{43}")
PAIRING_CODE = re.compile(r"[A-Z0-9]{4}-[A-Z0-9]{4}")
ZONE_CODE = re.compile(r"[A-Z]{2}[CZ]\d{3}", re.ASCII)
_LOGGER = logging.getLogger(__name__)


class SetupError(Exception):
    """A setup failure with a user-facing translation key."""


@dataclass(frozen=True)
class Connection:
    api_key: str = field(repr=False)
    zones: tuple[str, ...]
    binding: str
    site_coordinates: tuple[float, float] | None = None


def _connection(api_key: str, body: dict[str, Any], binding: str) -> Connection:
    zones = body.get("zones")
    if (
        not SUBSCRIBER_KEY.fullmatch(api_key)
        or not isinstance(zones, list)
        or not 1 <= len(zones) <= 32
        or any(not isinstance(zone, str) or not ZONE_CODE.fullmatch(zone) for zone in zones)
    ):
        raise SetupError("invalid_response")
    site = body.get("site_coordinates")
    if site is None:
        return Connection(api_key, tuple(zones), binding)
    if (not isinstance(site, list) or len(site) != 2 or any(type(value) not in (int, float) for value in site)
            or not -90 <= site[0] <= 90 or not -180 <= site[1] <= 180):
        raise SetupError("invalid_response")
    return Connection(api_key, tuple(zones), binding, (float(site[0]), float(site[1])))


class SetupApi:
    """Use a persistent installation proof to resume setup after a restart."""

    def __init__(self, session: ClientSession, proof: str) -> None:
        self._session = session
        self._proof = proof

    async def claim(self, api_key: str) -> Connection:
        """Claim a key or validate it using the legacy session API."""
        if not SUBSCRIBER_KEY.fullmatch(api_key):
            raise SetupError("invalid_auth")
        try:
            body = await self._post(f"{SETUP_PATH}/installations/claim", api_key)
        except SetupError as error:
            if error.args[0] != "setup_unavailable":
                raise
            body = await self._post(SESSION_PATH, api_key)
            return _connection(api_key, body, "session_lease")
        return _connection(api_key, body, "installation")

    async def begin_pairing(self) -> str:
        """Start or resume a pairing, returning only the public user code."""
        body = await self._post(f"{SETUP_PATH}/pairing/start")
        code = body.get("user_code")
        if not isinstance(code, str) or not PAIRING_CODE.fullmatch(code):
            raise SetupError("invalid_response")
        return code

    async def release(self, api_key: str) -> None:
        """Release the server binding before removing the Home Assistant entry."""
        if not SUBSCRIBER_KEY.fullmatch(api_key):
            raise SetupError("invalid_auth")
        body = await self._post(f"{SETUP_PATH}/installations/release", api_key)
        if body.get("status") != "released":
            raise SetupError("invalid_response")

    async def update_location(self, api_key: str, point: tuple[float, float]) -> Connection:
        """Save the Home Assistant coordinates and return confirmed coverage."""
        if not SUBSCRIBER_KEY.fullmatch(api_key):
            raise SetupError("invalid_auth")
        body = await self._post(f"{SETUP_PATH}/installations/location", api_key,
                                {"latitude": point[0], "longitude": point[1]})
        connection = _connection(api_key, body, "installation")
        if connection.site_coordinates != point:
            raise SetupError("invalid_response")
        return connection

    async def redeem_pairing(self) -> Connection:
        """Receive a credential only after account sign-in and approval."""
        body = await self._post(f"{SETUP_PATH}/pairing/redeem")
        status = body.get("status")
        if status in ("awaiting_account", "pending_approval", "denied", "expired"):
            raise SetupError(status)
        api_key = body.get("api_key")
        if status != "approved" or not isinstance(api_key, str):
            raise SetupError("invalid_response")
        return _connection(api_key, body, "installation")

    async def _post(self, path: str, api_key: str | None = None, payload=None) -> dict[str, Any]:
        headers = {
            "User-Agent": USER_AGENT,
            "WxAlert-Session": self._proof,
        }
        if api_key is not None:
            headers["Authorization"] = f"Bearer {api_key}"
        try:
            async with self._session.post(
                f"{API_ORIGIN}{path}",
                json={} if payload is None else payload,
                headers=headers,
                timeout=ClientTimeout(total=15, sock_connect=3),
                allow_redirects=False,
            ) as response:
                if response.status != 200:
                    _LOGGER.debug("WxAlert setup %s returned HTTP %s", path, response.status)
                match response.status:
                    case 200:
                        try:
                            body = await response.json()
                        except (ContentTypeError, ValueError):
                            raise SetupError("invalid_response") from None
                        if isinstance(body, dict):
                            return body
                        raise SetupError("invalid_response")
                    case 401:
                        raise SetupError("invalid_auth")
                    case 403:
                        raise SetupError("access_required")
                    case 404:
                        raise SetupError("setup_unavailable")
                    case 409:
                        raise SetupError("key_in_use")
                    case 410:
                        raise SetupError("expired")
                    case 422:
                        raise SetupError("location_unsupported")
                    case 429:
                        raise SetupError("try_later")
                    case 502 | 504:
                        raise SetupError("gateway_unavailable")
                    case 503:
                        raise SetupError("service_unavailable")
                    case _:
                        raise SetupError("server_error" if response.status >= 500 else "unexpected_status")
        except (ClientSSLError, ServerFingerprintMismatch):
            raise SetupError("tls_failed") from None
        except TimeoutError:
            raise SetupError("request_timeout") from None
        except ClientConnectorError as error:
            reason = "dns_failed" if isinstance(error.os_error, gaierror) else "cannot_connect"
            raise SetupError(reason) from None
        except ClientError:
            raise SetupError("cannot_connect") from None
