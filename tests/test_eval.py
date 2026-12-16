import json
from pathlib import Path
from lab import eval as exercise


def sample():
    return json.loads(Path("lab/cases/10.json").read_text())


def test_score_bundle():
    case = sample()
    assert exercise.score_bundle(case) == 1
    assert case == sample()


def test_audit_split():
    case = sample()
    assert exercise.audit_split(case) == False
    assert case == sample()
