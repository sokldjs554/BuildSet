from copy import deepcopy

import pytest

from scripts.final_study import TASKS, TARGETS, summarize
from buildset.workbench import run, Query


def test_prompts_replay_against_workstation():
    r = {k: run(Query(kind=k, **q)) for k, q in TARGETS.items()}
    assert r["channel"]["status"] == "blocked"
    assert r["signal"]["channels"]["R2"][0]["net"] == "N$7"
    assert len(r["signal"]["rows"][0][2]) == 7
    assert r["dc"]["status"] == "within" and r["dc"]["margins"]["io_relative_v"] == 0
    assert r["release"]["mixed"]
    assert r["release"]["issues"][0]["ref"] == "R3"


def sample():
    return dict(
        schema="buildset-final-v2",
        commit="e" * 40,
        participant="P01",
        experience="yes",
        answers=[
            dict(
                task=k,
                answer="fixture",
                outcome="done",
                assisted="no",
                elapsed_ms=123,
                clicks=5,
                difficulty="3",
                input=dict(kind=k, **TARGETS[k]),
            )
            for k in TASKS
        ],
    )


def test_different_version_and_missing_version_excluded():
    primary = sample()
    other = deepcopy(primary)
    other.update(participant="P02", answers=other["answers"][::-1])
    assert (
        summarize([primary, other])["tasks"]["signal"]["unassisted_done_on_target"] == 2
    )
    for field, value in [
        ("commit", "b" * 40),
        ("commit", "unverified"),
        ("schema", "buildset-final-v1"),
    ]:
        with pytest.raises(ValueError):
            summarize([primary, {**other, field: value}])
    with pytest.raises(ValueError):
        summarize([{**primary, "commit": "unverified"}])


def test_self_declared_done_is_not_accuracy():
    record = sample()
    record["answers"][0]["input"]["enabled"] = 1
    record["answers"][1]["assisted"] = "yes"
    record["answers"][2]["input"] = None
    result = summarize([record])
    assert result["needs_manual_scoring"]
    assert [result["tasks"][k]["unassisted_done_on_target"] for k in TASKS] == [
        0,
        0,
        0,
        1,
    ]


def test_reproduction_rejects_untrusted_and_missing_sources(tmp_path):
    from scripts.reproduce import materialize, stable

    spec = dict(url="https://example.invalid/a", sha256="e" * 64)
    with pytest.raises(FileNotFoundError, match="--fetch"):
        materialize(tmp_path, "input", spec, False)
    with pytest.raises(ValueError, match="unsafe"):
        materialize(tmp_path, "../escape", spec, True)
    (tmp_path / "input").write_text("local changes")
    with pytest.raises(ValueError, match="digest"):
        materialize(tmp_path, "input", spec, True)
    assert (tmp_path / "input").read_text() == "local changes"
    assert stable({"rows": [{"exact": 3, "index_ms": 3}]}) == {"rows": [{"exact": 3}]}


def test_check_replay_matches_version_and_metrics():
    from scripts.audit_final import audit, read
    from scripts.check_replay import validate

    version = "f" * 40
    report = dict(
        commit=version,
        tracked_changes=False,
        full=False,
        checked_files=48,
        python="3.12",
        arch="arm64",
        system="Darwin",
        dev=read("dev")["total"],
        held=read("held")["total"],
        saved_metrics=audit(),
    )
    report["dev"]["graph"]["total_ms"] = 100
    assert validate(report, version) == "boards"
    for key, value in [
        ("tracked_changes", True),
        ("full", True),
        ("commit", "0" * 40),
        ("checked_files", 47),
        ("saved_metrics", {}),
        ("held", {}),
    ]:
        with pytest.raises(ValueError):
            validate(dict(report, **{key: value}), version)
    report["held"]["graph"]["fp"] = False
    with pytest.raises(ValueError):
        validate(report, version)
