"""Pending setup/options for an optional outdoor exposure, separate from control telemetry."""
from __future__ import annotations

import voluptuous as vol
from homeassistant.data_entry_flow import section
from homeassistant.helpers import entity_registry as er, selector

from .membership import ANCHORS, EXCLUDED, exclusions, saved_identities
from .model import ROLES, inventory
from .opening_config import OpeningEditor

SECTION = "ventilation_guidance"
EFFORT_VIEWS = "system_effort_views"


def system_effort_views(settings):
    """Existing installations show effort on full cards. The mini-card is opt-in."""
    if not isinstance(settings, dict):
        return []
    selected = settings.get(EFFORT_VIEWS, ["full"])
    if not isinstance(selected, (list, tuple)):
        return []
    return [view for view in ("full", "mini") if view in selected]


def pin_indoor_sources(hass, config, pending):
    """Pin new inherited roles once. An unrelated save must not adopt a reused entity ID."""
    section = config.get(SECTION)
    if not isinstance(section, dict) or not section:
        return
    registry = er.async_get(hass)
    previous = section.get("indoor_registry_ids", {})
    pins = {}
    for row in config.get("telemetry", []):
        entity_id = row.get("entity_id")
        if row.get("sensor_type") in ROLES and entity_id:
            record = registry.async_get(entity_id)
            pins[entity_id] = previous.get(entity_id, record.id if record else None)
    pending[SECTION] = {**section, "indoor_registry_ids": pins}


class VentilationGuidanceEditor(OpeningEditor):
    _guidance_retry = None

    def _uses_outdoor_provider(self, entity_id):
        section = self._sensor_editor_context()[0].get(SECTION)
        if not isinstance(section, dict) or not entity_id:
            return False
        source = er.async_get(self.hass).async_get(entity_id)
        return bool(source and source.id in (section.get("temperature"), section.get("humidity")))

    async def async_step_ventilation_guidance(self, user_input=None):
        config, pending, _ = self._sensor_editor_context()
        saved = self._guidance_draft if self._guidance_draft is not None else config.get(SECTION) or {}
        rows = config.get("telemetry", [])
        rooms = inventory(rows)
        registry = er.async_get(self.hass)
        current = {role: registry.async_get(saved[role]) if saved.get(role) else None for role in ROLES}
        excluded, missing = exclusions(rooms, saved, registry)
        choices = {key: room.label for key, room in rooms.items()}
        choices.update({key: "Previously excluded room (unmapped)" for key in missing})
        pinned = saved.get("indoor_registry_ids", {})
        replacements = {}
        for row in rows:
            entity_id = row.get("entity_id")
            if entity_id not in pinned or row.get("sensor_type") not in ROLES:
                continue
            record = registry.async_get(entity_id)
            if record and not record.disabled_by and record.id != pinned[entity_id]:
                replacements[record.id] = entity_id
        advanced = {EXCLUDED: sorted(excluded | missing), EFFORT_VIEWS: system_effort_views(saved),
                    "accept_replacements": [], **(self._guidance_retry or {})}
        if user_input is not None:
            submitted = {**user_input, **user_input.get("show_advanced_options", {})}
            advanced.update({key: submitted[key] for key in advanced if key in submitted})
        errors = {}
        if user_input is not None:
            action = user_input.get("action")
            if action == "back":
                self._guidance_draft = self._guidance_retry = None
                return await self._async_leave_ventilation_guidance()
            if action == "disable":
                self._guidance_draft = self._guidance_retry = None
                pending[SECTION] = {}
                return await self._async_leave_ventilation_guidance()
            indoor = {row.get("entity_id") for row in rows}
            station = {}
            for role in ROLES:
                entity_id = user_input.get(role)
                source = registry.async_get(entity_id) if entity_id else None
                if not entity_id and saved.get(role) and current[role] is None:
                    station[role] = saved[role]
                    continue
                if (not source or not source.entity_id.startswith("sensor.") or source.disabled_by
                        or source.platform == "humidity_intelligence" or source.entity_id in indoor):
                    errors[role] = "guidance_source"
                    continue
                state = self.hass.states.get(source.entity_id)
                kind = source.device_class or source.original_device_class or (state and state.attributes.get("device_class"))
                if kind and kind != role:
                    errors[role] = "guidance_source"
                station[role] = source.id
            if station.get("temperature") and station.get("temperature") == station.get("humidity"):
                errors["humidity"] = "guidance_source"
            skipped = set(advanced.get(EXCLUDED, excluded | missing))
            if skipped - choices.keys():
                errors["base"] = "guidance_room"
            approved = set(advanced.get("accept_replacements", []))
            if approved - replacements.keys():
                errors["base"] = "guidance_replacement"
            # A source or room may disappear while the form is open. Report the change
            # once and retain just the choices that can still be corrected on this form.
            advanced[EXCLUDED] = sorted(skipped & choices.keys())
            advanced["accept_replacements"] = sorted(approved & replacements.keys())
            self._guidance_retry = advanced if errors else None
            if not errors:
                updated = {
                    **saved, **station, EXCLUDED: sorted(skipped),
                    "indoor_registry_ids": {**pinned, **{replacements[key]: key for key in approved}},
                    ANCHORS: {key: saved_identities(key, rooms, saved, registry) for key in skipped},
                    "representative": user_input.get("representative", saved.get("representative")) is True,
                    EFFORT_VIEWS: system_effort_views({**saved, **advanced}),
                }
                updated.pop("use_ha_report_times", None)  # Retired Beta 2 preference.
                if action == "openings":
                    self._guidance_draft = updated
                    return await self.async_step_guidance_openings()
                self._guidance_draft = None
                pending[SECTION] = updated
                return await self._async_leave_ventilation_guidance()

        fields = {vol.Required("action", default="save"): selector.SelectSelector(selector.SelectSelectorConfig(
            options=[{"value": "save", "label": "Keep guidance settings"},
                     {"value": "openings", "label": "Set up windows and exterior doors"},
                     {"value": "disable", "label": "Turn off ventilation guidance"},
                     {"value": "back", "label": "Back without changing guidance"}]))}
        for role in ROLES:
            field = vol.Optional(role, default=current[role].entity_id) if current[role] else vol.Optional(role)
            fields[field] = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", device_class=role))
        fields[vol.Optional("representative", default=saved.get("representative") is True)] = bool
        advanced_fields = {}
        advanced_fields[vol.Optional(EFFORT_VIEWS, default=advanced[EFFORT_VIEWS])] = selector.SelectSelector(
            selector.SelectSelectorConfig(multiple=True, options=[
                {"value": "full", "label": "Full Mobile and Tablet cards"},
                {"value": "mini", "label": "Ventilation mini-card"},
            ]))
        if choices:
            advanced_fields[vol.Optional(EXCLUDED, default=advanced[EXCLUDED])] = selector.SelectSelector(
                selector.SelectSelectorConfig(multiple=True, options=[{"value": k, "label": v} for k, v in choices.items()]))
        if replacements:
            advanced_fields[vol.Optional("accept_replacements", default=advanced["accept_replacements"])] = selector.SelectSelector(
                selector.SelectSelectorConfig(multiple=True, options=[
                    {"value": key, "label": entity_id} for key, entity_id in replacements.items()]))
        fields[vol.Optional("show_advanced_options")] = section(vol.Schema(advanced_fields), {"collapsed": True})
        schema = vol.Schema(fields)
        if errors:
            fields_to_retry = {key: value for key, value in user_input.items() if key != "show_advanced_options"}
            schema = self.add_suggested_values_to_schema(schema, fields_to_retry)
        included = len(rooms.keys() - set(advanced[EXCLUDED]))
        return self.async_show_form(step_id="ventilation_guidance", data_schema=schema, errors=errors,
                                    description_placeholders={"included": str(included), "total": str(len(rooms))})
