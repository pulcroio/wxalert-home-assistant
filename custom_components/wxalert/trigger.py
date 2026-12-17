"""Show WxAlert triggers directly in the Home Assistant automation editor."""

from homeassistant.core import callback
from homeassistant.helpers import entity_registry
from homeassistant.helpers.target import TargetSelection, async_extract_referenced_entity_ids
from homeassistant.helpers.trigger import TRIGGER_DESCRIPTION_CACHE, TRIGGER_PLATFORM_SUBSCRIPTIONS, Trigger

from . import DOMAIN, UNLINKED
from .alerts import ALERT_TYPES, AlertMode, EventType, selected_alerts
from .compat import validation
from .runtime import (
    ALERT_MODE, DEFAULT_ALERT_MODE, HIGHEST_ACTIVE_EVENT, HIGHEST_LIFECYCLES, highest_active_description,
    listen_for_alerts,
)

TARGET = {"device": [{"integration": DOMAIN}], "entity": [{"integration": DOMAIN}]}

class SiteTrigger(Trigger):
    def __init__(self, hass, config):
        super().__init__(hass, config)
        self.target = TargetSelection(config.target) if config.target else None

    def matches_target(self, device_id):
        if self.target is None:
            return True
        selected = async_extract_referenced_entity_ids(self._hass, self.target)
        if device_id in selected.referenced_devices:
            return True
        registry = entity_registry.async_get(self._hass)
        return any(
            (entry := registry.async_get(entity_id)) is not None and entry.device_id == device_id
            for entity_id in selected.referenced | selected.indirectly_referenced
        )


class AlertChangedTrigger(SiteTrigger):
    """Match a weather alert or a simulation of that alert."""

    simulation_only = False

    def __init__(self, hass, config):
        super().__init__(hass, config)
        self.options = config.options

    @classmethod
    async def async_validate_config(cls, hass, config):
        return validation.Schema({
            validation.Optional("target"): dict,
            validation.Required("options"): {
                validation.Required("alert_type"): validation.In(ALERT_TYPES),
                validation.Required("lifecycle"): validation.In(EventType),
            },
        })(config)

    async def async_attach_runner(self, run_action, did_not_trigger=None):
        alert_type = self.options["alert_type"]
        lifecycle = self.options["lifecycle"]

        @callback
        def match_alert(event):
            if (event.data.get("alert_type") == alert_type and event.data.get("event_type") == lifecycle
                    and self.matches_target(event.data.get("device_id"))):
                run_action({"event": event}, f"{ALERT_TYPES[alert_type].name} {lifecycle}", event.context)

        return listen_for_alerts(self._hass, match_alert, simulation_only=self.simulation_only)


class SimulatedAlertChangedTrigger(AlertChangedTrigger):
    """Match the same lifecycle on the separate simulation event bus."""

    simulation_only = True


class HighestActiveAlertChangedTrigger(SiteTrigger):
    """Run when a different enabled incident becomes the site's highest active alert."""

    @classmethod
    async def async_validate_config(cls, hass, config):
        return validation.Schema({validation.Optional("target"): dict,
                                  validation.Optional("options"): {}})(config)

    async def async_attach_runner(self, run_action, did_not_trigger=None):
        @callback
        def match_alert(event):
            if self.matches_target(event.data["device_id"]):
                run_action({"event": event}, highest_active_description(event.data), event.context)

        return self._hass.bus.async_listen(HIGHEST_ACTIVE_EVENT, match_alert)


async def async_get_triggers(hass):
    update_alert_choices(hass)
    return {
        "alert_changed": AlertChangedTrigger,
        "highest_alert": AlertChangedTrigger,
        "simulated_alert_changed": SimulatedAlertChangedTrigger,
        "highest_active_alert_changed": HighestActiveAlertChangedTrigger,
    }


def update_alert_choices(hass):
    """Refresh the editor's lifecycle and alert type choices."""
    cache = hass.data.get(TRIGGER_DESCRIPTION_CACHE)
    if cache is None:
        return set()
    entries = [
        entry for entry in hass.config_entries.async_entries(DOMAIN)
        if not entry.disabled_by and not entry.data.get(UNLINKED)
    ]
    # Keep existing trigger IDs registered so saved automations still load.
    descriptions = {
        "wxalert.alert_changed": None,
        "wxalert.highest_alert": None,
        "wxalert.simulated_alert_changed": None,
        "wxalert.highest_active_alert_changed": None,
    }
    if entries:
        alerts = {key: alert for entry in entries for key, alert in selected_alerts(entry.options).items()}
        alert_options = [{"value": key, "label": alert.name} for key, alert in alerts.items()]
        individual = any(entry.options.get(ALERT_MODE, DEFAULT_ALERT_MODE) == AlertMode.INDIVIDUAL for entry in entries)
        statuses = [{"value": event.value, "label": event.value.title()}
                    for event in (EventType if individual else HIGHEST_LIFECYCLES)]
        descriptions["wxalert.alert_changed"] = {
            "target": TARGET,
            "fields": {
                "alert_type": {"required": True, "selector": {"select": {"options": alert_options, "mode": "dropdown"}}},
                "lifecycle": {"required": True, "selector": {"select": {"options": statuses, "mode": "dropdown"}}},
            },
        }
    changed = {key: value for key, value in descriptions.items() if key not in cache or cache[key] != value}
    if changed:
        # Home Assistant uses cache identity to invalidate the serialized WebSocket descriptions.
        hass.data[TRIGGER_DESCRIPTION_CACHE] = {**cache, **changed}
    return set(changed)


async def async_refresh_alert_choices(hass):
    if changed := update_alert_choices(hass):
        for listener in tuple(hass.data.get(TRIGGER_PLATFORM_SUBSCRIPTIONS, ())):
            await listener(changed)
