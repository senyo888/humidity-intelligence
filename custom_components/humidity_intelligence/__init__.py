"""Humidity Intelligence integration for Home Assistant."""

from __future__ import annotations

import asyncio
from importlib import import_module
import logging
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.entity_platform import async_get_platforms

from .const import (
    AIRING_ADVICE_PAUSED,
    CONF_AUTO_REFRESH_UI_ON_STARTUP,
    CONF_MCP_READ_ONLY,
    CONF_ASSIST_AGENTS,
    CONF_HOUSEHOLD,
    ANSWER_OPTION_KEYS,
    CONF_SHOW_OUTPUT_ENTITY_DETAILS,
    DEFAULT_AUTO_REFRESH_UI_ON_STARTUP,
    DEFAULT_SHOW_OUTPUT_ENTITY_DETAILS,
    DOMAIN,
    STARTUP_UI_REFRESH_DELAY_SECONDS,
)
from .services import (
    SERVICE_REFRESH_UI,
    async_export_cards_to_owned_ui,
    async_register_services,
    async_unregister_services,
)
from .helpers.cleanup import list_owned_ui_filenames
from .helpers.report_exports import (
    ReportExportError,
    plan_owned_ui_export_removal,
    remove_owned_ui_export,
)
from .helpers.drift_repairs import async_update_humidity_drift_repair_issue
from .helpers.co_repairs import async_setup_co_unit_repair
from .helpers.entity_registry import normalize_pm25_aggregate_entity_ids
from .helpers.lifecycle import lifecycle_for
from .ui.register import async_register_cards, async_build_entity_mapping
from .automations import async_remove_protection
from .automations import async_setup_entry as async_setup_automations
from .automations import async_unload_entry as async_unload_automations

_LOGGER = logging.getLogger(__name__)
_UNLOAD_DRAIN_TIMEOUT_SECONDS = 30
_PLATFORMS = ("sensor", "binary_sensor", "switch")

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Set up the Humidity Intelligence integration via YAML."""
    if DOMAIN in config:
        _LOGGER.warning(
            "Configuration via YAML is deprecated for %s; please use the configuration UI.",
            DOMAIN,
        )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Humidity Intelligence from a config entry."""
    lifecycle = lifecycle_for(hass)
    await lifecycle.async_reserve_setup(entry.entry_id)
    try:
        result = await _async_setup_entry(hass, entry)
    except BaseException:
        # A failed setup can be the final reservation while another entry closes.
        # Use the same retained, bounded drain instead of orphaning public work.
        try:
            await async_unload_entry(hass, entry, _setup_rollback=True)
        except BaseException:
            lifecycle.fail_close(entry.entry_id)
            _LOGGER.exception("HI failed-setup cleanup did not complete; restart required")
        raise
    lifecycle.finish_setup(entry.entry_id)
    data = hass.data[DOMAIN].get(entry.entry_id, {})
    data.pop("setup_platforms_before", None)
    data.pop("setup_forward_task", None)
    return result


async def _async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Initialize one reserved entry without changing domain ownership."""
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    effective_config = _effective_entry_config(entry)
    hass.data.setdefault(DOMAIN, {})
    entry_data = hass.data[DOMAIN].setdefault(entry.entry_id, {})
    entry_data.update({
        "config": effective_config,
        "options": entry.options,
    })

    await async_register_services(hass)

    try:
        pm25_normalization = normalize_pm25_aggregate_entity_ids(hass, entry.entry_id)
    except Exception:
        _LOGGER.exception(
            "Failed PM2.5 aggregate entity ID normalization for HI entry %s",
            entry.entry_id,
        )
        pm25_normalization = {
            "changed": {},
            "blocked": [
                {
                    "reason": "normalization_exception",
                }
            ],
        }
    else:
        changed_pm25_entity_ids = pm25_normalization.get("changed", {})
        blocked_pm25_entity_ids = pm25_normalization.get("blocked", [])
        if changed_pm25_entity_ids:
            _LOGGER.info(
                "Normalized HI PM2.5 aggregate entity IDs for entry %s: %s",
                entry.entry_id,
                sorted(changed_pm25_entity_ids.values()),
            )
        if blocked_pm25_entity_ids:
            _LOGGER.warning(
                "HI PM2.5 aggregate entity ID normalization has blocked conflicts for entry %s: %s",
                entry.entry_id,
                blocked_pm25_entity_ids,
            )
    entry_data["pm25_entity_id_normalization"] = pm25_normalization

    # Older supported HA versions keep reset platforms in the public registry.
    # Retain the objects so rollback can distinguish this attempt from old ones.
    entry_data["setup_platforms_before"] = tuple(async_get_platforms(hass, DOMAIN))

    forwards = tuple(
        asyncio.create_task(
            hass.config_entries.async_forward_entry_setups(entry, (platform,)),
            name=f"hi-entry-platform-setup-{platform}",
        )
        for platform in _PLATFORMS
    )

    def forward_finished(platform: str, done: asyncio.Task) -> None:
        if done.cancelled():
            _LOGGER.warning("HI %s platform setup cancelled; retaining platform custody", platform)
        elif (error := done.exception()) is not None:
            _LOGGER.error(
                "HI %s platform setup failed; continuing rollback", platform,
                exc_info=(type(error), error, error.__traceback__),
            )

    for platform, child in zip(_PLATFORMS, forwards):
        child.add_done_callback(lambda done, platform=platform: forward_finished(platform, done))

    async def forward_platforms() -> list:
        # Retain every sibling through settlement, including cancelled children.
        # Report failures separately so a stalled sibling cannot delay rollback.
        return await asyncio.gather(*forwards, return_exceptions=True)

    forward = asyncio.create_task(
        forward_platforms(),
        name="hi-entry-platform-setup",
    )
    entry_data["setup_forward_task"] = forward
    # wait() observes without cancelling children if this setup caller is cancelled.
    # HA can shield platform setup; rollback must still await the retained gather.
    pending = set(forwards)
    while pending:
        done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
        for child in forwards:
            if child in done:
                child.result()
    await asyncio.shield(forward)
    await async_update_humidity_drift_repair_issue(hass)
    async_setup_co_unit_repair(hass, entry, effective_config)
    await async_setup_automations(hass, entry)

    # Optional static presentation resource; it has no authority over the engine.
    observation_settings = effective_config.get("output_observation", {})
    if isinstance(observation_settings, dict) and observation_settings.get("enabled") is True:
        try:
            from .adaptive_output.frontend import async_register_frontend

            await async_register_frontend(hass)
        except Exception:
            _LOGGER.exception("Output-status resource unavailable; native card export remains available")

    # Prepare UI card YAML for this entry using entity mapping.
    try:
        mapping = await async_build_entity_mapping(hass, entry.entry_id)
        cards = await async_register_cards(hass, entry.entry_id, mapping=mapping)
    except Exception:
        _LOGGER.exception("Failed to build UI mapping/cards for entry %s", entry.entry_id)
        mapping = {}
        cards = {}
    hass.data[DOMAIN][entry.entry_id]["cards"] = cards
    hass.data[DOMAIN][entry.entry_id]["entity_map"] = mapping
    _async_register_startup_ui_refresh(hass, entry)

    await _async_install_selected_ui(hass, entry)
    await _async_configure_mcp(hass, entry, hass.data[DOMAIN][entry.entry_id])
    await _async_configure_household(hass, entry, hass.data[DOMAIN][entry.entry_id])
    await _async_configure_assist(hass, entry, hass.data[DOMAIN][entry.entry_id])
    _LOGGER.info("Humidity Intelligence v2 entry %s set up", entry.entry_id)
    return True


async def _async_install_selected_ui(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> None:
    """Complete the persisted first-run UI choice without blocking backend setup."""
    ui_layouts = entry.data.get("ui_layouts") or []
    if not ui_layouts or entry.data.get("ui_install_done"):
        return

    written_cards = []
    card_export_error = None
    multi_entry_export = False
    try:
        all_entries = hass.config_entries.async_entries(DOMAIN)
        multi_entry_export = len(all_entries) > 1
        export_entry_id = None if multi_entry_export else entry.entry_id
        written_cards = await async_export_cards_to_owned_ui(
            hass,
            export_entry_id,
            None,
            layout=None,
        )
    except Exception as err:
        card_export_error = err
        _LOGGER.exception(
            "First-run generated card export failed for HI entry %s",
            entry.entry_id,
        )
    legacy_dashboard_selection = "create_dashboard" in ui_layouts
    if legacy_dashboard_selection:
        _LOGGER.info(
            "Ignoring legacy create_dashboard UI selection for HI entry %s; "
            "Manual-card exports remain available",
            entry.entry_id,
        )
    if card_export_error is not None:
        card_title = "Humidity Intelligence UI Card Export Incomplete"
        card_message = (
            "Generated cards could not be written to "
            "/config/humidity_intelligence/ui/. HI backend setup remains available. "
            "Retry humidity_intelligence.dump_cards from an authenticated admin UI "
            "or API session and check the Home Assistant log."
        )
    elif written_cards:
        card_title = "Humidity Intelligence UI Cards"
        card_message = (
            "Manual-card YAML written:\n"
            + "\n".join(written_cards)
            + "\n\nOpen the required file in File Editor and copy the complete YAML. "
            "For a new dashboard, create it through Home Assistant, open Edit "
            "dashboard, choose Add card -> Manual, and paste the YAML. For an "
            "existing HI Manual card, edit that card and replace its complete YAML. "
            "HI does not create or replace dashboards automatically. These exports "
            "are card fragments; do not copy them to /config/dashboards/."
            "\n\nSince v2.0.9, generated card files live under "
            "/config/humidity_intelligence/ui/. Older generated card files in the "
            "/config root are retained but are no longer refreshed. Use only the "
            "exact paths above."
        )
        if multi_entry_export:
            card_message += (
                "\n\nThis is a multi-entry installation. Use only the exact "
                "entry-qualified paths above. Any earlier unqualified owned UI "
                "exports are retained but are no longer refreshed."
            )
    else:
        card_title = "Humidity Intelligence UI Cards"
        card_message = "No generated cards were available to export."
    await hass.services.async_call(
        "persistent_notification",
        "create",
        {
            "title": card_title,
            "message": card_message,
        },
        blocking=False,
    )
    data = dict(entry.data)
    data["ui_install_done"] = True
    hass.config_entries.async_update_entry(entry, data=data)


async def async_unload_entry(
    hass: HomeAssistant, entry: ConfigEntry, *, _setup_rollback: bool = False,
) -> bool:
    """Drain runtime within 30 seconds, retaining custody if unload cannot finish.

    Timeout never cancels the retained drain or releases its light locks. Failed
    or interrupted unload leaves the entry stopped and requires a HA restart;
    late cleanup does not perform platform teardown or claim successful unload.
    Platform teardown is a subsequent HA operation, outside the drain deadline.
    """
    lifecycle = lifecycle_for(hass)
    data = hass.data.setdefault(DOMAIN, {}).setdefault(entry.entry_id, {})
    if "unload_task" in data or lifecycle.entries.get(entry.entry_id) == "failed":
        _LOGGER.error("HI unload is already pending or failed; retained custody requires a restart")
        return False
    public_drain = lifecycle.begin_close(entry.entry_id)
    _stop_assist(data)
    _stop_household(data)
    _stop_mcp(data)

    async def drain() -> bool:
        forwarding_cancelled = False
        if forward := data.get("setup_forward_task"):
            results = await asyncio.shield(forward)
            # Child cancellation is a settled result, not cancellation of this
            # drain. HA may still have a shielded setup body; drain runtime, but
            # cannot prove platform teardown is safe.
            forwarding_cancelled = any(isinstance(result, asyncio.CancelledError) for result in results)
        drains = [async_unload_automations(hass, entry)]
        if public_drain is not None:
            drains.append(asyncio.shield(public_drain))
        results = await asyncio.gather(*drains, return_exceptions=True)
        for result in results:
            if isinstance(result, BaseException):
                raise RuntimeError("HI runtime cleanup failed") from result
        return not forwarding_cancelled

    task = asyncio.create_task(drain(), name="hi-entry-unload-drain")
    data["unload_task"] = task

    def drain_finished(done: asyncio.Task) -> None:
        error = None if done.cancelled() else done.exception()
        if error is not None:
            _LOGGER.error(
                "HI retained runtime cleanup failed; restart required",
                exc_info=(type(error), error, error.__traceback__),
            )

    task.add_done_callback(drain_finished)
    try:
        done, _pending = await asyncio.wait({task}, timeout=_UNLOAD_DRAIN_TIMEOUT_SECONDS)
        if not done:
            lifecycle.fail_close(entry.entry_id)
            _LOGGER.error(
                "HI unload runtime drain timed out after %s seconds. Platforms and runtime "
                "custody are retained; pending device work and restoration may still finish. "
                "Resolve the service fault and restart Home Assistant; reload cannot recover "
                "a failed unload. Physical light restoration is unconfirmed.",
                _UNLOAD_DRAIN_TIMEOUT_SECONDS,
            )
            return False
        if task.cancelled() or task.exception() is not None:
            lifecycle.fail_close(entry.entry_id)
            return False
        if not task.result():
            lifecycle.fail_close(entry.entry_id)
            _LOGGER.error(
                "HI platform forwarding was cancelled; runtime drainage completed but "
                "platform setup completion is unconfirmed. Custody retained; restart required",
            )
            return False
        platforms = _PLATFORMS
        if _setup_rollback:
            # A loaded base component does not prove this entry's platform was
            # initialized. Skip only platforms absent from this setup attempt.
            before = data.get("setup_platforms_before")
            initialized = {
                platform.domain for platform in async_get_platforms(hass, DOMAIN)
                if before is not None
                and all(platform is not previous for previous in before)
                and platform.config_entry is not None
                and platform.config_entry.entry_id == entry.entry_id
            }
            platforms = tuple(platform for platform in _PLATFORMS if platform in initialized)
        if not await hass.config_entries.async_unload_platforms(entry, platforms):
            lifecycle.fail_close(entry.entry_id)
            _LOGGER.error("HI platform unload failed; stopped runtime retained, restart required")
            return False
        await _async_finish_unload(hass, entry, data)
    except BaseException:
        lifecycle.fail_close(entry.entry_id)
        _LOGGER.exception("HI unload interrupted; runtime custody retained, restart required")
        raise
    lifecycle.finish_close(entry.entry_id)
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    await async_unregister_services(hass)
    return True


async def _async_finish_unload(hass: HomeAssistant, entry: ConfigEntry, data: dict) -> None:
    """Remove listeners only after runtime drainage and platform unload succeed."""
    observer = data.pop("output_observer", None)
    if observer is not None and observer.active:
        try:
            await observer.async_stop()
        except Exception:
            _LOGGER.exception("Optional output observer cleanup failed")
    if unsub := data.get("startup_ui_refresh_unsub"):
        unsub()
    data.pop("startup_ui_refresh_scheduled", None)
    task = data.pop("startup_ui_refresh_task", None)
    if isinstance(task, asyncio.Task):
        task.cancel()
    if unsub := data.get("stability_snapshot_unsub"):
        unsub()
    if unsub := data.get("core_unsub"):
        unsub()
    if unsub := data.get("slope_unsub"):
        unsub()


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove config entry data and generated files."""
    cleanup_failures = []
    try:
        await async_remove_protection(hass, entry)
    except Exception as err:
        cleanup_failures.append(f"CO protection record: {type(err).__name__}")
    current_entries = hass.config_entries.async_entries(DOMAIN)
    remaining_entries = [
        item for item in current_entries if item.entry_id != entry.entry_id
    ]
    known_entry_ids = {item.entry_id for item in current_entries}
    known_entry_ids.add(entry.entry_id)
    multiple_installation = len(known_entry_ids) > 1
    filenames = list_owned_ui_filenames(
        [entry],
        multiple_installation=multiple_installation,
        include_unqualified_defaults=not multiple_installation,
    )
    try:
        ui_plans = await hass.async_add_executor_job(
            plan_owned_ui_export_removal,
            hass.config.path(),
            filenames,
        )
    except ReportExportError as err:
        ui_plans = []
        cleanup_failures.append(f"UI cleanup plan: {err}")
        _LOGGER.warning(
            "Unable to plan generated UI cleanup for HI entry %s: %s",
            entry.entry_id,
            err,
        )
    message_lines = [f"/config/{plan.relative_path}" for plan in ui_plans]
    cleanup_message = (
        "Removing generated artifacts:\n" + "\n".join(message_lines)
        if message_lines
        else "No existing generated UI files were found."
    )
    cleanup_message += (
        "\n\nHome Assistant dashboards are user-managed and are not removed by "
        "Humidity Intelligence."
    )
    await hass.services.async_call(
        "persistent_notification",
        "create",
        {
            "title": "Humidity Intelligence Cleanup",
            "message": cleanup_message,
        },
        blocking=False,
    )
    for plan in ui_plans:
        try:
            await hass.async_add_executor_job(
                remove_owned_ui_export,
                hass.config.path(),
                plan,
            )
        except ReportExportError as err:
            cleanup_failures.append(f"/config/{plan.relative_path}: {err}")
            _LOGGER.exception(
                "Unable to remove generated UI export %s during entry removal",
                plan.relative_path,
            )
    remaining_written = []
    if len(remaining_entries) == 1:
        try:
            remaining_written = await async_export_cards_to_owned_ui(
                hass,
                remaining_entries[0].entry_id,
                None,
                layout=None,
                multiple_installation=False,
            )
        except Exception as err:
            cleanup_failures.append(
                "Remaining single-entry card export: " + str(err)
            )
            _LOGGER.exception(
                "Unable to export unqualified generated UI after removing HI entry %s",
                entry.entry_id,
            )
    if remaining_written:
        await hass.services.async_call(
            "persistent_notification",
            "create",
            {
                "title": "Humidity Intelligence UI Cards Updated",
                "message": (
                    "The remaining single entry now uses these generated card paths:\n"
                    + "\n".join(remaining_written)
                ),
            },
            blocking=False,
        )
    if cleanup_failures:
        await hass.services.async_call(
            "persistent_notification",
            "create",
            {
                "title": "Humidity Intelligence Cleanup Incomplete",
                "message": (
                    "Some generated artifacts could not be removed:\n"
                    + "\n".join(cleanup_failures)
                ),
            },
            blocking=False,
        )


async def _async_refresh_and_dump_cards(
    hass: HomeAssistant,
    entry_id: str,
) -> list[str]:
    """Rebuild mapping and rewrite card files for explicit UI export refreshes."""
    await hass.services.async_call(
        DOMAIN,
        "refresh_ui",
        {"entry_id": entry_id},
        blocking=True,
    )
    return await async_export_cards_to_owned_ui(
        hass,
        entry_id,
        None,
        layout=None,
    )


def _async_register_startup_ui_refresh(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Refresh HI UI mapping once Home Assistant has finished startup."""
    if not _entry_auto_refresh_ui_on_startup(entry):
        _LOGGER.debug(
            "HI entry %s startup UI refresh skipped: option disabled.",
            entry.entry_id,
        )
        return

    if _hass_already_started(hass):
        _LOGGER.debug(
            "HI entry %s startup UI refresh skipped: Home Assistant is already running.",
            entry.entry_id,
        )
        return

    data = hass.data.setdefault(DOMAIN, {}).setdefault(entry.entry_id, {})
    if data.get("startup_ui_refresh_unsub") or data.get("startup_ui_refresh_scheduled"):
        _LOGGER.debug(
            "HI entry %s startup UI refresh skipped: listener/task already exists.",
            entry.entry_id,
        )
        return

    @callback
    def _handle_started(_event) -> None:
        data.pop("startup_ui_refresh_unsub", None)
        data["startup_ui_refresh_scheduled"] = True

        async def _run_startup_ui_refresh() -> None:
            try:
                await _async_delayed_startup_ui_refresh(hass, entry.entry_id)
            finally:
                data.pop("startup_ui_refresh_scheduled", None)
                data.pop("startup_ui_refresh_task", None)

        # EVENT_HOMEASSISTANT_STARTED can be fired from outside the event-loop
        # thread during startup; create_task may return None on some HA builds.
        task = hass.create_task(_run_startup_ui_refresh())
        if isinstance(task, asyncio.Task):
            data["startup_ui_refresh_task"] = task
        _LOGGER.debug(
            "HI entry %s startup UI refresh scheduled after Home Assistant started.",
            entry.entry_id,
        )

    data["startup_ui_refresh_unsub"] = hass.bus.async_listen_once(
        EVENT_HOMEASSISTANT_STARTED,
        _handle_started,
    )
    _LOGGER.debug(
        "HI entry %s startup UI refresh listener registered.",
        entry.entry_id,
    )


async def _async_delayed_startup_ui_refresh(hass: HomeAssistant, entry_id: str) -> None:
    """Run the startup UI refresh after a short availability delay."""
    try:
        await asyncio.sleep(STARTUP_UI_REFRESH_DELAY_SECONDS)
        if entry_id not in hass.data.get(DOMAIN, {}):
            _LOGGER.debug(
                "HI entry %s startup UI refresh skipped: integration data is no longer loaded.",
                entry_id,
            )
            return
        if not hass.config_entries.async_get_entry(entry_id):
            _LOGGER.debug(
                "HI entry %s startup UI refresh skipped: config entry is no longer loaded.",
                entry_id,
            )
            return

        await hass.services.async_call(
            DOMAIN,
            SERVICE_REFRESH_UI,
            {"entry_id": entry_id},
            blocking=True,
        )
        _LOGGER.debug("HI entry %s startup UI refresh completed.", entry_id)
    except asyncio.CancelledError:
        _LOGGER.debug("HI entry %s startup UI refresh cancelled.", entry_id)
        raise
    except Exception:
        _LOGGER.exception("HI entry %s startup UI refresh failed.", entry_id)


def _entry_auto_refresh_ui_on_startup(entry: ConfigEntry) -> bool:
    """Resolve startup UI refresh option with a default-on fallback."""
    return bool(
        _effective_entry_config(entry).get(
            CONF_AUTO_REFRESH_UI_ON_STARTUP,
            DEFAULT_AUTO_REFRESH_UI_ON_STARTUP,
        )
    )


def _hass_already_started(hass: HomeAssistant) -> bool:
    """Return true when setup is running after the startup event has passed."""
    state = getattr(hass, "state", None)
    return state == "running" or getattr(state, "value", None) == "running"


def _effective_entry_config(entry: ConfigEntry) -> dict:
    config = dict(entry.data or {})
    options = dict(entry.options or {})
    config.update(options)
    return config


def _stop_assist(runtime: dict) -> None:
    if api := runtime.pop("assist_api", None):
        api.close()


async def _async_configure_assist(hass, entry, runtime) -> None:
    """Only load conversation dependencies for an explicit Assist grant."""
    agents = entry.options.get(CONF_ASSIST_AGENTS)
    if not isinstance(agents, list):
        _stop_assist(runtime)
        return
    try:
        if api := runtime.get("assist_api"):
            api.refresh()
            return
        module = await hass.async_add_executor_job(import_module, ".assist", __package__)
        if (entry.options.get(CONF_ASSIST_AGENTS) == agents
                and hass.data.get(DOMAIN, {}).get(entry.entry_id) is runtime
                and "assist_api" not in runtime and "unload_task" not in runtime):
            runtime["assist_api"] = module.register(hass, entry)
    except Exception:
        _LOGGER.warning("HI signed-in Assist answers unavailable. Check the API selection.")


def _stop_mcp(runtime: dict) -> None:
    if close := runtime.pop("mcp_close", None):
        close()


def _stop_household(runtime: dict) -> None:
    if host := runtime.pop("household", None):
        host.close()


async def _async_configure_household(hass, entry, runtime) -> None:
    if entry.options.get(CONF_HOUSEHOLD) is not True:
        _stop_household(runtime)
        return
    try:
        if host := runtime.get("household"):
            host.update()
            return
        module = await hass.async_add_executor_job(import_module, ".household", __package__)
        if (entry.options.get(CONF_HOUSEHOLD) is True
                and hass.data.get(DOMAIN, {}).get(entry.entry_id) is runtime
                and "household" not in runtime and "unload_task" not in runtime):
            runtime["household"] = module.HouseholdAnswers(hass, entry)
    except Exception:
        _stop_household(runtime)
        _LOGGER.warning("HI household explanations unavailable")


async def _async_configure_mcp(hass, entry, runtime) -> None:
    """Keep optional explanation discovery independent of engine setup and reload."""
    if entry.options.get(CONF_MCP_READ_ONLY) is not True:
        _stop_mcp(runtime)
        return
    try:
        module = await hass.async_add_executor_job(import_module, ".mcp", __package__)
        if (entry.options.get(CONF_MCP_READ_ONLY) is True
                and hass.data.get(DOMAIN, {}).get(entry.entry_id) is runtime
                and "mcp_close" not in runtime and "unload_task" not in runtime):
            runtime["mcp_close"] = module.register(hass, entry)
    except Exception:
        _LOGGER.warning("HI read-only explanations unavailable. Check API registration and Core compatibility.")


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload entry when options change so runtime lanes immediately honor updates."""
    runtime = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
    previous_cfg = runtime.get("config", {}) or {}
    next_cfg = _effective_entry_config(entry)
    if entry.options.get(CONF_MCP_READ_ONLY) is not True:
        _stop_mcp(runtime)
    if entry.options.get(CONF_HOUSEHOLD) is not True:
        _stop_household(runtime)
    # Two deferred listeners can both see the latest save. Its first listener
    # records the options before yielding to route setup. A duplicate must
    # neither reload control nor reconfigure an already claimed connection.
    if (runtime.get("options") is entry.options and previous_cfg == next_cfg
            and runtime.get("answer_update") is entry.options):
        return
    # Changing answer access must not restart the control engine or collection.
    if (any(previous_cfg.get(key) is not next_cfg.get(key) for key in ANSWER_OPTION_KEYS)
            and {k: v for k, v in previous_cfg.items() if k not in ANSWER_OPTION_KEYS}
            == {k: v for k, v in next_cfg.items() if k not in ANSWER_OPTION_KEYS}):
        runtime["config"] = next_cfg
        runtime["options"] = entry.options
        runtime["answer_update"] = entry.options
        await _async_configure_household(hass, entry, runtime)
        await _async_configure_mcp(hass, entry, runtime)
        await _async_configure_assist(hass, entry, runtime)
        return
    previous_section = previous_cfg.get("ventilation_guidance")
    next_section = next_cfg.get("ventilation_guidance")
    refresh_guidance = runtime.get("ventilation_guidance_evaluated")
    # An airing preference can change twice before either update listener runs.
    if (callable(refresh_guidance) and AIRING_ADVICE_PAUSED in next_cfg and
            {**previous_cfg, AIRING_ADVICE_PAUSED: next_cfg[AIRING_ADVICE_PAUSED]} == next_cfg):
        runtime["config"] = next_cfg
        refresh_guidance()
        return
    if (callable(refresh_guidance) and isinstance(previous_section, dict) and previous_section
            and isinstance(next_section, dict) and next_section and previous_section != next_section):
        # Advisory timing and display preferences belong to the observer.
        updated = previous_section.copy()
        for key in ("system_effort_views", "use_ha_report_times"):
            updated.pop(key, None)
            if key in next_section:
                updated[key] = next_section[key]
        if {**previous_cfg, "ventilation_guidance": updated} == next_cfg:
            runtime["config"] = next_cfg
            refresh_guidance()
            return
    prev_alert_only = bool(previous_cfg.get("alert_only_mode", _entry_alert_only_mode(entry)))
    prev_output_details = bool(
        previous_cfg.get(
            CONF_SHOW_OUTPUT_ENTITY_DETAILS,
            _entry_show_output_entity_details(entry),
        )
    )
    def observation_presentation(config):
        settings = config.get("output_observation", {})
        if not isinstance(settings, dict):
            return (False, "native")
        return (settings.get("enabled") is True, settings.get("presentation", "native"))

    previous_observation = observation_presentation(previous_cfg)
    next_observation = observation_presentation({**entry.data, **entry.options})
    previous_guidance = bool(previous_cfg.get("ventilation_guidance"))
    next_guidance = bool(next_section)
    next_alert_only = _entry_alert_only_mode(entry)
    next_output_details = _entry_show_output_entity_details(entry)
    try:
        reloaded = await hass.config_entries.async_reload(entry.entry_id)
    except Exception:
        _LOGGER.exception("HI entry %s failed to reload after an options update", entry.entry_id)
        reloaded = False
    if not reloaded:
        _LOGGER.error("HI entry %s options were saved but reload did not complete", entry.entry_id)
        await hass.services.async_call(
            "persistent_notification",
            "create",
            {
                "title": "Humidity Intelligence Options Update Incomplete",
                "message": (
                    "Your options were saved, but Humidity Intelligence could not reload. "
                    "The new settings are not confirmed active. HI skipped the requested card refresh. "
                    "Check the Home Assistant log, resolve the reported fault, then restart "
                    "Home Assistant. After HI loads successfully, regenerate the cards if needed."
                ),
            },
            blocking=False,
        )
        return
    ui_visibility_changed = (
        prev_alert_only != next_alert_only
        or prev_output_details != next_output_details
        or previous_observation != next_observation
        or previous_guidance != next_guidance
    )
    if not ui_visibility_changed:
        return

    _LOGGER.info(
        "HI entry %s UI visibility changed; regenerating UI card exports.",
        entry.entry_id,
    )
    changed = []
    if prev_alert_only != next_alert_only:
        changed.append("alert-only mode")
    if prev_output_details != next_output_details:
        changed.append("generated-card output details")
    if previous_guidance != next_guidance:
        changed.append("ventilation guidance")
    if previous_observation != next_observation:
        changed.append("output observation presentation")
    try:
        written = await _async_refresh_and_dump_cards(hass, entry.entry_id)
    except Exception as err:
        _LOGGER.exception(
            "Failed UI refresh/export after options update for HI entry %s",
            entry.entry_id,
        )
        await hass.services.async_call(
            "persistent_notification",
            "create",
            {
                "title": "Humidity Intelligence UI Update Incomplete",
                "message": (
                    f"{', '.join(changed).title()} changed, but generated card "
                    "export did not complete. No success path is being reported. "
                    f"Check the Home Assistant log and retry dump_cards: {err}"
                ),
            },
            blocking=False,
        )
        return
    await hass.services.async_call(
        "persistent_notification",
        "create",
        {
            "title": "Humidity Intelligence UI Updated",
            "message": (
                f"{', '.join(changed).title()} changed. Updated card files:\n"
                + ("\n".join(written) if written else "No card files were generated.")
                + "\n\n"
                "Re-copy/paste the layout YAML into your Manual card to apply UI visibility changes. "
                "Use only the exact paths above; legacy generated card files in "
                "the /config root are no longer refreshed."
            ),
        },
        blocking=False,
    )


def _entry_alert_only_mode(entry: ConfigEntry) -> bool:
    options = getattr(entry, "options", None) or {}
    if "alert_only_mode" in options:
        return bool(options.get("alert_only_mode"))
    data = getattr(entry, "data", None) or {}
    return bool(data.get("alert_only_mode", False))


def _entry_show_output_entity_details(entry: ConfigEntry) -> bool:
    options = getattr(entry, "options", None) or {}
    if CONF_SHOW_OUTPUT_ENTITY_DETAILS in options:
        return bool(options.get(CONF_SHOW_OUTPUT_ENTITY_DETAILS))
    data = getattr(entry, "data", None) or {}
    if CONF_SHOW_OUTPUT_ENTITY_DETAILS in data:
        return bool(data.get(CONF_SHOW_OUTPUT_ENTITY_DETAILS))
    return DEFAULT_SHOW_OUTPUT_ENTITY_DETAILS
