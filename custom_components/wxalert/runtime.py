"""Home Assistant lifecycle, event publishing, and simulation."""

import logging
from asyncio import CancelledError
from contextlib import suppress
from datetime import UTC, datetime
from hashlib import sha256

from homeassistant.components import persistent_notification
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryError, HomeAssistantError
from homeassistant.helpers import device_registry, trigger as ha_trigger
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.service import async_set_service_schema
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.storage import Store

from .alerts import (
    ALERT_CATEGORIES, ALERT_TYPES, AlertMode, EventReason, EventType, SiteStatus, display_alert,
    nws_color_attributes, selected_alerts, simulation_event,
)
from .compat import validation
from .installation import installation_proof
from .live import FeedError, LiveFeed
from .setup_api import DOMAIN
from .tracker import SiteTracker
from .transport import async_get_clientsession

_LOGGER = logging.getLogger(__name__)

LIVE_EVENT = "wxalert_alert"
HIGHEST_ACTIVE_EVENT = "wxalert_highest_active_alert_changed"
HIGHEST_ALERT_EVENT = "wxalert_highest_alert"
HIGHEST_LIFECYCLES = (EventType.STARTED, EventType.ENDED)
SIMULATION_EVENT = "wxalert_simulated_alert"
SIMULATE = "simulate_alert"
NOTIFICATIONS = "home_assistant_notifications"
ALERT_MODE = "alert_mode"
DEFAULT_ALERT_MODE = AlertMode.HIGHEST
END_HIGHEST_ON_TAKEOVER = "end_highest_on_takeover"
DEFAULT_END_HIGHEST_ON_TAKEOVER = True
HISTORY_LIMIT = 100
DELIVERY_HISTORY_LIMIT = 2048
CATEGORY_PRIORITY = {"warnings": 0, "watches": 1, "advisories": 2, "other": 3}
ALERT_LOG_LEVELS = {"warnings": logging.ERROR, "watches": logging.WARNING}
EARLIEST_START = datetime.min.replace(tzinfo=UTC)
SIMULATION_STATUSES = {
    "scheduled": ("Scheduled", EventReason.SCHEDULED),
    "started": ("Started", EventReason.NEW),
    "ended": ("Ended", EventReason.EXPIRED),
}
SIMULATION_REASONS = {status: reason for status, (_, reason) in SIMULATION_STATUSES.items()} | {
    "cancelled": EventReason.CANCELLED,
    "expired": EventReason.EXPIRED,
}


def highest_active_description(data):
    previous = data["previous"]["alert_name"] if data["previous"] else "No active alert"
    current = data["current"]["alert_name"] if data["current"] else "No active alert"
    return f"{previous} → {current}"


def _log_lifecycle(event):
    if event.event_type not in (EventType.STARTED, EventType.ENDED):
        return
    name = event.alert.name
    article = "An" if name[0].lower() in "aeiou" else "A"
    action = "issued" if event.event_type == EventType.STARTED else "concluded"
    category = ALERT_CATEGORIES.get(event.alert.selection_id)
    level = logging.INFO if event.simulated else ALERT_LOG_LEVELS.get(category, logging.INFO)
    _LOGGER.log(level, "%s%s %s has been %s for this area.", "[Test] " if event.simulated else "", article, name, action)


def history_store(hass, entry):
    return Store(hass, 1, f"{DOMAIN}.history.{entry.entry_id}")


def stream_state_store(hass, entry):
    return Store(hass, 1, f"{DOMAIN}.stream.{entry.entry_id}", private=True, atomic_writes=True)


def update_signal(entry):
    return f"{DOMAIN}_update_{entry.entry_id}"


@callback
def listen_for_alerts(hass, match, *, simulation_only=False):
    @callback
    def handle(event):
        if not simulation_only or event.data.get("simulated") or event.event_type == SIMULATION_EVENT:
            match(event)

    listeners = [hass.bus.async_listen(event, handle) for event in (LIVE_EVENT, SIMULATION_EVENT, HIGHEST_ALERT_EVENT)]

    @callback
    def remove():
        for listener in listeners:
            listener()

    return remove


class Runtime:
    def __init__(self, hass, entry, device_id, proof, store, history, stream_store, stream_state):
        self.hass, self.entry, self.device_id = hass, entry, device_id
        self.tracker = SiteTracker(entry.data["zones"])
        self.site = tuple(entry.data.get("site_coordinates", (hass.config.latitude, hass.config.longitude)))
        self.store = store
        self.history = history[:HISTORY_LIMIT]
        self.history_changed = False
        self.feed_status = "connecting"
        self.last_complete_snapshot = None
        self._expiry_at = None
        self._cancel_expiry = None
        self.stream_store = stream_store
        self.stream_dirty = False
        self.delivered = {}
        self.stream_scope = {
            "site": list(self.site), "zones": sorted(self.tracker.zones),
            "credential": sha256(entry.data["api_key"].encode()).hexdigest(),
        }
        session = async_get_clientsession(hass)
        self.feed = LiveFeed(session, entry.data["api_key"], proof, entry.data["zones"],
                             self.receive, self.connection_changed, simulation=self.receive_simulation,
                             selected_types=lambda: list(selected_alerts(entry.options)))
        self.stream_checkpoint = None
        if isinstance(stream_state, dict) and stream_state.get("scope") == self.stream_scope:
            self.feed.checkpoint = self.stream_checkpoint = stream_state.get("checkpoint")
            self.feed.has_snapshot = bool(self.stream_checkpoint)
            self.tracker.restore_tracking_state(stream_state, self._site_point())
            deliveries = stream_state.get("delivered")
            if deliveries is None:
                # Older installations persisted the active snapshot but had no delivery ledger.
                deliveries = [(incident, EventType.STARTED.value) for incident, item in self.tracker.active.items()
                              if item.status == SiteStatus.ACTIVE]
            self.delivered = dict.fromkeys(tuple(delivery) for delivery in deliveries)
            # An automation could not run while Home Assistant was off. Reconcile its history
            # without running an already-ended warning's actions on startup.
            now = datetime.now(UTC)
            ended_offline = self.tracker.expire(now)
            if ended_offline:
                recorded = {
                    (item["incident_id"], item.get("ends_at"))
                    for item in self.history if item["status"] == "ended" and item["reason"] == "expired"
                }
                missing = [(event, starts, ends) for event, starts, ends in ended_offline
                           if (event.incident_id, ends.isoformat()) not in recorded]
                self._publish_transitions(missing, now.isoformat(), fire=False)
                self._save_stream_state()
        self._active_incidents = set()
        self._highest_active = None
        self._update_highest_active(fire=False)
        self.task = None
        self._cancel_feed_start = async_at_started(hass, self._start_feed)

    @callback
    def _start_feed(self, hass):
        # Home Assistant attaches startup automations before the started event.
        self._schedule_expiry()
        self.task = hass.async_create_background_task(self.feed.run(), "WxAlert live feed")

    def _site_point(self):
        latitude, longitude = self.site
        return (longitude, latitude) if latitude is not None and longitude is not None else None

    @property
    def alert_mode(self):
        return self.entry.options.get(ALERT_MODE, DEFAULT_ALERT_MODE)

    def _stream_state(self):
        return {"scope": self.stream_scope, "checkpoint": self.stream_checkpoint,
                "delivered": list(self.delivered), **self.tracker.tracking_state()}

    @callback
    def _claim_delivery(self, incident, lifecycle, *, fallback=False):
        """Suppress repeated lifecycle deliveries, allowing intentional priority fallback."""
        key = (incident, lifecycle.value)
        if key in self.delivered:
            return fallback
        self.delivered[key] = None
        if len(self.delivered) > DELIVERY_HISTORY_LIMIT:
            self.delivered.pop(next(iter(self.delivered)))
        self._save_stream_state()
        return True

    @callback
    def _saved_stream_state(self):
        self.stream_dirty = False
        return self._stream_state()

    @callback
    def _save_stream_state(self):
        if not self.stream_dirty:
            self.stream_dirty = True
            self.stream_store.async_delay_save(self._saved_stream_state, 5)

    @callback
    def connection_changed(self, status):
        if self.feed_status != status:
            self.feed_status = status
            self.notify()

    @callback
    def notify(self):
        async_dispatcher_send(self.hass, update_signal(self.entry))

    def current_alerts(self):
        selected = selected_alerts(self.entry.options)
        alerts = [
            {**display_alert(item.alert), "incident_id": incident, "status": item.status.value,
             "starts_at": item.starts_at.isoformat() if item.starts_at else None,
             "ends_at": item.ends_at.isoformat() if item.ends_at else None}
            for incident, item in self.tracker.active.items() if item.alert.selection_id in selected
        ]
        return sorted(alerts, key=lambda item: (item["status"] != SiteStatus.ACTIVE,
                                                CATEGORY_PRIORITY[item["category"]], item["name"]))

    def _highest_active_alert(self, active):
        if not active:
            return None
        incident, item = max(active.items(), key=lambda pair: (
            -CATEGORY_PRIORITY[ALERT_CATEGORIES[pair[1].alert.selection_id]],
            pair[1].starts_at or EARLIEST_START,
            pair[0],
        ))
        return {
            "alert_type": item.alert.selection_id,
            "alert_name": item.alert.name,
            "incident_id": incident,
            "starts_at": item.starts_at.isoformat() if item.starts_at else None,
            "ends_at": item.ends_at.isoformat() if item.ends_at else None,
        }

    @callback
    def _update_highest_active(self, changes=(), *, fire=True, replay_id=None):
        selected = selected_alerts(self.entry.options)
        active = {
            incident: item for incident, item in self.tracker.active.items()
            if item.status == SiteStatus.ACTIVE and item.alert.selection_id in selected
        }
        previous_incidents = self._active_incidents
        self._active_incidents = set(active)
        previous = self._highest_active
        current = self._highest_active = self._highest_active_alert(active)
        previous_id = previous["incident_id"] if previous else None
        current_id = current["incident_id"] if current else None
        if previous_id == current_id or self.alert_mode != AlertMode.HIGHEST:
            return
        if not fire:
            if current and current_id == replay_id:
                self._publish_highest(current, EventType.STARTED, "reconnect")
            return
        if previous:
            if previous_id in active:
                if self.entry.options.get(END_HIGHEST_ON_TAKEOVER, DEFAULT_END_HIGHEST_ON_TAKEOVER):
                    self._publish_highest(previous, EventType.ENDED, "takeover")
            else:
                reason = next((event.reason.value for event, _, _ in changes
                               if event.incident_id == previous_id and event.event_type == EventType.ENDED),
                              "inactive")
                self._publish_highest(previous, EventType.ENDED, reason)
        if current:
            reason = EventReason.FALLBACK if current_id in previous_incidents else EventReason.NEW
            self._publish_highest(current, EventType.STARTED, reason.value)
        self.hass.bus.async_fire(HIGHEST_ACTIVE_EVENT, {
            "device_id": self.device_id,
            "previous": previous,
            "current": current,
        })

    @callback
    def _publish_highest(self, alert, lifecycle, reason):
        # A takeover Ended is a priority handoff, separate from the alert's own Ended.
        if reason != "takeover" and not self._claim_delivery(
            alert["incident_id"], lifecycle, fallback=reason == EventReason.FALLBACK,
        ):
            return
        self.hass.bus.async_fire(HIGHEST_ALERT_EVENT, {
            **alert,
            **nws_color_attributes(ALERT_TYPES[alert["alert_type"]]),
            "device_id": self.device_id,
            "event_type": lifecycle.value,
            "reason": reason,
            "simulated": False,
        })
        if lifecycle == EventType.STARTED:
            self._notify_started(alert["alert_name"], alert["incident_id"],
                                 "This is now the highest active alert for your site.")

    def current_data(self):
        alerts = self.current_alerts()
        active_categories = {item["category"] for item in alerts if item["status"] == SiteStatus.ACTIVE}
        highest = self._highest_active
        return {
            "alerts": alerts,
            "active_count": sum(item["status"] == SiteStatus.ACTIVE for item in alerts),
            "scheduled_count": sum(item["status"] == SiteStatus.SCHEDULED for item in alerts),
            "in_warning_state": "warnings" in active_categories,
            "in_watch_state": "watches" in active_categories,
            **(nws_color_attributes(ALERT_TYPES[highest["alert_type"]]) if highest else
               {"nws_color": None, "nws_rgb_color": None}),
            "feed_status": self.feed_status,
            "last_complete_snapshot": self.last_complete_snapshot,
        }

    @callback
    def publish(self, event, starts_at=None, ends_at=None, *, context=None):
        if not event.simulated and not self._claim_delivery(event.incident_id, event.event_type):
            return
        event_name = LIVE_EVENT
        if event.simulated:
            event_name = HIGHEST_ALERT_EVENT if self.alert_mode == AlertMode.HIGHEST else SIMULATION_EVENT
        self.hass.bus.async_fire(
            event_name,
            {
                "device_id": self.device_id,
                "alert_type": event.alert.selection_id,
                "alert_name": event.alert.name,
                **nws_color_attributes(event.alert),
                "incident_id": event.incident_id,
                "event_type": event.event_type.value,
                "reason": event.reason.value,
                "simulated": event.simulated,
                "starts_at": starts_at.isoformat() if starts_at else None,
                "ends_at": ends_at.isoformat() if ends_at else None,
            },
            context=context,
        )
        if event.simulated:
            _log_lifecycle(event)
        if event.event_type == EventType.STARTED:
            title = f"Test alert: {event.alert.name}" if event.simulated else event.alert.name
            message = "This is a WxAlert simulation." if event.simulated else "This alert has started for your site."
            self._notify_started(title, event.incident_id, message)

    @callback
    def _notify_started(self, title, incident_id, message):
        if self.entry.options.get(NOTIFICATIONS):
            persistent_notification.async_create(
                self.hass, f"{message} [Open WxAlert](/wxalert)", title=title,
                notification_id=f"wxalert_{self.entry.entry_id}_{incident_id}",
            )

    @callback
    def simulate(self, alert, reason, context):
        if self.alert_mode == AlertMode.HIGHEST and reason == EventReason.SCHEDULED:
            raise HomeAssistantError("Highest active alert mode supports Started and Ended tests.")
        event = simulation_event(alert, reason)
        self._record_history([self._history_item(event, datetime.now(UTC).isoformat())])
        self.publish(event, context=context)

    async def receive_simulation(self, identifier, alert_type, status):
        alert = selected_alerts(self.entry.options).get(alert_type)
        if alert is None or status not in SIMULATION_STATUSES:
            return "disabled"
        _, reason = SIMULATION_STATUSES[status]
        if self.alert_mode == AlertMode.HIGHEST and reason == EventReason.SCHEDULED:
            return "disabled"
        event = simulation_event(alert, reason, identifier=identifier)
        if any(item.get("incident_id") == event.incident_id for item in self.history):
            return "recorded"
        self._record_history([self._history_item(event, datetime.now(UTC).isoformat())])
        try:
            await self.store.async_save(self.history)
        except (HomeAssistantError, OSError):
            self.history = [item for item in self.history if item.get("incident_id") != event.incident_id]
            raise FeedError("simulation_storage") from None
        self.publish(event)
        return "recorded"

    def _history_item(self, event, observed_at, starts_at=None, ends_at=None):
        return {
            **display_alert(event.alert), "incident_id": event.incident_id, "status": event.event_type.value,
            "reason": event.reason.value, "observed_at": observed_at, "simulated": event.simulated,
            "starts_at": starts_at.isoformat() if starts_at else None,
            "ends_at": ends_at.isoformat() if ends_at else None,
        }

    @callback
    def _record_history(self, items):
        self.history = (items + self.history)[:HISTORY_LIMIT]
        self.history_changed = True
        self.store.async_delay_save(lambda: self.history, 5)

    @callback
    def _publish_transitions(self, changes, observed_at, *, fire=True, catchup=False, reconnect_event_id=None):
        selected = selected_alerts(self.entry.options)
        run_automations = fire and self.alert_mode == AlertMode.INDIVIDUAL
        history = []
        for event, starts, ends in changes:
            if event.alert.selection_id not in selected:
                continue
            if fire:
                _log_lifecycle(event)
            if run_automations and (not catchup or (event.event_type == EventType.STARTED
                                                    and event.incident_id == reconnect_event_id)):
                self.publish(event, starts, ends)
            history.append(self._history_item(event, observed_at, starts, ends))
        if history:
            self._record_history(history)

    @callback
    def _schedule_expiry(self):
        deadline = self.tracker.next_expiry()
        if deadline == self._expiry_at:
            return
        if self._cancel_expiry is not None:
            self._cancel_expiry()
        self._expiry_at = deadline
        self._cancel_expiry = (
            async_track_point_in_utc_time(self.hass, self._expire_alerts, deadline) if deadline is not None else None
        )

    @callback
    def _expire_alerts(self, deadline):
        if deadline != self._expiry_at:
            return
        self._expiry_at = self._cancel_expiry = None
        now = datetime.now(UTC)
        changes = self.tracker.expire(now)
        self._publish_transitions(changes, now.isoformat())
        self._update_highest_active(changes)
        self._schedule_expiry()
        if changes:
            self._save_stream_state()
            self.notify()

    @callback
    def receive(self, frame, *, baseline, catchup=False):
        observed_at = datetime.now(UTC).isoformat()
        changes = self.tracker.apply(frame, self._site_point(), baseline=baseline)
        replay_id = frame.get("reconnect_event_id")
        self._publish_transitions(changes, observed_at, catchup=catchup, reconnect_event_id=replay_id)
        self._update_highest_active(changes, fire=not (baseline or catchup), replay_id=replay_id if catchup else None)
        self.stream_checkpoint = frame.get("checkpoint")
        self._save_stream_state()
        self._schedule_expiry()
        self.feed_status = "current" if frame["complete"] else "incomplete"
        if frame["complete"]:
            self.last_complete_snapshot = observed_at
        self.notify()

    async def stop(self):
        self._cancel_feed_start()
        if self._cancel_expiry is not None:
            self._cancel_expiry()
            self._expiry_at = self._cancel_expiry = None
        if self.task is not None:
            self.task.cancel()
            with suppress(CancelledError):
                await self.task
        if self.history_changed:
            await self.store.async_save(self.history)
        if self.stream_dirty:
            await self.stream_store.async_save(self._stream_state())


@callback
def register_simulation(hass):
    """Expose the simulation action through Developer Tools and automations."""
    @callback
    def simulate(call):
        runtime = next(iter(hass.data.get(DOMAIN, {}).values()), None)
        if runtime is None:
            raise HomeAssistantError("Load the WxAlert integration before simulating an alert.")
        alert = selected_alerts(runtime.entry.options).get(call.data["alert_type"])
        if alert is None:
            raise HomeAssistantError("Select this alert type in the WxAlert integration settings first.")
        reason = SIMULATION_REASONS[call.data["status"]]
        runtime.simulate(alert, reason, call.context)

    hass.services.async_register(
        DOMAIN, SIMULATE, simulate,
        schema=validation.Schema({
            validation.Required("alert_type"): validation.In(ALERT_TYPES),
            validation.Required("status"): validation.In(SIMULATION_REASONS),
        }),
    )
    async_set_service_schema(hass, DOMAIN, SIMULATE, {
        "name": "Simulate alert",
        "description": "Run matching WxAlert individual alert automations with a simulated event.",
        "fields": {
            "alert_type": {
                "name": "Alert type",
                "description": "Choose an alert type enabled in the WxAlert integration.",
                "required": True,
                "selector": {"select": {"options": [
                    {"value": key, "label": alert.name} for key, alert in ALERT_TYPES.items()
                ]}},
            },
            "status": {
                "name": "Status",
                "required": True,
                "selector": {"select": {"options": [
                    {"value": key, "label": label} for key, (label, _) in SIMULATION_STATUSES.items()
                ]}},
            },
        },
    })


async def start_entry(hass, entry):
    proof = await installation_proof(hass)
    if not proof:
        raise ConfigEntryError("The WxAlert installation proof is missing. Restore it or set up WxAlert again.")
    device = device_registry.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, entry.entry_id)}, name="WxAlert",
        entry_type=device_registry.DeviceEntryType.SERVICE,
    )
    store = history_store(hass, entry)
    history = await store.async_load()
    stream_store = stream_state_store(hass, entry)
    stream_state = await stream_store.async_load()
    runtime = Runtime(hass, entry, device.id, proof, store, history if isinstance(history, list) else [],
                      stream_store, stream_state)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = runtime

    async def preferences_changed(hass, entry):
        runtime._update_highest_active(fire=False)
        runtime.notify()
        await refresh_trigger_choices(hass)

    entry.async_on_unload(entry.add_update_listener(preferences_changed))
    await refresh_trigger_choices(hass)


async def refresh_trigger_choices(hass):
    if hasattr(ha_trigger, "TRIGGER_DESCRIPTION_CACHE"):
        from .trigger import async_refresh_alert_choices

        await async_refresh_alert_choices(hass)
