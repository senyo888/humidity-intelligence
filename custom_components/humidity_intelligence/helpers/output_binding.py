"""Private identity of the output that produced a humidifier observation."""
from __future__ import annotations


class _RegistryRow:
    """Pin one live row. HA can restore both its ID and its creation time."""

    __slots__ = ("_row",)

    def __init__(self, row):
        self._row = row

    def __eq__(self, other):
        return isinstance(other, _RegistryRow) and self._row is other._row

    def __hash__(self):
        return id(self._row)


def output_binding(hass, entity_id):
    """A reused entity ID cannot authorise disclosure of the predecessor's facts."""
    try:
        from homeassistant.helpers import entity_registry as er

        record = er.async_get(hass).async_get(entity_id)
        if record is not None:
            return ("registry", record.id, _RegistryRow(record)) if record.disabled_by is None else None
        # Unregistered providers have no persistent ID. Limit the answer to the
        # same state until HI observes the output again.
        state = hass.states.get(entity_id)
        if state is not None:
            return ("state", state.last_updated, state.context.id)
    except Exception:
        # Registry availability must never become a control dependency.
        return None
    return None
