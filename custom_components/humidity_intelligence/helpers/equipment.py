"""Private evidence for a selected function. Never a command or an outcome."""
from __future__ import annotations

import logging

_LOGGER = logging.getLogger(__name__)


def selected_outputs(hass, details, started):
    """Pin the complete fan selection for one decision, including shared outputs."""
    try:
        from homeassistant.helpers import entity_registry as er

        registry = er.async_get(hass)
        pins = {}
        for item in details:
            outputs = item["outputs"]
            if not isinstance(outputs, (list, tuple)) or not outputs:
                return ()
            for eid in outputs:
                row = registry.async_get(eid)
                if (not eid.startswith("fan.") or not row or row.disabled_by
                        or not row.device_id or row.modified_at.timestamp() > started):
                    return ()
                pins[eid] = row
        return tuple(pins.values())
    except Exception as err:
        # Only the failure class is safe to log. Provider messages can contain IDs.
        _LOGGER.debug("Selected output evidence unavailable (%s)", type(err).__name__)
        return ()


def _uid(device):
    """Match VeSyncBaseEntity's primary device and sub-device identifiers."""
    cid, sub = device.cid, device.sub_device_no
    if not isinstance(cid, str) or not cid:
        raise ValueError
    return f"{cid}{sub}" if isinstance(sub, int) else cid


def _purifier(reader, row, started):
    """The provider has separate purifier and fan inventories on one HA platform."""
    from homeassistant.helpers import device_registry as dr

    if row.platform != "vesync" or reader.registry.async_get(row.entity_id) is not row:
        return ()
    entry = reader.hass.config_entries.async_get_entry(row.config_entry_id)
    device = dr.async_get(reader.hass).async_get(row.device_id)
    state = reader.hass.states.get(row.entity_id)
    if (not entry or entry.domain != "vesync" or entry.state.value != "loaded"
            or not device or device.disabled_by or entry.entry_id != device.config_entry_id
            or device.modified_at.timestamp() > started
            or ("vesync", row.unique_id) not in device.identifiers
            or not state or state.state not in ("on", "off") or state.last_updated < row.created_at
            or state.attributes.get("restored") or state.attributes.get("assumed_state")):
        return ()
    coordinator = entry.runtime_data
    inventory = coordinator.manager.devices
    matches = [item for item in inventory.air_purifiers if _uid(item) == row.unique_id]
    if len(matches) != 1 or any(_uid(item) == row.unique_id for item in inventory.fans):
        return ()
    return row, device, state, entry, coordinator, matches[0]


def selected_function(reader, user, cycle, links):
    """Only classify an entirely verified, readable selection. Never list its members."""
    try:
        from homeassistant.auth.permissions.const import POLICY_READ

        pins = cycle.get("selected_outputs")
        if not pins or (user and not all(user.permissions.check_entity(row.entity_id, POLICY_READ)
                                         for row in pins)):
            return "unknown"
        evidence = [_purifier(reader, row, cycle["started"]) for row in pins]
        if all(evidence):
            links.extend(item for group in evidence for item in group)
            return "filtration"
    except Exception as err:
        _LOGGER.debug("Selected equipment function unavailable (%s)", type(err).__name__)
    return "unknown"


def configured_fans(reader):
    """Identify only the enabled ventilation and AQ fan outputs in this entry."""
    from ..adaptive_output.config_adapter import extract_configured

    config = reader.runtime.get("config", {})
    try:
        rows = extract_configured({key: config[key] for key in ("zones", "aq") if key in config}, {})
    except (ValueError, TypeError):
        return ()
    return tuple(sorted({r["entity_id"] for r in rows
                         if r["role_enabled"] and r["entity_id"].startswith("fan.")}))


def _fan_roster(reader, user):
    """Resolve labels against the same groups and exact per-channel grants as guidance."""
    import math
    import time

    from homeassistant.auth.permissions.const import POLICY_READ

    from ..outdoor.combined import combined_inventory
    from ..outdoor.model import inventory, room_display_names
    from .conversation import approved_names, room_label

    options = reader.entry.options
    section = options.get("ventilation_guidance", reader.entry.data.get("ventilation_guidance")) or {}
    raw = inventory(options.get("telemetry", reader.entry.data.get("telemetry", [])))
    rooms = combined_inventory(raw, section, reader.registry, reader.hass)
    names = room_display_names(rooms)
    configured = [{"key": k, "display_name": v} for k, v in names.items()]
    allowed = approved_names(configured, reader.channel, options)
    published = {}
    if section.get("combined_rooms"):
        guide = reader.guide
        expiry, state = reader.runtime.get("guidance_publication") or (0, None)
        if (guide and reader._record("sensor", "ventilation_guidance") is guide
                and user.permissions.check_entity(guide.entity_id, POLICY_READ)
                and state and reader.hass.states.get(guide.entity_id) is state
                and math.isfinite(expiry) and time.time() < expiry
                and state.state not in ("unknown", "unavailable")
                and not state.attributes.get("restored") and not state.attributes.get("assumed_state")):
            rows = state.attributes.get("rooms", ())
            if state.attributes.get("configured_rooms") == len(rows) == len(rooms):
                published = {r["key"]: r["display_name"] for r in rows}
                if published != names:
                    published = {}

    # Hidden rooms still block collisions. A component spelling must identify
    # an actual member, not just a word in the chosen name of the group.
    matches = {}
    for row in configured:
        key, label = row["key"], room_label(row)
        if not label:
            continue
        group = rooms[key]
        valid = label in allowed
        members = []
        if group.combined:
            valid = valid and key in published and not group.mapping_issue
            members = [room_label({"display_name": member.name}) for member in group.members.values()]
        matches.setdefault(label, []).append(label if valid else None)
        if "/" in label:
            for part in label.split("/"):
                verified = valid and (not group.combined or members.count(part) == 1)
                matches.setdefault(part, []).append(label if verified else None)
    return {name: choices[0] for name, choices in matches.items() if len(choices) == 1 and choices[0]}


def _fan_label(row, device, roster):
    """Only speak category labels from a pinned, exposed fan, never arbitrary HA text."""
    import re

    from .conversation import room_label

    name = row.name or device.name_by_user or row.original_name or device.name
    if not isinstance(name, str) or not name.isascii() or len(name) > 96:
        return None
    label = " ".join(name.lower().split())
    label = re.sub(r" (?:air(?: purifier)?|extractor|purifier|fan)(?: fan)?$", "", label)
    if label in {"upstairs", "downstairs", "ground floor", "first floor", "second floor"}:
        return label.title()
    room = room_label({"display_name": label})
    return room if room in roster else None


def _reported_fan(state, target, now):
    """Power, preset and percentage are separate reports. Never use a retained speed in Auto."""
    from ..outdoor.model import sample_time
    from .environment import _fresh

    try:
        # Freshness uses the older clock. Keep both original clocks for comparison.
        _fresh(state, now)
        stamp = (state.last_reported.timestamp(), sample_time(state.attributes.get("sampled_at")))
    except (ValueError, TypeError, OverflowError, AttributeError):
        return "no fresh report", None, None
    if state.state == "off":
        return "off", False if target and target != "auto" else None, stamp
    if state.state != "on":
        return "power unknown", None, None
    preset = state.attributes.get("preset_mode")
    if isinstance(preset, str) and preset.casefold() == "auto":
        return "on in Auto", target == "auto" if target else None, stamp
    if preset not in (None, "", "manual", "Manual"):
        return "on with another preset", None, stamp
    pct = state.attributes.get("percentage")
    if type(pct) not in (float, int) or not 0 < pct <= 100:
        return "on, speed unknown", None, stamp
    match = None if not target else target != "auto" and pct == int(target)
    return f"on at {pct}%", match, stamp


def _advanced(stamp, previous):
    """HA may advance last_reported on the same state object. Compare immutable times."""
    return stamp[0] > previous[0] and (previous[1] is None or stamp[1] is not None and stamp[1] > previous[1])


def fan_report(reader, user, check):
    """Project one completed selection and currently authorised reports, without service calls."""
    from time import time

    from homeassistant.auth.permissions.const import POLICY_READ
    from homeassistant.helpers import device_registry as dr

    from ..const import ASSIST_ROOMS
    from ..outdoor.effort import _source
    from .dashboard_topics import CONTROL
    from .household_guidance import DENIED, Reply
    from .output_binding import output_binding

    if not user or reader.channel != ASSIST_ROOMS:
        return DENIED, {}
    name, first = check.name, check.first
    control, _ = reader.read(user, CONTROL, fan_context=True)
    if control.status != "answered" or control.facts["family"] == "co_emergency" or (
        "co_warning" in control.facts.get("panel", {}).get("triggers", ())
    ):
        return Reply(control.status, control.reason, control.answer), {}

    def unavailable():
        return Reply("unavailable", "fan_reports_unavailable",
                     control.answer + " I can’t verify that fan selection here."), {}

    ids = configured_fans(reader)
    if not ids or ids != tuple(reader.fan_rows):
        return unavailable()
    if not all(user.permissions.check_entity(eid, POLICY_READ) for eid in ids):
        return DENIED, {}
    cycle = reader.runtime["completed_control"]
    roster = _fan_roster(reader, user)
    rows = {}
    for eid in ids:
        row = reader.registry.async_get(eid)
        if not row or row is not reader.fan_rows[eid] or not row.device_id:
            return unavailable()
        if (row.disabled_by or row.hidden_by or row.entity_category
                # HA's default exposure resolver may persist a setting on first use.
                or row.options.get("conversation", {}).get("should_expose") is not True):
            return DENIED, {}
        device = dr.async_get(reader.hass).async_get(row.device_id)
        if (not device or device is not reader.fan_devices.get(eid) or device.disabled_by
                or device.config_entry_id != row.config_entry_id):
            return unavailable()
        rows[eid] = (row, _fan_label(row, device, roster))
    labels = [label for _, label in rows.values()]
    if check.singular and len(ids) != 1:
        return unavailable()
    if name:
        selected = [label for label in labels if label and (name == label or name == roster.get(label))]
        if len(selected) != 1:
            return unavailable()
        name = selected[0]

    now = time()
    lines = [control.answer]
    differences = {}
    automatic = uncertain = numbered = False
    for number, (eid, (row, label)) in enumerate(rows.items(), 1):
        if name and label != name:
            continue
        if not label or labels.count(label) > 1:
            numbered = True
            label = f"Fan {number}"
        target, binding = cycle.get("fan_targets", {}).get(eid, (None, None))
        if not binding or binding != output_binding(reader.hass, eid):
            target = None
        _, state = _source(reader.hass, row)
        report, matches, stamp = _reported_fan(state, target, now)
        automatic |= target == "auto" or report == "on in Auto"
        uncertain |= matches is None
        line = f"{label} reports {report}"
        if not target:
            line += ". No verified HI target"
        else:
            requested = "Auto" if target == "auto" else target + "%"
            line += f". HI selected {requested}"
            if matches is True:
                line += " and the report matches"
            elif matches is None:
                line += ". I can’t verify a match"
            else:
                key = (eid, cycle["started"], target)
                differences[key] = stamp
                if first is None:
                    line += ". The report differs"
                elif key in first and _advanced(stamp, first[key]):
                    line += ". A newer report still differs"
                elif key in first:
                    line += ". The report differs, with no newer reading to confirm it"
                else:
                    line += ". The current report differs"
        lines.append(line + ".")
    if numbered:
        lines.append("I’ve numbered fans without a unique name I can share.")
    if check.detail:
        if automatic:
            lines.append("Auto lets the fan choose its own speed, so there’s no fixed percentage to compare.")
        if uncertain:
            lines.append("HI needs a verified target and a recent, comparable report to confirm a match.")
        if not automatic and not uncertain:
            lines.append("HI compares the reported percentage with the speed selected for that output, "
                         "even if several requests share it.")
    lines.append("These are Home Assistant reports. They can’t confirm airflow or who started a fan.")
    return Reply("answered", "fan_comparison", " ".join(lines)), differences
