import json
from copy import deepcopy
import pytest
from pathlib import Path
from lab import review as exercise

pytestmark = pytest.mark.lab_ready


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


@pytest.mark.parametrize("fn", [exercise.apply_review, exercise.replay_snapshot])
def test_order_and_deep_isolation(fn):
    case = sample()
    case["before"].update(evidence={"links": [{"page": 17}]})
    case["before"]["mount"]["R27"] = "on"
    first = case["events"][0]
    case["events"] += [dict(first, key="R27"), dict(first, value="unknown")]
    original = deepcopy(case)
    state = fn(case)
    assert state["mount"] == {"R26": "unknown", "R27": "off"}
    state["evidence"]["links"][0]["page"] = 0
    state["mount"].clear()
    assert case == original
    assert fn(case) == exercise.apply_review(original)
    assert (
        fn(dict(case, events=list(reversed(case["events"]))))["mount"]["R26"] == "off"
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"kind": "approval"},
        {"kind": "exception"},
        {"kind": "correction"},
        {"field": "ohms"},
        {"key": "R999"},
        {"key": " "},
        {"value": True},
        {"value": "DNP"},
        {"extra": "note"},
    ],
)
def test_invalid_event_after_valid_event_is_atomic(changes):
    case = sample()
    case["events"].append(dict(case["events"][0], **changes))
    original = deepcopy(case)
    for fn in [exercise.apply_review, exercise.replay_snapshot]:
        with pytest.raises(ValueError):
            fn(case)
        assert case == original


@pytest.mark.parametrize(
    "change",
    [
        {"before": None},
        {"before": {"mount": []}},
        {"events": {}},
        {"events": [{}]},
        {"events": [None]},
    ],
)
def test_malformed_case(change):
    with pytest.raises(ValueError):
        exercise.replay_snapshot(dict(sample(), **change))


def test_empty_log_is_an_independent_copy():
    case = dict(sample(), events=())
    snapshot = exercise.replay_snapshot(case)
    assert (
        snapshot == case["before"] and snapshot["mount"] is not case["before"]["mount"]
    )


def test_repeated_set_is_idempotent():
    case = sample()
    case["events"] *= 3
    assert exercise.apply_review(case) == exercise.replay_snapshot(sample())
