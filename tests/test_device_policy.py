"""Replay the 12 submitted model labels against retrieval and the electrical API."""

from copy import deepcopy
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from buildset import api
from buildset.evidence import Index
from buildset.fusion import BoardSearch, pull_paths


CASES = json.loads(Path("tests/device_cases.json").read_text())
client = TestClient(api.app)


@pytest.mark.parametrize("case", CASES)
def test_label(case, monkeypatch):
    f = deepcopy(api.facts)
    f["parts"]["U5"]["board"]["value"] = case["label"]
    snapshot = deepcopy(f)
    expected = ["R26", "R27"] if case["allow"] else []
    assert sorted(pull_paths(f)) == expected
    idx = Index(f)
    search = BoardSearch(f, idx)
    for ref in ["R26", "R27"]:
        row = search.search(ref + " 풀업")
        assert [h["id"] for h in row["hits"]] == [ref] + (
            ["pull-spec"] if case["allow"] else []
        )
        if not case["allow"]:
            assert row["reason"] == "unverified_link"
            assert "pull-spec" not in idx.docs
            assert "pull-spec" not in str(search.search(ref + " 풀업", graph=False))
    monkeypatch.setattr(api, "facts", f)
    response = client.post("/api/check", json={"state": {"drive": "open-drain"}})
    assert response.status_code == 200
    result = response.json()
    assert result["conflicts"] == expected
    assert result["results"]["mode"]["status"] == (
        "discouraged" if expected else "unknown"
    )
    assert result["applicability"]["status"] == ("matched" if expected else "review")
    if not expected:
        row = result["results"]["pull/R26"]
        assert row["status"] == "unknown" and "quote" not in row and "source" not in row
    assert f == snapshot


def test_reviewed_rules_are_the_published_snapshot():
    rules = json.loads(Path("data/device_rules.json").read_text())
    assert rules == api.facts["device_rules"]
    assert len({(r["sha256"], r["page"], r["device"]) for r in rules}) == len(rules)
    for r in rules:
        assert r["manufacturer"] and r["revision"] and len(r["sha256"]) == 64
        assert r["device"] in r["labels"] and r["footprints"]
        for key in ["labels", "footprints", "bom_packages"]:
            assert all(isinstance(x, str) and x.strip() == x and x for x in r[key])
            assert len(set(r[key])) == len(r[key])


@pytest.mark.parametrize(
    "change, reason",
    [
        ("digest", "unregistered_document"),
        ("page", "unregistered_document"),
        ("duplicate", "ambiguous_document"),
        ("footprint", "unverified_footprint"),
        ("sch", "unregistered_schematic_label"),
    ],
)
def test_stale_retrieval_and_warm_check_cannot_reuse_approval(
    monkeypatch, change, reason
):
    f = deepcopy(api.facts)
    monkeypatch.setattr(api, "facts", f)
    monkeypatch.setattr(api, "memos", api.OrderedDict())
    index = Index(f)
    state = {"mount": {"R26": "on", "R27": "off"}}
    assert client.post("/api/check", json={"state": state}).json()["conflicts"] == [
        "R26"
    ]
    if change == "digest":
        f["sources"]["g3"]["sha256"] = "0" * 64
    elif change == "page":
        f["scope"]["source"]["page"] += 1
    elif change == "duplicate":
        f["device_rules"] *= 2
    elif change == "footprint":
        f["parts"]["U5"]["board"]["package"] = "other"
    else:
        f["parts"]["U5"]["symbol"]["value"] = "TXB01080"
    assert "pull-spec" not in BoardSearch(f, index).docs
    warm = client.post("/api/check", json={"state": state, "before": state}).json()
    cold = client.post("/api/check", json={"state": state}).json()
    assert warm["results"] == cold["results"]
    assert warm["applicability"]["reason"] == reason
    assert warm["results"]["pull/R26"]["status"] == "unknown"
    assert warm["results"]["pull/R27"]["status"] == "excluded"
    assert warm["conflicts"] == []


@pytest.mark.skipif(
    not all(
        Path("raw", k).is_file() for k in ("gateAkicad_pcb", "gateAkicad_sch", "g3")
    ),
    reason="requires pinned sources",
)
def test_upload_uses_actual_bytes_and_driver_across_documents():
    files = {
        k: Path("raw", v).read_bytes()
        for k, v in dict(
            schematic="gateAkicad_sch", pcb="gateAkicad_pcb", datasheet="g3"
        ).items()
    }
    files["bom"] = b"Ref,Value,DNP\nR26,56k,NO\nR27,2k2,DNP\n"

    def run(**replacements):
        resp = client.post(
            "/api/analyze",
            files={**files, **replacements},
            data={"binding": Path("data/binding.json").read_text()},
        )
        assert resp.status_code == 200, resp.text
        return resp.json()

    good = run()
    assert good["applicability"]["revision"] == "SCES643L"
    assert good["records"][0]["status"] == "within"
    for change, why in [
        (
            dict(pcb=files["pcb"].replace(b"TXB0108PWR(TSSOP-20)", b"TXB01080")),
            "unregistered_pcb_label",
        ),
        (
            dict(
                schematic=files["schematic"].replace(
                    b"TXB0108PWR(TSSOP-20)", b"TXB01080"
                )
            ),
            "unregistered_schematic_label",
        ),
        (dict(bom=files["bom"] + b"U5,TXB01080,NO\n"), "unregistered_bom_label"),
        (dict(bom=files["bom"] + b"U5,TXB0108,DNP\n"), "driver_not_fitted"),
        (
            dict(
                bom=b"Ref,Value,DNP,Footprint\nU5,TXB0108,NO,QFN\nR26,56k,NO,\nR27,2k2,DNP,\n"
            ),
            "unverified_bom_package",
        ),
        (
            dict(datasheet=files["datasheet"] + b"\n% unreviewed copy\n"),
            "unregistered_document",
        ),
    ]:
        held = run(**change)
        assert held["applicability"]["reason"] == why
        assert held["limits"] == held["boxes"] == []
        assert held["mode"]["status"] == "unknown"
        a, b = held["records"]
        assert a["reason"] == why and a["status"] == a["electrical_status"] == "unknown"
        assert b["status"] == "excluded"
        assert "quote" not in a and "threshold" not in a
        if why == "driver_not_fitted":
            # CAD still shows the copper. The populated circuit has no driver.
            assert a["paths"] == good["records"][0]["paths"]
            assert a["busreach"] == {"path": [], "branches": [], "unknown_branches": []}
        else:
            assert a["busreach"] == good["records"][0]["busreach"]
        assert a["assembly"] == 56000 and a["discrepancy"]


def test_another_customer_requires_its_own_aliases_and_document():
    f = deepcopy(api.facts)
    s = f["scope"]
    s["device"] = "EXAMPLE42"
    f["parts"]["U5"]["board"]["value"] = "EXAMPLE42-R"
    f["parts"]["U5"]["symbol"]["value"] = "EXAMPLE42"
    f["parts"]["U5"]["board"]["package"] = "Package-R"
    f["sources"]["g3"]["sha256"] = "1" * 64
    assert pull_paths(f) == {}
    f["device_rules"].append(
        dict(
            device="EXAMPLE42",
            manufacturer="Example",
            revision="spec-r1",
            sha256="1" * 64,
            page=17,
            labels=["EXAMPLE42", "EXAMPLE42-R"],
            footprints=["Package-R"],
            bom_packages=[],
        )
    )
    assert sorted(pull_paths(f)) == ["R26", "R27"]
    f["parts"]["U5"]["board"]["value"] = "TXB0108"
    assert pull_paths(f) == {}


def test_review_replay_matches_published_results():
    from scripts.verify_device import replay

    report = replay()
    assert report == json.loads(Path("reports/device-review.json").read_text())
    assert report["correct"] == {"before": 8, "after": 12, "policy": 12}
    assert [
        case["label"]
        for case in report["results"]
        if case["before"] != case["expected"]
    ] == ["TXB01080", "TXB0108PWR", "TXB0108PWR(TSSOP-20)-X", "TXB0108 PWR(TSSOP-20)"]
