import json
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from buildset import api, reviews

client = TestClient(api.app)


def request():
    case = json.loads(Path("lab/cases/11.json").read_text())
    return dict(
        **case, project=api.facts["project"], variant="LOT-7", evidence="검토 요청 101"
    )


def apply(case):
    return client.post("/api/reviews/apply", json=case)


def replay(saved, variant="LOT-7"):
    return client.post("/api/reviews/replay", json=dict(record=saved, variant=variant))


def test_review_replay_full_vs_selective_and_source_unchanged():
    req = request()
    original = deepcopy(req)
    baseline = client.post("/api/check", json={"state": req["before"]}).json()
    applied = apply(req).json()
    record = applied["record"]
    assert record["request"]["before"]["mount"] == {"R26": "on"}
    assert record["snapshot"]["mount"] == {"R26": "off"}
    assert record["conflicts"] == ["R27"]
    assert applied["result"]["ran"] == ["pull/R26"]
    assert applied["result"]["results"]["pull/R26"]["status"] == "excluded"
    assert applied["result"]["results"]["pull/R27"] == baseline["results"]["pull/R27"]
    for _ in range(2):
        out = replay(record).json()
        assert out["record"] == record
        assert out["result"]["results"] == applied["result"]["results"]
        assert len(out["result"]["ran"]) > 1
    assert req == original
    assert client.post("/api/check", json={"state": req["before"]}).json() == baseline
    assert api.facts == json.loads(Path("web/facts.json").read_text())


def test_multistep_preserves_other_assumptions():
    req = request()
    req["before"].update(
        mount={"R26": "on", "R27": "unknown"},
        ohms={"R27": 56000},
        drive="push-pull",
        tolerance=0.05,
        lot="2024-01-03",
    )
    first = req["events"][0]
    req["events"] += [dict(first, key="R27"), dict(first, value="unknown")]
    saved = apply(req).json()["record"]
    assert saved["snapshot"]["mount"] == {"R26": "unknown", "R27": "off"}
    assert saved["snapshot"]["ohms"] == {"R27": 56000}
    assert replay(saved).json()["record"] == saved


@pytest.mark.parametrize(
    "change",
    [
        {"kind": "approval"},
        {"field": "drive"},
        {"key": "R5"},
        {"key": "R27"},
        {"expires": "2020-01-01"},
        {"value": "invalid"},
    ],
)
def test_invalid_change_does_not_partially_apply(change):
    req = request()
    req["events"].append({**req["events"][0], **change})
    response = apply(req)
    assert response.status_code == 422 and "record" not in response.json()


@pytest.mark.parametrize(
    "change,code",
    [
        ({"evidence": "  "}, 422),
        ({"variant": ""}, 422),
        ({"events": []}, 422),
        ({"project": "Rev B"}, 409),
        ({"expires_on": "2001-01-01"}, 409),
    ],
)
def test_metadata(change, code):
    assert apply({**request(), **change}).status_code == code


def test_reject_stale_or_edited_record():
    record = apply(request()).json()["record"]
    assert replay(record, "LOT-8").json() == {"detail": "variant_mismatch"}
    record["request"]["evidence"] = "changed"
    assert replay(record).json() == {"detail": "record_mismatch"}


@pytest.mark.parametrize("field", ["facts", "rules"])
def test_new_basis_requires_review(field, monkeypatch):
    saved = apply(request()).json()["record"]
    monkeypatch.setattr(
        api, "review_basis", api.review_basis.model_copy(update={field: "0" * 64})
    )
    assert replay(saved).json() == {"detail": "basis_mismatch"}


def test_expired_replay_is_held(monkeypatch):
    from datetime import datetime

    saved = apply(dict(request(), expires_on="2100-01-01")).json()["record"]

    class Future(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2100, 1, 2, tzinfo=tz)

    monkeypatch.setattr(reviews.datetime, "datetime", Future)
    assert replay(saved).json() == {"detail": "expired"}


def test_matching_snapshot_does_not_hide_different_evidence(monkeypatch):
    saved = apply(request()).json()["record"]
    original = api.node

    def drift(payload):
        report = original(payload)
        report["result"]["results"]["pull/R26"]["source"] = "new-source"
        return report

    monkeypatch.setattr(api, "node", drift)
    resp = replay(saved)
    assert resp.status_code == 409 and resp.json() == {"detail": "verdict_mismatch"}
