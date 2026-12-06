"""Whole-house effort must credit each observed interval to its own source."""
from datetime import UTC, datetime, timedelta
from enum import Enum
from importlib import import_module
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

package = ModuleType("_hi_effort_contract")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components/humidity_intelligence")]
sys.modules[package.__name__] = package
effort = import_module(package.__name__ + ".outdoor.effort")
START = datetime(2026, 1, 1, tzinfo=UTC)

class EntryState(Enum):
    LOADED = "loaded"
    SETUP_IN_PROGRESS = "setup_in_progress"


def line(role, code, truth, **args):
    return dict(role=role, code=code, truth=truth, scope="ventilation", text="Observed.", args=args)


def reason(family, variant, *lines):
    return dict(schema="hi.reason.v1", locale="en", family=family, variant=variant, attention="neutral",
                truncated=False, headline="Current control", lines=list(lines))


def demand():
    return reason("zone", "zone1", line("why", "zone.humidity_delta", "observed"),
                  line("action", "zone.output_level_selected", "selected", output_count=1, output_level="50%"))


def observed_state(value, **attributes):
    return SimpleNamespace(state=value, attributes=attributes, last_updated=START)


def fixture(entry_state=EntryState.LOADED):
    config = {"zones": {"zone1": {"enabled": True, "outputs": ["fan.extract", "switch.auxiliary"]}},
              "aq": {"level1": {"enabled": True, "outputs": ["fan.extract"]}}}
    states = {"sensor.reason": observed_state("Normal", display_reason=demand()),
              "fan.extract": observed_state("on")}
    registry = {}
    for entity, owner, unique, platform in [("sensor.reason", "hi", "hi_hi_air_control_reason", "humidity_intelligence"),
                                           ("fan.extract", "provider", "extract", "fan_source")]:
        registry[entity] = SimpleNamespace(id=unique, platform=platform, config_entry_id=owner, unique_id=unique,
            device_id="device", disabled_by=None, entity_id=entity, created_at=START - timedelta(days=1))
    hass = SimpleNamespace(config_entries=SimpleNamespace(async_get_entry=lambda key: SimpleNamespace(state=entry_state)),
                           states=SimpleNamespace(get=states.get))
    observer = effort.EffortWindow(config)

    def sample(seconds):
        return observer.observe(hass, "hi", "sensor.reason", seconds, SimpleNamespace(async_get=registry.get))

    return config, registry, states, sample


def test_unloaded_registry_owners_leave_both_measures_unobserved():
    _, _, _, sample = fixture(EntryState.SETUP_IN_PROGRESS)
    sample(0)
    result = sample(60)
    for key in ("fan", "demand"):
        assert result[key] == {"active_seconds": 0, "observed_seconds": 0}


def test_coverage_is_independent_and_missing_time_stays_missing():
    _, _, states, sample = fixture()
    assert sample(0)["fan"]["observed_seconds"] == 0
    for minute in range(1, 61):
        # Ten minutes of demand. Demand missing for [45,60] while the fan is
        # on for 30 minutes, off for 20, and unreported for the final 10.
        if minute == 10:
            states["sensor.reason"] = observed_state("Normal", display_reason=reason(
                "normal", "monitoring", line("why", "normal.no_higher_priority_lane", "observed")))
        if minute == 30:
            states["fan.extract"] = observed_state("off")
        if minute == 45:
            states["sensor.reason"] = observed_state("unknown")
        if minute == 50:
            states["fan.extract"] = observed_state("unavailable")
        summary = sample(minute * 60)
    assert summary["demand"] == {"active_seconds": 600, "observed_seconds": 2700}
    assert summary["fan"] == {"active_seconds": 1800, "observed_seconds": 3000}
    assert sample(3630)["demand"] == {"active_seconds": 570, "observed_seconds": 2670}


def test_unlinked_intervals_and_reused_fan_do_not_join():
    _, records, _, sample = fixture()
    sample(0)
    sample(60)
    assert sample(136)["fan"]["active_seconds"] == 60
    assert sample(160)["fan"]["active_seconds"] == 84
    records["fan.extract"].id = "different"
    s = sample(170)
    assert s["fan"]["observed_seconds"] == 0
    assert s["demand"]["active_seconds"] == 94
    assert sample(230)["fan"]["observed_seconds"] == 0
    assert sample(12)["demand"]["observed_seconds"] == 0


def test_manual_time_and_fan_report_are_separate():
    _, records, states, sample = fixture()
    manual = reason("manual", "manual_override", line("notice", "manual.active", "observed"))
    states["sensor.reason"] = observed_state("Manual", display_reason=manual)
    sample(0)
    s = sample(30)
    assert s["demand"] == {"active_seconds": 0, "observed_seconds": 30}
    assert s["fan"]["active_seconds"] == 30
    assert s["context_seconds"] == {"manual": 30, "co": 0, "aq": 0}
    records["fan.extract"].disabled_by = "user"
    sample(30)
    assert sample(65)["fan"]["observed_seconds"] == 30
    del records["sensor.reason"]
    assert sample(70)["demand"]["observed_seconds"] == 0


def test_ambiguous_sources_and_unsupported_reason_stay_unknown():
    config, _, _, _ = fixture()
    assert effort.mapped_fan(config) == "fan.extract"
    config["aq"]["level1"]["outputs"].append("fan.second")
    config["zones"]["zone1"]["outputs"].append("fan.second")
    assert effort.mapped_fan(config) is None
    config["zones"]["zone1"]["outputs"] = ["switch.only"]
    config["aq"] = {}
    assert effort.mapped_fan(config) is None
    for altered in ({"truncated": True}, {"schema": "other"},
                    {"lines": [line("why", "zone.humidity_delta", "observed"),
                               line("why", "zone.co2", "observed"), demand()["lines"][-1]]},
                    {"lines": [demand()["lines"][0], line("action", "zone.output_level_selected", "selected",
                                                         output_count=0, output_level="65%")]}):
        assert effort.demand_cause(observed_state("selection", display_reason={**demand(), **altered})) is None


def test_iaq_only_zone_counts_as_observed_without_humidity_demand():
    _, _, states, sample = fixture()
    facts = demand()
    facts["lines"][0] = line("why", "zone.iaq_bad", "observed")
    states["sensor.reason"] = observed_state("Zone", display_reason=facts)
    sample(0)
    summary = sample(60)
    assert summary["context_seconds"]["aq"] == 60
    assert summary["demand"] == {"observed_seconds": 60, "active_seconds": 0}
