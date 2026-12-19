from copy import deepcopy
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from buildset.api import app, facts
from buildset import revisions
from scripts.prepare import raw

client = TestClient(app)


def test_pinned_impact_in_workstation():
    report = client.post("/api/check", json={"state": {}}).json()["results"]["fab"][
        "impact"
    ]
    [row] = report["rows"]
    assert row["ran"] == ["bom", "placement", "stencil"]
    assert row["reused"] == ["electrical"]
    assert row["checks"]["bom"]["missing"] == ["mpn"]
    assert report["matches_full"]


def test_evidence_reanchored_when_lines_move():
    a, b = deepcopy(facts["revision"])
    b.update(a, start=9999)
    b["pads"] = list(reversed(deepcopy(a["pads"])))
    b["pads"][0]["line"] = 10000
    report = revisions.compare([a], [b])
    assert report["counts"]["ran"] == 0
    assert report["rows"][0]["after_line"] == 9999
    assert report["matches_full"]


def test_net_change_and_broken_selector_detected(monkeypatch):
    a = deepcopy(facts["revision"][0])
    b = deepcopy(a)
    b["pads"][0]["net"] = "NEW_SIGNAL"
    row = revisions.compare([a], [b])["rows"][0]
    assert row["ran"] == ["electrical"]
    assert row["checks"]["electrical"]["evidence"]["connections"][0][2] == "NEW_SIGNAL"
    monkeypatch.setattr(revisions, "affected_checks", lambda case: [])
    report = revisions.compare([a], [b])
    assert not report["matches_full"]
    assert report["mismatches"] == [dict(uuid=a["uuid"], check="electrical")]


def test_removed_rows_retired_and_added_rows_evaluated():
    a, b = facts["revision"]
    old = dict(a, uuid="retired", ref="X2")
    new = dict(b, uuid="added", ref="X2")
    report = revisions.compare([a, old], [b, new])
    rows = {row["uuid"]: row for row in report["rows"]}
    assert report["matches_full"]
    assert rows["retired"]["checks"] == {} and rows["retired"]["retired"] == sorted(
        revisions.READS
    )
    assert rows["added"]["ran"] == sorted(revisions.READS)


@pytest.mark.parametrize(
    "change", [{"path": "/other"}, {"uuid": "different"}, {"uuid": ""}]
)
def test_incompatible_identity(change):
    a, b = facts["revision"]
    with pytest.raises(ValueError):
        revisions.compare([a], [dict(b, **change)])


def test_bad_uploads():
    part = '(footprint "0603" (uuid abc) (path "/a") (property "Reference" "L2"))'
    board = f"(kicad_pcb {part})"
    for invalid in [
        "",
        "bad",
        board.replace("/a", "/b"),
        f"(kicad_pcb {part} {part})",
        board.replace("abc", "xyz"),
    ]:
        assert (
            client.post(
                "/api/impact", files={"before": board, "after": invalid}
            ).status_code
            == 422
        )


@pytest.mark.skipif(
    not all(
        (Path(os.getenv("RAW", "raw")) / k).exists() for k in ("gg2pcb", "gfixpcb")
    ),
    reason="pinned KiCad sources unavailable",
)
def test_bonanza_whole_board():
    keys = ["gg2pcb", "gfixpcb"]
    response = client.post(
        "/api/impact", files={"before": raw(keys[0]), "after": raw(keys[1])}
    )
    assert response.status_code == 200, response.text[:400]
    report = response.json()
    assert report["sha256"] == [facts["sources"][k]["sha256"] for k in keys]
    assert report["counts"] == dict(
        matched=68, added=1, removed=9, ran=34, retired=36, reused=242, full=276
    )
    assert report["matches_full"] and report["mismatches"] == []
    row = next(r for r in report["rows"] if r["ref"] == "C26")
    assert row == revisions.compare(*[[r] for r in facts["revision"]])["rows"][0]
    assert (row["before_line"], row["after_line"]) == (11093, 10442)


def test_legacy_modules_and_unlinked_artwork():
    board = """(kicad_pcb (version 20171130)
      (module "part" (tstamp A) (path /ABC) (fp_text reference J1))
      (module "logo" (tstamp B) (fp_text reference G***)))"""
    after = board.replace("(tstamp B)", "(tstamp B) (path /unsafe)")
    report = client.post("/api/impact", files={"before": board, "after": after}).json()
    assert report["coverage"] == "partial"
    assert [r["ref"] for r in report["rows"]] == ["J1"]
    assert [r["side"] for r in report["unlinked"]] == ["before", "after"]
    assert report["counts"]["added"] == 0
    assert report["counts"]["removed"] == 0
    assert report["matches_full"]
    with pytest.raises(ValueError):
        revisions.compare_uploads([dict(facts["revision"][0], path="")], [facts["revision"][1]])


@pytest.mark.parametrize(
    "flag,expected",
    [
        ("dnp", ["bom", "electrical", "placement", "stencil"]),
        ("exclude_from_bom", ["bom"]),
        ("exclude_from_pos_files", ["placement"]),
        ("smd", []),
    ],
)
def test_population_change_both_directions(flag, expected):
    board = '(kicad_pcb (footprint "P" (uuid A) (path "/sym") (property "Reference" "R1") (attr smd)))'
    edited = board.replace("attr smd", "attr " + flag)
    for a, b in [(board, edited), (edited, board)]:
        report = client.post("/api/impact", files={"before": a, "after": b}).json()
        row, = report["rows"]
        assert row["ran"] == expected
        assert report["matches_full"]
        for check in row["checks"].values():
            assert not {"dnp_flag", "exclude_from_bom", "exclude_from_pos_files"}.intersection(check["missing"])


def test_per_board_limit(monkeypatch):
    from buildset import api

    board = '(kicad_pcb (footprint "P" (uuid A) (path "/sym") (attr smd)))'
    monkeypatch.setattr(api, "MAX_BYTES", len(board))
    for a, b, status in [(board, board, 200), (board+" ", board, 413), (board, board+" ", 413)]:
        assert client.post("/api/impact", files={"before": a, "after": b}).status_code == status
