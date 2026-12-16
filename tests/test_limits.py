import json
from pathlib import Path
from lab import limits as exercise


def sample():
    return json.loads(Path("lab/cases/07.json").read_text())


def test_check_limits():
    case = sample()
    assert exercise.check_limits(case) == {"operating": -1.35, "absolute": -0.8}
    assert case == sample()
