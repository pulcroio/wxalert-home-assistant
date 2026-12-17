"""Dashboard entities for the installation's selected site alerts."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from . import DOMAIN
from .alerts import SiteStatus
from .runtime import update_signal


async def async_setup_entry(hass, entry, async_add_entities):
    runtime = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([CurrentAlerts(runtime), FeedStatus(runtime)])


class WxAlertSensor(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, runtime, key):
        self.runtime = runtime
        self._attr_unique_id = f"{runtime.entry.entry_id}_{key}"
        self._attr_device_info = {"identifiers": {(DOMAIN, runtime.entry.entry_id)}}

    async def async_added_to_hass(self):
        self.async_on_remove(async_dispatcher_connect(
            self.hass, update_signal(self.runtime.entry), self.async_write_ha_state,
        ))


class CurrentAlerts(WxAlertSensor):
    _attr_name = "Current alerts"
    _attr_translation_key = "current_alerts"
    _attr_icon = "mdi:weather-lightning"
    _unrecorded_attributes = frozenset({"alerts", "last_complete_snapshot"})

    def __init__(self, runtime):
        super().__init__(runtime, "current_alerts")

    @property
    def available(self):
        return self.runtime.feed_status == "current"

    @property
    def native_value(self):
        return self.runtime.current_data()["active_count"]

    @property
    def icon(self):
        if self.available:
            icons = {alert["icon"] for alert in self.runtime.current_alerts() if alert["status"] == SiteStatus.ACTIVE}
            if len(icons) == 1:
                return next(iter(icons))
        return self._attr_icon

    @property
    def extra_state_attributes(self):
        return self.runtime.current_data()


class FeedStatus(WxAlertSensor):
    _attr_name = "Feed status"
    _attr_icon = "mdi:access-point"
    _unrecorded_attributes = frozenset({"last_complete_snapshot"})

    def __init__(self, runtime):
        super().__init__(runtime, "feed_status")

    @property
    def native_value(self):
        return self.runtime.feed_status

    @property
    def extra_state_attributes(self):
        return {"last_complete_snapshot": self.runtime.last_complete_snapshot}
