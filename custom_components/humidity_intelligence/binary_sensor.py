"""Binary sensor platform for Humidity Intelligence."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry

from .sensors.core import entry_entities


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    _, binary_sensors, _ = entry_entities(hass, entry)
    if binary_sensors:
        async_add_entities(binary_sensors)
