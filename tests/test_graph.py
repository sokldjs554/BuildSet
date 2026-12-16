import json
from pathlib import Path
from lab import graph as exercise


def sample():
    return json.loads(Path("lab/cases/05.json").read_text())


def test_validate_edges():
    case = sample()
    assert exercise.validate_edges(case) == True
    assert case == sample()


def test_group_lineage():
    case = sample()
    assert exercise.group_lineage(case) == 2
    assert case == sample()
