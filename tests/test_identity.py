import json
from pathlib import Path

import pytest

from lab import identity as exercise

pytestmark = pytest.mark.lab_ready


def sample():
    return json.loads(Path("lab/cases/04.json").read_text())


def test_resolve_instance():
    case = sample()
    assert exercise.resolve_instance(case) == "R26"
    assert case == sample()


def test_resolve_instance_all_reviewed_parts():
    facts = json.loads(Path("web/facts.json").read_text())
    for ref, part in facts["parts"].items():
        case = dict(project=facts["project"], root=facts["root"], symbol=part["symbol"])
        assert exercise.resolve_instance(case) == ref


def test_resolve_instance_order_and_other_project():
    case = sample()
    other, current = case["symbol"]["instances"]
    case["symbol"]["instances"] = [current, other]
    assert exercise.resolve_instance(case) == "R26"
    case.update(project=other["project"], root=other["path"].removeprefix("/"))
    assert exercise.resolve_instance(case) == "R33"


@pytest.mark.parametrize("field", ["project", "root"])
def test_resolve_instance_requires_both_keys(field):
    case = sample()
    case[field] = "unrelated"
    assert exercise.resolve_instance(case) is None


@pytest.mark.parametrize("duplicate_ref", ["R26", "R99"])
def test_resolve_instance_rejects_ambiguous_rows(duplicate_ref):
    case = sample()
    rows = case["symbol"]["instances"]
    rows.append({**rows[1], "ref": duplicate_ref})
    assert exercise.resolve_instance(case) is None


@pytest.mark.parametrize("ref", [None, "", "   ", 26])
def test_resolve_instance_invalid_reference(ref):
    case = sample()
    case["symbol"]["instances"][1]["ref"] = ref
    assert exercise.resolve_instance(case) is None


def test_resolve_instance_missing_instances():
    case = sample()
    del case["symbol"]["instances"]
    assert exercise.resolve_instance(case) is None


def test_match_footprint():
    case = sample()
    assert exercise.match_footprint(case) == "1fe7fee0-4710-4d29-9188-13ef962655c3"
    assert case == sample()


def test_match_footprint_reviewed_parts_in_reverse_order():
    facts = json.loads(Path("web/facts.json").read_text())
    boards = [part["board"] for part in reversed(facts["parts"].values())]
    for part in facts["parts"].values():
        case = dict(
            project=facts["project"],
            root=facts["root"],
            symbol=part["symbol"],
            candidates=boards,
        )
        assert exercise.match_footprint(case) == part["board"]["uuid"]


def test_match_footprint_requires_both_fields_on_one_candidate():
    case = sample()
    first, second = case["candidates"]
    first["path"], second["path"] = second["path"], first["path"]
    assert exercise.match_footprint(case) is None


def test_match_footprint_rejects_duplicate_binding():
    case = sample()
    rows = case["candidates"]
    rows.append({**rows[0], "uuid": rows[1]["uuid"]})
    assert exercise.match_footprint(case) is None


def test_match_footprint_ambiguous_instance():
    case = sample()
    rows = case["symbol"]["instances"]
    rows.append({**rows[1], "ref": "R99"})
    assert exercise.match_footprint(case) is None


def test_match_footprint_no_candidates():
    case = sample()
    del case["candidates"]
    assert exercise.match_footprint(case) is None


@pytest.mark.parametrize("target", ["symbol", "footprint"])
@pytest.mark.parametrize("invalid", [None, "", "  ", 17])
def test_match_footprint_rejects_invalid_uuid(target, invalid):
    case = sample()
    board = case["candidates"][0]
    if target == "symbol":
        case["symbol"]["uuid"] = invalid
        board["path"] = f"/{invalid}"
    else:
        board["uuid"] = invalid
    assert exercise.match_footprint(case) is None
