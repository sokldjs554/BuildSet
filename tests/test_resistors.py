from pathlib import Path
import os

from fastapi.testclient import TestClient
import pytest

from buildset.api import app
from buildset.documents import candidates
from buildset.resistors import pull_checks

client = TestClient(app)
raw = Path(os.getenv("RAW", "raw"))


def check(quote, notation):
    resp = client.post("/api/resistance", json=dict(quote=quote, notation=notation))
    assert resp.status_code == 200
    return resp.json()


@pytest.mark.parametrize(
    "op,symbol,answer",
    [
        ("higher than", ">", False),
        ("at least", ">=", True),
        ("at most", "<=", True),
        ("lower than", "<", False),
    ],
)
def test_equality(op, symbol, answer):
    row = check(op + " 0.05 MΩ", "50k")
    assert row["ohms"] == row["rule"]["limit"] == 50000
    assert row["rule"]["op"] == symbol and row["meets"] is answer


@pytest.mark.parametrize(
    "quote",
    [
        "at leaſt 1kΩ",
        "hİgher than 1kΩ",
        "not higher than 1kΩ",
        "> 50 V",
        "higher than 1kΩ and < 3kΩ",
        "> 1kΩ ±1%",
    ],
)
def test_unknown(quote):
    assert check(quote, "2k2")["meets"] is None


@pytest.mark.parametrize(
    "text",
    [
        "not higher than 1kΩ",
        "must not be higher than 1kΩ",
        "at most 2kΩ and higher than 1kΩ",
        "higher than 1kΩ ±5%",
        "higher than 1kΩ and < 3kΩ",
        "at least 1kΩ/V",
        "at least 10kΩ to 30kΩ",
    ],
)
def test_dont_extract_partial_predicate(text):
    assert not candidates(text)


def test_input_validation():
    assert check("> 1kΩ", "2.2k/R0402")["ohms"] == 2200
    assert check("> 1kΩ", "2.2k/5%")["meets"] is None
    assert check("> 1kΩ", "2200")["meets"] is None
    assert check("> 1kΩ", "2.2k")["meets"] is True
    assert check("> 50kΩ", "50000.000000000000001 Ω")["meets"] is True
    assert not check("> 50kΩ", "50000.000000000000001 Ω")["reusable"]
    assert (
        client.post(
            "/api/resistance", json={"notation": "2k2", "quote": "x" * 500}
        ).status_code
        == 422
    )


def test_normalization_does_not_turn_unknown_into_pass():
    scope = dict(pulls=["RX"], source=dict(rows=candidates("at least 1kΩ")))
    parts = {"RX": {"board": {"value": "1K0/R0402"}}}
    assert pull_checks(scope, parts, {}, None)["RX"]["meets"] is True
    assert (
        pull_checks(scope, parts, {}, {"RX": {"value": "1k/10k"}})["RX"]["meets"]
        is None
    )
    scope["source"]["rows"][0]["op"] = ">"
    assert pull_checks(scope, parts, {}, None)["RX"]["meets"] is None


@pytest.mark.skipif(
    not all(
        (raw / name).exists() for name in ("gateAkicad_sch", "gateAkicad_pcb", "g3")
    ),
    reason="pinned files unavailable",
)
def test_board_bundle():
    files = {
        k: (raw / name).read_bytes()
        for k, name in dict(
            schematic="gateAkicad_sch", pcb="gateAkicad_pcb", datasheet="g3"
        ).items()
    }

    def run(csv):
        result = client.post(
            "/api/analyze",
            files={**files, "bom": csv},
            data={"binding": Path("data/binding.json").read_text()},
        )
        assert result.status_code == 200, result.text
        return result.json()["records"]

    a, b = run("Ref,Value,DNP\nR26,2k2,NO\nR27,0.05 MΩ,NO\n")
    assert a["discrepancy"] is False and a["design"] == a["assembly"] == 2200
    assert b["assembly"] == 50000 and b["operator"] == ">" and b["status"] == "conflict"
    a, b = run("Ref,Value,DNP\nR26,50k001,NO\nR27,2.2k/5%,NO\n")
    assert a["assembly"] == 50001 and a["status"] == "within"
    assert b["assembly"] is None and b["status"] == "unknown"


def test_original_and_counterfactual_on_same_engine(monkeypatch):
    from buildset import api
    from copy import deepcopy

    local = deepcopy(api.facts)
    monkeypatch.setattr(api, "facts", local)
    state = {"ohms": {"R26": 50000}}

    def calculate():
        report = client.post(
            "/api/check", json={"state": state, "before": state}
        ).json()
        return report["results"]["pull/R26"]

    original = calculate()
    assert original["status"] == "conflict" and original["operator"] == ">"
    local["scope"]["source"]["rows"] = candidates("at least 50 kΩ")
    inclusive = calculate()
    assert inclusive["status"] == "within" and inclusive["operator"] == ">="
    assert inclusive["quote"] == "at least 50 kΩ"
    local["scope"]["source"]["rows"][0]["limit"] = 1
    assert calculate()["status"] == "unknown"
