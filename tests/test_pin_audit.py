import json
import subprocess
from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from buildset.api import app
from buildset.gates import inspect_channel, pin_references
from buildset.workbench import Query, bundle, run


def test_traces_are_separate_from_loops():
    r = run(Query(kind="signal", board="f06", signal="VSENSOR"))
    assert sorted(p["net"] for p in r["channels"]["R3"]) == ["SCL", "SDA"]
    [loop] = r["audit"]["R3"]["same_net"]
    assert loop["gate"] == "G$3" and loop["net"] == "VSENSOR"
    assert {loop["start"], loop["end"]} == {"3", "6"}
    assert "VSENSOR" not in next(row[2] for row in r["rows"] if row[0] == "R3")


def test_pin_swap_holds_channel_and_does_not_change_bundle():
    client = TestClient(app)
    q = dict(kind="signal", board="f11", signal="TXLED")
    before = client.post("/api/workbench", json=q).json()
    trial = client.post("/api/workbench", json=dict(q, swap_ref="R2")).json()
    assert before["rows"] == trial["rows"]
    assert before["channels"]["R2"][0]["net"] == "N$7"
    assert trial["channels"]["R2"] is None
    audit = trial["audit"]["R2"]
    assert (audit["reason"], audit["swap"], audit["simulated"]) == (
        "conflict",
        ["6", "1"],
        True,
    )
    assert [
        (e["schematic"], e["pcb"], e["pin_line"])
        for e in audit["evidence"]
        if e["schematic"] != e["pcb"]
    ] == [("N$1", "TXLED", 9123), ("TXLED", "N$1", 9245)]
    assert client.post("/api/workbench", json=q).json() == before
    for invalid in [
        dict(q, swap_ref="R999"),
        dict(q, swap_ref="R2", signal=""),
        dict(q, swap_ref="R2", kind="dc"),
        dict(q, board="f10", signal="LIS_SDA", swap_ref="R2"),
    ]:
        assert client.post("/api/workbench", json=invalid).status_code == 422


def test_parse_only_connected_schematic_pins():
    assert pin_references(b"""<drawing><sheet><nets><net name="CLK">
<segment><pinref part="R4" gate="A" pin="K"/></segment>
</net></nets></sheet><pinref part="R4" gate="A" pin="Z"/></drawing>""") == {
        "R4": [dict(gate="A", logical="K", net="CLK", line=2)]
    }


@pytest.mark.parametrize(
    "mode,reason",
    [
        ("none", "missing"),
        ("missing", "missing"),
        ("extra", "ambiguous"),
        ("duplicate", None),
        ("same-pad", None),
        ("swapped", "conflict"),
        ("collision", "ambiguous"),
        ("unmapped", "mapping"),
        ("unused", "mapping"),
    ],
)
def test_invalid_mapping_or_evidence_matches_javascript(mode, reason):
    b = deepcopy(bundle()["boards"]["f11"])
    pins = b["pinrefs"]["R2"]
    pads = b["pads"]["R2"]
    if mode == "none":
        del b["pinrefs"]
    if mode == "missing":
        pins.pop()
    if mode == "extra":
        pins.append(dict(pins[0], net="X"))
    if mode == "duplicate":
        pins.append(dict(pins[0]))
    if mode == "same-pad":
        pads.append(dict(pads[0]))
    if mode == "swapped":
        pins[0]["net"] = "X"
    if mode == "collision":
        pads.append(dict(pads[0], net="X"))
    if mode == "unmapped":
        b["binding"]["R2"].pop()
    if mode == "unused":
        pins.append(dict(pins[0], gate="absent"))
    paths, audit = inspect_channel(b, "TXLED", "R2")
    assert audit["reason"] == reason
    assert (paths is None) == (reason is not None)
    js = subprocess.run(
        [
            "node",
            "--input-type=module",
            "-e",
            """
    import {inspectChannel} from './web/workbench.mjs'
    import {readFileSync} from 'node:fs'
    console.log(JSON.stringify(inspectChannel(JSON.parse(readFileSync(0)), 'TXLED', 'R2')))
    """,
        ],
        input=json.dumps(b),
        capture_output=True,
        text=True,
        check=True,
    )
    assert [paths, audit] == json.loads(js.stdout)


def test_original_and_injected_observations_from_35_boards():
    import os
    from scripts.verify_pin_audit import measure

    if not all(os.getenv(k) for k in ("TRANSFER_RAW", "FINAL_RAW")):
        pytest.skip("public board corpus required")
    results = measure()
    assert results["paired_checks"] == 2656
    for key, boards, count, swaps, loops in [
        ("transfer", 11, 240, 64, 1),
        ("final-boards", 24, 408, 0, 0),
    ]:
        r = results[key]
        assert (r["boards"], r["queries"], r["loops"]) == (boards, count, loops)
        assert r["matches"] == r["duplicate"] == r["collision"] == r["missing"] == count
        assert r.get("held_swaps", 0) == r.get("swaps", 0) == swaps
