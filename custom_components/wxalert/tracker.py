"""Reconcile the live feed at the site's coordinates."""

from dataclasses import dataclass
from datetime import datetime

from .alerts import ALERT_TYPES, ALERT_TYPES_BY_NAME, AlertType, SiteStatus, live_event


def parse_time(value):
    if isinstance(value, str):
        try:
            result = datetime.fromisoformat(value)
        except ValueError:
            return None
        if result.tzinfo is not None:
            return result
    return None


def _ring_position(point, ring):
    x, y = point
    inside = False
    for index, (ax, ay, *_) in enumerate(ring):
        bx, by, *_ = ring[(index + 1) % len(ring)]
        cross = (bx - ax) * (y - ay) - (by - ay) * (x - ax)
        if (abs(cross) < 1e-10 and min(ax, bx) <= x <= max(ax, bx)
                and min(ay, by) <= y <= max(ay, by)):
            return 0
        if (ay > y) != (by > y) and x < ax + (bx - ax) * (y - ay) / (by - ay):
            inside = not inside
    return 1 if inside else -1


def _matches(area, point, zones):
    if not zones.intersection(area.get("zones") or ()):
        return False
    geometry = area.get("geometry")
    if geometry is None:
        return True
    if point is None:
        return None
    try:
        kind = geometry["type"]
        if kind == "Polygon":
            polygons = [geometry["coordinates"]]
        elif kind == "MultiPolygon":
            polygons = geometry["coordinates"]
        else:
            return None
        if not polygons or any(not polygon or any(len(ring) < 4 for ring in polygon) for polygon in polygons):
            return None
        return any(
            _ring_position(point, outer) >= 0
            and not any(_ring_position(point, hole) == 1 for hole in holes)
            for outer, *holes in polygons
        )
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


@dataclass(frozen=True)
class Observation:
    alert: AlertType
    status: SiteStatus
    starts_at: datetime | None = None
    ends_at: datetime | None = None


TRACKED = {SiteStatus.SCHEDULED, SiteStatus.ACTIVE}
WIRE_STATUSES = {
    "Scheduled": SiteStatus.SCHEDULED,
    "Active": SiteStatus.ACTIVE,
    "Cancelled": SiteStatus.CANCELLED,
    "Expired": SiteStatus.EXPIRED,
    "Upgraded": SiteStatus.REPLACED,
}


def _observe(record, alert, point, zones, now):
    if record.get("coverage_removed") is True:
        return Observation(alert, SiteStatus.OUTSIDE_COVERAGE)
    observed, uncertain = [], False
    for area in record["areas"]:
        match = _matches(area, point, zones)
        if match is None:
            uncertain = True
        if match is not True:
            continue
        status = WIRE_STATUSES.get(area.get("status"), SiteStatus.UNKNOWN)
        starts, ends = parse_time(area.get("starts_at")), parse_time(area.get("ends_at"))
        if status in TRACKED and ends and ends <= now:
            status = SiteStatus.EXPIRED
        if status in TRACKED and not ends:
            change = area.get("change")
            refresh = parse_time(change.get("valid_until")) if isinstance(change, dict) else None
            if refresh and refresh <= now:
                status = SiteStatus.UNKNOWN
        observed.append(Observation(alert, status, starts, ends))

    live = [item for item in observed if item.status in TRACKED]
    if live:
        status = SiteStatus.ACTIVE if any(item.status == SiteStatus.ACTIVE for item in live) else SiteStatus.SCHEDULED
        starts = min((item.starts_at for item in live if item.starts_at), default=None)
        ends = max(item.ends_at for item in live) if all(item.ends_at for item in live) else None
        return Observation(alert, status, starts, ends)
    if uncertain or any(item.status == SiteStatus.UNKNOWN for item in observed):
        return Observation(alert, SiteStatus.UNKNOWN)
    for status in (SiteStatus.CANCELLED, SiteStatus.EXPIRED, SiteStatus.REPLACED):
        if closed := next((item for item in observed if item.status == status), None):
            return closed
    return Observation(alert, SiteStatus.OUTSIDE_COVERAGE)


class SiteTracker:
    """Keep the last confirmed coverage independent of notification preferences."""

    def __init__(self, zones):
        self.zones = frozenset(zones)
        self.point = None
        self.active = {}
        self.expired = {}
        self.latest = None

    def next_expiry(self):
        return min((item.ends_at for item in self.active.values() if item.ends_at is not None), default=None)

    def tracking_state(self):
        return {
            "active": {
                incident: {"alert": item.alert.selection_id, "status": item.status.value,
                           "starts_at": item.starts_at.isoformat() if item.starts_at else None,
                           "ends_at": item.ends_at.isoformat() if item.ends_at else None}
                for incident, item in self.active.items()
            },
            "expired": {
                incident: deadline.isoformat() if deadline else None for incident, deadline in self.expired.items()
            },
        }

    def restore_tracking_state(self, state, point):
        """Restore confirmed observations for the same location and subscription."""
        self.point = point
        self.expired = {incident: parse_time(deadline) for incident, deadline in state.get("expired", {}).items()}
        for incident, item in state.get("active", {}).items():
            alert = ALERT_TYPES.get(item["alert"])
            if alert and item["status"] in TRACKED:
                starts, ends = parse_time(item["starts_at"]), parse_time(item["ends_at"])
                self.active[incident] = Observation(alert, SiteStatus(item["status"]), starts, ends)

    def expire(self, now):
        """End alerts whose last confirmed deadline passed on the local clock."""
        changes = []
        for incident, previous in list(self.active.items()):
            if previous.ends_at is not None and previous.ends_at <= now:
                self.active.pop(incident)
                changes.append(self._expire(incident, previous))
        return changes

    def _expire(self, incident, previous):
        self._remember_expiry(incident, previous.ends_at)
        event = live_event(previous.alert, incident, previous.status, SiteStatus.EXPIRED)
        return event, previous.starts_at, previous.ends_at

    def _remember_expiry(self, incident, deadline):
        self.expired[incident] = deadline
        if len(self.expired) > 256:
            del self.expired[next(iter(self.expired))]

    def apply(self, frame, point, *, baseline=False):
        now = parse_time(frame.get("server_time"))
        if now is None or (not baseline and self.latest is not None and now < self.latest):
            return []
        self.latest = now
        if point != self.point:
            self.point = point
            self.active.clear()
            self.expired.clear()
            baseline = True
        if baseline and frame["complete"]:
            self.active.clear()
        changes = []
        missing = set(self.active)
        for record in frame["alerts"]:
            incident = record["event_id"]
            missing.discard(incident)
            previous = self.active.get(incident)
            alert = (ALERT_TYPES.get(record.get("event_code"))
                     or ALERT_TYPES_BY_NAME.get(record.get("label", "").strip().casefold())
                     or (previous.alert if previous else None))
            if alert is None:
                continue
            current = _observe(record, alert, point, self.zones, now)
            late_extension = False
            if incident in self.expired and current.status in TRACKED:
                prior_end = self.expired[incident]
                if prior_end is not None and current.ends_at is not None and current.ends_at <= prior_end:
                    continue
                local = [
                    area for area in record["areas"] if WIRE_STATUSES.get(area.get("status")) in TRACKED
                    and _matches(area, point, self.zones) is True
                ]
                late_extension = bool(local) and all(
                    isinstance(area.get("change"), dict) and area["change"].get("source_action") in
                    ("time_extension", "continued", "correction")
                    for area in local
                )
            if current.status in TRACKED:
                self.active[incident] = current
                self.expired.pop(incident, None)
            elif current.status != SiteStatus.UNKNOWN:
                self.active.pop(incident, None)
            if current.status == SiteStatus.EXPIRED and previous:
                self._remember_expiry(incident, current.ends_at or previous.ends_at)
            event = live_event(alert, incident, previous.status if previous else None, current.status,
                               baseline=baseline or late_extension)
            if event:
                changes.append((event, current.starts_at or (previous.starts_at if previous else None),
                                current.ends_at or (previous.ends_at if previous else None)))
        if frame["complete"]:
            for incident in sorted(missing):
                previous = self.active.pop(incident)
                if previous.ends_at and previous.ends_at <= now and not baseline:
                    changes.append(self._expire(incident, previous))
        return changes
