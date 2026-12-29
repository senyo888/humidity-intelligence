"""Opt-in local HI answers. The trusted adapter owns transport and output.

No listener, HA service, agent selection or credential store is created here.
All operations except reading/writing the adapter stream run on the HA loop.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import secrets
import ssl
import weakref
from dataclasses import asdict, dataclass, replace
from time import monotonic, time

from homeassistant.auth.models import TOKEN_TYPE_NORMAL
from homeassistant.config_entries import ConfigEntryState

from .const import CONF_CONNECTIONS, CONF_HOUSEHOLD, DOMAIN
from .helpers.answers import QUESTIONS
from .helpers.conversation import PANEL_FOCUS, WindowFocus, window_focus
from .helpers.dashboard_help import BadgeQuery, explain_dashboard
from .helpers.dashboard_topics import GUIDANCE, GUIDE_REVISION, LAYOUTS, TOPICS
from .helpers.household_answers import DASHBOARD, panel_answer, sample_progress
from .helpers.household_guidance import (
    CHANGED,
    DENIED,
    EXPIRED,
    Reply,
    Summary,
    focus_window,
)
from .household_publications import Publications
from .ui.revision import UI_LAYOUT_REVISIONS

TOOLS = (*QUESTIONS, DASHBOARD)
_INVALID = Reply("unavailable", "invalid_request", "Please ask about one HI item at a time.")
_MAX_CONNECTIONS = 32


def get_household(hass, entry_id):
    """Return the current local interface, or None if unavailable."""
    host = hass.data.get(DOMAIN, {}).get(entry_id, {}).get("household")
    return host if host and host.current() else None


def _pin(writer):
    """Require a live, mutually authenticated server-side connection."""
    if not isinstance(writer, asyncio.StreamWriter) or writer.is_closing():
        return None
    tls = writer.get_extra_info("ssl_object")
    if not tls or not tls.server_side or tls.context.verify_mode != ssl.CERT_REQUIRED:
        return None
    cert = tls.getpeercert()
    if not cert or not ssl.cert_time_to_seconds(cert["notBefore"]) <= time() < ssl.cert_time_to_seconds(
        cert["notAfter"]
    ):
        return None
    return hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest()


@dataclass(eq=False, repr=False, slots=True)
class _Route:
    adapter: object
    writer: object = None
    pin: str | None = None
    choice: str | None = None
    approved: bool = False
    offer_deadline: float = 0
    timely_selection: list[str] | None = None
    session: object = None
    user: object = None
    session_id: str | None = None
    pending: object = None
    display: object = None
    owned: bool = False


@dataclass(frozen=True, repr=False, slots=True)
class _Pending:
    reference: object
    topic: str | BadgeQuery | None
    reply: Reply
    witness: tuple
    deadline: float
    hint: tuple[str, str | None, WindowFocus] | None


def _close(writer):
    try:
        writer.close()
    except Exception:  # noqa: BLE001 - optional stream cleanup must not stop entry unload
        return


def _unique_fields(pairs):
    """Reject duplicate JSON fields before one value can replace another."""
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Ambiguous household request")
    return fields


def _resolve_request(tool, args):
    """Only a fixed topic and public display hints can enter the queue."""
    if tool is not None and (type(tool) is not str or tool not in TOOLS):
        raise ValueError
    if tool and tool != DASHBOARD:
        if args:
            raise ValueError
        return tool, None, None
    if set(args) - {"question", "selected", "revision", "layout"}:
        raise ValueError
    layout = args.get("layout")
    if layout is not None and (type(layout) is not str or layout not in LAYOUTS):
        raise ValueError
    if layout != "standalone" and any(
        UI_LAYOUT_REVISIONS.get(k) != GUIDE_REVISION for k in ([layout] if layout else LAYOUTS[:2])
    ):
        return None, Reply("unavailable", "unsupported_revision", "This card needs an updated guide."), None
    guide = explain_dashboard(**args)
    if guide.get("live_badge"):
        return BadgeQuery.from_guide(guide), None, None
    if topic := guide.get("live_question"):
        focus = window_focus(args.get("question", ""), contextual=args.get("selected") in ("logo", "rooms"))
        item = "check_in" if guide.get("check_in") else guide.get("control_focus", guide["subject"])
        if guide.get("sample_count"):
            item = "sample_" + guide["sample_count"]
        return topic, None, (item, guide.get("reported_colour"), focus)
    kind = guide["status"]
    if kind == "explained":
        facts = {k: guide[k] for k in ("subject", "label", "basis", "layout", "guide", "navigation") if k in guide}
        facts["meaning"] = TOPICS[guide["subject"]].meaning
        return None, Summary("answered", kind, guide["answer"], facts), None
    return None, Reply("unavailable", kind, guide["answer"]), None


def _with_hint(reply, hint):
    if not hint:
        return reply
    subject, colour, focus = hint
    if subject in {"sample_collected", "sample_remaining"}:
        reply = sample_progress(reply, collected=subject == "sample_collected")
        if not colour:
            return reply
        subject = "stability"
    if subject in PANEL_FOCUS or subject == "co_status":
        reply = panel_answer(reply, subject)
        if not colour or subject == "co_status":
            return reply
        if subject not in TOPICS:
            subject = "control"
    if not colour and (subject == "logo" or (subject == "rooms" and (focus.room or focus.detail))):
        return focus_window(reply, focus)
    if colour:
        red_logo = subject == "logo" and colour == "red"
        if red_logo and reply.reason in {"co", "moisture_alert"}:
            return replace(reply, answer=reply.answer + " The open card may show an earlier result.")
        meaning = (
            "Red on the logo means an alert takes priority. Check the alert before airing."
            if red_logo
            else TOPICS[subject].meaning
        )
        disclaimer = " I can’t verify the colour on your screen."
        if red_logo and reply.status == "answered":
            # An unverified alert colour must not be paired with advice to air.
            return Reply("unavailable", "unverified_colour", meaning + disclaimer)
        # Keep the publication and its warnings first. Only the screen claim
        # is unsupported. Never turn a recorded alert into a clearance claim.
        return replace(reply, status="unavailable", answer=reply.answer + " " + meaning + disclaimer)
    if subject == "rooms" and not any(
        row.get("rooms") for row in getattr(reply, "facts", {}).get("comparisons", ())
    ):
        return replace(reply, answer=reply.answer + " This house summary cannot identify a room’s result.")
    return reply


def _read_options(topic, hint):
    """Apply the same scope before projection at request and at delivery."""
    if hint and topic == GUIDANCE and not hint[1]:
        focus = hint[2]
        return {"room": focus.room, "detail": focus.detail if focus.detail in ("detail", "conditions") else False}
    return {"check_in": bool(hint and hint[0] == "check_in")}


class HouseholdAnswers:
    """In-memory authority for exactly one HA installation and HI entry lifetime."""

    offer_timeout = 300  # Seconds to approve a new device, never a session lifetime.

    def __init__(self, hass, entry):
        self.hass, self.entry = hass, entry
        self.publications = Publications(hass, entry)
        self.routes = set()
        self._adapters = set()
        self._closed = False

    def _track(self, route):
        adapter = route.adapter
        if not self._loaded(adapter):
            return False
        if adapter.entry_id not in self._adapters:
            owner = weakref.ref(self)

            def unloaded():
                if host := owner():
                    host._adapters.discard(adapter.entry_id)
                    for current in tuple(host.routes):
                        if current.adapter is adapter:
                            host.disconnect(current)

            adapter.async_on_unload(unloaded)
            self._adapters.add(adapter.entry_id)
        self.routes.add(route)
        return True

    def _loaded(self, entry):
        return (
            entry is not None
            and getattr(entry, "state", None) is ConfigEntryState.LOADED
            and self.hass.config_entries.async_get_entry(entry.entry_id) is entry
        )

    def current(self):
        runtime = self.hass.data.get(DOMAIN, {}).get(self.entry.entry_id)
        return (
            not self._closed
            and self._loaded(self.entry)
            and self.entry.options.get(CONF_HOUSEHOLD) is True
            and runtime is self.publications.runtime
            and runtime.get("household") is self
            and "unload_task" not in runtime
        )

    def record_selection(self, choices: list[str]) -> bool:
        """Check the whole selection before recording any pending approval."""
        selected = [r for r in self.routes if r.writer is not None and r.choice in choices]
        if len(selected) != len(choices) or not all(self._verified(r) for r in selected):
            return False
        for route in selected:
            if not route.approved:
                route.timely_selection = choices
        return True

    def _verified(self, route):
        if type(route) is not _Route or route not in self.routes:
            return False
        try:
            if not self.current() or not self._loaded(route.adapter):
                return False
            if route.writer is not None:
                # HA installs the returned options before dispatching listeners.
                # Only the very list it committed can attest to a timely save.
                saved = route.timely_selection
                if (saved is not None and saved is self.entry.options.get(CONF_CONNECTIONS)
                        and route.choice in saved):
                    route.approved = True
                    route.timely_selection = None
                return (
                    route.user is None
                    and route.session is None
                    and route.pin is not None
                    and route.pin == _pin(route.writer)
                    and (route.approved or monotonic() < route.offer_deadline)
                )
            # Only the adapter's direct, currently authenticated resident session.
            # Do not accept a bearer credential, service account or delegated user ID.
            token = route.session()
            return (
                token is not None
                and token.id == route.session_id
                and token is self.hass.auth.async_get_refresh_token(route.session_id)
                and token.token_type == TOKEN_TYPE_NORMAL
                and (token.expire_at is None or token.expire_at > time())
                and token.user is route.user
                and route.user.is_active
                and not route.user.is_admin
                and not route.user.system_generated
            )
        except Exception:  # noqa: BLE001 - untrusted or failed adapter, deny without details
            return False

    def _authorised(self, route):
        if not self._verified(route):
            self.disconnect(route)
            return False
        if route.writer is None:
            return True
        choices = self.entry.options.get(CONF_CONNECTIONS, ())
        if route.approved and (not isinstance(choices, (list, tuple)) or route.choice not in choices):
            self.disconnect(route)
            return False
        return route.approved

    def update(self):
        """Apply only HA options-flow decisions. Retire revoked connections permanently."""
        choices = self.entry.options.get(CONF_CONNECTIONS, ())
        for route in tuple(self.routes):
            if not self._verified(route):
                self.disconnect(route)
            elif route.writer is not None:
                if isinstance(choices, (list, tuple)) and route.choice in choices:
                    route.approved = True
                elif route.approved:
                    self.disconnect(route)

    def connections(self):
        """Configuration only. An opaque selection expires with its actual connection."""
        self.update()
        return {
            r.choice: f"{r.adapter.domain} · SHA-256 {r.pin}" for r in self.routes if r.writer is not None
        }

    def offer(self, adapter, writer, *, local_only):
        """Offer one dedicated device stream for explicit selection by an administrator."""
        if local_only is not True or not self.current() or not self._loaded(adapter):
            return None
        try:
            pin = _pin(writer)
        except Exception:  # noqa: BLE001 - untrusted or failed adapter, deny without details
            return None
        if not pin:
            return None
        self.update()
        for prior in tuple(self.routes):
            if prior.pin == pin:
                self.disconnect(prior)
        if len(self.routes) >= _MAX_CONNECTIONS:
            return None
        route = _Route(
            adapter, writer, pin, secrets.token_hex(16), offer_deadline=monotonic() + self.offer_timeout
        )
        return route if self._track(route) else None

    def resident(self, adapter, session, *, local_only):
        """Bind a direct personal turn to a trusted host's synchronous session resolver."""
        if local_only is not True or not self.current() or not self._loaded(adapter):
            return None
        self.update()
        if len(self.routes) >= _MAX_CONNECTIONS:
            return None
        try:
            token = session()
            route = _Route(adapter, session=session, user=token.user, session_id=token.id)
        except Exception:  # noqa: BLE001 - untrusted or failed adapter, deny without details
            return None
        return route if self._track(route) and self._authorised(route) else None

    def disconnect(self, route):
        if type(route) is _Route and route in self.routes:
            self.routes.remove(route)
            writer = route.writer
            route.timely_selection = None
            route.pending = route.display = route.session = route.user = route.writer = None
            if route.owned:
                _close(writer)

    def close(self):
        self._closed = True
        for route in tuple(self.routes):
            self.disconnect(route)

    def discover(self, route):
        return TOOLS if self._authorised(route) else ()

    def begin(self, route, tool=None, **args):
        """Return a single-use host handle, never the queued reply."""
        if not self._authorised(route):
            return None
        route.pending = route.display = None
        started = monotonic()
        try:
            topic, reply, hint = _resolve_request(tool, args)
        except (ValueError, TypeError, KeyError):
            topic, reply, hint = None, _INVALID, None
        witness = ()
        if topic:
            reply, witness = self.publications.read(route.user, topic, **_read_options(topic, hint))
            if reply == DENIED:
                return None
        ref = object()
        route.pending = _Pending(ref, topic, reply, witness, started + 10, hint)
        return ref

    def _release(self, route, saved):
        if not self._authorised(route):
            return DENIED
        if saved.topic:
            fresh, witness = self.publications.read(
                route.user, saved.topic, **_read_options(saved.topic, saved.hint)
            )
            if fresh in (DENIED, EXPIRED):
                return fresh
        if monotonic() >= saved.deadline:
            return EXPIRED
        if saved.topic:
            if (
                fresh != saved.reply
                or len(saved.witness) != len(witness)
                or any(a is not b for a, b in zip(saved.witness, witness))
            ):
                return CHANGED
            return _with_hint(fresh, saved.hint)
        return saved.reply

    def deliver(self, route, reference, *, display=False):
        """Call synchronously at local handoff, after any wait."""
        if not self._authorised(route) or not (saved := route.pending) or reference is not saved.reference:
            return DENIED
        route.pending = None
        reply = self._release(route, saved)
        if display and reply.status == "answered":
            route.display = saved
        return reply

    def visible(self, route):
        """Pull-only display lease. The client must clear when this returns None."""
        if self._authorised(route) and (saved := route.display):
            reply = self._release(route, saved)
            if reply.status == "answered":
                return reply
            route.display = None
        return None

    def ask(self, route, tool=None, **args):
        return self.deliver(route, self.begin(route, tool, **args))

    async def async_serve(self, adapter, reader, writer, *, local_only):
        """Serve a dedicated local stream already accepted by a trusted adapter.

        One JSON object per line. Neither credentials nor a request-supplied
        identity, connection mode or grant identifier are part of the protocol.
        """
        route = self.offer(adapter, writer, local_only=local_only)
        if route:
            route.owned = True
        try:
            while route and route in self.routes:
                remaining = None if route.approved else route.offer_deadline - monotonic()
                try:
                    async with asyncio.timeout(remaining):
                        line = await reader.readline()
                except TimeoutError:
                    # An on-time approval can arrive during the idle read.
                    if remaining is not None and self._authorised(route):
                        continue
                    break
                if not line or len(line) > 2048 or reader.at_eof() or not self._verified(route):
                    break
                request = json.loads(line.decode("utf-8"), object_pairs_hook=_unique_fields)
                result = asdict(DENIED)
                if self._authorised(route):
                    if type(request) is dict and len(request) == 1 and request.get("list") is True:
                        result = {"tools": list(TOOLS)}
                    elif type(request) is dict and not set(request) - {
                        "tool",
                        "question",
                        "selected",
                        "revision",
                        "layout",
                    }:
                        result = asdict(self.ask(route, **request))
                    else:
                        result = asdict(_INVALID)
                writer.write(json.dumps({"version": 1, **result}).encode() + b"\n")
                await writer.drain()
        except (ValueError, RecursionError, ConnectionError):
            pass
        finally:
            self.disconnect(route)
            if route is None:
                _close(writer)
