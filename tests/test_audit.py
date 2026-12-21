"""Regression cases reproduced by the submission audit. Inputs are synthetic."""

import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from buildset.api import app
from buildset.supplier import compare
from scripts.field_check import sample

client = TestClient(app)


@pytest.mark.parametrize("invalid", [True, False, "50001", "0", None])
def test_check_requires_numeric_resistance(invalid):
    for key in ("state", "before"):
        body = {"state": {}}
        body[key] = {"ohms": {"R26": invalid}}
        assert client.post("/api/check", json=body).status_code == 422


@pytest.mark.parametrize("column", ["Qty", "Quantity", "QNTY", "Count"])
def test_upload_retains_group_count_and_dnp_basis(column):
    doc = f"{column},Ref,Value,DNP\n2,R40 R41,2k,DNP\n3,R42,56k,NO\n"
    r = (
        client.post("/api/documents/bom", content=doc.encode())
        .raise_for_status()
        .json()
    )
    assert r["observations"]["R40"]["qty"] == "2"
    assert [q["bom_line"] for q in r["quantity_issues"]] == [3]
    assert r["quantity_issues"][0]["placement_value"] == "1"
    assert r["quantity_status"] == "review"
    assert (
        client.post("/api/documents/bom", content=b"Ref\nR42").json()["quantity_status"]
        == "not_provided"
    )


@pytest.mark.parametrize(
    "bad",
    [
        b"Ref,Qty,Count\nX,1,1",
        b"Ref,DNP,DNP\nX,NO,DNP",
        b'Ref,Qty\n"X,1',
        b"Ref\n;;",
        b"Ref,dnp\nX,DNP",
    ],
)
def test_ambiguous_csv_rejected(bad):
    assert client.post("/api/documents/bom", content=bad).status_code == 422


def test_ambiguous_supplier_note_is_not_a_unique_suggestion():
    data = sample()
    data["replies"][0]["note"] += " Part Number [ABC] is indeed [0201]."
    assert compare(**data)["reviews"][0]["reason"] == "unresolved_identity"


@pytest.mark.skipif(
    not Path("raw/g3").exists(), reason="requires original KiCad project and TI PDF"
)
def test_four_document_guard():
    files = {
        k: Path("raw/" + v).read_bytes()
        for k, v in dict(
            schematic="gateAkicad_sch", pcb="gateAkicad_pcb", datasheet="g3"
        ).items()
    }
    binding = json.loads(Path("data/binding.json").read_text())

    def run(dev, qty):
        csv = f"Qty,Ref,Value,DNP\n{qty},R26,56k,NO\n1,R27,2.2k,DNP\n"
        return client.post(
            "/api/analyze",
            files=dict(**files, bom=csv),
            data={"binding": json.dumps(dict(binding, device=dev))},
        )

    assert run("TXB", 1).status_code == 422
    result = run(binding["device"], 2).raise_for_status().json()
    assert result["quantity_status"] == "review"
    assert result["quantity_issues"][0]["bom_line"] == 2
    a, b = result["records"]
    assert a["electrical_status"] == "within" and a["status"] == "unknown"
    assert b["status"] == "excluded"
    corrected = run(binding["device"], 1).raise_for_status().json()
    assert (
        corrected["quantity_status"] == "match"
        and corrected["records"][0]["status"] == "within"
    )


def test_recompute_from_raw_rows_and_reject_tampered_ocr():
    from scripts.audit_release import read, recount

    data = read("reports/field-confirm-first.json")["current"]
    labels = read("data/field-confirm.json")
    assert recount(data["docs"], labels) == data["summary"]
    data["docs"]["tmp116"]["auto"][0]["ocr"][1] = "55"
    with pytest.raises(ValueError, match="complete"):
        recount(data["docs"], labels)


def test_ambiguous_family_cannot_create_a_second_supplier_suggestion():
    data = sample()
    data["replies"][0]["note"] = "Part Number [RB161QS-40T18R] is indeed [   ]"
    assert compare(**data)["reviews"][0]["reason"] == "unresolved_identity"
