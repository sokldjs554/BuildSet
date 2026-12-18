import pytest
from copy import deepcopy
import json
from pathlib import Path
from lab import graph as exercise


pytestmark = pytest.mark.lab_ready


def sample():
    return json.loads(Path("lab/cases/05.json").read_text())


def test_validate_edges():
    case = sample()
    assert exercise.validate_edges(case) is True
    assert case == sample()


def test_group_lineage():
    case = sample()
    assert exercise.group_lineage(case) == 2
    assert case == sample()


@pytest.mark.parametrize(
    "case",
    [
        None,
        [],
        {},
        {"origins": {}, "edges": None},
        {"origins": {"x": " "}, "edges": []},
        {"origins": {"": "a"}, "edges": []},
        {"origins": {"x": []}, "edges": []},
        {"origins": {"a": "a"}, "edges": []},
        {"origins": {"a": "b", "b": "a"}, "edges": []},
        {
            "origins": {"good": "root", "a": "b", "b": "c", "c": "a"},
            "edges": [["good", "root"]],
        },
        {"origins": {"a": "b"}, "edges": [["b", "a"]]},
        {"origins": {"a": "b"}, "edges": [["a", "c"]]},
        {"origins": {"a": "b", "c": "d"}, "edges": [["a", "d"]]},
        {"origins": {"a": "b"}, "edges": ["ab"]},
        {"origins": {"a": "b"}, "edges": [["a", "b", 1]]},
        {"origins": {"a": "b"}, "edges": [[[], "b"]]},
    ],
)
def test_invalid_graphs(case):
    before = deepcopy(case)
    assert exercise.validate_edges(case) is False
    assert exercise.group_lineage(case) is None
    assert case == before


@pytest.mark.parametrize(
    "case,count",
    [
        ({"origins": {}, "edges": []}, 0),
        ({"origins": {"bom": "cad", "pos": "cad"}, "edges": [["bom", "cad"]] * 3}, 1),
        ({"origins": {"bom": "export", "export": "cad"}, "edges": []}, 2),
        ({"origins": {"x": "a", "y": "b"}, "edges": [("y", "b")]}, 2),
    ],
)
def test_direct_origin_count(case, count):
    before = deepcopy(case)
    assert exercise.validate_edges(case) is True
    assert exercise.group_lineage(case) == count
    assert case == before


def test_long_chain_without_recursion():
    origins = {str(i): str(i + 1) for i in range(5000)}
    case = {"origins": origins, "edges": []}
    assert exercise.group_lineage(case) == 5000
    origins["5000"] = "2500"
    assert exercise.group_lineage(case) is None
