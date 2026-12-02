"""Stage optional resident-named windows and exterior doors in the guidance editor."""
from __future__ import annotations

import voluptuous as vol
from homeassistant.helpers import entity_registry as er, selector

from .membership import exclusions, room_identities
from .model import inventory
from .openings import KINDS, OPENINGS, contact_identity, contact_position, contact_supported, opening_name, saved_openings


def select(choices):
    return selector.SelectSelector(selector.SelectSelectorConfig(
        options=[{"value": key, "label": value} for key, value in choices.items()]))


class OpeningEditor:
    _guidance_draft = None
    _opening_index = None
    _review_contact = None

    def _opening_rooms(self):
        rooms = inventory(self._sensor_editor_context()[0].get("telemetry", []))
        registry = er.async_get(self.hass)
        excluded, _ = exclusions(rooms, self._guidance_draft, registry)
        eligible = {key: room for key, room in rooms.items() if key not in excluded and room_identities(room, registry)}
        return rooms, eligible

    async def async_step_guidance_openings(self, user_input=None):
        rows = saved_openings(self._guidance_draft)
        rooms, eligible = self._opening_rooms()
        choices = {"add": "Add an opening"} if eligible else {}
        choices["back"] = "Back to ventilation guidance"
        for i, row in enumerate(rows):
            room = rooms.get(row.get("room"))
            choices[str(i)] = f"{room.label if room else 'Unmapped room'} · {row.get('name', '')}"
        if user_input and (choice := user_input.get("opening")) in choices:
            if choice == "back":
                return await self.async_step_ventilation_guidance()
            self._review_contact = None
            self._opening_index = None if choice == "add" else int(choice)
            return await self.async_step_guidance_opening()
        return self.async_show_form(step_id="guidance_openings", data_schema=vol.Schema({
            vol.Required("opening", default="add" if eligible else "back"): select(choices),
        }))

    async def async_step_guidance_opening(self, user_input=None):
        rows = saved_openings(self._guidance_draft)
        editing = self._opening_index
        saved = rows[editing] if editing is not None else {}
        registry = er.async_get(self.hass)
        rooms, eligible = self._opening_rooms()
        choices = {key: room.label for key, room in eligible.items()}
        contacts = {"none": "No sensor"}
        for record in registry.entities.values():
            if record.domain == "binary_sensor" and contact_supported(record, self.hass.states.get(record.entity_id)):
                contacts[record.id] = f"{record.name or record.original_name or record.entity_id} ({record.entity_id})"
        previous = saved.get("contact")
        if previous and previous not in contacts:
            contacts[previous] = "Previously selected contact (unavailable)"
        previous_record = registry.async_get(previous) if previous else None
        same_source = bool(previous_record and saved.get("contact_identity") == contact_identity(previous_record))
        errors = {}
        if user_input is not None:
            action = user_input.get("action")
            if action == "back":
                return await self.async_step_guidance_openings()
            if action == "remove" and editing is not None:
                self._guidance_draft[OPENINGS] = rows[:editing] + rows[editing + 1:]
                return await self.async_step_guidance_openings()
            room, name = user_input.get("room"), opening_name(user_input.get("name"))
            kind, contact = user_input.get("kind"), user_input.get("contact", "none")
            others = [row for i, row in enumerate(rows) if i != editing]
            if room not in choices:
                errors["room"] = "opening_room"
            if not name or len(name) > 64:
                errors["name"] = "opening_name"
            elif any(row.get("room") == room and opening_name(row.get("name")).casefold() == name.casefold() for row in others):
                errors["name"] = "opening_duplicate_name"
            if kind not in KINDS:
                errors["kind"] = "required"
            if contact not in contacts or (contact != "none" and any(row.get("contact") == contact for row in others)):
                errors["contact"] = "opening_contact"
            record = registry.async_get(contact) if contact != "none" else None
            identity = contact_identity(record) if record else None
            if not errors:
                commissioned = user_input.get("commissioned") is True and contact != "none"
                # Replacing a contact requires a new explicit reporting confirmation.
                replacing = previous and (contact != previous or not same_source)
                retained = contact == previous and same_source and saved.get("commissioned") is True
                state = self.hass.states.get(record.entity_id) if record else None
                if commissioned and not retained and contact_position(record, state) is None:
                    errors["commissioned"] = "opening_position_required"
                elif replacing and commissioned and saved.get("commissioned") and self._review_contact != identity:
                    self._review_contact = identity
                    errors["commissioned"] = "opening_reconfirm"
                else:
                    # Keep the old identity when an unavailable saved contact is retained.
                    if previous and contact == previous and not commissioned and not same_source:
                        identity = saved.get("contact_identity")
                    item = {
                        "room": room, "name": name, "kind": kind, "commissioned": commissioned,
                        "contact": None if contact == "none" else contact, "contact_identity": identity,
                        "room_sources": sorted(room_identities(rooms[room], registry)),
                    }
                    if editing is None:
                        rows.append(item)
                    else:
                        rows[editing] = item
                    self._guidance_draft[OPENINGS] = rows
                    return await self.async_step_guidance_openings()
        actions = {"save": "Keep opening"} if choices else {}
        actions["back"] = "Back without changing this opening"
        if saved:
            actions["remove"] = "Remove opening"
        values = {**saved, **(user_input or {})}
        fields = {vol.Required("action", default="save" if choices else "back"): select(actions)}
        # Optional inputs let Back and Remove work even after the room or source was deleted.
        room = values.get("room")
        room_field = vol.Optional("room", default=room) if room in choices else vol.Optional("room")
        if choices:
            fields[room_field] = select(choices)
        fields[vol.Optional("name", default=values.get("name", ""))] = str
        fields[vol.Optional("kind", default=values.get("kind", "window"))] = select(KINDS)
        fields[vol.Optional("contact", default=values.get("contact") or "none")] = select(contacts)
        confirmed = not errors.get("commissioned") and values.get("commissioned") is True and (user_input is not None or same_source)
        fields[vol.Optional("commissioned", default=confirmed)] = bool
        return self.async_show_form(step_id="guidance_opening", data_schema=vol.Schema(fields), errors=errors)
