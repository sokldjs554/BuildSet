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


@pytest.mark.parametrize(
    "mutation",
    [
        "index",
        "redirect",
        "wrong_rev",
        "pin",
        "value",
        "notice",
        "date",
        "rule",
        "quote",
        "driver_dnp",
        "branch_dnp",
        "anchor",
        "cross_net",
        "sha",
        "text",
    ],
)
def test_unverified_claims_never_reach_generation(mutation):
    f = deepcopy(facts)
    parts = f["parts"]
    branch = parts["R26"]["board"]
    spec = f["scope"]["source"]["rows"][0]
    q = "R5" if mutation in {"notice", "date"} else "R26"
    if mutation == "redirect":
        f["sources"]["gateAkicad_pcb"]["url"] = "https://invalid.example/other"
    if mutation == "wrong_rev":
        f["project"] = "GateMateA1-EVB_Rev_B"
    if mutation == "pin":
        next(p for p in parts["U5"]["board"]["pads"] if p["pin"] == "17")["pin"] = "21"
    if mutation == "value":
        branch["value"] = "51k"
    if mutation == "notice":
        f["shipping"]["fix"] = 220
    if mutation == "date":
        f["shipping"]["before"] = "2025-03-01"
    if mutation == "rule":
        spec["limit"] = 500
    if mutation == "quote":
        spec["quote"] = "less than 50kΩ"
    if mutation == "driver_dnp":
        parts["U5"]["board"]["dnp_flag"] = True
    if mutation == "branch_dnp":
        branch["dnp_flag"] = True
    if mutation == "anchor":
        branch["start"] += 1
    if mutation == "sha":
        f["sources"]["gateAkicad_pcb"]["sha256"] = "0" * 64
    search = BoardSearch(f, Index(f))
    if mutation == "index":
        branch["value"] = "51k"
    if mutation == "cross_net":
        search.paths["R26"][0] = "U5.16"
    if mutation == "text":
        search.docs["R26"]["text"] = "R26 51k"

    def fail(*args, **kw):
        pytest.fail("unchecked input reached the model")

    r = answer(f, search, q, generate=fail)
    assert r["status"] == "abstained" and not r["citations"] and not r["generated"]


@pytest.mark.parametrize(
    "value,label,result",
    [
        ("50.00001k", "50.00001 kΩ", "above"),
        ("49.99999k", "49.99999 kΩ", "outside"),
        ("50k", "50 kΩ", "outside"),
    ],
)
def test_nominal_does_not_round_over_boundary(value, label, result):
    f = deepcopy(facts)
    f["parts"]["R26"]["board"]["value"] = value
    claims, *_, a = collect(f, BoardSearch(f, Index(f)), "R26", None)
    assert claims[0].value == label and a["result"] == result


@pytest.mark.parametrize(
    "q,ref",
    [
        ("R26의 풀업 저항값은 왜 문제가 되는가?", "R26"),
        ("R27이 데이터시트 권장값을 만족하나요?", "R27"),
        ("Rev A U5.17에 연결된 풀업 저항은?", "R26"),
        ("R5의 수정값을 알려주세요", "R5"),
        ("UEXT1.6의 풀업 저항이 권장 조건에 맞나요?", "R27"),
        ("GateMate A1-EVB Rev A R26의 신호는?", "R26"),
    ],
)
def test_natural_questions(q, ref, monkeypatch):
    monkeypatch.delenv("BUILDSET_LLM", raising=False)
    r = answer(facts, board_search, q)
    assert r["status"] == "unavailable" and r["citations"][0]["id"] == ref


@pytest.mark.parametrize(
    "q",
    [
        "R5 공지 발행일",
        "R5 공지 날짜",
        "R5 실장 확인",
        "R26 TXB01080의 규격은?",
        "R26은 50k인가요?",
        "U5.17 /UEXT_SDA 연결",
        "R26의 풀다운 조건",
    ],
)
def test_misleading_questions(q):
    assert answer(facts, board_search, q)["status"] == "abstained"


@pytest.mark.parametrize(
    "text",
    [
        "52.2 kΩ /UEXT_SCL 50 kΩ 초과",
        "2.2 kΩ /UEXT_SCL 150 kΩ 초과",
        "2.2 kΩ /UEXT_SCL2 50 kΩ 초과",
    ],
)
def test_score_rejects_embedded_values(text):
    from scripts.evaluate_rag import score

    assert not score(text, "R26")["required_tokens"]


def test_unreadable_reference_packet(tmp_path, monkeypatch):
    from buildset import rag_sources

    monkeypatch.setattr(rag_sources, "_ROOT", tmp_path)
    rag_sources._sources.cache_clear()
    try:
        r = answer(
            facts,
            board_search,
            "R26",
            generate=lambda *a, **kw: pytest.fail("no packet"),
        )
        assert r["status"] == "abstained"
    finally:
        rag_sources._sources.cache_clear()


def test_snapshot_replay():
    import json
    from pathlib import Path

    from scripts.evaluate_rag import score

    rows = json.loads(Path("reports/e18-rag.json").read_bytes())
    assert [r["q"] for r in rows["rows"]] == [q for qs in CASES.values() for q in qs]
    assert rows["abstentions"] == NEGATIVE
    for saved in rows["rows"]:

        def replay(q, claims, grammar, record=saved):
            return record["answer"] if grammar else record["draft"]

        r = answer(facts, board_search, saved["q"], generate=replay)
        assert (
            r["generated"]
            and r["status"] == saved["status"]
            and r["answer"] == saved["answer"]
        )
        assert score(saved["open_text"], saved["ref"]) == saved["open_score"]
        assert score(saved["answer"], saved["ref"]) == saved["score"]
        assert [[c["id"], c["anchor"]] for c in r["citations"]] == saved["anchors"]
