# Native configuration-flow testing

Run native Home Assistant tests in a separate process from the stub-based suite.
The configuration-flow fixture uses disposable configuration directories and
does not set up HI. The wider native suite also exercises isolated HI setup
and unload. Neither requires a live Home Assistant instance or real devices.

## What the transaction tests cover

`tests 2/test_config_flow_cancel_native.py` checks all six setup/options telemetry
Cancel entry points, Return with unsubmitted values, nested staged changes, Close
without saving, and rejection of a return destination that could invoke Save.

The guidance cases exercise inherited room counts, collapsed advanced defaults and staged edits to multiple openings. Presence validation, reversed custom ranges and humidity-only Back navigation run through the native forms.

The AQ cases use the native Options flow manager to add several triggers on one
level, discard unfinished thresholds, retry an invalid value and apply the lane
at the main save step. They check house-only sensors, a lost level selection,
explicit threshold repair, and preservation of disabled lanes and legacy values.

The zone cases exercise the configured-zone picker, tuning active and inactive
thresholds, empty slots and the final save. They check that a zone with unreadable
legacy settings cannot become runnable by enabling it or adding its first output.

The profile cases submit both native sections, including their prefilled values.
They verify legacy humidity keys, fixed seasons, dormant custom limits and
independent temperature edits. A rejected edit leaves both groups unstaged.
First-run coverage checks empty, Mobile and Tablet layout selections and the
status shown when HI cannot inspect optional dashboard resources.
The native setup and Options test also starts with legacy resources in the
dashboard and no separate resource store. Opening either form must leave
both stores untouched. After Core loads the resources, the next check must
recognise the declared card without triggering another load or save.

Navigation checks use Home Assistant’s flow managers to follow the no-air-quality
route back from Alerts to Sensors, add a sensor and finish with a single entry.
The temperature route tests recovery from a rejected edit, retaining the
confirmed trend choice and cancelling setup. A changed temperature source,
room or level needs a fresh selection of provided trend sensors. An unchanged
advanced override survives a return visit. If sensor edits leave draft air
quality or humidifier settings without a matching level, the user must return
to Sensors or explicitly discard those settings before saving. These checks
apply to first setup. Both setup and Options ask for confirmation if editing
an advanced source would move an existing trend sensor to a different source.
Changing the proposed pair invalidates the prior confirmation. The Options walkthrough visits
every top-level editor, returns without committing, cancels a draft, and checks
that explicit MCP changes survive Save and reopen.

The persistence case creates a custom monitoring meaning and detection rule,
then uses HI's actual **Save changes** step and Home Assistant's unmodified
options-flow finish handler. Changes must remain staged until that boundary.
Home Assistant shutdown flushes the scheduled save, and a fresh Home Assistant
instance reads the same directory. The reopened options must retain the meaning,
guidance, rule and source identity. Reopening does not reuse the original storage
cache or call the store's private save method.

This exercises native selectors, flow results and persistence. It is not a browser
walkthrough of every configuration screen or evidence from an installed system.

## Reproduce the checks

Use a disposable virtual environment with a supported Python and Home Assistant.
The 2026-10-04 investigation used Home Assistant **2026.9.3**, its pinned
**orjson 3.11.9**, and CPython **3.14.5** and **3.14.7** on macOS arm64. Preserve
Home Assistant's dependency pins; record the resolved environment with the results.

```sh
python -X faulthandler "tests 2/test_config_flow_cancel_native.py"
python -X faulthandler "tests 2/test_config_flow_cancel_native.py" \
  NativeCancelTests.test_custom_meaning_main_save_persists_and_reopens_from_native_entry_store
python -X faulthandler -m pytest -q "tests 2/test_config_flow_cancel_native.py"
```

Each command must pass its assertions **and exit with status 0**. Repeat the full
suite and the isolated persistence case when changing fixture lifecycle or native
dependencies. An `OK` printed before a process crash is a failed run.

## Native compatibility checks

The [validation matrix](../.github/workflows/validate.yml) runs the native and
Options suites with Python fault handling enabled. It also runs the full native
flow module and the individual persistence case in separate processes. Each
process must exit successfully. Keep Home Assistant's dependency pins intact.

For the full native suite, also install the requirements from the pinned
Home Assistant package's `components/conversation/manifest.json`, as in the
workflow. The Assist tests import Conversation during collection. These
dependencies belong to the test environment only.

Run the adaptive fixture independently with the same environment:

```sh
python -X faulthandler "tests 2/test_adaptive_ha_native.py"
```

It compares HI diagnostics through Home Assistant's diagnostics encoder and
JSON byte serializer, checks entry ID redaction and reloads output monitoring
data through a fresh Store. Only the 2026.12.2 job also verifies that the
`orjson` import resolves to `meteorjson` and round-trips a JSON fragment.
The fixture stops observers before forcing shutdown of its unstarted Home
Assistant instances. It checks for retained instances after registry cleanup.

The rename tests use HI's actual Output Status sensor and Home Assistant's
entity platform. Repeated registry ID changes must keep one subscription,
publish fresh observations under the new ID and leave no old state. A rename
during an evidence gap must preserve the unavailable state until monitoring
recovers. Disabling or removing the sensor must still stop observation.
The tests also check storage on removal and reject any device service call.

## Fixture cleanup and the shutdown failure

The original harness passed five tests and then crashed during interpreter
finalization. Stopping Home Assistant alone did not resolve it. Registry singleton
caches retained stopped fixture instances, including native storage fragments,
until Python destroyed its modules.

The fixture now registers shutdown and temporary-directory cleanup immediately,
runs shutdown even though it never starts HA, releases its thread-local ownership,
clears available singleton caches for the registries it used, and collects cycles
at module teardown. This includes the device-registry cache on older supported HA
versions; getters without a cache need no cleanup.
A weak-reference assertion fails if any fixture Home Assistant instance survives.
Persistence remains real; no storage, serializer or finish-handler substitution is
used. The registry cleanup is scoped to this separately run native test module.
Home Assistant's own [test fixtures](https://github.com/home-assistant/core/blob/2026.9.3/tests/conftest.py)
also reset thread-local ownership and collect garbage at known module boundaries.

This repairs the harness lifecycle; it does **not** fix the independent native
dependency/interpreter failure. The following minimal example reproduced SIGSEGV
on CPython 3.14.5 with orjson 3.11.9, without importing Home Assistant or HI:

```python
import orjson

cycle = {}
cycle["self"] = cycle
cycle["fragment"] = orjson.Fragment(b"{}")
```

Run that diagnostic only as its own disposable process. The tiny example exited
cleanly on the tested 3.14.7 build, while the earlier native persistence fixture
still crashed there. A diagnostic orjson 3.12.0 comparison also failed to resolve
the native fixture crash. Neither comparison justifies changing HA's dependency
pins or declaring the upstream issue fixed. Fixture results and this residual
environment risk must remain separate in release evidence.
