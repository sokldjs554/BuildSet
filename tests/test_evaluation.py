import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from buildset.api import app, facts
from buildset.evaluation import voltage_summary
from scripts.verify_events import measure


client = TestClient(app)
baseline = dict(project="A", event="A-repair", revision="1")
sample = dict(
    project="B", event="B-repair", revision="2", expected=["X1", "X2"], predicted=["X1"]
)


def run(train, test, unit="project"):
    res = client.post(
        "/api/evaluate", json=dict(train=train, test=test, split_unit=unit)
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_units_are_independent_and_deduplicated():
    result = run([baseline], [sample, sample, dict(sample, predicted=["X1", "X1"])])
    assert result["valid"]
    m = result["metrics"]
    assert m["events"]["tp"] == 1
    assert m["events"]["f1"] == 1
    assert m["locations"]["tp"] == 1 and m["locations"]["fn"] == 1
    assert m["locations"]["f1"] == pytest.approx(2 / 3)
    assert m["exact_positive_events"] == 0


def test_two_positive_events_plus_false_alarm():
    miss = dict(sample, event="B-other", predicted=[])
    alarm = dict(sample, event="B-clear", expected=[], predicted=["X9"])
    m = run([baseline], [sample, miss, alarm])["metrics"]
    assert m["positive_events"] == 2
    assert m["events"] == dict(tp=1, fp=1, fn=1, precision=0.5, recall=0.5, f1=0.5)
    assert m["locations"]["fn"] == 3


def test_revision_mismatch_does_not_count_as_hit():
    a = dict(sample, revision="1", predicted=[])
    b = dict(sample, revision="2", expected=[])
    m = run([baseline], [a, b])["metrics"]
    assert m["events"]["tp"] == 0
    assert m["events"]["fp"] == m["events"]["fn"] == 1


def test_same_event_across_revisions_blocks_both_modes():
    test = dict(sample, project="A", event="  A-repair ", revision="2")
    for unit in ("event", "project"):
        out = run([baseline], [test], unit)
        assert not out["valid"] and out["metrics"] is None
        assert out["audit"]["event"]["overlap"] == ["A-repair"]


def test_same_project_distinct_events():
    case = dict(sample, project="A")
    assert run([baseline], [case])["metrics"] is None
    out = run([baseline], [case], "event")
    assert out["valid"] and out["audit"]["project"]["overlap"] == ["A"]


def test_shared_cause_across_projects_blocks_event_leak():
    out = run([baseline], [dict(sample, event=baseline["event"])])
    assert not out["valid"] and out["metrics"] is None


@pytest.mark.parametrize("train,test", [([], [sample]), ([baseline], []), ([], [])])
def test_empty_split_is_not_scored(train, test):
    assert run(train, test)["metrics"] is None


def test_undefined_metrics_stay_null():
    m = run([baseline], [dict(sample, expected=[], predicted=[])])["metrics"]
    assert m["events"]["f1"] is None and m["locations"]["precision"] is None


@pytest.mark.parametrize(
    "fields",
    [
        {"event": " "},
        {"predicted": [""]},
        {"expected": "X1"},
        {"expected": [False]},
        {"extra": 1},
    ],
)
def test_malformed_evaluation(fields):
    res = client.post(
        "/api/evaluate", json={"train": [baseline], "test": [{**sample, **fields}]}
    )
    assert res.status_code == 422


def test_voltage_site_missing_is_reported():
    response = client.post("/api/check", json={"state": {}}).json()
    row = response["voltage_event"]
    assert row["events"] == 1 and row["sites"] == 4
    assert row["conflicts"] == ["U2", "U3", "U4", "U5"]
    del response["results"]["supply/U5"]
    incomplete = voltage_summary(facts, response["results"])
    assert incomplete["unknown"] == ["U5"]
    assert incomplete["events"] == 1 and len(incomplete["conflicts"]) == 3


def test_selective_and_full_voltage_summary_agree():
    start = {"supply": 1.8, "tolerance": 0.05}
    end = dict(start, tolerance=0.06)
    first = client.post("/api/check", json=dict(state=start)).json()
    delta = client.post("/api/check", json=dict(state=end, before=start)).json()
    full = client.post("/api/check", json=dict(state=end)).json()
    assert first["voltage_event"]["events"] == 0
    assert delta["voltage_event"] == full["voltage_event"]
    assert delta["voltage_event"]["events"] == 1
    assert delta["voltage_event"]["event"] == first["voltage_event"]["event"]


def test_report_reproduces_split_controls():
    result = measure()
    assert result == json.loads(Path("reports/events.json").read_text())
    assert result["same_event_control"]["metrics"] is None
    assert result["separate_project_control"]["metrics"]["exact_positive_events"] == 1
    assert [x["events"] for x in result["observations"]] == [1, 1, 0, 1]
