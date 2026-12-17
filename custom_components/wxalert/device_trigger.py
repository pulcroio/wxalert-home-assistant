"""Expose the selected live and simulated lifecycle triggers."""

from homeassistant.components.device_automation import DEVICE_TRIGGER_BASE_SCHEMA
from homeassistant.core import HassJob, callback

from .alerts import ALERT_TYPES, AlertMode, EventType, selected_alerts
from .compat import validation
from .runtime import HIGHEST_ACTIVE_EVENT, HIGHEST_LIFECYCLES, highest_active_description, listen_for_alerts
from .setup_api import DOMAIN

SUBTYPES = {key.lower(): key for key in ALERT_TYPES}
HIGHEST_ACTIVE = "highest_active_alert_changed"
HIGHEST_TRIGGERS = {f"highest_{event.value}": event.value for event in HIGHEST_LIFECYCLES}
TRIGGERS = ({event.value: (False, event.value) for event in EventType}
            | {f"simulated_{event.value}": (True, event.value) for event in EventType}
            | {kind: (False, lifecycle) for kind, lifecycle in HIGHEST_TRIGGERS.items()})
TRIGGER_SCHEMA = validation.Any(
    DEVICE_TRIGGER_BASE_SCHEMA.extend({
        validation.Required("type"): validation.In(TRIGGERS),
        validation.Required("subtype"): validation.In(SUBTYPES),
    }),
    DEVICE_TRIGGER_BASE_SCHEMA.extend({validation.Required("type"): HIGHEST_ACTIVE}),
)


async def async_get_triggers(hass, device_id):
    """List the triggers configured for this WxAlert device."""
    for runtime in hass.data.get(DOMAIN, {}).values():
        if runtime.device_id == device_id:
            alerts = selected_alerts(runtime.entry.options)
            kinds = HIGHEST_LIFECYCLES if runtime.alert_mode == AlertMode.HIGHEST else EventType
            return [
                {"platform": "device", "domain": DOMAIN, "device_id": device_id, "type": kind,
                 "subtype": alert_type.lower()}
                for alert_type in alerts
                for kind in kinds
            ]
    return []


async def async_attach_trigger(hass, config, action, trigger_info):
    """Subscribe an automation to a specific lifecycle and alert type."""
    device_id = config["device_id"]
    if config["type"] == HIGHEST_ACTIVE:
        job = HassJob(action, "WxAlert highest active alert changed")

        @callback
        def highest_changed(event):
            if event.data["device_id"] == device_id:
                hass.async_run_hass_job(job, {"trigger": {
                    **trigger_info["trigger_data"], "platform": "device", "event": event,
                    "description": highest_active_description(event.data),
                }}, event.context)

        return hass.bus.async_listen(HIGHEST_ACTIVE_EVENT, highest_changed)

    simulation_only, lifecycle = TRIGGERS[config["type"]]
    alert = SUBTYPES[config["subtype"]]
    job = HassJob(action, f"WxAlert {config['type']} {alert}")

    @callback
    def fire(event):
        data = event.data
        if (data.get("device_id") != device_id or data.get("alert_type") != alert
                or data.get("event_type") != lifecycle):
            return
        hass.async_run_hass_job(job, {"trigger": {
            **trigger_info["trigger_data"],
            "platform": "device",
            "event": event,
            "description": f"WxAlert {config['type']} {alert}",
        }}, event.context)

    return listen_for_alerts(hass, fire, simulation_only=simulation_only)
