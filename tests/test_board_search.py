from copy import deepcopy
import json
from pathlib import Path
import os
import pytest
from fastapi.testclient import TestClient
from buildset.api import app, facts
from buildset.fusion import BoardSearch
from buildset.evidence import Index
from lab import retrieval

client = TestClient(app)


def query(q, **kwargs):
    result = client.get("/api/search", params=dict(q=q, method="rrf", **kwargs))
    assert result.status_code == 200
    return result.json()


@pytest.mark.parametrize(
    "ref,net,pin,anchor",
    [("R26", "/UEXT_SCL", "17", "L3048"), ("R27", "/UEXT_SDA", "16", "L3847")],
)
def test_scoped_pair_and_source(ref, net, pin, anchor):
    result = query(ref + "의 풀업 저항값은 왜 문제가 되는가?", scope="Rev A")
    assert result["path"][:2] == ["U5." + pin, net]
    assert [(h["id"], h["anchor"]) for h in result["hits"]] == [
        (ref, anchor),
        ("pull-spec", "page=17"),
    ]
    assert "2.2k" in result["answer"] and "higher than 50kΩ" in result["answer"]
    assert "flash-U5" not in json.dumps(result)
    assert result["reason"] is None


def test_submitted_functions_are_called_before_graph(monkeypatch):
    sample = json.loads(Path("lab/cases/09.json").read_text())
    calls = []
    for name in ("fuse_ranks", "rank_evidence"):
        fn = getattr(retrieval, name)

        def record(case, fn=fn):
            calls.append(fn.__name__)
            return fn(case)

        monkeypatch.setattr(retrieval, name, record)
    response = query(sample["query"], graph=False)
    assert calls == ["fuse_ranks", "rank_evidence"]
    assert response["fusion"]["top"] == "R26"
    assert response["fusion"]["ranked"] == [hit["id"] for hit in response["hits"]]
    assert response["path"] == []


@pytest.mark.parametrize(
    "request_query",
    [
        "R26 Rev B",
        "revB R26",
        "Revision B2 R26",
        "R26 Rev A Rev C",
        "R260 풀업",
        "R26_A",
        "R26.1",
        "R26-1",
        "notacircuitterm",
    ],
)
def test_no_unverified_substitution(request_query):
    assert query(request_query)["hits"] == []


def test_scope_is_enforced_for_candidates_and_graph():
    assert query("R26", scope="foreign")["hits"] == []
    assert (
        client.get("/api/search", params=dict(q="R26", scope="other")).status_code
        == 422
    )
    idx = Index(facts)
    for key, changes in [
        ("other-tenant", dict(tenant="external")),
        ("prior", dict(project="Rev B")),
        ("untagged", dict(project=None)),
    ]:
        idx.docs[key] = dict(
            idx.docs["R26"], id=key, text="R26 " + key + " R26", **changes
        )
    search = BoardSearch(facts, idx)
    row = search.search("R26")
    for key in ["other-tenant", "prior", "untagged"]:
        assert key not in search.ids and key not in json.dumps(row)
    idx.docs["pull-spec"]["tenant"] = "external"
    result = BoardSearch(facts, idx).search("R26 풀업")
    assert [h["id"] for h in result["hits"]] == ["R26"]
    assert result["reason"] == "unverified_link"
    assert "pull-spec" not in json.dumps(result)


def test_connection_lost_and_evidence_not_assumed():
    f = deepcopy(facts)
    f["parts"]["R26"]["board"]["pads"][1]["net"] = "/OPEN"
    search = BoardSearch(f, Index(f))
    row = search.search("R26 풀업")
    assert row["reason"] == "unverified_link" and not row["path"]
    assert [h["id"] for h in row["hits"]] == ["R26"]
    assert [h["id"] for h in search.search("R27")["hits"]] == ["R27", "pull-spec"]


def test_renamed_branch_and_budget():
    f = deepcopy(facts)
    o = f["parts"].pop("R26")
    o["board"]["ref"] = "R805"
    f["parts"]["R805"] = o
    f["scope"]["pulls"] = ["R805", "R27"]
    search = BoardSearch(f, Index(f))
    assert [h["id"] for h in search.search("R805")["hits"]] == ["R805", "pull-spec"]
    pair = search.search("R805 R27")
    assert {h["id"] for h in pair["hits"]} == {"R805", "R27"} and pair[
        "reason"
    ] == "budget"


@pytest.mark.skipif(
    not all(
        (Path(os.getenv("RAW", "raw")) / k).exists() for k in ("gateAkicad_pcb", "g3")
    ),
    reason="pinned source files unavailable",
)
def test_pinned_board_and_pdf():
    from scripts.prepare import obj, raw
    from buildset.documents import candidates, page_region

    board = obj("gateAkicad_pcb", ["R26", "R27", "U5", "UEXT1"])
    for ref, part in board.items():
        assert part == facts["parts"][ref]["board"]
    for ref in ["R26", "R27"]:
        part, rule = query(ref)["hits"]
        assert part["anchor"] == "L" + str(board[ref]["start"])
        page = page_region(raw(rule["doc"]), int(rule["anchor"].split("=")[1]))
        assert any(
            r["quote"] in rule["text"] and r["limit"] == 50000
            for r in candidates(page["text"])
        )


def test_report_reproduces_evidence_sets():
    from scripts.verify_fusion import measure

    saved = json.loads(Path("reports/fusion.json").read_text())
    # Equal score ties can differ across BLAS versions, so compare membership.
    actual = measure()
    assert actual["complete_pairs"] == saved["complete_pairs"]
    assert actual["query_count"] == saved["query_count"]
    for row, expected in zip(actual["queries"], saved["queries"], strict=True):
        assert row["query"] == expected["query"]
        assert row["expected"] == expected["expected"]
        for key in row["top2"]:
            assert set(row["top2"][key]) == set(expected["top2"][key])
