"""Home Assistant sidebar and authenticated settings commands."""

from asyncio import Lock
from datetime import UTC, datetime
from hashlib import sha256
from inspect import signature
from pathlib import Path

from aiohttp.web import FileResponse
from homeassistant.components import panel_custom, websocket_api
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.loader import async_get_integration

from . import PANEL_STATE, UNLINKED
from .alerts import ALERT_GROUPS, ALERT_TYPES, AlertMode, hazard_icon, ordered_alert_groups, regional_defaults, selected_alerts
from .compat import validation
from .installation import installation_id, installation_proof
from .runtime import (
    ALERT_MODE, DEFAULT_ALERT_MODE, DEFAULT_END_HIGHEST_ON_TAKEOVER, END_HIGHEST_ON_TAKEOVER, NOTIFICATIONS,
    SIMULATE, SIMULATION_REASONS,
    SIMULATION_STATUSES,
)
from .setup_api import DOMAIN, SetupApi, SetupError
from .transport import async_get_clientsession

PANEL_ASSET = "/api/wxalert/settings-0.1-panel.js"
BRAND_ASSET = "/api/wxalert/brand-icon.png"
PANEL_SOURCE = Path(__file__).with_name("settings-panel.js")
NO_CACHE = {"Cache-Control": "no-store"}


def _home_location(hass):
    lat, lon = hass.config.latitude, hass.config.longitude
    if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat, lon) == (0, 0):
        return None
    return float(lat), float(lon)


class WxAlertSettingsAsset(HomeAssistantView):
    """Serve only the bundled JavaScript without requiring a browser API token."""

    url = PANEL_ASSET
    name = "wxalert:settings_asset"
    requires_auth = False

    async def get(self, request):
        return FileResponse(PANEL_SOURCE, headers=NO_CACHE)


class WxAlertBrandAsset(HomeAssistantView):
    """Serve the bundled WxAlert mark."""

    url = BRAND_ASSET
    name = "wxalert:brand_asset"
    requires_auth = False

    async def get(self, request):
        return FileResponse(Path(__file__).with_name("brand") / "icon.png", headers=NO_CACHE)


def _panel_revision():
    return sha256(PANEL_SOURCE.read_bytes()).hexdigest()[:16]


async def register_panel(hass):
    if PANEL_STATE in hass.data:
        return
    integration = await async_get_integration(hass, DOMAIN)
    revision = await hass.async_add_executor_job(_panel_revision)
    hass.http.register_view(WxAlertSettingsAsset())
    hass.http.register_view(WxAlertBrandAsset())
    for command in (get_settings, get_overview, save_settings, set_notifications, simulate, update_location, detach):
        websocket_api.async_register_command(hass, command)
    extra = {}
    if "config_panel_domain" in signature(panel_custom.async_register_panel).parameters:
        extra["config_panel_domain"] = DOMAIN
    await panel_custom.async_register_panel(
        hass, DOMAIN, f"wxalert-settings-panel-{revision}", sidebar_title="WxAlert",
        sidebar_icon="mdi:weather-lightning", module_url=f"{PANEL_ASSET}?v={revision}",
        config={"version": str(integration.version)},
        embed_iframe=False, trust_external=True, require_admin=True, **extra,
    )
    hass.data[PANEL_STATE] = Lock()


def _entry(hass, connection, msg):
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry is None or entry.domain != DOMAIN:
        connection.send_error(msg["id"], "not_found", "This WxAlert installation was removed.")
        return None
    return entry


@websocket_api.websocket_command({"type": "wxalert/settings/get"})
@websocket_api.require_admin
@websocket_api.async_response
async def get_settings(hass, connection, msg):
    entry = next(iter(hass.config_entries.async_entries(DOMAIN)), None)
    result = {"installation": None}
    if entry is not None:
        region, recommended = regional_defaults(entry.data["zones"])
        result = {
            "installation": {
                "id": entry.entry_id,
                "instance_id": await installation_id(hass),
                "active": entry.entry_id in hass.data.get(DOMAIN, {}),
                "binding": entry.data.get("binding", "installation"),
                "selected": list(selected_alerts(entry.options)),
                "notifications": entry.options.get(NOTIFICATIONS, False),
                "alert_mode": entry.options.get(ALERT_MODE, DEFAULT_ALERT_MODE),
                "end_highest_on_takeover": entry.options.get(END_HIGHEST_ON_TAKEOVER, DEFAULT_END_HIGHEST_ON_TAKEOVER),
                "region": region,
                "recommended": [key for keys in recommended.values() for key in keys],
                "location": entry.data.get("site_coordinates"),
                "home_location": _home_location(hass),
                "location_changed_at": entry.data.get("location_changed_at"),
            },
            "groups": {
                group: [{"id": alert.selection_id, "name": alert.name, "code": alert.code,
                         "icon": hazard_icon(alert),
                         "critical": alert.selection_id in recommended[group]}
                        for alert in alerts]
                for group, alerts in ordered_alert_groups(recommended).items()
            },
            "statuses": [{"id": status, "name": label}
                         for status, (label, _) in SIMULATION_STATUSES.items()],
        }
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({
    "type": "wxalert/settings/overview",
    validation.Required("entry_id"): str,
})
@websocket_api.require_admin
@callback
def get_overview(hass, connection, msg):
    entry = _entry(hass, connection, msg)
    if entry is None:
        return
    runtime = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if runtime is None:
        connection.send_result(msg["id"], {"feed_status": "not_loaded", "alerts": [], "history": []})
        return
    history = []
    for item in runtime.history:
        public_item = {key: value for key, value in item.items() if key != "zones"}
        if alert := ALERT_TYPES.get(item.get("alert_type")):
            public_item["icon"] = hazard_icon(alert)
        history.append(public_item)
    connection.send_result(msg["id"], {**runtime.current_data(), "history": history})


@websocket_api.websocket_command({
    "type": "wxalert/settings/save",
    validation.Required("entry_id"): str,
    validation.Required("selected"): [validation.In(ALERT_TYPES)],
    validation.Required("previous"): [validation.In(ALERT_TYPES)],
    validation.Optional("alert_mode"): validation.In(tuple(AlertMode)),
    validation.Optional("previous_alert_mode"): validation.In(tuple(AlertMode)),
    validation.Optional("end_highest_on_takeover"): bool,
    validation.Optional("previous_end_highest_on_takeover"): bool,
})
@websocket_api.require_admin
@callback
def save_settings(hass, connection, msg):
    entry = _entry(hass, connection, msg)
    if entry is None:
        return
    end_on_takeover = entry.options.get(END_HIGHEST_ON_TAKEOVER, DEFAULT_END_HIGHEST_ON_TAKEOVER)
    mode = entry.options.get(ALERT_MODE, DEFAULT_ALERT_MODE)
    if (len(msg["selected"]) > len(ALERT_TYPES) or set(msg["previous"]) != set(selected_alerts(entry.options))
            or msg.get("previous_alert_mode", mode) != mode
            or msg.get("previous_end_highest_on_takeover", end_on_takeover) != end_on_takeover):
        connection.send_error(msg["id"], "conflict", "Settings have changed. Reload the page before saving.")
        return
    selected = set(msg["selected"])
    options = {
        **entry.options,
        **{group: [alert.selection_id for alert in alerts if alert.selection_id in selected]
           for group, alerts in ALERT_GROUPS.items()},
    }
    if "end_highest_on_takeover" in msg:
        options[END_HIGHEST_ON_TAKEOVER] = msg["end_highest_on_takeover"]
    if "alert_mode" in msg:
        options[ALERT_MODE] = msg["alert_mode"]
    hass.config_entries.async_update_entry(entry, options=options)
    connection.send_result(msg["id"])


@websocket_api.websocket_command({
    "type": "wxalert/settings/notifications",
    validation.Required("entry_id"): str,
    validation.Required("enabled"): bool,
})
@websocket_api.require_admin
@callback
def set_notifications(hass, connection, msg):
    entry = _entry(hass, connection, msg)
    if entry is None:
        return
    hass.config_entries.async_update_entry(entry, options={**entry.options, NOTIFICATIONS: msg["enabled"]})
    connection.send_result(msg["id"])


@websocket_api.websocket_command({
    "type": "wxalert/settings/simulate",
    validation.Required("entry_id"): str,
    validation.Required("alert_type"): validation.In(ALERT_TYPES),
    validation.Required("status"): validation.In(SIMULATION_REASONS),
})
@websocket_api.require_admin
@websocket_api.async_response
async def simulate(hass, connection, msg):
    entry = _entry(hass, connection, msg)
    if entry is None:
        return
    if entry.entry_id not in hass.data.get(DOMAIN, {}):
        connection.send_error(msg["id"], "not_loaded", "Load the WxAlert installation before simulating alerts.")
        return
    try:
        await hass.services.async_call(DOMAIN, SIMULATE, {
            "alert_type": msg["alert_type"], "status": msg["status"],
        }, blocking=True, context=connection.context(msg))
    except HomeAssistantError as error:
        connection.send_error(msg["id"], "simulation_failed", str(error))
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command({
    "type": "wxalert/settings/update_location",
    validation.Required("entry_id"): str,
    validation.Required("latitude"): validation.Coerce(float),
    validation.Required("longitude"): validation.Coerce(float),
})
@websocket_api.require_admin
@websocket_api.async_response
async def update_location(hass, connection, msg):
    async with hass.data[PANEL_STATE]:
        entry = _entry(hass, connection, msg)
        if entry is None:
            return
        point = _home_location(hass)
        if point is None or point != (msg["latitude"], msg["longitude"]):
            connection.send_error(msg["id"], "home_location_changed",
                                  "Check your Home Assistant Home location and reload this page.")
            return
        if entry.data.get(UNLINKED) or entry.data.get("binding") != "installation":
            connection.send_error(msg["id"], "location_locked", "This key requires support to change coverage.")
            return
        proof = await installation_proof(hass)
        if not proof:
            connection.send_error(msg["id"], "missing_proof", "The installation proof is unavailable.")
            return
        api = SetupApi(async_get_clientsession(hass), proof)
        try:
            coverage = await api.update_location(entry.data["api_key"], point)
        except SetupError as error:
            code = error.args[0]
            message = {
                "location_unsupported": "WxAlert requires a supported Home location in the United States.",
                "access_required": "This account or key requires support to change coverage.",
                "setup_unavailable": "The WxAlert server does not support location updates yet.",
            }.get(code, "WxAlert could not confirm the update. Try again to check and finish the change.")
            connection.send_error(msg["id"], code, message)
            return
        old = entry.data
        changed = old.get("site_coordinates") != list(point) or old["zones"] != list(coverage.zones)
        if changed:
            hass.config_entries.async_update_entry(entry, data={
                **old, "site_coordinates": list(point), "zones": list(coverage.zones),
                "location_changed_at": datetime.now(UTC).isoformat(),
            })
        # Retrying can complete a restart that failed after the server accepted the change.
        def matches(runtime):
            return (runtime is not None and runtime.site == point
                    and runtime.tracker.zones == frozenset(coverage.zones))

        runtime = hass.data.get(DOMAIN, {}).get(entry.entry_id)
        if changed or not matches(runtime):
            await hass.config_entries.async_reload(entry.entry_id)
        runtime = hass.data.get(DOMAIN, {}).get(entry.entry_id)
        if runtime is not None and not matches(runtime):
            await runtime.stop()
            runtime.connection_changed("stopped")
        connection.send_result(msg["id"], {"restarted": matches(runtime)})


@websocket_api.websocket_command({
    "type": "wxalert/settings/detach",
    validation.Required("entry_id"): str,
    validation.Required("confirm"): validation.In((True,)),
})
@websocket_api.require_admin
@websocket_api.async_response
async def detach(hass, connection, msg):
    if msg["confirm"] is not True:
        connection.send_error(msg["id"], "confirmation_required", "Confirm that you want to detach this installation.")
        return
    async with hass.data[PANEL_STATE]:
        entry = _entry(hass, connection, msg)
        if entry is None:
            return
        if entry.data.get("binding") != "session_lease" and not entry.data.get(UNLINKED):
            proof = await installation_proof(hass)
            if proof is None:
                connection.send_error(msg["id"], "missing_proof", "Release this installation from your WxAlert account.")
                return
            api = SetupApi(async_get_clientsession(hass), proof)
            try:
                await api.release(entry.data["api_key"])
            except SetupError:
                connection.send_error(
                    msg["id"], "release_failed", "WxAlert could not confirm the release. Check your WxAlert account."
                )
                return
            hass.config_entries.async_update_entry(entry, data={**entry.data, UNLINKED: True})
        result = await hass.config_entries.async_remove(entry.entry_id)
        connection.send_result(msg["id"], result)
