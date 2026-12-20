import json
import os
import subprocess
from itertools import product
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from buildset.api import app
from buildset.workbench import Query, bundle, run
from scripts.transfer import measure


def queries():
    d = bundle()
    for i in range(len(d["channels"])):
        for switch, pop in product([True, False, None], repeat=2):
            yield dict(kind="channel", index=i, enabled=switch, mounted=pop)
    for board, b in d["boards"].items():
        for signal in [*b["nets"], "__missing__"]:
            yield dict(kind="signal", board=board, signal=signal)
    for i in range(3):
        for v, t in [(1.8, 0.05), (1.8, 0.05001), (2.5, 0), (3.3, 0.1), (None, 0)]:
            for io in [1.81, 1.81001, None, 1.7]:
                yield dict(
                    kind="dc",
                    index=i,
                    volts=v,
                    tolerance=t,
                    io=io,
                    io_tolerance=0,
                    ripple_mv=None if io is None else 50,
                )
    for variant, v in d["releases"].items():
        for x, y in product(v, repeat=2):
            yield dict(kind="release", variant=variant, bom_rev=x, pos_rev=y)
    peers = json.loads(Path("reports/deep/peers.json").read_text())
    for r in peers["resistance"]:
        yield dict(kind="fields", notation=r["raw"], flags={})
    for r in peers["population"]:
        yield dict(kind="fields", notation="R47", flags=r["input"])


def test_static_and_python_engines():
    questions = list(queries())
    out = subprocess.run(
        [
            "node",
            "--input-type=module",
            "-e",
            """
    import {readFileSync} from 'node:fs'
    import {evaluate} from './web/workbench.mjs'
    const d=JSON.parse(readFileSync('web/workbench.json'))
    console.log(JSON.stringify(JSON.parse(readFileSync(0)).map(q=>evaluate(d,q))))
    """,
        ],
        input=json.dumps(questions),
        text=True,
        capture_output=True,
        check=True,
    )
    for q, row in zip(questions, json.loads(out.stdout), strict=True):
        assert run(Query(**q)) == row, q


def test_api_queries():
    c = TestClient(app)
    for q in [
        dict(kind="signal", board="f11", signal="D13"),
        dict(kind="dc", volts=1.8, tolerance=0.05, io=1.82),
        dict(kind="channel", index=7, enabled=True, mounted=False),
        dict(kind="fields", notation="4,7K", flags={"DNP": "?"}),
    ]:
        assert c.post("/api/workbench", json=q).json() == run(Query(**q))
    for q in [
        dict(kind="dc", tolerance=5),
        dict(kind="channel", index=-1),
        dict(kind="channel", index=999),
        dict(kind="channel", enabled="off"),
        dict(kind="signal", board="invalid"),
    ]:
        assert c.post("/api/workbench", json=q).status_code == 422


@pytest.mark.skipif("TRANSFER_RAW" not in os.environ, reason="external corpus")
@pytest.mark.parametrize("split", ["dev", "held"])
def test_source_replay(split):
    measured = measure(split)
    frozen = json.loads(Path("reports/transfer", split + ".json").read_text())
    for key in measured:
        for metric in ["graph", "single", "two_pass", "exhaustive"]:
            for data in [measured, frozen]:
                data[key][metric].pop("ms")
    assert measured == frozen


def test_missing_and_duplicate_pad_links():
    from copy import deepcopy

    from buildset.gates import channels

    b = deepcopy(bundle()["boards"]["f11"])
    [r] = channels(b, "D13", "R2")
    assert (r["start"], r["end"], r["net"]) == ("8", "1", "N$1")
    b["binding"]["R2"].append(dict(b["binding"]["R2"][0]))
    assert channels(b, "D13", "R2") is None
    b["binding"]["R2"] = []
    assert channels(b, "D13", "R2") is None


def test_duplicate_pad_only_collapses_on_same_net():
    from copy import deepcopy
    from buildset.gates import channels

    b = deepcopy(bundle()["boards"]["f10"])
    assert len(b["pads"]["R2"]) == 3
    assert [p["net"] for p in channels(b, "LIS_SDA", "R2")] == ["3.3V"]
    b["pads"]["R2"][0]["net"] = "GND"
    assert channels(b, "LIS_SDA", "R2") is None


@pytest.mark.skipif(
    not (os.getenv("TRANSFER_RAW") and os.getenv("DEEP_RAW")),
    reason="optional public sources",
)
def test_bundle_from_pinned_sources():
    from scripts.workbench import build
    from scripts.verify_gates import measure

    assert json.loads(json.dumps(build())) == bundle()
    assert measure() == json.loads(Path("reports/transfer/gates.json").read_text())


def test_study_records_are_separate_from_automation():
    from scripts.final_study import summarize, TASKS

    record = dict(
        schema="buildset-final-v1",
        participant="P01",
        experience="yes",
        answers=[
            dict(
                task=k,
                answer="fixture",
                outcome="partial",
                elapsed_ms=123,
                clicks=5,
                difficulty="3",
            )
            for k in TASKS
        ],
    )
    assert summarize([record])["awaiting"] == ["P02"]
    with pytest.raises(ValueError):
        summarize([record, record])
    record["answers"][0]["answer"] = "AUTOMATED TEST ONLY"
    with pytest.raises(ValueError):
        summarize([record])
