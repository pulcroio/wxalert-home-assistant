"""WxAlert starter profiles by state and NWS public forecast zone."""

import json
from pathlib import Path

HAZARDS = {
    "severe": ("Tornado Warning", "Severe Thunderstorm Warning", "Tornado Watch", "Severe Thunderstorm Watch"),
    "flood": ("Flash Flood Warning", "Flood Warning", "Flood Watch"),
    "winter": ("Winter Storm Warning", "Winter Storm Watch", "Winter Weather Advisory"),
    "blizzard": ("Blizzard Warning",),
    "ice": ("Ice Storm Warning",),
    "cold": ("Extreme Cold Warning", "Extreme Cold Watch"),
    "heat": ("Extreme Heat Warning", "Extreme Heat Watch", "Heat Advisory"),
    "fire": ("Red Flag Warning", "Fire Weather Watch"),
    "wind": ("High Wind Warning", "High Wind Watch"),
    "extreme_wind": ("Extreme Wind Warning",),
    "dust": ("Dust Storm Warning",),
    "tropical": ("Hurricane Warning", "Tropical Storm Warning", "Hurricane Watch", "Tropical Storm Watch"),
    "surge": ("Storm Surge Warning", "Storm Surge Watch"),
    "coastal_flood": ("Coastal Flood Warning", "Coastal Flood Watch", "Coastal Flood Advisory"),
    "surf": ("High Surf Warning", "High Surf Advisory"),
    "tsunami": ("Tsunami Warning", "Tsunami Watch", "Tsunami Advisory"),
    "lakeshore": ("Lakeshore Flood Warning", "Lakeshore Flood Watch", "Lakeshore Flood Advisory"),
    "lake_snow": ("Lake Effect Snow Warning",),
    "avalanche": ("Avalanche Warning", "Avalanche Watch"),
}

# These are editable WxAlert recommendations, ordered roughly by local relevance.
# A short profile always also includes the flood alerts.
STATES = {
    "AL": ("Alabama", ("severe", "flood", "tropical", "heat")),
    "AK": ("Alaska", ("winter", "blizzard", "cold", "wind", "avalanche")),
    "AZ": ("Arizona", ("heat", "flood", "dust", "fire")),
    "AR": ("Arkansas", ("severe", "flood", "ice", "heat")),
    "CA": ("California", ("fire", "heat", "flood", "wind")),
    "CO": ("Colorado", ("winter", "flood", "fire", "wind")),
    "CT": ("Connecticut", ("winter", "flood", "severe", "heat")),
    "DE": ("Delaware", ("flood", "severe", "winter", "heat")),
    "FL": ("Florida", ("tropical", "severe", "flood", "extreme_wind")),
    "GA": ("Georgia", ("severe", "flood", "tropical", "heat")),
    "HI": ("Hawaii", ("flood", "tropical", "wind")),
    "ID": ("Idaho", ("winter", "fire", "wind", "cold")),
    "IL": ("Illinois", ("severe", "flood", "winter", "heat")),
    "IN": ("Indiana", ("severe", "flood", "winter", "heat")),
    "IA": ("Iowa", ("severe", "flood", "blizzard", "winter")),
    "KS": ("Kansas", ("severe", "flood", "fire", "blizzard")),
    "KY": ("Kentucky", ("severe", "flood", "ice", "heat")),
    "LA": ("Louisiana", ("tropical", "severe", "flood", "heat")),
    "ME": ("Maine", ("winter", "blizzard", "cold", "flood")),
    "MD": ("Maryland", ("flood", "severe", "winter", "heat")),
    "MA": ("Massachusetts", ("winter", "blizzard", "flood", "severe")),
    "MI": ("Michigan", ("winter", "severe", "flood", "cold")),
    "MN": ("Minnesota", ("blizzard", "winter", "cold", "severe")),
    "MS": ("Mississippi", ("severe", "flood", "tropical", "heat")),
    "MO": ("Missouri", ("severe", "flood", "ice", "heat")),
    "MT": ("Montana", ("blizzard", "winter", "cold", "fire")),
    "NE": ("Nebraska", ("severe", "flood", "blizzard", "winter")),
    "NV": ("Nevada", ("heat", "flood", "fire", "wind", "dust")),
    "NH": ("New Hampshire", ("winter", "blizzard", "cold", "flood")),
    "NJ": ("New Jersey", ("flood", "winter", "severe", "heat")),
    "NM": ("New Mexico", ("fire", "flood", "heat", "dust")),
    "NY": ("New York", ("winter", "flood", "severe", "cold")),
    "NC": ("North Carolina", ("tropical", "flood", "severe", "ice")),
    "ND": ("North Dakota", ("blizzard", "winter", "cold", "severe")),
    "OH": ("Ohio", ("severe", "flood", "winter", "heat")),
    "OK": ("Oklahoma", ("severe", "flood", "fire", "ice")),
    "OR": ("Oregon", ("winter", "fire", "flood", "wind")),
    "PA": ("Pennsylvania", ("winter", "flood", "severe", "heat")),
    "RI": ("Rhode Island", ("winter", "flood", "severe", "wind")),
    "SC": ("South Carolina", ("tropical", "flood", "severe", "heat")),
    "SD": ("South Dakota", ("blizzard", "winter", "severe", "cold")),
    "TN": ("Tennessee", ("severe", "flood", "ice", "heat")),
    "TX": ("Texas", ("severe", "flood", "extreme_wind")),
    "UT": ("Utah", ("flood", "winter", "fire", "heat")),
    "VT": ("Vermont", ("winter", "cold", "flood", "ice")),
    "VA": ("Virginia", ("flood", "severe", "winter", "heat")),
    "WA": ("Washington", ("winter", "flood", "fire", "wind")),
    "WV": ("West Virginia", ("flood", "winter", "ice", "severe")),
    "WI": ("Wisconsin", ("winter", "blizzard", "cold", "severe")),
    "WY": ("Wyoming", ("blizzard", "winter", "wind", "fire")),
}
PACIFIC = {"AK", "CA", "HI", "OR", "WA"}
ZONE_GEOGRAPHY = {
    zone: geography for geography, zones in json.loads(
        Path(__file__).with_name("forecast_zone_profiles.json").read_text(encoding="utf-8")
    )["profiles"].items() for zone in zones
}


def location_recommendations(zones):
    """Return a profile name and ordered alert names for known U.S. coverage."""
    states = {zone[:2].upper() for zone in zones}
    if len(states) != 1 or (state := next(iter(states))) not in STATES:
        return "National", None
    region, hazards = STATES[state]
    kinds = {ZONE_GEOGRAPHY[zone.upper()] for zone in zones if zone.upper() in ZONE_GEOGRAPHY}
    geography = next(iter(kinds)) if len(kinds) == 1 else None
    if geography == "coast":
        if state in PACIFIC:
            hazards = ("tsunami", "coastal_flood", "surf", *hazards)
        else:
            hazards = ("tropical", "surge", "coastal_flood", *hazards)
        region += " coast"
    elif geography == "lakeshore":
        hazards = ("lakeshore", "lake_snow", *hazards)
        region += " Great Lakes shore"
    elif geography is None and state == "HI":
        # Retain the statewide tsunami recommendation when the forecast zone is unavailable.
        hazards = ("tsunami", *hazards)
    return region, tuple(dict.fromkeys(alert for hazard in (*hazards, "flood") for alert in HAZARDS[hazard]))
