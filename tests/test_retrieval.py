import json
from pathlib import Path
from lab import retrieval as exercise


def sample():
    return json.loads(Path("lab/cases/09.json").read_text())


def test_fuse_ranks():
    case = sample()
    assert exercise.fuse_ranks(case) == "R26"
    assert case == sample()


def test_rank_evidence():
    case = sample()
    assert exercise.rank_evidence(case) == ["R26", "pull-spec"]
    assert case == sample()
