"""Follow an excluded HI room through a label change when its sensors still identify it."""

EXCLUDED = "excluded_rooms"

ANCHORS = "excluded_room_registry_ids"


def room_identities(room, registry):
    return {
        item.id
        for ids in room.channels.values()
        for entity in ids
        if (item := registry.async_get(entity)) is not None
    }


def saved_identities(key, rooms, config, registry):
    previous = config.get(ANCHORS, {})
    if key not in rooms:
        return previous.get(key, [])
    room = rooms[key]
    current = room_identities(room, registry)
    complete = all(
        len(room.channels.get(role, ())) == 1
        and registry.async_get(next(iter(room.channels[role]))) is not None
        for role in ("temperature", "humidity")
    )
    if complete:
        return sorted(current)
    # An unrelated options save during a partial mapping must preserve evidence
    # for whichever member of the pair is first to return under a new room name.
    retained = set(current)
    for old_key, identities in previous.items():
        if old_key == key or current.intersection(identities):
            retained.update(identities)
    return sorted(retained)


def exclusions(rooms, config, registry):
    saved = set(config.get(EXCLUDED, ()))
    if not saved:
        return set(), set()
    previous = config.get(ANCHORS, {})
    current = {key: room_identities(room, registry) for key, room in rooms.items()}
    excluded, unresolved = set(), set()
    for key in saved:
        matches = {
            name
            for name, ids in current.items()
            if name == key or ids.intersection(previous.get(key, ()))
        }
        if matches:
            excluded.update(matches)
        else:
            unresolved.add(key)
    return excluded, unresolved
