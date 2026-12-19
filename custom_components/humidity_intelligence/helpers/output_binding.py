"""Private identity of the output that produced a humidifier observation."""
from __future__ import annotations


def output_binding(hass, entity_id):
    """A reused entity ID cannot authorise disclosure of the predecessor's facts."""
    try:
        from homeassistant.helpers import entity_registry as er

        record = er.async_get(hass).async_get(entity_id)
        if record is not None:
            return ("registry", record.id) if record.disabled_by is None else None
        # Unregistered providers have no persistent ID. Limit the answer to the
        # same state until HI observes the output again.
        state = hass.states.get(entity_id)
        if state is not None:
            return ("state", state.last_updated, state.context.id)
    except Exception:
        # Registry availability must never become a control dependency.
        return None
    return None
