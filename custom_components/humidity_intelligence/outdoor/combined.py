"""Guidance-only spaces made from existing HI rooms and two Home Assistant means."""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
from fractions import Fraction

from .physics import Pair, finite, measured_channels, timing_spread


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


def combined_read(room, lookup, read_room, station_for, now):
    """Prefer the configured mean; one qualified member can speak for the space."""
    from .model import ROLES, RoomReading, SourceGap, channel, mapped_exposures, timing_status

    def group_lookup(entity):
        state = lookup(entity)
        if entity in room.report_since and state and not isinstance(state, SourceGap):
            if state.last_reported.timestamp() < room.report_since[entity]:
                return SourceGap("waiting for a new report from the replacement sensor", "identity")
        return state

    means, observed = {}, []
    for role, unit in zip(ROLES, ("°C", "% RH"), strict=True):
        eid = room.means.get(role)
        state = group_lookup(eid) if eid else None
        state = None if isinstance(state, SourceGap) else state
        mean = channel(state, role)
        valid = mean and mean.unit == unit and finite(mean.value) and 0 <= mean.value <= (50 if role == "temperature" else 100)
        observed.append(mean.value if valid else None)
        if valid:
            means[role] = (state, mean)

    members = {key: read_room(member, group_lookup) for key, member in sorted(room.members.items())}
    exposures = Counter()
    for key, member in room.members.items():
        instruments = mapped_exposures((e for ids in member.channels.values() for e in ids), group_lookup)
        pair = members[key].pair
        if pair and pair.temperature.exposure:
            instruments.add(pair.temperature.exposure)
        exposures.update(instruments)
    if room.mapping_issue or any(count > 1 for count in exposures.values()) or not members:
        gap = SourceGap("combined room membership has changed; review its settings", "mapping")
        return RoomReading(None, [gap], observed, "physical_sample")

    eligible = []
    gaps = []
    for key, reading in members.items():
        outdoor, outside_gaps, _ = station_for(reading.basis)
        if not reading.gaps and not outside_gaps and timing_status(reading.pair, outdoor, now, reading.basis) == "aligned":
            oldest = min(c.oldest_stamp for c in measured_channels(reading.pair, outdoor))
            eligible.append((oldest, key))
        gaps.extend(replace(g, reason=f"{room.members[key].label}: {g.reason}") for g in reading.gaps)
    if not eligible:
        # Keep cross-pair timing details available when the room and station
        # are individually fresh but their readings are too far apart.
        first = next(iter(members.values()))
        return RoomReading(first.pair, gaps, observed, first.basis)

    # Start with the most recent complete comparison. Other members may
    # contribute only if all their readings fit the same clock and time span.
    eligible.sort(key=lambda item: (-item[0], item[1]))
    key = eligible[0][1]
    first = members[key]
    selected = [key]
    channels = measured_channels(first.pair, station_for(first.basis)[0])
    for _, member in eligible[1:]:
        reading = members[member]
        if reading.basis == first.basis:
            joined = channels + measured_channels(reading.pair)
            if timing_spread(joined, first.basis) == "aligned":
                selected.append(member)
                channels = joined
    if len(selected) == 1:
        return replace(first, members=(key,))

    keys = tuple(sorted(selected))
    readings = []
    # Template helpers can expose their source counts as either numbers or text.
    expected_counts = (len(keys), str(len(keys)))
    for role in ROLES:
        parts = tuple(getattr(members[k].pair, role) for k in keys)
        exact = sum(c.exact_celsius if role == "temperature" else Fraction(str(c.value)) for c in parts) / len(parts)
        mean = replace(parts[0], value=float(exact), exact_celsius=exact if role == "temperature" else None)
        if len(keys) == len(members):
            state, helper = means.get(role, (None, None))
            sources = source_list(state, room.source_fields.get(role, "source_entities"))
            if not helper or sorted(sources) != sorted(room.channels[role]):
                gaps.append(SourceGap("select an available room average with the matching source list", "mapping", role))
                continue
            attrs = state.attributes
            if (attrs.get("coverage", "complete") != "complete"
                    or attrs.get("source_count", len(keys)) not in expected_counts
                    or attrs.get("expected_sources", len(keys)) not in expected_counts):
                gaps.append(SourceGap("the room average is waiting for all its sensors", "unavailable", role))
                continue
            if abs(helper.value - mean.value) > 0.0050001:
                gaps.append(SourceGap("the room average has not caught up with its sensors", "alignment", role))
                continue
            mean = helper
        readings.append(replace(mean, contributors=parts, sample_s=min(c.sample_s for c in parts),
                                bridge_s=min(c.bridge_s for c in parts) if first.basis == "ha_report" else None))
    if len(readings) != 2:
        return RoomReading(None, gaps, observed, first.basis)
    return RoomReading(Pair(*readings), [], [c.value for c in readings], first.basis, keys)
