import json
import hashlib
import subprocess
import pytest
from fastapi.testclient import TestClient
from buildset.api import app
from buildset import production

client = TestClient(app)
HEADER = "Qty,References,Value,Package,DNP\n"
OLD = HEADER + "3,X4 X5 X6,4k7,0603,\n"
NOW = HEADER + "3,X4 X5,4k7,0603,\n"
POS = "Ref,Val,Package\nX4,4k7,0603\nX5,4k7,0603\n"
PCB = '(kicad_pcb\n (footprint "0603" (property "Reference" "X4"))\n (footprint "0603" (property "Reference" "X6")))'
SOURCE = dict(project="board", revision="B", variant="base", origin="cad-B")


def run(bom=NOW, pos=POS, previous=OLD, pcb=None, overrides=None):
    files = dict(bom=bom, placement=pos)
    sources = {"bom": SOURCE, "placement": SOURCE}
    if previous is not None:
        files["previous"] = previous
        sources["previous"] = dict(SOURCE, revision="A", origin="cad-A")
    if pcb is not None:
        files["pcb"] = pcb
        sources["pcb"] = SOURCE
    sources.update(overrides or {})
    return client.post("/api/production", data={"binding": json.dumps(sources)}, files=files)


@pytest.mark.parametrize("old,pos,pcb,expected", [
    (None, POS, None, "unknown"),
    (OLD, POS, None, "retained"),
    (OLD, POS + "X6,4k7,0603\n", None, "retained_pos"),
    (OLD, POS + "X6,4k7,0603\n", PCB, "retained_pcb"),
    (NOW.replace("3,X", "2,X"), POS, None, "qty_only"),
    (OLD.replace("3,X", "4,X"), POS, None, "prior_error"),
    (OLD.replace("4k7", "100k"), POS, None, "changed_part"),
    (OLD.replace("X", "Y"), POS, None, "ambiguous"),
    (None, POS.replace("X5", "X6"), None, "current_gap"),
])
def test_supported_explanations(old, pos, pcb, expected):
    report = run(previous=old, pos=pos, pcb=pcb).raise_for_status().json()
    [trace] = report["traces"]
    assert trace["code"] == expected
    assert trace["cause_status"] == "unconfirmed" and trace["hypotheses"]
    assert report["source_count"] == 1
    assert trace["delta"] == 1 and trace["line"] == 2
    keys = {item["key"] for item in report["reviews"]}
    assert keys == set(trace["review_keys"])
    assert keys >= {"bom", "purchase", "export"}
    if expected == "qty_only":
        assert not keys.intersection({"cad", "placement", "aoi", "stencil"})
    if expected == "retained_pcb":
        assert keys >= {"placement", "aoi", "cad", "change"}
        assert trace["removed"] == ["X6"]
        assert trace["evidence"][-1] == dict(
            ref="X6", previous_line=2, bom_line=None, placement_line=4, pcb_lines=[3],
            previous_dnp=False, current_dnp=None, issues=["extra"])
        assert report["sha256"]["previous"] == hashlib.sha256(old.encode()).hexdigest()
        assert report["sha256"]["pcb"] == hashlib.sha256(PCB.encode()).hexdigest()


def test_regroup_is_not_deletion():
    data = run(bom=NOW+"1,X6,4k7,0603,DNP\n").json()
    [trace] = data["traces"]
    assert trace["code"] == "split" and not trace["removed"]


def test_repair_and_invalid_count():
    fixed = run(bom=NOW.replace("3,X", "2,X")).json()
    assert fixed["traces"] == fixed["reviews"] == []
    [trace] = run(bom=NOW.replace("3,X", "N/A,X")).json()["traces"]
    assert trace["code"] == "invalid" and trace["delta"] is None


def test_dnp_must_not_imply_a_deleted_part():
    old = NOW.replace("3,X", "2,X")
    [trace] = run(bom=NOW.replace("0603,", "0603,DNP"), previous=old).json()["traces"]
    assert trace["code"] == "dnp" and trace["removed"] == []
    assert trace["dnp_changes"] == ["X4", "X5"]
    assert "assembly" in trace["review_keys"]


def test_mismatched_context_and_unavailable_tracer(monkeypatch):
    for key, src in [("previous", SOURCE), ("previous", dict(SOURCE, revision="A", variant="other")),
                     ("pcb", dict(SOURCE, revision="A")), ("pcb", dict(SOURCE, project="another"))]:
        assert run(pcb=PCB, overrides={key:src}).status_code == 409
    assert run(pcb=PCB.replace("X", "Y")).status_code == 409
    assert run(pcb="bad").status_code == 422
    assert run(previous=None, overrides={"previous": dict(SOURCE, revision="A")}).status_code == 422
    def unavailable(*args, **kwargs):
        raise subprocess.TimeoutExpired("node", 12)
    monkeypatch.setattr(production.subprocess, "run", unavailable)
    assert run().status_code == 503


def test_multiple_lines_preserve_distinct_review_scopes():
    before = OLD + "1,Z1,22k,0805,\n"
    after = NOW + "0,Z1,22k,0805,\n"
    report = run(after, POS + "Z1,22k,0805\n", before).raise_for_status().json()
    assert [(t["line"], t["delta"], t["code"]) for t in report["traces"]] == [
        (2, 1, "retained"), (3, -1, "qty_only")]
    rows = {r["key"]: r["bom_lines"] for r in report["reviews"]}
    assert rows["purchase"] == [2, 3] and rows["placement"] == [2]
    assert "stencil" not in rows


def test_package_gap_is_only_a_conditional_stencil_review():
    report = run(pos=POS.replace("0603", "0805")).raise_for_status().json()
    assert "stencil" in report["traces"][0]["review_keys"]
    assert report["traces"][0]["evidence"][0]["issues"] == ["package"]
