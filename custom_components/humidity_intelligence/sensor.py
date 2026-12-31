"""Sensor platform for Humidity Intelligence."""

from __future__ import annotations

import logging
import hashlib
import json
from datetime import datetime, timedelta, timezone
from functools import partial
from math import ceil
from typing import Callable

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import (
    async_track_point_in_utc_time,
    async_track_state_change_event,
)
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .helpers.drift_repairs import async_update_humidity_drift_repair_issue
from .helpers.level_labels import resolve_level_label_details
from .helpers.air_quality import capture_configured_aq_evidence
from .helpers.score_reading import prepare_reading
from .helpers.stability import (
    publish_stability_score,
    SNAPSHOT_LATE_GRACE_SECONDS,
    StabilitySnapshotRing,
    bucket_start_for,
    capture_stability_snapshot,
    crossed_bucket_count,
    next_bucket_boundary_after,
    record_stability_score_movement,
    record_stability_bucket_outcome,
    stability_diagnostics_payload,
    stability_snapshot_invalid_reasons,
)
from .helpers.zone_validation import (
    detect_zone_mapping_duplicates,
    summarize_zone_mapping_duplicate_count_warning,
)
from .services import _build_diagnostics_summary
from .sensors.core import entry_entities
from .sensors.slope import build_slope_entities
from homeassistant.helpers.device_registry import DeviceInfo

_LOGGER = logging.getLogger(__name__)


TIMER_KEYS = [
    "air_aq_upstairs_run",
    "air_aq_downstairs_run",
    "air_bathroom_min_run",
    "air_cooking_min_run",
    "air_control_pause",
]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    alert_only_mode = bool(_entry_section(entry, "alert_only_mode", False))
    sensors, binary_sensors, sources = entry_entities(hass, entry)
    runtime_data = hass.data[DOMAIN][entry.entry_id]
    slope_sensors, slope_sources, slope_map = build_slope_entities(hass, entry)
    diagnostics = HIDiagnosticsSensor(hass, entry.entry_id)
    timer_sensors = [] if alert_only_mode else [HITimerSensor(entry.entry_id, key) for key in TIMER_KEYS]
    if alert_only_mode:
        _LOGGER.info(
            "HI entry %s sensor platform running in alert-only mode; timer control entities are suppressed.",
            entry.entry_id,
        )
    async_add_entities(sensors + slope_sensors + timer_sensors + [diagnostics], update_before_add=True)
    await async_update_humidity_drift_repair_issue(hass)

    runtime_data["slope_map"] = slope_map
    runtime_data["hi_timers"] = {t._key: t for t in timer_sensors}
    runtime_data.setdefault("stability_snapshot_ring", StabilitySnapshotRing())
    runtime_data["stability_failed_buckets"] = set()
    sampling = runtime_data["stability_sampling"] = {
        "scheduler_active": True,
        "last_capture_status": "pending",
        "last_bucket_start_utc": None,
        "missed_buckets_since_setup": 0,
        "last_invalid_reasons": [],
    }

    stopped = False

    def _active() -> bool:
        return (
            not stopped
            and "unload_task" not in runtime_data
            and hass.data.get(DOMAIN, {}).get(entry.entry_id) is runtime_data
        )

    async def _handle_change(event) -> None:
        if not _active():
            return
        for sensor in (*sensors, *binary_sensors):
            sensor.async_refresh()
        # Scoring also runs when the Diagnostics entity is disabled.
        _refresh_stability_aq(hass, runtime_data)
        publish_stability_score(runtime_data, observed_at=_utc_now())
        diagnostics.async_refresh()
        await async_update_humidity_drift_repair_issue(hass)

    unsubscribe = None

    def _arm_stability_bucket(scheduled_at: datetime) -> None:
        nonlocal unsubscribe
        if stopped:
            return
        unsubscribe = async_track_point_in_utc_time(
            hass,
            _capture_stability_bucket,
            scheduled_at,
        )

    @callback
    def _capture_stability_bucket(scheduled_at: datetime) -> None:
        nonlocal unsubscribe
        unsubscribe = None
        if not _active():
            return
        scheduled_at = (
            scheduled_at.replace(tzinfo=timezone.utc)
            if scheduled_at.tzinfo is None
            else scheduled_at.astimezone(timezone.utc)
        )
        observed_at = _utc_now()
        observed_at = (
            observed_at.replace(tzinfo=timezone.utc)
            if observed_at.tzinfo is None
            else observed_at.astimezone(timezone.utc)
        )
        sampling["last_bucket_start_utc"] = scheduled_at.isoformat()
        lateness = (observed_at - scheduled_at).total_seconds()
        capture_failed = False
        try:
            if lateness < 0 or lateness > SNAPSHOT_LATE_GRACE_SECONDS:
                sampling["last_capture_status"] = "late_skipped"
                sampling["missed_buckets_since_setup"] += crossed_bucket_count(
                    scheduled_at,
                    observed_at,
                )
                sampling["last_invalid_reasons"] = []
                runtime_data["stability_snapshot_ring"].prune(observed_at)
                return
            _refresh_stability_aq(hass, runtime_data)
            snapshot = capture_stability_snapshot(
                hass,
                entry,
                runtime_data,
                observed_at=observed_at,
            )
            if snapshot is None:
                sampling["last_capture_status"] = "incomplete"
                sampling["missed_buckets_since_setup"] += 1
                sampling["last_invalid_reasons"] = []
                runtime_data["stability_snapshot_ring"].prune(observed_at)
                return
            invalid_reasons = stability_snapshot_invalid_reasons(snapshot)
            stored = runtime_data["stability_snapshot_ring"].add(snapshot)
            sampling["last_capture_status"] = (
                "captured" if stored else "incomplete"
            )
            sampling["last_invalid_reasons"] = invalid_reasons
            if not stored:
                sampling["missed_buckets_since_setup"] += 1
        except Exception:
            capture_failed = True
            sampling["last_capture_status"] = "incomplete"
            sampling["missed_buckets_since_setup"] += 1
            sampling["last_invalid_reasons"] = []
            raise
        finally:
            try:
                record_stability_bucket_outcome(
                    runtime_data, scheduled_at, observed_at,
                    successful=sampling["last_capture_status"] == "captured",
                    missed_range=sampling["last_capture_status"] == "late_skipped",
                )
            except Exception:
                _LOGGER.exception("Unable to record Stability collection history")
            if lateness >= 0:
                try:
                    if sampling["last_capture_status"] == "late_skipped":
                        # A missed history sample is not proof that live inputs failed.
                        _refresh_stability_aq(hass, runtime_data)
                        publish_stability_score(runtime_data, observed_at=observed_at,
                            sample_history=True, history_available=False)
                    else:
                        record_stability_score_movement(
                            runtime_data, observed_at=observed_at,
                            capture_available=not capture_failed and sampling["last_capture_status"] == "captured",
                        )
                    diagnostics.async_refresh()
                except Exception:
                    _LOGGER.exception(
                        "Unable to record Stability Score movement for HI entry %s",
                        entry.entry_id,
                    )
            if _active():
                _arm_stability_bucket(next_bucket_boundary_after(observed_at))

    all_sources = list(set(sources + slope_sources))
    unsub = async_track_state_change_event(hass, all_sources, _handle_change)
    runtime_data["core_unsub"] = unsub
    _arm_stability_bucket(next_bucket_boundary_after(_utc_now()))

    def _stop_stability_scheduler() -> None:
        nonlocal stopped, unsubscribe
        if stopped:
            return
        stopped = True
        sampling["scheduler_active"] = False
        if unsubscribe is not None:
            unsubscribe()
            unsubscribe = None

    runtime_data["stability_snapshot_unsub"] = _stop_stability_scheduler
    entry.async_on_unload(_stop_stability_scheduler)

    guidance_section = _entry_section(entry, "ventilation_guidance", None)
    if guidance_section is not None:
        try:
            from .outdoor.sensor import setup_guidance

            setup_guidance(hass, entry, async_add_entities, guidance_section)
        except Exception:
            _LOGGER.exception("Optional ventilation guidance setup failed")

    index_section = _entry_section(entry, "voc_index_sources", None)
    if index_section is not None:
        try:
            from .sensors.voc_index import async_setup_index_sensor

            async_setup_index_sensor(hass, entry, async_add_entities, index_section)
        except Exception:
            _LOGGER.exception("Optional VOC index display setup failed; core sensors remain available")

    # Observation is optional and cannot prevent existing sensors or control setup.
    observation_settings = _entry_section(entry, "output_observation", {})
    if isinstance(observation_settings, dict) and observation_settings.get("enabled") is True:
        try:
            from .adaptive_output.sensor import async_setup_observation

            await async_setup_observation(hass, entry, async_add_entities)
        except Exception:
            _LOGGER.exception("Optional output-status setup failed; existing HI sensors remain available")


def _refresh_stability_aq(hass, runtime_data: dict) -> None:
    """Capture score-specific evidence without changing engine AQ configuration."""
    config = dict(runtime_data.get("config") or {})
    config.update(dict(runtime_data.get("options") or {}))
    policy = {
        "aq": {str(level): {key: value.get(key) for key in ("enabled", "triggers", "thresholds")}
            for level, value in (config.get("aq", {}) or {}).items() if isinstance(value, dict)},
        "telemetry": [{key: item.get(key) for key in ("entity_id", "sensor_type", "level")}
            for item in config.get("telemetry", []) or [] if isinstance(item, dict)
            and item.get("sensor_type") in {"co2", "pm25", "voc", "iaq", "co"}],
    }
    fingerprint = hashlib.sha256(json.dumps(policy, sort_keys=True, default=str).encode()).hexdigest()
    previous = runtime_data.get("stability_source_fingerprint")
    if previous is not None and previous != fingerprint:
        runtime_data["stability_snapshot_ring"] = StabilitySnapshotRing()
        runtime_data["stability_failed_buckets"] = set()
        for key in ("stability_published", "stability_aq_adjustment", "stability_score_movement", "stability_score_history", "stability_movement_observations"):
            runtime_data.pop(key, None)
    runtime_data["stability_source_fingerprint"] = fingerprint
    runtime_data["stability_selected_aq"] = capture_configured_aq_evidence(hass, config, stability_selection=True)


# Reserve 2 KiB of Recorder's 16 KiB limit for HA's entity attributes.
_DIAGNOSTICS_HISTORY_BUDGET = 14 * 1024
_DIAGNOSTICS_LIVE_ONLY = frozenset({"config", "current_air_sources", "slope_map", "unresolved_placeholders",
                                    "stability_score", "Stability Score", "diagnostics_detail"})


def _fit_diagnostics_history(attributes: dict) -> None:
    """Keep history useful if a large installation outgrows the compact summary."""
    def size(value: dict) -> int:
        return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())

    recorded = {k: v for k, v in attributes.items() if k not in _DIAGNOSTICS_LIVE_ONLY}
    if size(recorded) <= _DIAGNOSTICS_HISTORY_BUDGET:
        return

    summary = recorded["diagnostics_summary"]
    retained = {"additional_live_details": True}
    recorded["diagnostics_summary"] = retained
    remaining = _DIAGNOSTICS_HISTORY_BUDGET - size(recorded)
    details = {}
    # Keep whole sections. Prefer the history that explains a control decision to
    # inventories that can be inspected on the current entity or in a support dump.
    priority = ("runtime_control", "target_profile", "voc_index_sources", "aq_inputs",
                "stability_score", "active_alert_resolution", "unavailable_or_unknown_entities_count")
    mappings = ("zone_mappings", "alert_mappings", "visual_alerts")
    other = [key for key in summary if key not in priority and key not in mappings]
    for key in (*priority, *other, *mappings):
        value = summary[key]
        # A new member replaces the enclosing braces of {key:value} with one comma.
        cost = size({key: value}) - 1
        if cost <= remaining:
            retained[key] = value
            remaining -= cost
        else:
            details[key] = value
    attributes["diagnostics_summary"] = retained
    attributes["diagnostics_detail"] = details


class HIDiagnosticsSensor(SensorEntity):
    """Expose configuration and entity mapping diagnostics."""
    _attr_should_poll = True
    # The cards read these live inventories. History uses the compact summary and counts.
    _unrecorded_attributes = _DIAGNOSTICS_LIVE_ONLY

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self._attr_extra_state_attributes = {}
        self._attached = False
        self._air_keys: dict[str, tuple[str, ...]] | None = None
        self._attr_name = "HI Diagnostics"
        self._attr_unique_id = f"hi_{entry_id}_diagnostics"
        self._attr_icon = "mdi:clipboard-text"
        self._attr_native_value = "ok"

    async def async_added_to_hass(self) -> None:
        """Refresh display bindings on registry changes, independently of scoring."""
        await super().async_added_to_hass()
        # Renaming Diagnostics can re-add the same object. Only a new platform
        # instance should adopt saved Options after a successful reload.
        if self._air_keys is None:
            from .ui.register import air_source_keys

            entry = self.hass.config_entries.async_get_entry(self.entry_id)
            if entry is None:
                return
            self._air_keys = air_source_keys(entry)
        self.async_on_remove(self.hass.bus.async_listen(
            er.EVENT_ENTITY_REGISTRY_UPDATED, self._air_registry_changed
        ))
        self._refresh_air_sources()
        self.async_on_remove(self._detach)
        self._attached = True

    def _detach(self) -> None:
        self._attached = False

    @callback
    def async_refresh(self) -> None:
        """Publish after scoring, only while HA owns this entity."""
        if self._attached and self.enabled:
            self.update(publish=False)
            self.async_write_ha_state()

    @callback
    def _air_registry_changed(self, event) -> None:
        if not self._attached or not self.enabled:
            return
        entity_id = event.data.get("entity_id", "")
        if not entity_id.startswith(("sensor.", "switch.")):
            return
        previous = (self._attr_extra_state_attributes or {}).get("current_air_sources", {})
        old_id = event.data.get("old_entity_id", entity_id)
        if (old_id not in (previous.get("context"), previous.get("co"))
                and old_id not in previous.get("alerts", ())
                and old_id not in previous.get("deltas", ())):
            record = er.async_get(self.hass).async_get(entity_id)
            if not record or record.config_entry_id != self.entry_id:
                return
        if self._refresh_air_sources():
            self.async_write_ha_state()

    def _refresh_air_sources(self) -> bool:
        from .ui.register import current_air_sources

        if self._air_keys is None:
            return False
        sources = current_air_sources(er.async_get(self.hass), self.entry_id, self._air_keys)
        attrs = self._attr_extra_state_attributes or {}
        if sources == attrs.get("current_air_sources"):
            return False
        self._attr_extra_state_attributes = {**attrs, "current_air_sources": sources}
        return True

    async def async_update(self) -> None:
        """Keep polling publication on the loop with scheduled Stability updates."""
        self.update()

    def update(self, *, publish: bool = True) -> None:
        data = self.hass.data.get(DOMAIN, {}).get(self.entry_id, {})
        if publish:
            _refresh_stability_aq(self.hass, data)
            publish_stability_score(data, observed_at=_utc_now())
        config = data.get("config", {})
        options = data.get("options", {}) if isinstance(data.get("options", {}), dict) else {}
        telemetry = config.get("telemetry", []) if isinstance(config, dict) else []
        zones = config.get("zones", {}) if isinstance(config, dict) else {}
        cards = data.get("cards") or {}
        entity_map = data.get("entity_map") or {}
        alert_telemetry = data.get("alert_telemetry") or []
        unresolved = data.get("unresolved_placeholders") or []
        unresolved_by_card = data.get("unresolved_placeholders_by_card") or {}
        duplicates = detect_zone_mapping_duplicates(telemetry, zones if isinstance(zones, dict) else {})
        duplicate_summary = summarize_zone_mapping_duplicate_count_warning(duplicates)
        self._attr_native_value = "warning" if duplicates else "ok"
        summary = _build_diagnostics_summary(
            self.hass,
            config if isinstance(config, dict) else {},
            options,
            entity_map,
            data,
        )
        compact_summary = _compact_diagnostics_summary(summary)
        previous_attributes = getattr(self, "_attr_extra_state_attributes", None) or {}
        previous_score = previous_attributes.get("diagnostics_summary", {}).get("stability_score")
        if previous_score is None:
            previous_score = previous_attributes.get("diagnostics_detail", {}).get("stability_score", {})
        compact_score = compact_summary.get("stability_score", {})
        previous_movement = previous_score.get("movement", {})
        current_movement = compact_score.get("movement", {})
        if (
            isinstance(previous_movement, dict) and isinstance(current_movement, dict)
            and previous_movement.get("direction") == current_movement.get("direction") == "steady"
            and previous_movement.get("current_display_score") == current_movement.get("current_display_score")
            and previous_movement.get("end_position_degrees") == current_movement.get("end_position_degrees")
            and previous_movement.get("color_token") == current_movement.get("color_token")
            and all(previous_movement.get(key) == current_movement.get(key) for key in (
                "comparison_basis", "reference_at", "reference_display_score",
                "recent_delta_points", "reference_advanced",
            ))
        ):
            # Keep the recorded steady comparison stable; the live attribute retains
            # each fresh publication and its precise observation timestamps.
            compact_score["movement"] = dict(previous_movement)
        self._attr_extra_state_attributes = {
            "update_observation": _sanitize_json(summary.get("update_observation", {})),
            "Stability Score": _readable_stability_score(summary.get("stability_score")),
            "stability_score": _sanitize_json(summary.get("stability_score", {})),
            "diagnostics_summary": _sanitize_json(compact_summary),
            "config": _sanitize_json(_compact_ui_config(config, options)),
            "slope_map": _sanitize_json(data.get("slope_map") or {}),
            "cards": list(cards.keys()),
            # Describes successfully generated compatible UI revisions only;
            # exporting a file does not verify any saved or rendered dashboard.
            "ui_revision": _sanitize_json(data.get("ui_revision") or {}),
            "unresolved_placeholders_count": len(unresolved),
            "unresolved_placeholders": _sanitize_json(unresolved[:20]),
            "unresolved_placeholders_by_card_count": len(unresolved_by_card),
            "zone_mapping_duplicate_summary": duplicate_summary,
            "zone_mapping_duplicate_count": len(duplicates),
            "counts": {
                "telemetry": len(telemetry),
                "mapped_entities": len([v for v in entity_map.values() if v]),
                "card_templates": len(cards.keys()),
                "unresolved_placeholders": len(unresolved),
                "active_alerts": len(alert_telemetry),
            },
            "full_diagnostics": "Use service humidity_intelligence.dump_diagnostics for full config, options, entity map, and state export.",
        }
        if "current_air_sources" in previous_attributes:
            self._attr_extra_state_attributes["current_air_sources"] = previous_attributes["current_air_sources"]
        _fit_diagnostics_history(self._attr_extra_state_attributes)


def _readable_stability_score(score) -> str:
    """Expose backend explanations in the tablet-accessible entity details."""
    score = score if isinstance(score, dict) else {}
    presentation = score.get("presentation")
    presentation = presentation if isinstance(presentation, dict) else {}
    reading = score.get("reading")
    if isinstance(reading, dict):
        try:
            expected = prepare_reading(score)
            headline = reading["headline"]
            if (not expected or any(reading.get(k) != v for k, v in expected.items())
                    or not isinstance(headline, str) or expected["warning"] not in headline):
                reading = {}
        except (KeyError, ValueError, TypeError, AttributeError):
            reading = {}
    else:
        reading = {}
    detail = reading.get("headline") or presentation.get("detail_text") or score.get("message")
    lines = [detail if isinstance(detail, str) and detail.strip() else "Stability Score unavailable."]
    window = score.get("window")
    window = window if isinstance(window, dict) else {}
    valid = window.get("valid_samples")
    minimum = window.get("minimum_valid_samples")
    if presentation.get("state_code") == "collecting":
        if type(valid) is int and valid >= 0 and type(minimum) is int and minimum > 0:
            lines.append(f"Baseline progress: {valid} of {minimum} valid samples.")
        else:
            lines.append("Baseline progress unavailable.")
    expected = window.get("expected_samples")
    hours = window.get("duration_hours")
    if all(type(value) is int for value in (valid, expected, hours)) and 0 <= valid <= expected and expected > 0 and hours > 0:
        lines.append(f"Window: {valid}/{expected} valid snapshots over {hours} hours.")
    else:
        lines.append("Window coverage unavailable.")
    sampling = score.get("sampling")
    sampling = sampling if isinstance(sampling, dict) else {}
    history = sampling.get("failure_history")
    history = history if isinstance(history, dict) else {}
    failed = history.get("failed_bucket_count")
    if history.get("status") == "available" and type(failed) is int and 0 <= failed <= 432:
        lines.append(f"Unsuccessful collections: {failed} scheduled buckets in the current 72-hour window.")
    else:
        lines.append("Collection failure history unavailable.")
    movement = score.get("movement")
    movement = movement if isinstance(movement, dict) else {}
    movement_detail = (reading.get("opened", "Comparison unavailable.") if "reading" in score
                       else movement.get("detail_text"))
    if isinstance(movement_detail, str) and movement_detail.strip():
        lines.append(movement_detail)
    return "\n\n".join(lines)


def _compact_stability_score(score: dict) -> dict:
    """Keep Stability Score diagnostics compact and read-only."""
    if not isinstance(score, dict):
        return {}
    return {
        "schema": score.get("schema"),
        "formula_version": score.get("formula_version"),
        "availability": score.get("availability"),
        "message": score.get("message"),
        "score_basis": score.get("score_basis"),
        "environmental_evidence": score.get("environmental_evidence"),
        "live_truth": score.get("live_truth", {}),
        "window": score.get("window", {}),
        "score": score.get("score", {}),
        "subscores": score.get("subscores", {}),
        "caps": score.get("caps", {}),
        "component_coverage": score.get("component_coverage", {}),
        "penalties": score.get("penalties", {}),
        "presentation": score.get("presentation", {}),
        "movement": score.get("movement", {}),
        "snapshot": score.get("snapshot", {}),
        "sampling": score.get("sampling", {}),
        "control_contract": score.get("control_contract", {}),
    }


class HITimerSensor(SensorEntity):
    """Lightweight timer sensor with remaining attribute."""

    def __init__(self, entry_id: str, key: str) -> None:
        self._entry_id = entry_id
        self._key = key
        self._end: datetime | None = None
        self._cancel_scheduled_update: Callable[[], None] | None = None
        self._generation = 0
        self._removed = False
        self._attr_name = f"HI {key.replace('_', ' ').title()}"
        self._attr_unique_id = f"hi_{entry_id}_timer_{key}"
        self._attr_icon = "mdi:timer-outline"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, "hi")},
            name="Humidity Intelligence",
            manufacturer="Humidity Intelligence",
        )

    @property
    def should_poll(self) -> bool:
        return False

    @property
    def native_value(self) -> str:
        return "active" if self._end and dt_util.utcnow() < self._end else "idle"

    @property
    def extra_state_attributes(self) -> dict:
        return {"remaining": self._remaining_str()}

    def _remaining_str(self) -> str:
        if not self._end:
            return "00:00:00"
        remaining = max(self._end - dt_util.utcnow(), timedelta(0))
        total = ceil(remaining.total_seconds())
        hours = total // 3600
        minutes = (total % 3600) // 60
        seconds = total % 60
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    async def async_start(self, duration: timedelta) -> None:
        self._invalidate_schedule()
        if self._removed:
            return
        now = dt_util.utcnow()
        self._end = now + max(duration, timedelta(0))
        if self._end <= now:
            self._end = None
        self.async_write_ha_state()
        if self._end:
            self._schedule_update(now, self._generation)

    async def async_cancel(self) -> None:
        self._invalidate_schedule()
        self._end = None
        if not self._removed:
            self.async_write_ha_state()

    async def async_will_remove_from_hass(self) -> None:
        self._handle_remove()

    def _handle_remove(self) -> None:
        self._removed = True
        self._invalidate_schedule()
        self._end = None

    def _invalidate_schedule(self) -> None:
        self._generation += 1
        if self._cancel_scheduled_update:
            self._cancel_scheduled_update()
            self._cancel_scheduled_update = None

    def _schedule_update(self, now: datetime, generation: int) -> None:
        if self._removed or self._end is None or generation != self._generation:
            return
        next_update = min(self._end, now + timedelta(seconds=60))
        self._cancel_scheduled_update = async_track_point_in_utc_time(
            self.hass,
            partial(self._handle_scheduled_update, generation=generation),
            next_update,
        )

    @callback
    def _handle_scheduled_update(
        self, _scheduled_now: datetime, generation: int
    ) -> None:
        if self._removed or self._end is None or generation != self._generation:
            return
        self._cancel_scheduled_update = None
        now = dt_util.utcnow()
        if now >= self._end:
            self._end = None
            self._generation += 1
            self.async_write_ha_state()
            return
        self.async_write_ha_state()
        self._schedule_update(now, generation)


def _sanitize_json(value):
    if isinstance(value, dict):
        return {k: _sanitize_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize_json(v) for v in value]
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except (AttributeError, TypeError, ValueError):
            pass
    if isinstance(value, set):
        return list(value)
    # mappingproxy or other mapping types
    try:
        if hasattr(value, "keys") and hasattr(value, "__getitem__"):
            return {k: _sanitize_json(value[k]) for k in value.keys()}
    except (KeyError, TypeError, ValueError):
        pass
    return value


def _compact_diagnostics_summary(summary: dict) -> dict:
    """Keep recorder-safe diagnostics attributes under Home Assistant's limit."""
    unavailable = list(summary.get("unavailable_or_unknown_entities") or [])
    active_alerts = [
        _compact_alert_detail(item)
        for item in list(summary.get("active_alert_resolution") or [])[:5]
        if isinstance(item, dict)
    ]
    index_counts = summary.get("voc_index_sources")
    configured = index_counts.get("configured") if isinstance(index_counts, dict) else None
    return {
        "voc_index_sources": {"configured": configured} if type(configured) is int and configured >= 0 else {},
        "aq_inputs": summary.get("aq_inputs", {}),
        "update_observation": summary.get("update_observation", {}),
        "runtime_control": summary.get("runtime_control", {}),
        "target_profile": summary.get("target_profile", {}),
        "temperature_comfort": summary.get("temperature_comfort", {}),
        "level_labels": summary.get("level_labels", {}),
        "zone_mappings": _compact_zone_mappings(summary.get("zone_mappings", {})),
        "alert_mappings": _compact_alert_mappings(summary.get("alert_mappings", [])),
        "visual_alerts": _compact_visual_alerts(summary.get("visual_alerts", [])),
        "active_alert_resolution": active_alerts,
        "humidity_drift_7d": summary.get("humidity_drift_7d", {}),
        "stability_score": _compact_stability_score(summary.get("stability_score", {})),
        "humidifier_reconciliation": _compact_humidifier_reconciliation(
            summary.get("humidifier_reconciliation", {})
        ),
        "pm25_entity_id_normalization": summary.get("pm25_entity_id_normalization", {}),
        "local_version_preservation": summary.get("local_version_preservation", {}),
        "unavailable_or_unknown_entities_count": len(unavailable),
        "unavailable_or_unknown_entities_sample": unavailable[:20],
        "warnings": list(summary.get("warnings") or [])[:10],
    }


def _compact_humidifier_reconciliation(value: dict) -> dict:
    """Keep only recorder-useful aggregate humidifier reconciliation truth."""
    if not isinstance(value, dict):
        return {}
    summary = value.get("summary") if isinstance(value.get("summary"), dict) else {}
    return {
        "schema": value.get("schema", 1),
        "status": value.get("status", "not_available"),
        "summary": {
            key: summary.get(key, 0)
            for key in (
                "requested_lanes",
                "degraded_lanes",
                "unknown_lanes",
                "matched_outputs",
                "retrying_outputs",
                "faulted_outputs",
                "degraded_outputs",
                "unknown_outputs",
                "isolated_outputs",
                "manual_hold_outputs",
                "ownership_conflicts",
            )
        },
        "truth_boundary": value.get("truth_boundary"),
    }


def _compact_ui_config(config: dict, options: dict) -> dict:
    """Expose only the UI mapping context generated cards need."""
    effective = dict(config or {}) if isinstance(config, dict) else {}
    if isinstance(options, dict):
        effective.update(options)
    telemetry = []
    for item in effective.get("telemetry", []) or []:
        if not isinstance(item, dict):
            continue
        telemetry.append({
            "entity_id": item.get("entity_id"),
            "sensor_type": item.get("sensor_type"),
            "room": item.get("room"),
            "level": item.get("level"),
            "friendly_name": item.get("friendly_name"),
        })

    zones = {}
    for key, zone in (effective.get("zones", {}) or {}).items():
        if not isinstance(zone, dict):
            continue
        zones[key] = {
            "enabled": bool(zone.get("enabled", False)),
            "level": zone.get("level"),
            "rooms": list(zone.get("rooms") or []),
        }

    slope = effective.get("slope", {}) if isinstance(effective.get("slope", {}), dict) else {}
    return {
        "telemetry": telemetry,
        "level_labels": resolve_level_label_details(effective),
        "zones": zones,
        "slope": {
            "mode": slope.get("mode"),
            "source_entities": list(slope.get("source_entities") or []),
            "provided_sensors": list(slope.get("provided_sensors") or []),
            "show_temperature_chips": bool(slope.get("show_temperature_chips")),
        },
    }


def _compact_zone_mappings(zones: dict) -> dict:
    compact = {}
    if not isinstance(zones, dict):
        return compact
    for key, zone in zones.items():
        if not isinstance(zone, dict):
            continue
        compact[key] = {
            "enabled": zone.get("enabled"),
            "level": zone.get("level"),
            "rooms": list(zone.get("rooms") or []),
            "output_count": len(zone.get("outputs") or []),
            "output_level": zone.get("output_level"),
            "boost_output_level": zone.get("boost_output_level"),
            "triggers": list(zone.get("triggers") or []),
            "thresholds": zone.get("thresholds") or {},
        }
    return compact


def _compact_alert_mappings(alerts: list) -> list:
    compact = []
    for alert in list(alerts or [])[:20]:
        if not isinstance(alert, dict):
            continue
        compact.append({
            "index": alert.get("index"),
            "enabled": alert.get("enabled"),
            "trigger_type": alert.get("trigger_type"),
            "room": alert.get("room"),
            "threshold": alert.get("threshold"),
            "visual_light_count": len(alert.get("visual_lights") or []),
            "has_power_entity": bool(alert.get("power_entity")),
            "flash_mode": alert.get("flash_mode"),
            "duration": alert.get("duration"),
        })
    return compact


def _compact_visual_alerts(alerts: list) -> list:
    compact = []
    for alert in list(alerts or [])[:20]:
        if not isinstance(alert, dict):
            continue
        compact.append({
            "index": alert.get("index"),
            "trigger_type": alert.get("trigger_type"),
            "room": alert.get("room"),
            "light_count": len(alert.get("lights") or []),
            "has_power_entity": bool(alert.get("power_entity")),
            "flash_mode": alert.get("flash_mode"),
            "flash_count": alert.get("flash_count"),
            "repeat_minutes": alert.get("repeat_minutes"),
            "restore_state": alert.get("restore_state"),
        })
    return compact


def _compact_alert_detail(detail: dict) -> dict:
    visual = detail.get("visual_alert") if isinstance(detail.get("visual_alert"), dict) else {}
    return {
        "source_summary": detail.get("source_summary"),
        "trigger_type": detail.get("trigger_type"),
        "source": detail.get("source"),
        "sensor": detail.get("sensor"),
        "room": detail.get("room"),
        "zone": detail.get("zone"),
        "measured": detail.get("measured"),
        "threshold": detail.get("threshold"),
        "threshold_source": detail.get("threshold_source"),
        "boost_level": detail.get("boost_level"),
        "output_count": len(detail.get("outputs") or []),
        "visual_configured": bool(visual.get("configured")),
        "visual_light_count": len(visual.get("lights") or []),
        "degraded": bool(detail.get("degraded")),
        "degraded_reasons": list(detail.get("degraded_reasons") or [])[:5],
    }


def _entry_section(entry: ConfigEntry, key: str, default):
    options = getattr(entry, "options", None) or {}
    if key in options:
        return options.get(key, default)
    data = getattr(entry, "data", None) or {}
    return data.get(key, default)
