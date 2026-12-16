import json
from pathlib import Path
from lab import identity as exercise


def sample():
    return json.loads(Path("lab/cases/04.json").read_text())


def test_resolve_instance():
    case = sample()
    assert exercise.resolve_instance(case) == "R26"
    assert case == sample()


def test_match_footprint():
    case = sample()
    assert exercise.match_footprint(case) == "1fe7fee0-4710-4d29-9188-13ef962655c3"
    assert case == sample()
