"""Explicit local installation. Every device still needs independent HI approval."""

from pathlib import Path

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState, ConfigFlow

from . import DOMAIN, HI
from .transport import local, server_context


class HouseholdAdapterFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        entries = self.hass.config_entries.async_entries(HI)
        if len(entries) != 1 or entries[0].state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="need_hi")
        hi = entries[0]
        if hi.options.get("household_answers") is not True:
            return self.async_abort(reason="enable_sharing")
        errors = {}
        if user_input is not None:
            try:
                address = str(local(user_input["address"]))
            except ValueError:
                errors["address"] = "invalid_address"
            else:
                try:
                    await self.hass.async_add_executor_job(
                        server_context, Path(self.hass.config.path(DOMAIN))
                    )
                except (OSError, ValueError):
                    errors["base"] = "invalid_keys"
                else:
                    await self.async_set_unique_id(DOMAIN)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title="HI Household Adapter",
                        data={"address": address, "port": user_input["port"], "hi_entry": hi.entry_id},
                    )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required("address", default="127.0.0.1"): str,
                    vol.Required("port", default=18766): vol.All(
                        vol.Coerce(int), vol.Range(min=1024, max=65535)
                    ),
                }
            ),
            errors=errors,
        )
