"""Bind a local Assist grant to a specific registered agent, not its display name."""

from __future__ import annotations

from hashlib import sha256

from homeassistant.helpers import entity_registry as er


def binding(row):
    """Do not transfer a grant to a new agent reusing the same entity ID."""
    return sha256(
        "\0".join(
            (
                row.id,
                row.entity_id,
                row.platform,
                row.unique_id,
                row.config_entry_id or "",
                row.config_subentry_id or "",
            )
        ).encode()
    ).hexdigest()


def choices(hass):
    return {
        binding(
            row
        ): f"{row.name or row.original_name or row.entity_id} ({row.entity_id})"
        for row in er.async_get(hass).entities.values()
        if row.entity_id.startswith("conversation.")
        and row.config_entry_id
        and not row.disabled_by
    }
