import json
from copy import deepcopy
import pytest
from pathlib import Path
from lab import impact as exercise

pytestmark = pytest.mark.lab_ready


def sample():
    return json.loads(Path("lab/cases/08.json").read_text())


def test_affected_checks():
    case = sample()
    assert exercise.affected_checks(case) == ["bom", "placement", "stencil"]
    assert case == sample()


@pytest.mark.parametrize(
    "field,value,expected",
    [
        ("package", "Other", ["bom", "placement", "stencil"]),
        ("value", "22uF", ["bom", "electrical"]),
        ("mpn", "", ["bom"]),
        ("at", [0, 1, 90], ["placement"]),
        ("layer", "F.Cu", ["placement", "stencil"]),
        ("start", 42, []),
        ("value", "4.7uF", []),
    ],
)
def test_individual_inputs(field, value, expected):
    case = sample()
    case["after"] = {**case["before"], field: value}
    first = deepcopy(case)
    assert exercise.affected_checks(case) == expected
    assert first == case


def test_both_sides_of_changed_dependencies():
    case = dict(
        before={"old_net": None, "stable": 0},
        after={"new_net": None, "stable": 0},
        reads={
            "z_old": ["old_net"],
            "a_new": ["new_net"],
            "both": ["old_net", "new_net"],
            "fixed": ["stable"],
            "other": [],
        },
    )
    assert exercise.affected_checks(case) == ["a_new", "both", "z_old"]


@pytest.mark.parametrize("side", ["before", "after"])
def test_entire_part_added_or_removed(side):
    case = sample()
    case[side] = {}
    assert exercise.affected_checks(case) == sorted(case["reads"])


def test_no_dependencies():
    assert exercise.affected_checks(dict(sample(), reads={})) == []


def test_nested_value_and_new_name():
    case = dict(
        before={"pins": [{"net": "A"}]},
        after={"pins": [{"net": "B"}]},
        reads={"check-pins": ["pins", "pins"], "other": ["net"]},
    )
    assert exercise.affected_checks(case) == ["check-pins"]
