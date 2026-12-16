import json
from pathlib import Path
from lab import review as exercise


def sample():
    return json.loads(Path("lab/cases/11.json").read_text())


def test_apply_review():
    case = sample()
    assert exercise.apply_review(case) == {"mount": {"R26": "off"}}
    assert case == sample()


def test_replay_snapshot():
    case = sample()
    assert exercise.replay_snapshot(case) == {"mount": {"R26": "off"}}
    assert case == sample()
