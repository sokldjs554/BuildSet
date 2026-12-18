import hashlib
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from buildset.api import app
from buildset.production import compare_pair

client = TestClient(app)
RAW = Path(os.getenv("RAW", "raw"))
SCOPE = {"project": "board-X", "revision": "A", "variant": "pilot", "origin": "cad/A"}
BOM = "References,Value,Footprint,DNP\nR1 R2,1k,0402,\nR3,1k,0402,DNP\n"
POS = "Ref,Val,Package\nR1,1k,0402\nR2,1k,0402\n"


def upload(bom=BOM, pos=POS, **changes):
    binding = {"bom": SCOPE, "placement": {**SCOPE, **changes}}
    return client.post(
        "/api/production",
        data={"binding": json.dumps(binding)},
        files={"bom": bom, "placement": pos},
    )


def test_lineage_contract():
    case = json.loads(Path("lab/cases/05.json").read_text())
    result = client.post("/api/lineage", json=case).json()
    assert result["source_count"] == 2 and result["document_count"] == 4
    assert result["groups"]["head/full"] == ["dfullbom", "dfullpos"]
    case["edges"].append(["head/full", "dfullbom"])
    assert client.post("/api/lineage", json=case).json()["source_count"] is None
    assert (
        client.post("/api/lineage", json={"origins": {"a": "a"}, "edges": []}).json()[
            "valid"
        ]
        is False
    )
    assert (
        client.post("/api/lineage", json={"origins": {}, "edges": []}).json()[
            "source_count"
        ]
        == 0
    )


def test_linked_graph():
    graph = client.get("/api/graph").json()
    assert graph["lineage"]["source_count"] == 2
    assert len([e for e in graph["edges"] if e["relation"] == "derived_from"]) == 4


def test_shared_export_not_double_counted():
    result = upload().json()
    assert result["status"] == "match"
    assert result["count"] == result["placed"] == 2
    assert result["dnp"] == ["R3"]
    assert result["source_count"] == 1 and result["issues"] == []
    assert result["sha256"]["bom"] == hashlib.sha256(BOM.encode()).hexdigest()
    assert upload(origin="cad/B").json()["source_count"] == 2


def test_matching_totals_can_hide_two_errors():
    data = upload(pos=POS.replace("R2", "R3")).json()
    assert data["count"] == data["placed"] == 2 and data["source_count"] == 1
    assert data["missing"] == ["R2"] and data["extra"] == ["R3"]
    assert [
        (i["ref"], i["reason"], i["bom_line"], i["placement_line"])
        for i in data["issues"]
    ] == [("R2", "missing", 2, None), ("R3", "dnp_placed", 3, 3)]
    assert data["status"] == "review"


def test_missing_lineage_does_not_suppress_the_comparison():
    data = upload(pos=POS + "C7,1u,0603\n", origin=None).json()
    assert data["source_count"] is None and data["extra"] == ["C7"]
    assert data["status"] == "review"


def test_value_and_package_changes():
    result = upload(pos=POS.replace("R1,1k,0402", "R1,2k,0603")).json()
    assert result["status"] == "review"
    assert result["missing"] == result["extra"] == []
    assert [a["reason"] for a in result["issues"]] == ["value", "package"]


@pytest.mark.parametrize("field", ["project", "revision", "variant"])
def test_different_scope_never_compared(field):
    result = upload(**{field: "different"})
    assert result.status_code == 409 and "issues" not in result.json()


@pytest.mark.parametrize(
    "text",
    [
        "bad",
        "Ref\n",
        "Ref\nR1\nR1\n",
        "Ref,DNP\nR1,maybe\n",
        "Ref,Value\n,1k\n",
        "Ref,Value\nR1,1k,2k\n",
    ],
)
def test_bad_bom(text):
    assert upload(bom=text).status_code == 422


def test_invalid_lineage_preserves_missing_rows():
    data = compare_pair(
        {"A": {"line": 1, "dnp": ""}}, {}, {"bom": "placement", "placement": "bom"}
    )
    assert data["source_count"] is None and data["missing"] == ["A"]


@pytest.mark.skipif(not (RAW / "dbasebom").exists(), reason="source data unavailable")
def test_real_pairs():
    result = client.post("/api/check", json={"state": {}}).json()["results"]
    for group, count, excluded in [("dbase", 49, 18), ("dfull", 67, 0)]:
        a = (RAW / (group + "bom")).read_bytes()
        b = (RAW / (group + "pos")).read_bytes()
        live = upload(a, b).json()
        row = result["production/" + group + "bom"]
        for item in [row, live]:
            assert item["count"] == item["placed"] == count
            assert len(item["dnp"]) == excluded
            assert item["source_count"] == 1 and item["issues"] == []


def test_changed_file_rechecks_its_own_pair_and_retains_both_issues(monkeypatch):
    from buildset import api
    from copy import deepcopy
    from collections import OrderedDict

    facts = deepcopy(api.facts)
    monkeypatch.setattr(api, "facts", facts)
    monkeypatch.setattr(api, "memos", OrderedDict())
    state = {"state": {}}
    client.post("/api/check", json=state).raise_for_status()
    pos = facts["outputs"]["dbasepos"]
    pos["C22"] = pos.pop("C1")
    changed = client.post("/api/check", json={**state, "before": {}}).json()
    assert changed["ran"] == ["production/dbasebom"]
    pair = changed["results"]["production/dbasebom"]
    assert pair["missing"] == ["C1"] and pair["extra"] == ["C22"]
    assert pair["count"] == pair["placed"] == 49 and pair["source_count"] == 1
    assert any("dbasebom" in row for row in changed["todo"])
    full = client.post("/api/check", json=state).json()
    assert changed["results"] == full["results"] and changed["todo"] == full["todo"]


def test_all_injected_differences_reproduce_report():
    if not all(
        (RAW / key).exists()
        for key in ("dexport", "dfullbom", "dfullpos", "dbasebom", "dbasepos")
    ):
        pytest.skip("source data unavailable")
    from scripts.verify_lineage import measure

    assert measure() == json.loads(Path("reports/lineage.json").read_text())


def test_lineage_keeps_explicit_generations():
    origins = {"bill": "out", "pos": "out", "out": "CAD"}
    body = dict(origins=origins, edges=[["pos", "out"], ["pos", "out"]])
    result = client.post("/api/lineage", json=body).json()
    assert result["groups"] == {"out": ["bill", "pos"], "CAD": ["out"]}
    assert result["source_count"] == 2


def test_missing_placement_and_unavailable_provenance():
    done = upload(pos="Ref,Value\n").json()
    assert done["missing"] == ["R1", "R2"]
    unknown = upload(origin=None).json()
    assert (
        unknown["status"] == "review"
        and unknown["source_count"] is None
        and not unknown["issues"]
    )


@pytest.mark.parametrize("qty", ["1", "3", "2.5", "", "2e0", "-2"])
def test_quantity_mismatch_survives_matching_placement(qty):
    bom = f"Qty,References,Value,DNP\n{qty},R1 R2,1k,\n1,R3,1k,DNP\n"
    result = upload(bom=bom).json()
    assert result["status"] == "review"
    assert result["source_count"] == 1
    assert [(i["reason"], i["bom_line"]) for i in result["issues"]] == [("quantity", 2)]
    assert result["missing"] == result["extra"] == []


def test_quantity_includes_dnp_references():
    assert upload(bom="Quantity,Ref,DNP\n2.0,R1 R2,\n1,R3,DNP\n").json()["status"] == "match"
    assert upload(bom="Qty,Count,Ref\n1,1,R1").status_code == 422
