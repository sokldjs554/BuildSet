import json
from copy import deepcopy
import pytest
from pathlib import Path
from lab import eval as exercise

pytestmark = pytest.mark.lab_ready


def sample():
    return json.loads(Path("lab/cases/10.json").read_text())


def test_score_bundle():
    case = sample()
    assert type(exercise.score_bundle(case)) is int
    assert exercise.score_bundle(case) == 1
    assert case == sample()


def test_audit_split():
    case = sample()
    assert exercise.audit_split(case) is False
    assert case == sample()


@pytest.mark.parametrize(
    "refs,expected",
    [([], 0), (["C26"], 1), (["A", "A", "A"], 1), (("X1", "X2", "X1"), 1)],
)
def test_single_event(refs, expected):
    case = dict(event="package-change", refs=refs)
    original = deepcopy(case)
    assert exercise.score_bundle(case) == expected
    assert case == original


@pytest.mark.parametrize(
    "train,test,expected",
    [
        (["a", "a"], ["b", "b"], True),
        (("a", "b"), ("c", "b"), False),
        ([], ["b"], False),
        (["a"], [], False),
        ([], [], False),
        (["change-1"], ["change-10"], True),
    ],
)
def test_split(train, test, expected):
    case = dict(train=train, test=test)
    original = deepcopy(case)
    assert exercise.audit_split(case) is expected
    assert case == original


@pytest.mark.parametrize(
    "field,invalid",
    [
        ("event", "  "),
        ("event", False),
        ("refs", "U5"),
        ("refs", [0]),
        ("refs", [""]),
        ("train", None),
        ("train", {"a"}),
        ("test", "abc"),
        ("test", ["a", " "]),
    ],
)
def test_invalid_ids(field, invalid):
    case = sample()
    case[field] = invalid
    fn = exercise.score_bundle if field in ("refs", "event") else exercise.audit_split
    with pytest.raises(ValueError):
        fn(case)


def test_identifiers_are_compared_literally():
    # Normalizing imported event labels is the adapter's responsibility.
    assert exercise.audit_split(dict(train=["event"], test=[" event "])) is True
