"""Guidance-only spaces made from existing HI rooms and two Home Assistant means."""
from __future__ import annotations

from collections import Counter
from dataclasses import replace

from .physics import Pair, finite


def member_attribute(hass, record):
    if record.platform in ("min_max", "group"):
        entry = hass.config_entries.async_get_entry(record.config_entry_id) if record.config_entry_id else None
        if entry and entry.domain == record.platform and entry.options.get("type") == "mean":
            return "entity_id"
    return "source_entities"


def source_list(state, attribute="source_entities"):
    sources = state.attributes.get(attribute) if state else None
    if not isinstance(sources, (list, tuple)) or not all(isinstance(e, str) for e in sources):
        return ()
    return tuple(sources)


def source_identity(record):
    return [record.id, record.platform, record.unique_id, record.device_id, record.config_entry_id]


def combined_inventory(raw, settings, registry, hass):
    from .model import ROLES, Room

    rooms = dict(raw)
    groups = settings.get("combined_rooms", {})
    membership = Counter(key for group in groups.values() for key in group["members"])
    for key, group in groups.items():
        name = group["name"]
        room = Room(name, name.casefold(), name=name)
        room.combined = True
        devices = set()
        for member_key, pins in group["members"].items():
            member = raw.get(member_key)
            if member is None:
                room.mapping_issue = True
                continue
            rooms.pop(member_key, None)
            room.members[member_key] = member
            room.particles.update(member.particles)
            member_devices = set()
            for role in ROLES:
                sources = member.channels.get(role, set())
                room.channels.setdefault(role, set()).update(sources)
                if len(sources) != 1:
                    room.mapping_issue = True
                    continue
                record = registry.async_get(next(iter(sources)))
                if not record or source_identity(record) != pins.get(role) or membership[member_key] != 1:
                    room.mapping_issue = True
                if record and record.device_id:
                    member_devices.add(record.device_id)
            if devices.intersection(member_devices):
                room.mapping_issue = True
            devices.update(member_devices)
        for role in ROLES:
            pin = group[role][0]
            record = registry.async_get(pin)
            if record and source_identity(record) == group[role] and not record.disabled_by:
                room.means[role] = record.entity_id
                room.source_fields[role] = member_attribute(hass, record)
        if len(room.members) < 2:
            room.mapping_issue = True
        for pin, stamp in group.get("report_since", {}).items():
            if record := registry.async_get(pin):
                room.report_since[record.entity_id] = stamp
        rooms[key] = room
    return rooms


def combined_read(room, lookup, now, deadlines, missing, clock, basis):
    from .model import ROLES, SourceGap, channel, read_pair

    def group_lookup(entity):
        state = lookup(entity)
        if entity in room.report_since and state and not isinstance(state, SourceGap):
            if state.last_reported.timestamp() < room.report_since[entity]:
                return SourceGap("waiting for a new report from the replacement sensor", "identity")
        return state

    pairs, gaps = [], []
    observed = []
    inputs = {role: [] for role in ROLES}
    for member in room.members.values():
        roles = [member.channels.get(role, ()) for role in ROLES]
        pair, problems, _ = read_pair(roles, group_lookup, now, deadlines, missing, clock, basis=basis)
        gaps.extend(replace(problem, reason=f"{member.name}: {problem.reason}") for problem in problems)
        if pair:
            pairs.append(pair)
        for role, entities in zip(ROLES, roles, strict=True):
            inputs[role].extend(entities)

    exposures = [p.temperature.exposure for p in pairs if p.temperature.exposure]
    if len(set(exposures)) != len(exposures):
        gaps.append(SourceGap("the same indoor instrument appears in multiple members", "mapping"))
    if room.mapping_issue:
        gaps.append(SourceGap("combined room membership has changed; review its settings", "mapping"))
    readings = []
    for role, unit in zip(ROLES, ("°C", "% RH"), strict=True):
        eid = room.means.get(role)
        state = group_lookup(eid) if eid else None
        state = None if isinstance(state, SourceGap) else state
        mean = channel(state, role)
        valid = mean and mean.unit == unit and finite(mean.value) and 0 <= mean.value <= (50 if role == "temperature" else 100)
        observed.append(mean.value if valid else None)
        expected = inputs[role]
        if not valid or len(expected) < 2 or len(set(expected)) != len(expected) or sorted(source_list(state, room.source_fields.get(role, "source_entities"))) != sorted(expected):
            gaps.append(SourceGap("select an available room average with the matching source list", "mapping", role))
            continue
        attrs = state.attributes
        if (attrs.get("coverage", "complete") != "complete" or attrs.get("source_count", len(expected)) != len(expected)
                or attrs.get("expected_sources", len(expected)) != len(expected) or len(pairs) != len(room.members)):
            gaps.append(SourceGap("the room average is waiting for all its sensors", "unavailable", role))
            continue
        parts = [getattr(pair, role) for pair in pairs]
        if any(c.unit != unit or not finite(c.value) for c in parts) or abs(mean.value - sum(c.value for c in parts) / len(parts)) > 0.0050001:
            gaps.append(SourceGap("the room average has not caught up with its sensors", "alignment", role))
            continue
        stamps = [c.sample_s for c in parts]
        bridges = [c.bridge_s for c in parts]
        readings.append(replace(mean, contributors=tuple(parts), sample_s=min(stamps) if all(finite(s) for s in stamps) else None,
                                bridge_s=min(bridges) if all(finite(s) for s in bridges) else None))
    return Pair(*readings) if len(readings) == 2 else None, gaps, observed
