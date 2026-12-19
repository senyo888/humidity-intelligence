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
