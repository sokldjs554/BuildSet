import json
from pathlib import Path
from lab import table as exercise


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
