"""Optional, separately installed local household transport for HI."""

from errno import EADDRINUSE
from importlib import import_module
from pathlib import Path

from .transport import Listener

DOMAIN = "hi_household_adapter"
HI = "humidity_intelligence"


async def async_setup_entry(hass, entry):
    """Start a dedicated device listener only for a configured adapter entry."""
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP
    from homeassistant.exceptions import ConfigEntryNotReady

    try:
        module = await hass.async_add_executor_job(
            import_module, "custom_components.humidity_intelligence.household"
        )
        lookup = module.get_household
    except (ImportError, AttributeError) as err:
        raise ConfigEntryNotReady("Compatible HI household interface required") from err

    def current():
        return lookup(hass, entry.data["hi_entry"])

    listener = Listener(hass, entry, current, Path(hass.config.path(DOMAIN)))
    try:
        await listener.start()
    except (OSError, ValueError) as err:
        if isinstance(err, OSError) and err.errno == EADDRINUSE:
            raise ConfigEntryNotReady(
                "Adapter port already in use. Free the port or recreate the entry with an unused port."
            ) from err
        raise ConfigEntryNotReady("Check adapter certificates, device list and local address") from err
    entry.runtime_data = listener

    async def stop(event):
        await listener.close()

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop))
    return True


async def async_unload_entry(hass, entry):
    await entry.runtime_data.close()
    return True
