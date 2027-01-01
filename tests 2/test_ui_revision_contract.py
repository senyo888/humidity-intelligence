"""Exercise revision identity through real card generation and Diagnostics."""

import asyncio
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest
import yaml

from test_runtime_card_sanity import (
    ENTRY_ID, PKG, _FakeHass, _FakeRegistry, _load_core_module, _load_sensor_platform_module,
    _load_target_modules, _unmapped_alert_case,
)


STAMP = "__HI_UI_REVISION_STAMP__"
TEMPLATE = "type: custom:button-card\nvariables:\n  revision: |\n    [[[ return " + STAMP + "; ]]]\n"


def generation(monkeypatch, *, unavailable=(), unresolved=False, guidance=False, entry_id=ENTRY_ID):
    _, register = _load_target_modules()
    entry = SimpleNamespace(entry_id=entry_id, data={}, options={"ventilation_guidance":{"enabled":True}} if guidance else {})
    hass = _FakeHass(entry, {})
    runtime = hass.data[register.DOMAIN][entry_id]
    runtime["ui_revision"] = {"schema": 1, "entry": "stale", "layouts": {"old": {}}}
    if unresolved:
        runtime["unresolved_placeholders"] = ["sensor.house_humidity_drift_7d"]

    def read(path, *_args):
        if path.stem in unavailable:
            raise OSError("Template unavailable")
        source = TEMPLATE if path.stem.startswith("v2_") else "type: markdown\ncontent: Legacy\n"
        if unresolved:
            source += "entity: sensor.house_humidity_drift_7d\n"
        return source

    monkeypatch.setattr(Path, "read_text", read)
    cards = asyncio.run(register.async_register_cards(hass, entry_id, {}))
    return register, hass, cards, runtime


@pytest.mark.parametrize("damage", ["moved_end", "wrong_owner", "cross_field", "styles_aq", "styles_summary"])
def test_voc_sync_rejects_misplaced_embeds_before_writing_any_target(tmp_path, damage):
    root = Path(__file__).resolve().parents[1]
    script = Path("scripts/sync_voc_presentation.py")
    ui = Path("custom_components/humidity_intelligence/ui")
    helper = ui / "voc_presentation.js"
    cards = [ui / "cards/v2_mobile.yaml", ui / "cards/v2_tablet.yaml",
             Path("ui-gallery/default-v2-mobile-aq/card.yaml"),
             Path("ui-gallery/default-v2-tablet-zone-1-cooking/card.yaml")]
    for relative in [script, helper, *cards]:
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / relative, target)
    # An earlier target would be rewritten if validation and writes were interleaved.
    with (tmp_path / helper).open("a") as handle:
        handle.write("\n// Updated helper.\n")
    target = tmp_path / cards[-1]
    lines = target.read_text().splitlines(keepends=True)
    end = next(i for i, line in enumerate(lines) if line.strip() == "// HI-VOC-PRESENTATION:END")
    if damage == "moved_end":
        lines.insert(end + 3, lines.pop(end))
    elif damage == "wrong_owner":
        owner = next(i for i, line in enumerate(lines) if line.strip() == "name: AQ")
        lines[owner] = lines[owner].replace("name: AQ", "name: Bathroom")
    elif damage.startswith("styles_"):
        owner_name = "Current Air Control" if damage == "styles_aq" else "AQ"
        owner = next(i for i, line in enumerate(lines) if line.strip() == f"name: {owner_name}")
        indent = lines[owner].split("name:")[0]
        field = damage.removeprefix("styles_")
        first = lines.index(f"{indent}  {field}: |\n", owner)
        last = next(i for i in range(first + 1, len(lines))
                    if lines[i].strip() and not lines[i].startswith(indent + "   "))
        scalar = lines[first:last]
        del lines[first:last]
        styles = lines.index(indent + "styles:\n", owner)
        lines[styles + 1:styles + 1] = scalar
    else:
        boundary = lines[end:end + 4]
        del lines[end:end + 4]
        close = next(i for i in range(end, len(lines)) if lines[i].strip() == "]]]")
        lines[close + 3:close + 3] = boundary
    target.write_text("".join(lines))
    before = [(tmp_path / card).read_bytes() for card in cards]
    for args in (["--check"], []):
        result = subprocess.run([sys.executable, tmp_path / script, *args], capture_output=True, text=True, timeout=10)
        assert result.returncode != 0 and f"{cards[-1]}: misplaced VOC preference helper" in result.stderr
        assert before == [(tmp_path / card).read_bytes() for card in cards]


def test_rendered_stamp_matches_backend_target_and_is_entry_scoped(monkeypatch):
    _, _, cards, runtime = generation(monkeypatch)
    metadata = runtime["ui_revision"]
    assert metadata["schema"] == 1
    assert set(metadata["layouts"]) == {"v2_mobile", "v2_tablet"}
    assert len(metadata["entry"]) == 64
    assert ENTRY_ID not in metadata["entry"]
    for layout in metadata["layouts"]:
        raw = cards[layout].split("[[[ return ", 1)[1].split("; ]]]", 1)[0]
        stamp = json.loads(raw)
        assert stamp == {
            "schema": 1, "entry": metadata["entry"], "layout": layout,
            "revision": 77, "generator": 1,
        }
        assert metadata["layouts"][layout] == {
            "revision": 77, "generator": 1, "supersedes": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76],
        }
        assert STAMP not in cards[layout]
    module = sys.modules[f"{PKG}.ui.revision"]
    assert module.revision_metadata(ENTRY_ID)["entry"] == metadata["entry"]
    assert module.revision_metadata("another_entry")["entry"] != metadata["entry"]
    assert "v1_mobile" not in metadata["layouts"]


def test_optional_guidance_export_failure_keeps_binding_and_permanently_withholds_revision(monkeypatch):
    _, _, failed, runtime = generation(monkeypatch, guidance=True)
    binding = runtime["ui_revision"]["entry"]
    assert runtime["ui_revision"]["layouts"] == {}
    _, _, _, recovered = generation(monkeypatch)
    for layout in ("v2_mobile", "v2_tablet"):
        stamp = json.loads(failed[layout].split("[[[ return ", 1)[1].split("; ]]]", 1)[0])
        assert stamp["entry"] == binding == recovered["ui_revision"]["entry"]
        assert stamp["revision"] is None
        assert recovered["ui_revision"]["layouts"][layout]["revision"] == 77


def test_failed_layout_does_not_retain_old_target(monkeypatch):
    _, _, cards, runtime = generation(monkeypatch, unavailable=("v2_tablet",))
    assert "v2_tablet" not in cards
    assert set(runtime["ui_revision"]["layouts"]) == {"v2_mobile"}


def test_unresolved_required_entities_do_not_advertise_success(monkeypatch):
    _, _, cards, runtime = generation(monkeypatch, unresolved=True)
    assert runtime["ui_revision"]["layouts"] == {}
    assert cards["v2_mobile"].startswith("# HI WARNING")
    assert STAMP not in cards["v2_mobile"]


def test_failed_rebuild_clears_previously_successful_metadata(monkeypatch):
    register, hass, _, runtime = generation(monkeypatch)
    assert runtime["ui_revision"]["layouts"]

    def fail(*_args):
        raise ValueError("Generation failed")

    monkeypatch.setattr(register, "_apply_level_labels", fail)
    with pytest.raises(ValueError, match="Generation failed"):
        asyncio.run(register.async_register_cards(hass, ENTRY_ID, {}))
    assert runtime["ui_revision"]["layouts"] == {}


def test_unstamped_template_remains_unverified_and_revisions_are_not_configuration_hashes(monkeypatch):
    _, _, _, runtime = generation(monkeypatch)
    module = sys.modules[f"{PKG}.ui.revision"]
    metadata = runtime["ui_revision"]
    original = "type: markdown\ncontent: Old card\n"
    assert module.stamp_card(original, "v2_mobile", metadata) == (original, None)
    assert module.stamp_card(TEMPLATE, "custom_layout", metadata) == (TEMPLATE, None)
    first, target = module.stamp_card(TEMPLATE + "name: First\n", "v2_mobile", metadata)
    second, other_target = module.stamp_card(TEMPLATE + "name: Other\n", "v2_mobile", metadata)
    assert first != second
    assert target == other_target
    target["supersedes"].append(99)
    assert other_target["supersedes"] == list(module.UI_LAYOUT_SUPERSEDES["v2_mobile"])


def test_diagnostics_publishes_revision_without_changing_primary_state(monkeypatch):
    _, _, _, generated = generation(monkeypatch)
    payload = generated["ui_revision"]
    sensor_module = _load_sensor_platform_module()
    monkeypatch.setattr(sensor_module, "_build_diagnostics_summary", lambda *_args: {})
    runtime = {"ui_revision": payload}
    hass = SimpleNamespace(data={"humidity_intelligence": {ENTRY_ID: runtime}})
    sensor = sensor_module.HIDiagnosticsSensor(hass, ENTRY_ID)
    sensor.update()
    assert sensor._attr_native_value == "ok"
    assert sensor._attr_extra_state_attributes["ui_revision"] == payload
    assert "installed" not in sensor._attr_extra_state_attributes["ui_revision"]
    runtime.pop("ui_revision")
    sensor.update()
    assert sensor._attr_extra_state_attributes["ui_revision"] == {}
    assert sensor._attr_native_value == "ok"


def card_nodes(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from card_nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from card_nodes(child)


@pytest.mark.parametrize("entry_id", ["entry_one", "entry_two"])
@pytest.mark.parametrize("show_outputs", [True, False])
def test_actual_templates_render_scoped_footer_with_optional_outputs(monkeypatch, entry_id, show_outputs):
    _, register = _load_target_modules()
    entry = SimpleNamespace(
        entry_id=entry_id,
        data={"zones": {
            "zone1": {"level": "level1", "outputs": ["fan.example_first", "fan.example_second"]},
            "zone2": {"level": "level2", "outputs": ["fan.example_third"]},
        }},
        options={"show_output_entity_details": show_outputs},
    )
    hass = _FakeHass(entry, {})
    monkeypatch.setattr(sys.modules["homeassistant.helpers.entity_registry"], "async_get", lambda _hass: _FakeRegistry())

    async def render():
        mapping = await register.async_build_entity_mapping(hass, entry_id)
        cards = await register.async_register_cards(hass, entry_id, mapping)
        return mapping, cards

    mapping, cards = asyncio.run(render())
    metadata = hass.data[register.DOMAIN][entry_id]["ui_revision"]
    assert set(metadata["layouts"]) == {"v2_mobile", "v2_tablet"}
    expected_binding = sys.modules[f"{PKG}.ui.revision"].revision_metadata(entry_id)["entry"]
    assert metadata["entry"] == expected_binding
    for layout in ("v2_mobile", "v2_tablet"):
        assert STAMP not in cards[layout]
        nodes = list(card_nodes(yaml.safe_load(cards[layout])))
        footer = [node for node in nodes if "hi_ui_stamp" in (node.get("variables") or {})]
        assert len(footer) == 1
        assert footer[0]["entity"] == mapping["sensor.hi_diagnostics"]
        encoded = re.search(r"JSON\.parse\('([^']+)'\)", footer[0]["variables"]["hi_ui_stamp"])
        assert encoded
        stamp = json.loads(encoded.group(1))
        target = metadata["layouts"][layout]
        assert stamp == {
            "schema": metadata["schema"], "entry": expected_binding, "layout": layout,
            "revision": target["revision"], "generator": target["generator"],
        }
        assert len([node for node in nodes if node.get("name") == "Outputs"]) == int(show_outputs)
        assert footer[0]["tap_action"] == {"action": "none"}
        assert footer[0]["hold_action"] == {"action": "none"}


def test_current_air_missing_context_does_not_advertise_a_complete_layout(monkeypatch):
    _, register = _load_target_modules()
    entry = SimpleNamespace(entry_id=ENTRY_ID, data={}, options={})
    hass = _FakeHass(entry, {})
    runtime = hass.data[register.DOMAIN][ENTRY_ID]
    runtime["unresolved_placeholders"] = ["sensor.active_alert_context"]
    monkeypatch.setattr(register.er, "async_get", lambda _: _FakeRegistry())
    cards = asyncio.run(register.async_register_cards(hass, ENTRY_ID, {}))
    for layout in ("v2_mobile", "v2_tablet"):
        assert "Current Air Control" in cards[layout]
        assert layout not in runtime["ui_revision"]["layouts"]
        assert "sensor.active_alert_context" in runtime["unresolved_placeholders_by_card"][layout]


@pytest.mark.parametrize("condition", [
    "absent", "foreign", "disabled", "owned", "disabled_during_read", "renamed_during_read",
])
def test_required_alert_context_checks_final_registry_even_with_an_earlier_id(monkeypatch, condition):
    _, register = _load_target_modules()
    entry = SimpleNamespace(entry_id=ENTRY_ID, options={}, data={
        "telemetry": [{"room": "Test Area", "sensor_type": "humidity"}],
    })
    hass = _FakeHass(entry, {})
    tablet_read = False

    async def read_template(func, *args):
        nonlocal tablet_read
        if getattr(getattr(func, "__self__", None), "stem", None) == "v2_tablet":
            # A registry change on the second read must also invalidate Mobile.
            await asyncio.sleep(0)
            tablet_read = True
        return func(*args)

    class Registry(_FakeRegistry):
        def async_get_entity_id(self, domain, integration, unique_id):
            if unique_id.endswith("_humidity_delta"):
                return "sensor.after_read" if tablet_read else "sensor.before_read"
            if (tablet_read and condition == "renamed_during_read"
                    and unique_id.endswith("_active_alert_context")):
                return "sensor.renamed_context"
            return super().async_get_entity_id(domain, integration, unique_id)

        def async_get(self, entity_id):
            if entity_id.endswith("_active_alert_context"):
                if condition == "absent":
                    return None
                disabled = condition == "disabled" or (tablet_read and condition == "disabled_during_read")
                return SimpleNamespace(
                    config_entry_id="different" if condition == "foreign" else ENTRY_ID,
                    disabled_by="user" if disabled else None,
                )
            return SimpleNamespace(config_entry_id=ENTRY_ID, disabled_by=None)

    monkeypatch.setattr(hass, "async_add_executor_job", read_template)
    monkeypatch.setattr(register.er, "async_get", lambda _: Registry())
    mapping = asyncio.run(register.async_build_entity_mapping(hass, ENTRY_ID))
    assert mapping["sensor.active_alert_context"]
    assert hass.states.get(mapping["sensor.active_alert_context"]) is None
    cards = asyncio.run(register.async_register_cards(hass, ENTRY_ID, mapping))
    assert tablet_read
    runtime = hass.data[register.DOMAIN][ENTRY_ID]
    for layout in ("v2_mobile", "v2_tablet"):
        assert "Current Air Control" in cards[layout]
        inventory = re.search(r"const exported = (.+); // HI air inventory", cards[layout])
        assert json.loads(inventory.group(1))["deltas"] == ["sensor.after_read"]
        assert (layout in runtime["ui_revision"]["layouts"]) == (condition == "owned")
        footer = next(node["variables"]["hi_ui_stamp"] for node in card_nodes(yaml.safe_load(cards[layout]))
                      if "hi_ui_stamp" in (node.get("variables") or {}))
        stamp = json.loads(re.search(r"JSON\.parse\('([^']+)'\)", footer).group(1))
        assert stamp["revision"] == runtime["ui_revision"]["layouts"].get(layout, {}).get("revision")
        missing = runtime["unresolved_placeholders_by_card"].get(layout, [])
        assert ("sensor.active_alert_context" in missing) == (condition != "owned")


def test_uninitialised_control_waits_for_published_decision():
    entry, hass = _unmapped_alert_case()
    core = _load_core_module()
    runtime = hass.data[core.DOMAIN][ENTRY_ID]
    runtime.pop("runtime_mode", None)
    runtime.pop("runtime_reason", None)
    sensors, _, _ = core.build_entities(hass, entry)
    values = {s._attr_unique_id.removeprefix(f"hi_{ENTRY_ID}_"): s for s in sensors}
    assert values["air_control_mode"]._attr_native_value is None
    assert "No action" not in values["air_control_reason"]._attr_native_value
    runtime["runtime_mode"] = "normal"
    values["air_control_mode"].update_from_hass()
    assert values["air_control_mode"]._attr_native_value == "normal"


def test_current_air_export_follows_its_own_sources_without_whole_state_reads(monkeypatch):
    """Execute the actual generated selectors, displays and fallback in both layouts."""
    _, register = _load_target_modules()
    entry = SimpleNamespace(entry_id=ENTRY_ID, data={}, options={
        "alerts": [{"trigger_type": "humidity_danger"}],
        "telemetry": [{"room": "Example", "sensor_type": "humidity", "entity_id": "sensor.example_rh"}],
    })
    hass = _FakeHass(entry, {})

    class Registry(_FakeRegistry):
        def async_get(self, entity_id):
            return SimpleNamespace(config_entry_id=ENTRY_ID, disabled_by=None)

    monkeypatch.setattr(register.er, "async_get", lambda _: Registry())
    mapping = asyncio.run(register.async_build_entity_mapping(hass, ENTRY_ID))
    cards = asyncio.run(register.async_register_cards(hass, ENTRY_ID, mapping))
    inputs = []
    for layout in ("v2_mobile", "v2_tablet"):
        stack = yaml.safe_load(cards[layout])["card"]["cards"]
        panel = next(c for c in stack if c.get("name") == "Current Air Control")
        outputs = next(c for c in stack if c.get("name") == "Outputs")
        inputs.append({
            "sources": panel["variables"]["hi_air_sources"],
            "co": panel["variables"]["hi_co_active"],
            "outputCo": outputs["variables"]["hi_co_active"],
            "outputLabel": outputs["label"],
            "mode": panel["variables"]["hi_mode"],
            "status": panel["custom_fields"]["status"],
            "humidity": panel["custom_fields"]["humidity"],
            "border": next(k["border"] for k in panel["styles"]["card"] if "border" in k),
        })
    subprocess.run(
        ["node", str(Path(__file__).with_name("current_air_sources.cjs"))],
        input=json.dumps({"panels": inputs, "mapping": mapping,
                          "entry": register.revision_metadata(ENTRY_ID)["entry"]}),
        text=True, check=True,
    )

def test_unmapped_humidity_warning_keeps_air_quality_selected(monkeypatch):
    """Follow a skipped alert from the real engine to each generated card."""
    engine, register = _load_target_modules()
    entry, hass = _unmapped_alert_case()

    class Registry(_FakeRegistry):
        def async_get(self, entity_id):
            return SimpleNamespace(config_entry_id=ENTRY_ID, disabled_by=None)

    monkeypatch.setattr(register.er, "async_get", lambda _: Registry())
    mapping = asyncio.run(register.async_build_entity_mapping(hass, ENTRY_ID))
    cards = asyncio.run(register.async_register_cards(hass, ENTRY_ID, mapping))
    asyncio.run(engine.HIAutomationEngine(hass, entry)._evaluate())
    runtime = hass.data[register.DOMAIN][ENTRY_ID]
    assert runtime["runtime_mode"] == "air_quality"
    flags = runtime["hi_input_booleans"]
    assert flags["air_alert_1_active"].is_on
    assert flags["air_aq_downstairs_active"].is_on
    owner = register.revision_metadata(ENTRY_ID)["entry"]
    states = {
        mapping["input_boolean.air_alert_1_active"]: {
            "state": "on", "attributes": {"alert_index": 1, "trigger_type": "humidity_danger",
                                           "hi_air_source": {"entry": owner, "kind": "alert"}},
        },
        mapping["input_boolean.air_aq_downstairs_active"]: {"state": "on"},
    }
    sensors, _, _ = _load_core_module().build_entities(hass, entry)
    for sensor in sensors:
        key = sensor._attr_unique_id.removeprefix(f"hi_{ENTRY_ID}_")
        if key in {"air_control_mode", "air_control_reason", "active_alert_context"}:
            states[mapping["sensor." + key]] = {
                "state": sensor._attr_native_value, "attributes": sensor._attr_extra_state_attributes,
            }

    panels = [next(card for card in yaml.safe_load(cards[layout])["card"]["cards"]
                   if card.get("name") == "Current Air Control") for layout in ("v2_mobile", "v2_tablet")]
    subprocess.run(["node", "-e", r"""
const {panels, states} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const assert = require('node:assert/strict');
for (const panel of panels) {
  const variables = {};
  const render = body => new Function('states','variables',body.trim().slice(3, -3))(states,variables);
  for (const key of ['hi_co_active','hi_air_sources','hi_reason_html']) {
    variables[key] = render(panel.variables[key]);
  }
  const status = render(panel.custom_fields.status);
  const labels = [...status.matchAll(/class="t">([^<]+)</g)].map(match => match[1]);
  assert.deepEqual(labels.slice(0,3), ['AQ', 'Warning · Humidity Danger · Kitchen', 'AQ Level 1']);
  assert.doesNotMatch(status, /#ef4444|>ALERT</);
  assert.match(render(panel.styles.card.find(rule => rule.border).border), /168,85,247/);
  assert.match(render(panel.custom_fields.reason), /Air quality.*could not select a boost/s);
}
"""], input=json.dumps({"panels": panels, "states": states}), text=True, check=True)


@pytest.mark.parametrize("markers", [
    ("P:START", "P:END", "D:START", "D:START", "D:END"),
    ("D:START", "P:START", "P:END", "D:END"),
    ("P:START", "D:START", "D:END", "P:END"),
    ("P:START", "D:START", "P:END", "D:END"),
], ids=["duplicate-start", "dialog-encloses", "presentation-encloses", "crossed"])
def test_stability_sync_rejects_nested_markers_before_writing_any_target(tmp_path, markers):
    root = Path(__file__).resolve().parents[1]
    script = Path("scripts/sync_stability_presentation.py")
    source = Path("custom_components/humidity_intelligence/ui")
    cards = [source / "cards/v2_mobile.yaml", source / "cards/v2_tablet.yaml",
             Path("ui-gallery/default-v2-mobile-aq/card.yaml"),
             Path("ui-gallery/default-v2-tablet-zone-1-cooking/card.yaml")]
    for path in [script, source / "stability_presentation.js", source / "stability_dialog.js", *cards]:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / path, tmp_path / path)
    with (tmp_path / source / "stability_dialog.js").open("a") as dialog:
        dialog.write("\n// Updated helper.\n")
    last = tmp_path / cards[-1]
    names = {"P": "PRESENTATION", "D": "DIALOG"}
    last.write_text("".join(f"                // HI-STABILITY-{names[key[0]]}{key[1:]}\n" for key in markers))
    before = [(tmp_path / card).read_bytes() for card in cards]
    for args in (["--check"], []):
        run = subprocess.run([sys.executable, str(tmp_path / script), *args], capture_output=True, text=True)
        assert run.returncode and str(cards[-1]) in run.stderr and "HI-STABILITY-DIALOG" in run.stderr
        assert before == [(tmp_path / card).read_bytes() for card in cards]
