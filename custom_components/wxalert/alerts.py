"""NWS alert catalog and site-level automation event rules."""

import json
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from uuid import uuid4

from .regional import location_recommendations


@dataclass(frozen=True)
class AlertType:
    code: str | None
    name: str

    @property
    def selection_id(self) -> str:
        """Return the identifier stored in Home Assistant options."""
        return self.code or self.name.lower().replace(" ", "_")


SAVED_CODES = {
    "Tornado Warning": "TOW",
    "Severe Thunderstorm Warning": "SVW",
    "Flash Flood Warning": "FFW",
    "Blizzard Warning": "BZW",
    "Hurricane Warning": "HUW",
    "Tsunami Warning": "TSW",
    "Tornado Watch": "TOA",
    "Severe Thunderstorm Watch": "SVA",
    "Winter Weather Advisory": "WWY",
}
CRITICAL_ALERTS = {
    "warnings": (
        "Tornado Warning",
        "Severe Thunderstorm Warning",
        "Flash Flood Warning",
        "Flood Warning",
        "Extreme Wind Warning",
        "Hurricane Warning",
        "Storm Surge Warning",
        "Tsunami Warning",
    ),
    "watches": ("Tornado Watch", "Severe Thunderstorm Watch", "Flood Watch"),
}


def _alert_group(names, critical):
    ordered = (*critical, *(name for name in names if name not in critical))
    return tuple(AlertType(SAVED_CODES.get(name), name) for name in ordered)


CATALOG = json.loads(Path(__file__).with_name("alert_catalog.json").read_text(encoding="utf-8"))
NWS_COLORS = json.loads(Path(__file__).with_name("nws_colors.json").read_text(encoding="utf-8"))
ALERT_GROUPS = {group: _alert_group(names, CRITICAL_ALERTS.get(group, ())) for group, names in CATALOG.items()}
ALERT_TYPES = {
    alert.selection_id: alert for group in ALERT_GROUPS.values() for alert in group
}
ALERT_TYPES_BY_NAME = {alert.name.casefold(): alert for alert in ALERT_TYPES.values()}
ALERT_CATEGORIES = {alert.selection_id: group for group, alerts in ALERT_GROUPS.items() for alert in alerts}
DEFAULT_ALERTS = {
    group: [ALERT_TYPES_BY_NAME[name.casefold()].selection_id for name in names]
    for group, names in CRITICAL_ALERTS.items()
}


def regional_defaults(zones):
    """Convert local recommendations to saved alert IDs without changing membership in the catalog."""
    region, names = location_recommendations(zones)
    if names is None:
        return region, {group: list(DEFAULT_ALERTS.get(group, ())) for group in ALERT_GROUPS}
    result = {group: [] for group in ALERT_GROUPS}
    for name in names:
        key = ALERT_TYPES_BY_NAME[name.casefold()].selection_id
        result[ALERT_CATEGORIES[key]].append(key)
    return region, result


def ordered_alert_groups(preferred):
    result = {}
    for group, alerts in ALERT_GROUPS.items():
        priorities = {key: index for index, key in enumerate(preferred.get(group, ()))}
        result[group] = sorted(alerts, key=lambda alert: priorities.get(alert.selection_id, len(priorities)))
    return result


PRESENTATION = {
    "warnings": ("#a32f3d", "#f5dce1"),
    "watches": ("#775214", "#f5e7b6"),
    "advisories": ("#234c76", "#ddeaf8"),
    "other": ("#425268", "#e7edf4"),
}
HAZARD_ICONS = (
    ("tornado", "weather-tornado"),
    ("dust", "weather-dust"),
    ("hurricane", "weather-hurricane"),
    ("tropical", "weather-hurricane"),
    ("typhoon", "weather-hurricane"),
    ("tsunami", "waves"),
    ("storm surge", "waves"),
    ("surf", "waves"),
    ("thunderstorm", "weather-lightning-rainy"),
    ("flood", "home-flood"),
    ("fire", "fire"),
    ("heat", "thermometer-high"),
    ("cold", "thermometer-low"),
    ("freeze", "snowflake"),
    ("snow", "weather-snowy-heavy"),
    ("winter", "weather-snowy"),
    ("blizzard", "weather-snowy-heavy"),
    ("wind", "weather-windy"),
    ("fog", "weather-fog"),
)
def hazard_icon(alert):
    name = alert.name.lower()
    icon = next((icon for hazard, icon in HAZARD_ICONS if hazard in name), "weather-cloudy-alert")
    return f"mdi:{icon}"


def nws_color_attributes(alert):
    """Expose the weather.gov hazard map color in template- and light-ready formats."""
    color = NWS_COLORS.get(alert.name)
    return {
        "nws_color": color,
        "nws_rgb_color": [int(color[index:index + 2], 16) for index in (1, 3, 5)] if color else None,
    }


def display_alert(alert):
    category = ALERT_CATEGORIES[alert.selection_id]
    color, background = PRESENTATION[category]
    return {"alert_type": alert.selection_id, "name": alert.name, "category": category,
            "icon": hazard_icon(alert), "color": color, "background": background, **nws_color_attributes(alert)}


def selected_alerts(options):
    """Return the selected catalog entries in display order."""
    selected = {key for group in ALERT_GROUPS for key in options.get(group, ())}
    return {key: alert for key, alert in ALERT_TYPES.items() if key in selected}


class SiteStatus(StrEnum):
    ACTIVE = "active"
    SCHEDULED = "scheduled"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    OUTSIDE_COVERAGE = "outside_coverage"
    REPLACED = "replaced"
    UNKNOWN = "unknown"


class EventType(StrEnum):
    SCHEDULED = "scheduled"
    STARTED = "started"
    ENDED = "ended"


class AlertMode(StrEnum):
    INDIVIDUAL = "individual"
    HIGHEST = "highest"


class EventReason(StrEnum):
    SCHEDULED = "scheduled"
    NEW = "new"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    FALLBACK = "fallback"


@dataclass(frozen=True)
class AutomationEvent:
    alert: AlertType
    incident_id: str
    event_type: EventType
    reason: EventReason
    simulated: bool = False


def live_event(
    alert: AlertType,
    incident_id: str,
    previous: SiteStatus | None,
    current: SiteStatus,
    *,
    baseline: bool = False,
) -> AutomationEvent | None:
    """Classify a confirmed transition for a selected alert.

    Retain the last confirmed status across incomplete or missed observations.
    """
    if baseline:
        return None
    if current == SiteStatus.SCHEDULED and previous in (None, SiteStatus.OUTSIDE_COVERAGE):
        return AutomationEvent(alert, incident_id, EventType.SCHEDULED, EventReason.SCHEDULED)
    if current == SiteStatus.ACTIVE and previous in (
        None, SiteStatus.SCHEDULED, SiteStatus.OUTSIDE_COVERAGE
    ):
        return AutomationEvent(alert, incident_id, EventType.STARTED, EventReason.NEW)
    if previous in (SiteStatus.ACTIVE, SiteStatus.SCHEDULED) and current in (
        SiteStatus.CANCELLED, SiteStatus.EXPIRED
    ):
        return AutomationEvent(alert, incident_id, EventType.ENDED, EventReason(current.value))
    return None


def simulation_event(alert: AlertType, reason: EventReason, *, identifier: str | None = None) -> AutomationEvent:
    """Build an event for the simulation trigger without altering live state."""
    event_type = {
        EventReason.SCHEDULED: EventType.SCHEDULED,
        EventReason.NEW: EventType.STARTED,
        EventReason.CANCELLED: EventType.ENDED,
        EventReason.EXPIRED: EventType.ENDED,
    }[reason]
    return AutomationEvent(alert, f"simulation-{identifier or uuid4()}", event_type, reason, simulated=True)
