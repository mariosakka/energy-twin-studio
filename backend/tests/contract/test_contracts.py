import json
from pathlib import Path

import jsonschema
import pytest
from pydantic import ValidationError

from energytwin.contracts import (
    FEATURE_COLUMNS,
    Fault,
    Scenario,
    Snapshot,
    load_scenario,
    validate_fault,
    zone_feature_row,
)

ROOT = Path(__file__).resolve().parents[3]
SCHEMA = json.loads((ROOT / "contracts/scenario.schema.json").read_text())
FIXTURES = ["summer", "winter", "summer_fault"]


def raw(name):
    return json.loads((ROOT / f"fixtures/{name}.json").read_text())


@pytest.mark.parametrize("name", FIXTURES)
def test_fixture_valid_in_schema_and_pydantic(name):
    jsonschema.validate(raw(name), SCHEMA)
    s = load_scenario(ROOT / f"fixtures/{name}.json")
    assert s.steps == 96 and len(s.zones) == 3 and len(s.occupants) == 8


def test_pydantic_fields_match_schema():
    assert set(Scenario.model_fields) == set(SCHEMA["properties"])
    zone_props = SCHEMA["properties"]["zones"]["items"]["properties"]
    assert set(Scenario.model_fields["zones"].annotation.__args__[0].model_fields) == set(zone_props)


def test_snapshot_fixture_parses():
    snap = Snapshot.model_validate(raw("snapshot"))
    assert snap.tick == 1 and set(snap.zones) == {"office", "meeting", "lounge"}


def _mutated(**kw):
    d = raw("summer")
    for path, value in kw.items():
        obj = d
        *head, last = path.split("__")
        for k in head:
            obj = obj[int(k)] if k.isdigit() else obj[k]
        obj[int(last) if last.isdigit() else last] = value
    return d


@pytest.mark.parametrize("mut", [
    {"dt_s": 600},
    {"zones__0__width_m": 0},
    {"zones__1__id": "office"},
    {"edges__0__b": "nowhere"},
    {"edges__0__b": "office"},
    {"zones__1__x_m": 3},  # overlaps office
    {"occupants__0__schedule__0__end_tick": 50},  # overlaps next interval
    {"occupants__0__schedule__0__zone_id": "attic"},
    {"steps": 95},  # weather length mismatch
    {"extra_field": 1},
])
def test_malformed_rejected(mut):
    with pytest.raises(ValidationError):
        Scenario.model_validate(_mutated(**mut))


def test_nan_rejected():
    with pytest.raises(ValidationError):
        Scenario.model_validate(_mutated(zones__0__ua_ext_w_k=float("nan")))


def test_fault_validation():
    s = load_scenario(ROOT / "fixtures/summer.json")
    validate_fault(Fault(kind="offset", sensor_id="office.temperature_c", start_tick=0,
                         duration_ticks=4, value=2), s)
    for bad in [dict(sensor_id="attic.temperature_c"), dict(start_tick=95),
                dict(kind="pv_derate", sensor_id="pv.power_w", value=1.5)]:
        f = dict(kind="offset", sensor_id="office.temperature_c", start_tick=0,
                 duration_ticks=4, value=0.3) | bad
        with pytest.raises(ValueError):
            validate_fault(Fault(**f), s)


def test_feature_row_order_and_neighbor_flow():
    s = load_scenario(ROOT / "fixtures/winter.json")
    temps = {"office": 20.0, "meeting": 22.0, "lounge": 18.0}
    row = zone_feature_row(s, "office", 20.0, 19.9, 40.0, 600.0, s.weather[0], 0, 500.0, 0.0, temps)
    assert tuple(row) == FEATURE_COLUMNS
    assert row["neighbor_heat_flow_w"] == pytest.approx(30 * 2 + 25 * -2)
    assert row["equipment_w"] == 0.0
