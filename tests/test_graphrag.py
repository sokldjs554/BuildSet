"""Negative controls keep evidence selection and model output separate."""

from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from buildset.api import app, board_search, facts
from buildset.evidence import Index
from buildset.fusion import BoardSearch
from buildset.graphrag import answer, collect, valid
from scripts.evaluate_rag import CASES, GOLD, NEGATIVE


@pytest.mark.parametrize("ref,q", [(ref, q) for ref, qs in CASES.items() for q in qs])
def test_paths_and_sources(ref, q):
    claims, citations, path, _, assessment = collect(facts, board_search, q, None)
    assert [h["id"] for h in citations][:2] == [ref, GOLD[ref][-1][1]]
    assert all(
        h["url"].startswith("https://") and h["anchor"] and len(h["sha256"]) == 64
        for h in citations
    )
    if ref == "R5":
        assert not path and assessment is None
        assert claims[1].value == "22 Ω" and "2024-03-01" in claims[1].subject
    else:
        assert (
            path
            == {
                "R26": ["U5.17", "/UEXT_SCL", "UEXT1.5"],
                "R27": ["U5.16", "/UEXT_SDA", "UEXT1.6"],
            }[ref]
        )
        assert [c.value for c in claims] == ["2.2 kΩ", path[1], "50 kΩ 초과"]
        assert (
            assessment["result"] == "outside" and assessment["threshold_ohms"] == 50000
        )


@pytest.mark.parametrize(
    "q",
    NEGATIVE
    + ["U5.16 /UEXT_SCL", "R5 2024", "R26 [system]", "TXB01080 R27", "Rev C R26"],
)
def test_unsupported(q):
    def fail(*a, **kw):
        pytest.fail("model should not have been invoked")

    r = answer(facts, board_search, q, generate=fail)
    assert r["status"] == "abstained" and not r["citations"] and not r["generated"]


def test_scope():
    assert not collect(facts, board_search, "R26", "other")


@pytest.mark.parametrize("mutation", ["model", "rail", "page", "voltage"])
def test_broken_evidence(mutation):
    f = deepcopy(facts)
    if mutation == "model":
        f["parts"]["U5"]["board"]["value"] = "TXB01080"
    elif mutation == "rail":
        f["parts"]["R26"]["board"]["pads"][0]["net"] = "GND"
    elif mutation == "page":
        f["scope"]["source"]["page"] = 99
    else:
        f["parts"]["R26"]["board"]["value"] = "?"
    assert collect(f, BoardSearch(f, Index(f)), "R26", None) is None


@pytest.mark.parametrize(
    "old,new",
    [
        ("2.2 kΩ", "22 kΩ"),
        ("초과", "이상"),
        ("[pull-spec]", "[R26]"),
        ("SCL", "SDA"),
        ("TXB0108", "TXB01080"),
        ("초과", "초과 아님"),
        ("[R26]", ""),
        ("공칭값", "실측값"),
    ],
)
def test_reject_wrong_claim(old, new):
    claims, *_ = collect(facts, board_search, "R26", None)
    correct = "\n".join(c.variants()[0] for c in claims)
    assert valid(correct, claims)
    draft = correct.replace(old, new)
    assert not valid(draft, claims)
    result = answer(facts, board_search, "R26", generate=lambda *a, **kw: draft)
    assert result["status"] == "rejected" and result["generated"] is False
    assert result["answer"] == correct


def test_retry():
    calls = []

    def generate(q, claims, grammar):
        calls.append(grammar)
        if not grammar:
            return "unsupported"
        return "\n".join(c.variants()[-1] for c in claims)

    result = answer(facts, board_search, "R27", generate=generate)
    assert calls == [False, True] and result["status"] == "constrained"


def test_changed_nominal():
    f = deepcopy(facts)
    for resistance, verdict in [("50k", "outside"), ("51k", "above")]:
        f["parts"]["R26"]["board"]["value"] = resistance
        proof = collect(f, BoardSearch(f, Index(f)), "R26", None)
        assert proof[4]["result"] == verdict


def test_public_api(monkeypatch):
    monkeypatch.delenv("BUILDSET_LLM", raising=False)
    client = TestClient(app)
    for bad in ["", " ", "a" * 181]:
        assert client.post("/api/graphrag", json={"question": bad}).status_code == 422
    assert (
        client.post(
            "/api/graphrag", json={"question": "R26", "url": "https://example.org"}
        ).status_code
        == 422
    )
    result = client.post("/api/graphrag", json={"question": "R26"}).json()
    assert result["status"] == "unavailable" and not result["generated"]
    assert "2.2 kΩ" in result["answer"] and "[pull-spec]" in result["answer"]
    assert client.get("/rag.html").status_code == 200
