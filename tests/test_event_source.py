"""Verify the event fixture against the pinned change and current board."""

import json
import os
from pathlib import Path
import re

import pytest
from fastapi.testclient import TestClient
from buildset.api import app, facts
from scripts.prepare import obj, txt


@pytest.mark.skipif(
    not all((Path(os.getenv("RAW", "raw")) / k).exists() for k in ("z2", "z8")),
    reason="pinned Artix board or change patch unavailable",
)
def test_voltage_event_footprints_match_changed_symbols():
    case = json.loads(Path("lab/cases/10.json").read_text())
    voltage = facts["voltage"]
    patch = txt("z8")
    board = obj("z2", case["refs"])
    assert board == voltage["pins"]
    assert set(case["refs"]) == set(board)
    # Skip the library definition. Bind each instance by its schematic UUID.
    blocks = re.split(r'^\+  \(symbol \(lib_id |^diff --git ', patch, flags=re.M)
    results = TestClient(app).post("/api/check", json={"state": {}}).json()["results"]
    for ref, part in board.items():
        symbol = part["path"].rsplit("/", 1)[-1]
        (block,) = [b for b in blocks if f"(uuid {symbol})" in b]
        assert f'(property "Reference" "{ref}"' in block
        assert re.findall(r'^([+-]) +\(property "MPN" "([^"]+)"', block, re.M) == [
            ("-", voltage["previous"]),
            ("+", part["mpn"]),
        ]
        assert part["mpn"] == voltage["mpn"]
        result = results["supply/" + ref]
        assert result["status"] == "conflict"
        assert result["pin"] in part["pads"]
        assert result["pin"]["net"] == voltage["rail"]
