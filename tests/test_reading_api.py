import base64
import hashlib
import os
from pathlib import Path
import subprocess
import pytest
from fastapi.testclient import TestClient
from buildset import api, readings

client = TestClient(api.app)


@pytest.fixture
def page(monkeypatch):
    def fake(*args, **kwargs):
        return dict(
            page=2,
            text="",
            size=[300, 400],
            vcc_table=dict(
                status="candidate",
                operating_max_v=1.95,
                rows=[
                    dict(
                        kind="operating",
                        unit="V",
                        low=1.7,
                        high=1.95,
                        max_text="1.95",
                        max_box=[120, 40, 137, 50],
                    )
                ],
            ),
        )

    monkeypatch.setattr(api, "page_region", fake)
    monkeypatch.setattr(readings, "render_cell", lambda *args: b"one crop")


def upload(vlm=True):
    result = client.post(
        "/api/documents/pdf",
        params={"page": 2, "supply": 2.2, "vlm": vlm},
        content=b"%PDF-example",
    )
    assert result.status_code == 200, result.text
    return result.json()["observations"]["vcc_table"]


@pytest.mark.parametrize(
    "ocr,vlm",
    [
        ("195", "1.95"),
        ("195", "195"),
        ("1.95", "195"),
        ("1.95", None),
        ("1.95", ""),
        ("1.95 V", "1.95"),
    ],
)
def test_review_blocks_downstream(page, monkeypatch, ocr, vlm):
    observed = []
    monkeypatch.setattr(readings, "read_ocr", lambda data: observed.append(data) or ocr)
    monkeypatch.setattr(readings, "read_vlm", lambda data: observed.append(data) or vlm)
    monkeypatch.setattr(
        api, "check_limits", lambda _: pytest.fail("review must not calculate margins")
    )
    table = upload()
    assert observed == [b"one crop", b"one crop"]
    audit = table["readings"]
    assert audit["decision"] == "review"
    assert audit["values"] == dict(native="1.95", ocr=ocr, vlm=vlm)
    assert (
        audit["source"]["page"] == 2 and audit["source"]["field"] == "VCC.operating.MAX"
    )
    assert audit["source"]["document"] == hashlib.sha256(b"%PDF-example").hexdigest()
    assert audit["source"]["image"] == hashlib.sha256(observed[0]).hexdigest()
    assert table["operating_max_v"] is None and "comparison" not in table
    assert table["rows"][0]["high"] == 1.95


def test_omitted_vlm_is_not_a_missing_requested_vlm(page, monkeypatch):
    monkeypatch.setattr(readings, "read_ocr", lambda data: "1.95\n")

    def unavailable(data):
        raise RuntimeError("unavailable")

    monkeypatch.setattr(readings, "read_vlm", unavailable)
    ok = upload(False)
    assert ok["readings"]["decision"] == "accept"
    assert "vlm" not in ok["readings"]["values"]
    assert ok["comparison"]["margins"]["operating"] == -0.25
    failed = upload()
    assert failed["readings"]["decision"] == "review"
    assert failed["readings"]["errors"] == {"vlm": "unavailable"}


def test_timeout(page, monkeypatch):
    def timeout(data):
        raise subprocess.TimeoutExpired("tesseract", 35)

    monkeypatch.setattr(readings, "read_ocr", timeout)
    table = upload(False)
    assert table["status"] == "reading_review"
    assert table["readings"]["errors"] == {"ocr": "timeout"}
    assert "comparison" not in table


def test_wrong_format():
    assert (
        client.post(
            "/api/documents/bom?vlm=true", content=b"Ref,Value\nR26,2k2"
        ).status_code
        == 422
    )


@pytest.mark.skipif(
    not (Path(os.getenv("RAW", "raw")) / "z1").exists(), reason="pinned PDF unavailable"
)
def test_winbond():
    raw = (Path(os.getenv("RAW", "raw")) / "z1").read_bytes()
    response = client.post("/api/documents/pdf?page=58&supply=2.2", content=raw)
    table = response.json()["observations"]["vcc_table"]
    row = next(r for r in table["rows"] if r["kind"] == "operating")
    assert row["max_text"] == "1.95"
    audit = table["readings"]
    assert audit["decision"] == "accept" and audit["values"]["ocr"].strip() == "1.95"
    png = base64.b64decode(audit["preview"])
    assert (
        png.startswith(b"\x89PNG")
        and hashlib.sha256(png).hexdigest() == audit["source"]["image"]
    )
    left, top, right, bottom = audit["source"]["box"]
    assert left < row["max_box"][0] < row["max_box"][2] < right
    assert row["columns"]["MIN"][2] < left < right < row["columns"]["UNIT"][0]
    assert top > row["columns"]["MAX"][3] and top < bottom


def test_raw_native_query_does_not_claim_multimodal_agreement(page, monkeypatch):
    monkeypatch.setattr(readings, "read_ocr", lambda _: pytest.fail("unexpected OCR"))
    result = client.post("/api/documents/pdf?page=2", content=b"%PDF-example")
    data = result.json()["observations"]["vcc_table"]
    assert "readings" not in data and "comparison" not in data


def test_invalid_structure_does_not_request_inference(monkeypatch):
    monkeypatch.setattr(
        readings, "render_cell", lambda *_: pytest.fail("no anchored cell")
    )
    data = {"vcc_table": {"status": "no_unique_operating_row", "rows": []}}
    readings.verify_max(b"", "demo", data, vlm=True)
    assert "readings" not in data["vcc_table"]


def test_ocr_and_vlm_receive_printed_token_before_scaling(monkeypatch):
    row = dict(
        kind="operating",
        unit="V",
        printed_unit="mV",
        max_box=[3, 5, 20, 14],
        max_text="1950",
        high=1.95,
    )
    obs = dict(page=1, size=[100, 100], vcc_table=dict(status="candidate", rows=[row]))
    monkeypatch.setattr(readings, "render_cell", lambda *_: b"crop")
    monkeypatch.setattr(readings, "read_ocr", lambda _: "1950")
    readings.verify_max(b"", "demo", obs)
    audit = obs["vcc_table"]["readings"]
    assert audit["decision"] == "accept" and audit["source"]["unit"] == "mV"
    assert row["high"] == 1.95
