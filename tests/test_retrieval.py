import json
from copy import deepcopy
import pytest
from pathlib import Path
from lab import retrieval as exercise

pytestmark = pytest.mark.lab_ready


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


def test_empty_candidates():
    assert exercise.fuse_ranks({}) is None
    assert exercise.rank_evidence({}) == []


def test_duplicate_not_boosted_or_charged_a_rank():
    case = dict(sparse=["A", "A", "B"], dense=["B", "A"], query="B")
    assert exercise.fuse_ranks(case) == "B"
    assert exercise.rank_evidence(case) == ["B", "A"]


def test_non_tied_fusion_vs_exact_reference():
    case = dict(sparse=["A", "Z"], dense=["A", "X"], query="Z")
    assert exercise.fuse_ranks(case) == "A"
    assert exercise.rank_evidence(case) == ["Z", "A"]


@pytest.mark.parametrize("query", ["R260", "X-R26", "R26_A", "R26.1", "XR26"])
def test_exact_reference_boundaries(query):
    case = dict(query=query, sparse=["A", "R26"])
    assert exercise.rank_evidence(case) == ["A", "R26"]


def test_literal_special_characters_and_korean():
    assert exercise.rank_evidence(
        dict(query="r.2의 규격", dense=["A", "R.2", "RX2"])
    ) == ["R.2", "A"]


def test_sorted_ties_and_no_mutation():
    case = dict(query="none", sparse=["Z", "A"], dense=["A", "Z"])
    original = deepcopy(case)
    assert exercise.rank_evidence(case) == ["A", "Z"]
    assert exercise.fuse_ranks(case) == "A"
    assert case == original


@pytest.mark.parametrize(
    "case",
    [
        {"query": 0},
        {"sparse": "A"},
        {"dense": {}},
        {"dense": [" "]},
        {"sparse": [None]},
    ],
)
def test_reject_bad_inputs(case):
    for fn in [exercise.fuse_ranks, exercise.rank_evidence]:
        with pytest.raises(ValueError):
            fn(case)


def test_id_ranking_alone_does_not_imply_applicability():
    # A plausible distractor can outrank the spec without upstream scoping.
    case = dict(query="R26", sparse=["R26", "R27"], dense=["R27", "pull-spec", "R26"])
    assert exercise.rank_evidence(case) == ["R26", "R27"]
