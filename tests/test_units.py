import json
from pathlib import Path
from lab import units as exercise


def sample():
    return json.loads(Path("lab/cases/02.json").read_text())


def test_parse_quantity():
    case = sample()
    assert exercise.parse_quantity(case) == 2200
    assert case == sample()


def test_parse_guard():
    case = sample()
    assert exercise.parse_guard(case) == False
    assert case == sample()
