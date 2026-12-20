import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from buildset.api import app
from buildset.board_graph import BoardGraph
from buildset.conditional import dc_margin, route
from buildset.import_fields import fitted, resistor_value
from buildset.ledger import RevisionLedger
from buildset.production import Binding, ScopeMismatch
from buildset.releases import release_delta
from buildset.supply import _candidates


def result(k):
    return json.loads(Path("reports/deep", k + ".json").read_text())


def test_never_merge_same_net_names_across_scopes():
    board = b'<eagle><drawing><board><elements><element name="R9" value="12K"/></elements><signals><signal name="N$1"><contactref element="R9" pad="1"/></signal></signals></board></drawing></eagle>'
    sch = b'<eagle><drawing><schematic><parts><part name="R9" value="12K"/></parts><sheets><sheet><nets><net name="N$1"><segment><pinref part="R9"/></segment></net></nets></sheet></sheets></schematic></drawing></eagle>'
    g = BoardGraph("one", board, sch)
    assert g.ask("one", "N$1", "graph")["answer"] == ["R9", "12K"]
    assert not g.ask("two", "N$1", "graph")["evidence"]
    assert (
        BoardGraph("one", board, sch.replace(b"12K", b"10K")).ask(
            "one", "N$1", "graph"
        )["answer"]
        is None
    )


def test_channel_search_cycles_rails_and_unknown_states():
    pins = {
        "A": ["left"],
        "B": ["right"],
        "X": ["left", "middle"],
        "Y": ["middle", "right"],
        "Z": ["right", "left"],
    }
    pads = {
        k: [dict(pin=str(i), net=n) for i, n in enumerate(names)]
        for k, names in pins.items()
    }

    def run(links, rails={}):
        return route(
            pads,
            ("A", "0"),
            ("B", "0"),
            [(r, "0", "1", v) for r, v in links.items()],
            dict.fromkeys(pads, True),
            rails,
        )

    assert run(dict(X=True, Y=True, Z=None))["path"] == [
        "left",
        "X",
        "middle",
        "Y",
        "right",
    ]
    assert run(dict(X=True, Y=True), {"middle": "ground"})["status"] == "blocked"
    assert run(dict(X=None, Y=True)) == dict(status="review", path=[])
    assert run(dict(X=None, Y=False))["status"] == "blocked"
    pads["X"].append(dict(pin="0", net="bad"))
    assert run(dict(X=True, Y=True))["status"] == "review"


def test_correlated_supply_guard_and_missing_data():
    rating = dict(kind="operating", unit="V", low=1.71, high=3.6)
    args = dict(io_rule=dict(min_v=1.71, offset_v=0.1), io_tolerance=0)
    assert dc_margin(rating, 1.8, 0.05, io=1.81, **args)["status"] == "within"
    assert dc_margin(rating, 1.8, 0.05, io=1.810001, **args)["status"] == "violated"
    assert dc_margin(rating, 1.8, 0.05, **args)["status"] == "review"
    assert dc_margin(rating, 4, 0.05, **args)["status"] == "violated"
    with pytest.raises(ValueError):
        dc_margin(dict(rating, kind="absolute"), 1.8, 0)


def footprint(uid):
    return dict(
        uuid=uid,
        path="/" + uid,
        start=1,
        at=[1, 2],
        pads=[],
        layer="F.Cu",
        ref=uid,
        mpn="chip",
        package="0603",
        value="0R",
    )


def test_revision_quarantine_partial_receipt_and_stale_rejection():
    x, y = footprint("X"), footprint("Y")
    ledger = RevisionLedger("board", "base", "a", [x, y])
    b = [dict(x, dnp_flag=True), dict(y, path="/new")]
    assert ledger.advance("a", "b", b)["pending"] == 8
    r = ledger.advance("b", "c", b)
    assert r["full_equal"] and r["pair_only"] == 0 and r["carried_linked"] == 4
    for variant, rev, ids in [
        ("full", "c", ["X"]),
        ("base", "b", ["X"]),
        ("base", "c", ["X", "Y"]),
    ]:
        with pytest.raises(ValueError):
            ledger.acknowledge("board", variant, rev, "bom", "0" * 64, ids)
    assert len(ledger.pending) == 8
    ledger.acknowledge("board", "base", "c", "bom", "a" * 64, ["X"])
    assert ("X", "bom") not in ledger.pending and ("X", "placement") in ledger.pending
    with pytest.raises(ValueError):
        ledger.advance("b", "d", b)
    assert ledger.advance("c", "d", [x, b[1]])["pending"] == 8


def test_impact_property_is_not_attr():
    old = b'(kicad_pcb (footprint "0603" (uuid abc) (path "/a") (property "Reference" "L2") (property "DNP" "DNP")))'
    new = old.replace(b'"DNP" "DNP"', b'"DNP" ""')
    r = TestClient(app).post(
        "/api/impact?track_properties=true", files=dict(before=old, after=new)
    )
    assert r.status_code == 200
    [row] = r.json()["rows"]
    assert set(row["changes"]) == {"population_note"} and len(row["ran"]) == 4


def test_two_document_delta():
    def pair(v, variant="base"):
        scope = dict(project="demo", revision=v, variant=variant, origin="CAD")
        csv = f"Ref,Value\nR77,{v}\n".encode()
        return Binding(bom=scope, placement=scope), dict(bom=csv, placement=csv)

    assert len(release_delta(pair("4K"), pair("5K"))["changes"]) == 2
    with pytest.raises(ScopeMismatch):
        release_delta(pair("4K"), pair("5K", "full"))


def test_source_fields():
    for row in result("peers")["population"]:
        assert fitted(row["input"]) == row["gold"]
    for row in result("peers")["resistance"]:
        assert resistor_value(row["raw"]) == row["gold"]
    assert fitted({"In BOM": "yes", "Excluded from BOM": "yes"}) is None
    assert resistor_value("R_4K7_0603") == 4700


def test_absolute_table_cannot_be_a_supply_candidate():
    def line(y, words):
        return [(w, [x, y, x + 5, y + 8]) for x, w in words]

    lines = [
        line(10, [(1, "SPECIFICATIONS")]),
        line(20, [(100, "Min"), (150, "Typ"), (200, "Max"), (250, "Unit")]),
        line(
            30,
            [
                (1, "VDD"),
                (20, "Supply"),
                (45, "voltage"),
                (100, "2.0"),
                (200, "3.6"),
                (250, "V"),
            ],
        ),
    ]
    assert len(list(_candidates(lines, 300, 600))) == 1
    lines.insert(1, line(15, [(1, "Absolute"), (50, "Maximum")]))
    assert not list(_candidates(lines, 300, 600))


@pytest.mark.skipif("DEEP_RAW" not in os.environ, reason="optional pinned data")
def test_real_sources():
    from scripts.deep_circuit import margins, routes
    from scripts.deep_graph import measure
    from scripts.deep_history import pair
    from scripts.deep_inputs import source

    assert all(x["graph"]["exact"] for x in measure())
    assert all(r["status"] == r["gold"] for r in [*routes(), *margins()])
    for v in ["base", "full"]:
        assert (
            release_delta(pair(v, "7378ea3"), pair(v, "95c6056"))
            in result("history")["ducks"]
        )
    for row in result("layout"):
        r = TestClient(app).post(
            "/api/documents/pdf",
            params=dict(page=row["page"]),
            content=source(row["doc"] + ".pdf").read_bytes(),
        )
        assert r.status_code == 200
        candidate = r.json()["observations"]["supply_candidate"]
        if row["gold"] == "review":
            assert (
                candidate["status"] == "review" and len(candidate["alternatives"]) == 2
            )
        else:
            assert [candidate["low"], candidate["high"]] == row["gold"]


def test_recorded_metrics_and_retained_failures():
    from scripts.deep_summary import summarize

    measured = summarize(Path("reports/deep"))
    assert measured == result("summary")
    assert (
        measured["history"]["full"]
        == measured["history"]["reused"] + measured["history"]["ran"]
    )
    assert measured["history"]["equal"] == 4 and measured["history"]["mixed"] == 4
    assert measured["layout"]["other_candidates"] == 0
    assert (
        measured["vision"]["row_vlm"]["exact"] < measured["vision"]["cell_vlm"]["exact"]
    )
    for row in result("vision")["runs"]:
        if row["gold"]:
            assert len(row["reads"]) == 4
            for i in (0, 2):
                a, b = row["reads"][i : i + 2]
                assert a["png"] == b["png"]
                assert all(x["exact"] == (x["value"] == row["gold"][1]) for x in (a, b))
    for row in result("graph"):
        assert row["graph"]["exact"] and row["two_pass"]["exact"]
    for channel in result("circuit").values():
        assert all(r["status"] == r["gold"] for r in channel)


def test_new_layout_disagreement_is_review(monkeypatch):
    from buildset import readings

    monkeypatch.setattr(readings, "render_cell", lambda *args: b"pixels")
    monkeypatch.setattr(readings, "read_ocr", lambda png: "36")
    monkeypatch.setattr(readings, "read_vlm", lambda png: "3.6")
    obj = dict(
        page=1,
        vcc_table=dict(status="no_anchors"),
        supply_candidate=dict(status="candidate", high="3.6", cell=[1, 2, 3, 4]),
    )
    readings.verify_max(b"data", "document", obj, vlm=True)
    assert obj["supply_candidate"]["status"] == "reading_review"
    assert "comparison" not in obj["vcc_table"]
