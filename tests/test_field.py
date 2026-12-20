from contextlib import nullcontext
from types import SimpleNamespace
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from buildset.api import app
from buildset.rails import inspect
from buildset.supplier import compare, classify
from scripts import field_check as field, field_eks as eks


def test_supplier_case():
    req = dict(**field.sample(), scopes=["order-1"] * 3)
    client = TestClient(app)
    response = client.post("/api/supplier", json=req)
    assert response.status_code == 200
    assert field.summarize(response.json())["LED2"] == "dimension_conflict"
    assert all(x["status"] == "review" for x in response.json()["reviews"])
    for scope in ["order-2", ""]:
        req["scopes"][2] = scope
        assert client.post("/api/supplier", json=req).status_code == 422


@pytest.mark.parametrize(
    "key", ["mpn", "duplicate", "unknown", "note", "package", "duplicate-ref"]
)
def test_hold(key):
    d = field.sample()
    if key == "duplicate":
        d["placements"] *= 2
    elif key == "unknown":
        d["bom"].pop(0)
    elif key == "duplicate-ref":
        d["bom"][0]["refs"] *= 2
    elif key == "note":
        d["replies"][0]["note"] = "Confirm"
    else:
        d["placements"][0][key] = "other"
    row = compare(**d)["reviews"][0]
    assert row["reason"] == "unresolved_identity" and "proposed" not in row


def test_same_dimensions_not_approval():
    assert classify("L1.7-W0.6", "1.70x0.60mm") == "same_envelope_check_pads"


def test_auto_bounds_and_exclusion():
    data = field.fixture()
    (row,) = inspect(data, 1)
    assert (row["low"], row["high"], row["condition"]) == ("1.4", "3.6", "check_notes")
    for word in (b"Absolute Maximum Ratings", b"Storage Ratings"):
        assert not inspect(
            data.replace(b"Recommended Operating Conditions", word.ljust(32)), 1
        )


def test_field_scores():
    for name in (
        "dev",
        "held-first",
        "dev-retest",
        "held-retest",
        "confirm-first",
        "confirm-retest",
    ):
        for run in json.loads(Path(f"reports/field-{name}.json").read_text()).values():
            rows = [x for doc in run["docs"].values() for x in doc["rows"]]
            assert run["summary"] == dict(
                docs=len(run["docs"]),
                rows=len(rows),
                cells=2 * len(rows),
                correct=sum(a == b for x in rows for a, b in zip(x["gold"], x["ocr"])),
                layout=sum(x["layout"] for x in rows),
                complete=sum(x["complete"] for x in rows),
                extra=sum(doc["extra"] for doc in run["docs"].values()),
            )


@pytest.mark.parametrize(
    "error", ["context", "endpoint", "image", "rollout", "kube-transport", None]
)
def test_cluster_boundaries(monkeypatch, error):
    args = SimpleNamespace(
        context="test",
        namespace="space",
        region="region",
        cluster="cluster",
        image="image",
    )
    calls = []

    def mock(*cmd):
        calls.append(cmd)
        if "current-context" in cmd:
            return "other" if error == "context" else "test"
        if "view" in cmd:
            return json.dumps(
                {
                    "clusters": [
                        {
                            "cluster": {
                                "server": "https://test",
                                "insecure-skip-tls-verify": error == "kube-transport",
                            }
                        }
                    ]
                }
            )
        if cmd[0] == "aws":
            return "https://other" if error == "endpoint" else "https://test"
        assert cmd[1:5] == ("--context", "test", "--namespace", "space")
        assert cmd[5:7] == ("get", "deployment/buildset")
        return json.dumps(
            dict(
                metadata=dict(generation=1, uid="id"),
                spec=dict(
                    replicas=1,
                    template=dict(
                        spec=dict(
                            containers=[
                                dict(
                                    name="workstation",
                                    image="old" if error == "image" else "image",
                                )
                            ]
                        )
                    ),
                ),
                status=dict(
                    observedGeneration=1,
                    availableReplicas=1,
                    readyReplicas=int(error != "rollout"),
                    updatedReplicas=1,
                    replicas=1,
                ),
            )
        )

    def forward(kube):
        assert error is None
        return nullcontext(17316)

    monkeypatch.setattr(eks, "capture", mock)
    monkeypatch.setattr(eks, "tunnel", forward)
    if error:
        with pytest.raises(ValueError, match=error):
            eks.run(args, "release", None)
    else:
        assert eks.run(args, "release", lambda p, s: dict(port=p))["port"] == 17316
        assert len(calls) == 5


def test_return_rejects_wrong_or_partial_run():
    report = dict(mode="eks", commit="wrong", passed=True, checks={})
    for sha in ("right", "wrong"):
        with pytest.raises(ValueError):
            field.validate(report, sha, "eks")


def test_review_shared_unit_and_skip_other_reference():
    from buildset.rails import extra_rows

    def line(y, items):
        return [(s, [x, y, x + 3, y + 4]) for x, s in items]

    base = [
        line(10, [(5, "Recommended Operating Conditions")]),
        line(30, [(100, "MIN"), (150, "MAX"), (200, "UNIT")]),
        line(42, [(10, "AVDD to AVSS"), (100, "2.7"), (150, "5.25")]),
    ]
    tail = line(
        54,
        [
            (5, "Analog"),
            (20, "power"),
            (30, "supply"),
            (40, "AVSS to DGND"),
            (100, "–2.625"),
            (125, "0"),
            (150, "0.05"),
            (200, "V"),
        ],
    )
    rows = list(extra_rows(base + [tail], 300, 300))
    assert (
        len(rows) == 1 and rows[0]["high"] == "5.25" and "0.05" not in rows[0]["quote"]
    )
    for k, word in [(7, "mV"), (3, "IOVDD to DGND")]:
        other = tail.copy()
        other[k] = (word, tail[k][1])
        assert not list(extra_rows(base + [other], 300, 300))
