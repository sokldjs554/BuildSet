import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from buildset.api import app
from buildset.hierarchy import resolve, evidence
from buildset.rails import rows


def project():
    return {
        "device.kicad_sch": b"""(kicad_sch (uuid root)
    (sheet (uuid a) (property "Sheetfile" "c.kicad_sch"))
    (sheet (uuid b) (property "Sheetfile" "c.kicad_sch")))""",
        "c.kicad_sch": b"""(kicad_sch (uuid child)
    (symbol (uuid p) (at 1 2) (property "Reference" "R9")
     (instances (project "device" (path "/root/a" (reference "R1")) (path "/root/b" (reference "R2"))))))""",
        "device.kicad_pcb": b"""(kicad_pcb (net 1 "SCL")
    (footprint "r" (at 0 0) (path "/a/p") (uuid z) (property "Reference" "R1") (pad "1" (at 1 2) (net 1 "SCL")))
    (footprint "r" (at 0 0) (path "/b/p") (uuid y) (property "Reference" "R2") (pad "2" (at 2 3) (net 1 "SCL"))))""",
    }


def request(files):
    return TestClient(app).post(
        "/api/hierarchy",
        data={"project": "device", "query": "R2"},
        files=[("files", (k, v)) for k, v in files.items()],
    )


def test_repeated_instance():
    r = request(project()).json()
    assert r["sheets"] == 3 and r["answer"]["board_observation"] == ["R1"]
    assert r["answer"]["anchor"]["source"]["ref"] == "R2"
    assert r["answer"]["scope"] == "linked"
    for q in ("R3", "R1 R2", "R11"):
        assert evidence(r, q)["decision"] == "review"


@pytest.mark.parametrize(
    "old,new", [(b"/root/b", b"/other/b"), (b"device", b"unknown"), (b"R2", b"R9")]
)
def test_unbound_source(old, new):
    f = project()
    f["c.kicad_sch"] = f["c.kicad_sch"].replace(old, new)
    a = request(f).json()["answer"]
    assert (
        a["decision"] == "review"
        and not a["anchor"]["source"]
        and a["scope"] == "pcb_only"
    )


def test_duplicate_uuid_and_cycle():
    f = project()
    f["device.kicad_pcb"] = f["device.kicad_pcb"].replace(b"uuid y", b"uuid z")
    assert not any(p["source"] for p in resolve("device", f)["parts"])
    for path in (b"device.kicad_sch", b"../x", b"missing.kicad_sch"):
        f = project()
        f["device.kicad_sch"] = f["device.kicad_sch"].replace(b"c.kicad_sch", path)
        assert request(f).status_code == 422


def line(y, *items):
    return [(s, [x, y, x + 6, y + 4]) for x, s in items]


@pytest.mark.parametrize(
    "name,unit,high,ok",
    [
        ("A", "V", "3.6", True),
        ("B", "V", "3.6", False),
        ("A", "mV", "3.6", False),
        ("A", "V", "3..6", False),
    ],
)
def test_table_roles(name, unit, high, ok):
    row = line(
        20,
        (1, "VCCA"),
        (20, "Supply"),
        (35, "voltage"),
        (52, name),
        (107, "1.65"),
        (164, high),
        (200, unit),
    )
    body = [line(10, (86, "Min"), (145, "Max"), (200, "Unit")), row]
    for title, want in [
        ("Recommended Operating Conditions", ok),
        ("Absolute Maximum Ratings", False),
    ]:
        assert bool(list(rows([line(1, (1, title))] + body, 300, 300))) == want


def test_report_invariants():
    r = json.loads(Path("reports/extension-v4.json").read_text())
    for d in r["boards"].values():
        assert d["linked"] + sum(d["held"].values()) == d["pcb"]
        if "search" in d:
            s = d["search"]
            assert all(
                sum(x[k] for x in s["trials"]) == s[k]
                for k in (
                    "graph_exact",
                    "pcb_exact",
                    "flat_exact",
                    "scan_exact",
                    "review",
                )
            )
            for k, n in s["top1"].items():
                assert n == sum(x["ref"] == x[k] for x in s["trials"])
    assert all(x["fitted"] == "unknown" for x in r["revision"]["records"])


def test_report_search_budget_and_unseen_ids():
    from buildset.hierarchy import exact_candidate

    assert exact_candidate("look at R2 now", ["R12", "R2"]) == "R2"
    assert exact_candidate("look at R12", ["R1", "R2"]) is None
    assert exact_candidate("R1 R2", ["R2"]) is None
    r = json.loads(Path("reports/extension-v4.json").read_text())
    for b in r["boards"].values():
        for row in b.get("search", {}).get("trials", []):
            assert max(row["flat_hits"], row["graph_hits"]) <= row["available"] <= 3
    for d in r["pdf"].values():
        assert len(d["rows"]) == len(d["iou"]) == len(d["highlight_iou"])
