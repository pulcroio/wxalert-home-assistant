"""Consume the WxAlert discovery and WebSocket subscriber protocol."""

import asyncio
import json
import logging
import random
import re
from urllib.parse import urlsplit

import aiohttp
from aiohttp import ClientError, ClientTimeout, TraceConfig, WSCloseCode, WSMsgType, WSServerHandshakeError

from .setup_api import API_ORIGIN, USER_AGENT
from .tracker import parse_time

DISCOVERY_PATH = "/api/v1/discovery"
STREAM_PATH = "/api/v1/subscriber/stream"
TICKET = re.compile(r"wxg_[A-Za-z0-9_-]{43}")
SIMULATION_ID = re.compile(r"[a-f0-9]{32}")
LOG = logging.getLogger(__name__)
WS_CLOSE_TIMEOUT = 2


class FeedError(Exception):
    def __init__(self, code, *, stopped=False, retry_after=0):
        super().__init__(code)
        self.stopped = stopped
        self.retry_after = retry_after


def secure_transport():
    """Reject redirects before a WebSocket ticket could be forwarded."""
    tracing = TraceConfig()

    async def reject_redirect(session, context, request):
        raise FeedError("redirect")

    tracing.on_request_redirect.append(reject_redirect)
    return tracing


def _gateway(candidate):
    try:
        url = candidate["url"]
        token = candidate["ticket"]
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        if (parsed.scheme == "wss" and host.endswith(".wxalert.pulcro.io")
                and parsed.netloc in (host, f"{host}:443") and parsed.path == STREAM_PATH
                and not parsed.query and not parsed.fragment and TICKET.fullmatch(token)):
            return url, token
    except (KeyError, TypeError, ValueError):
        pass
    return None


def _snapshot(frame):
    return (
        isinstance(frame, dict) and frame.get("type") == "snapshot"
        and frame.get("schema_version") == "1.0"
        and isinstance(frame.get("checkpoint"), str) and bool(frame["checkpoint"])
        and parse_time(frame.get("server_time")) is not None
        and isinstance(frame.get("complete"), bool)
        and isinstance(frame.get("alerts"), list)
        and all(
            isinstance(record, dict) and isinstance(record.get("event_id"), str)
            and (record.get("event_code") is None or isinstance(record["event_code"], str))
            and isinstance(record.get("label", ""), str)
            and isinstance(record.get("areas"), list)
            and all(
                isinstance(area, dict) and isinstance(area.get("status"), str)
                and isinstance(area.get("zones"), list)
                and all(isinstance(zone, str) for zone in area["zones"])
                for area in record["areas"]
            )
            for record in frame["alerts"]
        )
    )


class LiveFeed:
    """Keep one stream per installation and resume after recoverable disconnects."""

    def __init__(self, session, api_key, proof, zones, received, connection_changed=None, *, simulation=None,
                 selected_types=None):
        self.session = session
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "User-Agent": USER_AGENT,
            "WxAlert-Session": proof,
        }
        self.zones = list(zones)
        self.received = received
        self.connection_changed = connection_changed
        self.instance_id = proof.partition(".")[0].removeprefix("wxs_")
        self.simulation = simulation
        self.selected_types = selected_types
        self.checkpoint = None
        self.has_snapshot = False
        self.received_snapshot = False

    async def _discover(self):
        payload = {"zones": self.zones}
        if self.checkpoint:
            payload["checkpoint"] = self.checkpoint
        headers = dict(self.headers)
        if self.selected_types is not None:
            headers["WxAlert-Alert-Types"] = json.dumps(self.selected_types(), separators=(",", ":"))
        async with self.session.post(
            f"{API_ORIGIN}{DISCOVERY_PATH}", json=payload, headers=headers,
            timeout=ClientTimeout(total=15, sock_connect=3), allow_redirects=False,
        ) as response:
            if response.status == 429:
                retry = response.headers.get("Retry-After", "")
                seconds = min(600, int(retry)) if retry.isdecimal() and len(retry) < 7 else 5
                raise FeedError("rate_limited", retry_after=seconds)
            if response.status == 503:
                raise FeedError("service_unavailable")
            body = await response.json()
            if not isinstance(body, dict):
                raise FeedError("invalid_discovery")
            if response.status != 200:
                code = body.get("error")
                if response.status in (401, 403):
                    raise FeedError("authorization", stopped=True)
                if response.status == 409 and code == "invalid_checkpoint" and self.checkpoint:
                    self.checkpoint = None
                    return []
                raise FeedError("discovery_failed")
            gateways = body.get("gateways")
            if not isinstance(gateways, list):
                raise FeedError("invalid_discovery")
            targets = [target for candidate in gateways[:3] if (target := _gateway(candidate))]
            if not targets:
                raise FeedError("no_gateway_available")
            return targets

    async def _stream(self, url, token):
        headers = {"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT}
        if self.simulation:
            headers["WxAlert-Simulations"] = "1"
        # Older aiohttp versions take the close timeout as a number.
        ws_timeout = (aiohttp.ClientWSTimeout(ws_close=WS_CLOSE_TIMEOUT)
                      if hasattr(aiohttp, "ClientWSTimeout") else WS_CLOSE_TIMEOUT)
        async with asyncio.timeout(15):
            ws = await self.session.ws_connect(url, headers=headers, heartbeat=25,
                                               max_msg_size=16 * 1024 * 1024, timeout=ws_timeout)
        async with ws:
            first = True
            while True:
                # A peer answering pings still needs to deliver an initial baseline.
                message = await asyncio.wait_for(ws.receive(), 20) if first else await ws.receive()
                if message.type != WSMsgType.TEXT:
                    if message.type == WSMsgType.CLOSE and message.data == WSCloseCode.POLICY_VIOLATION:
                        raise FeedError("session_terminated", stopped=True)
                    return
                frame = message.json()
                if isinstance(frame, dict) and frame.get("type") == "terminate_session":
                    if frame.get("reason") == "session_expired":
                        raise FeedError("stream_interrupted")
                    raise FeedError("session_terminated", stopped=True)
                if isinstance(frame, dict) and frame.get("type") == "simulation":
                    identifier = frame.get("id")
                    if (first or not self.simulation or frame.get("instance_id") != self.instance_id
                            or not isinstance(identifier, str) or not SIMULATION_ID.fullmatch(identifier)
                            or not isinstance(frame.get("alert_type"), str) or not isinstance(frame.get("status"), str)):
                        raise FeedError("invalid_simulation")
                    outcome = await self.simulation(identifier, frame["alert_type"], frame["status"])
                    await ws.send_json({"type": "simulation_ack", "id": identifier, "result": outcome})
                    continue
                if not _snapshot(frame):
                    raise FeedError("invalid_snapshot")
                if first and self.has_snapshot:
                    self.received(frame, baseline=False, catchup=True)
                else:
                    self.received(frame, baseline=first or frame.get("quiet") is True)
                first = False
                self.has_snapshot = True
                self.checkpoint = frame["checkpoint"]
                self.received_snapshot = True

    async def _connect(self):
        targets = await self._discover()
        if not targets:
            targets = await self._discover()
        for address, ticket in targets:
            try:
                await self._stream(address, ticket)
            except WSServerHandshakeError as error:
                if error.status == 410:
                    raise FeedError("session_terminated", stopped=True) from None
            except FeedError as error:
                if error.stopped:
                    raise
            except (ClientError, TimeoutError, ValueError):
                pass
            if self.received_snapshot:
                break
        raise FeedError("stream_interrupted")

    async def run(self):
        delay = 1
        failed = False
        while True:
            self.received_snapshot = False
            try:
                await self._connect()
            except FeedError as error:
                if error.stopped:
                    if self.connection_changed is not None:
                        self.connection_changed("stopped")
                    LOG.warning("WxAlert delivery stopped (%s)", error)
                    return
                retry = error.retry_after
            except (ClientError, TimeoutError, ValueError):
                retry = 0
            if self.connection_changed is not None:
                self.connection_changed("reconnecting")
            if not failed:
                LOG.warning("WxAlert feed disconnected. Reconnecting automatically.")
            failed = not self.received_snapshot
            delay = 1 if self.received_snapshot else min(60, delay * 2)
            await asyncio.sleep(max(retry, delay + random.random()))
