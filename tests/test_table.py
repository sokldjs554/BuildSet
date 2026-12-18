import json
from copy import deepcopy
import pytest
from pathlib import Path
from lab import table as exercise


pytestmark = pytest.mark.lab_ready


def sample():
    return json.loads(Path("lab/cases/01.json").read_text())


def test_align_cells():
    case = sample()
    assert exercise.align_cells(case) == ["absolute", "operating"]
    assert case == sample()


def test_inherit_headers():
    case = sample()
    assert exercise.inherit_headers(case) == 1.95
    assert case == sample()


def test_pair_order_and_tie_break():
    case = sample()
    case["rows"].reverse()
    case["boxes"].reverse()
    original = deepcopy(case)
    assert exercise.align_cells(case) == ["absolute", "operating"]
    assert exercise.inherit_headers(case) == 1.95
    assert case == original
    case["boxes"] = [[10, 0, 20, 5], [0, 0, 8, 5]]
    assert exercise.align_cells(case) == ["absolute", "operating"]


@pytest.mark.parametrize(
    "box",
    [
        None,
        [0, 1, 2],
        [0, 0, 0, 3],
        [0, 3, 1, 2],
        [0, True, 1, 2],
        [0, 0, float("inf"), 1],
        [0, float("nan"), 1, 2],
        [0, 0, 10**400, 1],
    ],
)
def test_bad_geometry(box):
    case = sample()
    case["boxes"][0] = box
    for fn in (exercise.align_cells, exercise.inherit_headers):
        with pytest.raises(ValueError):
            fn(case)


def test_missing_box_and_missing_header():
    case = sample()
    case["boxes"].pop()
    with pytest.raises(ValueError):
        exercise.align_cells(case)
    case = sample()
    del case["rows"][1]["kind"]
    with pytest.raises(ValueError):
        exercise.inherit_headers(case)


@pytest.mark.parametrize(
    "change",
    [
        dict(signal="VCCQ"),
        dict(kind="absolute"),
        dict(unit="mV"),
        dict(guard=None),
        dict(low=2),
        dict(high=False),
        dict(high=float("nan")),
    ],
)
def test_no_fallback_to_absolute(change):
    case = sample()
    case["rows"][1].update(change)
    assert exercise.inherit_headers(case) is None


def test_two_possible_operating_conditions():
    case = sample()
    case["rows"].append(dict(case["rows"][1], guard="other", high=1.85))
    case["boxes"].append([1, 500, 100, 520])
    assert exercise.inherit_headers(case) is None


def test_empty_guard_is_a_candidate_not_a_condition_check():
    case = sample()
    case["rows"][1].update(guard="", high=2.1)
    assert exercise.inherit_headers(case) == 2.1
    del case["rows"][1]["guard"]
    assert exercise.inherit_headers(case) is None
