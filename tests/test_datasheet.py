"""Native single-column PDF table scope and fail-closed tests."""

import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from buildset.api import app, facts
from buildset.datasheet import vcc_table

RAW = Path(os.getenv("RAW", "raw"))
client = TestClient(app)


class Page:
    """Minimal text-layer fixture. Each visible character is one point wide."""

    def __init__(self, lines):
        self.text = "\r\n".join(lines)

    def count_chars(self):
        return len(self.text)

    def get_text_range(self, **kwargs):
        return self.text

    def get_charbox(self, i):
        x = i - self.text.rfind("\n", 0, i) - 1
        y = 780 - 15 * self.text.count("\n", 0, i)
        return x, y, x + 1, y + 8


def lines():
    return [
        "5.1 Recommended Operating Conditions",
        "Parameter       Symbol  Conditions      Min     Max    Unit",
        "Supply Voltage  VCC     T = 25 C        1.2     1.8    V",
    ]


def scan(text):
    return vcc_table(Page(text), 800)


def test_page_without_builtin_ids():
    result = scan(lines())
    assert result["operating_max_v"] == 1.8
    assert result["rows"][0]["guard"] == "T = 25 C"
    assert result["rows"][0]["header"].startswith("5.1")
    assert result["rows"][0]["box"][1] > result["rows"][0]["header_box"][1]


@pytest.mark.parametrize(
    "mode",
    [
        "notes",
        "new_section",
        "reverse",
        "bad_alignment",
        "no_title",
        "no_guard",
        "duplicate",
        "extra",
        "no_text",
    ],
)
def test_ambiguous_or_unbound(mode):
    text = lines()
    if mode == "notes":
        text.insert(2, "Notes:")
    if mode == "new_section":
        text.insert(2, "5.2 Other Ratings")
    if mode == "reverse":
        text[1] = text[1].replace("Min     Max", "Max     Min")
    if mode == "bad_alignment":
        text[2] = "Supply Voltage VCC A 1.2 1.8 V"
    if mode == "no_title":
        text.pop(0)
    if mode == "no_guard":
        text[2] = text[2].replace("T = 25 C", "        ")
    if mode == "duplicate":
        text.append(text[2])
    if mode == "extra":
        text.append("Supply Voltage VCC unparsed")
    if mode == "no_text":
        text = []
    assert scan(text)["operating_max_v"] is None


@pytest.mark.skipif(not (RAW / "z1").exists(), reason="pinned PDF unavailable")
def test_native_table_and_query_are_independent():
    meta = facts["voltage"]["source"]
    payload = (RAW / meta["doc"]).read_bytes()
    response = client.post(
        "/api/documents/pdf",
        params={"page": meta["page"], "query": "Operating Ranges", "supply": 2.2},
        content=payload,
    )
    assert response.status_code == 200
    page = response.json()["observations"]
    assert len(page["boxes"]) == 1
    data = page["vcc_table"]
    assert data["comparison"]["margins"] == {"operating": -0.25, "absolute": 0.3}
    assert data["order"] == ["absolute", "operating"]
    assert data["operating_max_v"] == 1.95
    assert [r["high"] for r in data["rows"]] == [2.5, 1.95]
    assert data["rows"][1]["guard"] == meta["rows"][1]["guard"]
    assert data["rows"][1]["header"].startswith("9.2")
    assert data["rows"][1]["header_box"][1] <= page["boxes"][0][1]
    assert data["rows"][1]["box"][1] == pytest.approx(455.69, abs=1)


def test_wrong_column_and_unrelated_table():
    for source, replacement in (
        ("Symbol", "Other "),
        ("Conditions", "Unknown   "),
        ("Min", "Max"),
    ):
        sample = lines()
        sample[1] = sample[1].replace(source, replacement)
        assert scan(sample)["operating_max_v"] is None
    sample = lines()
    sample[0] = "3.3 Absolute Maximum Ratings"
    assert scan(sample)["operating_max_v"] is None


def test_missing_condition_is_explicitly_held():
    sample = lines()
    sample[2] = sample[2].replace("T = 25 C", "        ")
    assert scan(sample)["status"] == "missing_guard"


def test_unscoped_voltage_query():
    assert (
        client.post(
            "/api/documents/bom?supply=1.8", content=b"Ref,Value\nR1,10k"
        ).status_code
        == 422
    )
    assert (
        client.post("/api/documents/pdf?tolerance=0.1", content=b"bad").status_code
        == 422
    )
