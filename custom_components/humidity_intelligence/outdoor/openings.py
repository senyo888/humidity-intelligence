"""Read Home Assistant opening positions for resident advice. No device actions."""
from __future__ import annotations

from collections import Counter

from .membership import room_identities

OPENINGS = "room_openings"
KINDS = {"window": "Window", "door": "Exterior door"}
CLASSES = ("window", "door", "opening")


def contact_supported(record, state):
    if not record or record.domain != "binary_sensor" or record.disabled_by:
        return False
    classes = (record.device_class, record.original_device_class, state and state.attributes.get("device_class"))
    return any(kind in CLASSES for kind in classes) and all(kind is None or kind in CLASSES for kind in classes)


def contact_position(record, state, report_since):
    if (not state or not contact_supported(record, state) or state.last_reported < record.created_at
            or state.attributes.get("restored") or state.attributes.get("assumed_state")):
        return None
    if report_since is not None and (type(report_since) not in (int, float) or not state.last_reported.timestamp() >= report_since):
        return None
    return state.state if state.state in ("on", "off") else None


def contact_identity(record):
    """Persist the provider identity separately from its renameable entity ID."""
    return [record.platform, record.unique_id, record.device_id, record.config_entry_id]


def opening_name(value):
    return " ".join(value.split()) if isinstance(value, str) else ""


def saved_openings(section):
    rows = section.get(OPENINGS)
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


class OpeningObserver:
    def __init__(self):
        self.rooms = {}
        self.pins = set()

    def bind(self, section, rooms, registry, states):
        rows = saved_openings(section)
        self.pins = {row["contact"] for row in rows if isinstance(row.get("contact"), str)}
        counts = Counter(row["contact"] for row in rows if isinstance(row.get("contact"), str))
        names = Counter((row.get("room"), opening_name(row.get("name")).casefold()) for row in rows
                        if isinstance(row.get("room"), str))
        self.rooms = {}
        for row in rows:
            key, kind, name, pin = row.get("room"), row.get("kind"), opening_name(row.get("name")), row.get("contact")
            if not isinstance(key, str) or key not in rooms or kind not in ("window", "door") or not name:
                continue
            entry = {"name": name, "kind": kind}
            self.rooms.setdefault(key, []).append(entry)
            anchors = row.get("room_sources")
            if (not isinstance(anchors, list) or not all(isinstance(value, str) for value in anchors)
                    or not room_identities(rooms[key], registry).intersection(anchors)
                    or names[key, name.casefold()] != 1):
                entry["position"] = "check_mapping"
                continue
            if pin is None:
                entry["position"] = "no_sensor"
                continue
            if not isinstance(pin, str) or counts[pin] != 1:
                entry["position"] = "check_mapping"
                continue
            record = registry.async_get(pin)
            state = states.get(record.entity_id) if record else None
            if not record or record.id != pin or not contact_supported(record, state):
                entry["position"] = "unavailable"
                continue
            if row.get("contact_identity") != contact_identity(record):
                entry["position"] = "check_mapping"
                continue
            # Existing revision 55 cards render this wire value as “Open”.
            position = contact_position(record, state, row.get("contact_report_since"))
            entry["position"] = {"on": "open_confirmed", "off": "closed"}.get(position, "unavailable")

    def annotate(self, rows):
        for row in rows:
            openings = self.rooms.get(row["key"])
            if openings:
                row["openings"] = [
                    {**opening, "suggest_close": bool(row["status"] == "adverse" and row.get("direction")
                                                      and opening["position"] == "open_confirmed")}
                    for opening in openings
                ]
