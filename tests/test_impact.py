import json
from pathlib import Path
from lab import impact as exercise


def sample():
    return json.loads(Path("lab/cases/08.json").read_text())


def test_affected_checks():
    case = sample()
    assert exercise.affected_checks(case) == ["bom", "placement", "stencil"]
    assert case == sample()
