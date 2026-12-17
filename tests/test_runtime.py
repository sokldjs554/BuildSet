import json, os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from buildset.api import app, facts
from buildset.analysis import attach_busreach
from buildset.adapters import native, bom
from buildset.documents import candidates
from scripts.prepare import supply_annotation

client = TestClient(app)
raw = Path(os.getenv("RAW", "raw"))


def test_source_anchors():
    for ref, prop, at, pin, net, line in [
        ("R26", "R33", 3050, "17", "/UEXT_SCL", 11432),
        ("R27", "R34", 3849, "16", "/UEXT_SDA", 11430),
    ]:
        part = facts["parts"][ref]
        assert part["board"]["atLine"] == at
        assert part["symbol"]["ref"] == prop
        assert part["symbol"]["uuid"] == part["board"]["path"][1:]
        row = client.post("/api/check", json={"state": {}}).json()["results"][
            "pull/" + ref
        ]
        a = row["paths"][0]
        assert (a["net"], a["driver"]["pin"], a["driver"]["line"]) == (net, pin, line)
        assert len(row["paths"]) == 1


def test_input_changes_and_scope():
    before = {"ohms": {"R26": 50000}}
    first = client.post("/api/check", json={"state": before}).json()
    assert first["conflicts"] == ["R26", "R27"]
    after = {"ohms": {"R26": 50001}}
    update = client.post("/api/check", json={"state": after, "before": before}).json()
    assert update["ran"] == ["pull/R26"] and update["conflicts"] == ["R27"]
    assert (
        update["results"]
        == client.post("/api/check", json={"state": after}).json()["results"]
    )


@pytest.mark.parametrize(
    "body",
    [
        {"ohms": {"R26": -1}},
        {"mount": {"R1": "off"}},
        {"lot": "2024-02-31"},
        {"supply": -1},
        {"supply": True},
        {"tolerance": -0.01},
        {"tolerance": 5},
        {"tolerance": False},
        {"drive": "wild"},
    ],
)
def test_input_errors(body):
    assert client.post("/api/check", json={"state": body}).status_code == 422


def test_schematic_references():
    s = native(
        '(kicad_sch (uuid root)(symbol (uuid s1)(property "Reference" "R9")(instances (project "rev" (path "/root" (reference "R3"))))))',
        "sch",
    )
    assert s["objects"][0]["instances"][0]["ref"] == "R3"
    with pytest.raises(ValueError):
        native("(kicad_sch", "sch")


def test_input_formats():
    assert (
        client.post("/api/documents/bom", content=b"Ref,Value\nZ2,1k").json()[
            "observations"
        ]["Z2"]["line"]
        == 2
    )
    for kind in ["bom", "pcb", "sch", "pdf"]:
        assert client.post("/api/documents/" + kind, content=b"bad").status_code == 422
    with pytest.raises(ValueError):
        bom("Ref,Value\nA,1\nA,2")
    p = client.post(
        "/api/documents/pcb",
        content=b'(kicad_pcb (footprint "E" (property "Reference" "Y4") (pad "9" smd rect (net "AA"))))',
    ).json()
    assert p["observations"]["connections"] == {"AA": [["Y4", "9", 1]]}


def test_supply_annotation_not_first():
    s = '(kicad_sch (text "1.8V/3A" (at 4 1))(text "3.3V/3A" (at 40 41))(global_label "P" (shape output) (at 42 41)))'
    assert supply_annotation(s, "P")["nominal"] == 3.3
    with pytest.raises(ValueError):
        supply_annotation(s.replace("4 1", "40 42"), "P")


def test_unscoped_limits_not_accepted():
    assert not candidates("Supply Voltage VCC 1.3 to 1.8 V")
    r = candidates("Operating Ranges\nSupply Voltage VCC 1200 to 1800 mV")
    assert r[0]["high"] == 1.8 and candidates("higher than 2kΩ")[0]["limit"] == 2000


def test_search_abstention_and_citation():
    assert (
        client.get("/api/search", params={"q": "R26"}).json()["hits"][0]["id"] == "R26"
    )
    assert client.get("/api/search?q=notacircuitterm").json()["hits"] == []
    assert client.get("/api/search?q=R26&method=invalid").status_code == 422


@pytest.mark.skipif(
    not (raw / "gateAkicad_sch").exists(), reason="pinned raw sources unavailable"
)
def test_full_bundle():
    files = {
        k: (raw / v).read_bytes()
        for k, v in dict(
            schematic="gateAkicad_sch", pcb="gateAkicad_pcb", datasheet="g3"
        ).items()
    }
    binding = json.loads(Path("data/binding.json").read_text())

    def invoke(csv):
        return client.post(
            "/api/analyze",
            files={**files, "bom": csv},
            data={"binding": json.dumps(binding)},
        )

    x = invoke(Path("data/what-if.csv").read_bytes()).json()
    assert x["limits"][0]["limit"] == 50000 and x["page"] == 17
    assert [r["status"] for r in x["records"]] == ["within", "excluded"]
    scl, sda = x["records"]
    assert scl["busreach"] == {
        "path": ["U5.17", "/UEXT_SCL", "UEXT1.5"],
        "branches": ["R26"],
        "unknown_branches": [],
    }
    assert sda["busreach"] == {
        "path": ["U5.16", "/UEXT_SDA", "UEXT1.6"],
        "branches": [],
        "unknown_branches": [],
    }
    changed = invoke(b"Ref,Value,DNP\nR26,56k,DNP\nR27,2.2k,\n").json()
    clock, data = changed["records"]
    assert clock["status"] == "excluded"
    assert clock["busreach"]["path"] == scl["busreach"]["path"]
    assert clock["busreach"]["branches"] == []
    assert data["fitted"] == "unknown"
    assert data["busreach"]["branches"] == []
    assert data["busreach"]["unknown_branches"] == ["R27"]
    assert x["records"][0]["discrepancy"]
    assert x["anchors"]["R27"]["pcb"] == 3849
    for ref, anchor in x["anchors"].items():
        assert anchor["symbol_uuid"] == facts["parts"][ref]["symbol"]["uuid"]
        assert anchor["footprint_uuid"] == facts["parts"][ref]["board"]["uuid"]
    assert x["sources"]["pcb"] == facts["sources"]["gateAkicad_pcb"]["sha256"]
    assert "R27" in files["pcb"].decode().splitlines()[3857]
    binding["project"] = "wrong"
    assert invoke(Path("data/what-if.csv").read_bytes()).status_code == 422
    binding["project"] = facts["project"]
    # Keep the right reference but add a conflicting one on the same root.
    original = files["schematic"]
    line = b'(path "/' + facts["root"].encode() + b'"'
    start = original.index(facts["parts"]["R26"]["symbol"]["uuid"].encode())
    offset = original.index(line, start)
    files["schematic"] = (
        original[:offset] + line + b' (reference "X99") (unit 1))\n' + original[offset:]
    )
    assert invoke(Path("data/what-if.csv").read_bytes()).status_code == 422


@pytest.mark.parametrize("block", ["connector_dnp", "stop", "ambiguous"])
def test_busreach_rejects_unavailable_routes(block):
    scope = json.loads(Path("data/binding.json").read_text())
    custom = dict(scope=scope, parts=facts["parts"], bom={})
    result = client.post("/api/check", json={"state": {"mount": {"R26": "on"}}})
    record = result.json()["results"]["pull/R26"]
    assert record["status"] == "conflict"
    if block == "connector_dnp":
        custom["bom"]["UEXT1"] = {"dnp": "DNP"}
    elif block == "stop":
        scope["stop"].append("/UEXT_SCL")
    else:
        record["paths"].append(record["paths"][0].copy())
    attach_busreach(custom, {"R26": "on", "R27": "on"}, [record])
    assert record["status"] == "unknown"
    assert record["busreach"] == {"path": [], "branches": [], "unknown_branches": []}


@pytest.mark.skipif(
    not (raw / "gateAkicad_sch").exists(), reason="pinned raw sources unavailable"
)
def test_gatemate_whole_board_bindings():
    from collections import Counter
    from lab.identity import match_footprint, resolve_instance

    sch = native((raw / "gateAkicad_sch").read_text(), "sch")
    boards = native((raw / "gateAkicad_pcb").read_text(), "pcb")["objects"]
    linked = []
    unmatched = Counter()
    for symbol in sch["objects"]:
        case = dict(
            project=facts["project"], root=sch["root"], symbol=symbol, candidates=boards
        )
        uuid = match_footprint(case)
        if uuid is not None:
            linked.append(uuid)
        else:
            ref = resolve_instance(case)
            assert ref is not None
            if not ref.startswith("#"):
                unmatched[ref] += 1
    assert len(linked) == len(set(linked)) == 297
    assert set(linked) == {b["uuid"] for b in boards if b["path"]}
    markings = [b["ref"] for b in boards if not b["path"]]
    assert len(markings) == 7
    assert all(ref.startswith(("Sign_", "Logo_")) for ref in markings)
    assert unmatched == {"U1": 7, "RM1": 3, "RM2": 3, "RM3": 3}


def test_graph_relations():
    g = client.get("/api/graph").json()
    ids = {n["id"] for n in g["nodes"]}
    assert len(ids) == len(g["nodes"])
    assert all(e["source"] in ids and e["target"] in ids for e in g["edges"])
    assert (
        len({e["target"] for e in g["edges"] if e["relation"] == "derived_from"}) == 2
    )
    assert len({n["id"] for n in g["nodes"] if n.get("ref") == "U5"}) == 2


def test_explicit_reference_pair():
    assert {
        h["id"] for h in client.get("/api/search?q=R26%20R27").json()["hits"][:2]
    } == {"R26", "R27"}


@pytest.mark.skipif(not (raw / "z1").exists(), reason="pinned Winbond PDF unavailable")
def test_altlimit_original():
    from buildset.documents import page_region

    source = facts["voltage"]["source"]
    pdf = page_region((raw / source["doc"]).read_bytes(), 58, "Supply Voltage")
    assert source["page"] == 58 and len(pdf["boxes"]) == 2
    assert (
        candidates(pdf["text"])
        == source["rows"]
        == json.loads(Path("lab/cases/07.json").read_text())["ratings"]
    )


def test_altlimit_selective_recheck(monkeypatch):
    from buildset import api

    calls = []
    original = api.check_limits

    def observe(case):
        calls.append((case["volts"], case["tolerance"]))
        return original(case)

    monkeypatch.setattr(api, "check_limits", observe)

    def check(state, before=None):
        response = client.post("/api/check", json=dict(state=state, before=before))
        assert response.status_code == 200, response.text
        return response.json()

    before = {"supply": 1.8, "tolerance": 0.05}
    after = dict(before, tolerance=0.06)
    refs = {"supply/" + ref for ref in facts["voltage"]["pins"]}
    first = check(before)
    changed = check(after, before)
    assert set(changed["ran"]) == refs and len(refs) == 4
    for key in refs:
        assert first["results"][key]["status"] == "nominal"
        row = changed["results"][key]
        assert row["status"] == "conflict"
        assert {m["kind"]: m["margin"] for m in row["margins"]} == {
            "operating": -0.008,
            "absolute": 0.592,
        }
    other = check(dict(after, ohms={"R26": 12345}), after)
    assert other["ran"] == ["pull/R26"]
    assert calls == [(1.8, 0.05), (1.8, 0.06)]
    assert changed["results"] == check(after)["results"]
    assert calls[-1] == (1.8, 0.06) and len(calls) == 3
    u2 = check({"supply": 2.2})["results"]["supply/U2"]
    assert u2["status"] == "conflict" and u2["pin"]["line"] == 425225
    assert {m["kind"]: m["margin"] for m in u2["margins"]} == {
        "operating": -0.25,
        "absolute": 0.3,
    }
