import json
from pathlib import Path
from lab import reading as exercise


def sample():
    return json.loads(Path("lab/cases/03.json").read_text())


def test_reconcile_readings():
    case = sample()
    assert exercise.reconcile_readings(case) == "review"
    assert case == sample()
