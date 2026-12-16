import json
from pathlib import Path
from lab import paths as exercise


def sample():
    return json.loads(Path("lab/cases/06.json").read_text())


def test_trace_path():
    case = sample()
    assert exercise.trace_path(case) == {
        "path": ["U5.17", "/UEXT_SCL", "UEXT1.5"],
        "branches": ["R26"],
    }
    assert case == sample()
