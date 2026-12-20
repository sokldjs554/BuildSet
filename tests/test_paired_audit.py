import json
import os
from pathlib import Path
from copy import deepcopy

import pytest

from scripts import paired_vision as pv
from scripts.audit_paired import audit
from buildset import readings


def test_offline_audit_recalculates_from_the_images(tmp_path, monkeypatch):
    monkeypatch.setattr(pv, "LEDGER", tmp_path)
    monkeypatch.setattr(
        pv, "read_keys", lambda _: dict(openai="fixture", anthropic="fixture")
    )
    monkeypatch.setattr(pv, "request", lambda *args: {})

    def observation(p, c, result, ms):
        return dict(
            provider=p,
            model=pv.MODELS[p][2],
            png=c["png"],
            doc=c["doc"],
            page=c["page"],
            region=c["region"],
            complete=True,
            exact=True,
            value=c["gold"],
            input_tokens=5,
            output_tokens=3,
            ms=3 if p == "openai" else 2,
            cost=pv.price(p, 5, 3),
        )

    monkeypatch.setattr(pv, "observation", observation)
    pv.run(pv.crops(frozen=True), live=True)
    data = json.loads((tmp_path / "comparison.json").read_text())
    data["records"].reverse()
    assert audit(data)["anthropic_faster"] == 16
    for field, value in [
        ("page", 99),
        ("cost", 0),
        ("value", "0.00"),
        ("complete", False),
        ("model", "fake"),
        ("ms", -1),
    ]:
        broken = deepcopy(data)
        broken["records"][0][field] = value
        with pytest.raises(ValueError):
            audit(broken)
    data["records"][1] = data["records"][0]
    with pytest.raises(ValueError):
        audit(data)


@pytest.mark.parametrize(
    "read,expected",
    [("171", "reading_review"), ("", "reading_review"), ("1.71", "candidate")],
)
def test_minimum_mismatch_is_not_masked_by_maximum(monkeypatch, read, expected):
    candidate = dict(
        status="candidate",
        low="1.71",
        high="3.6",
        low_cell=[2, 2, 4, 4],
        cell=[6, 2, 8, 4],
    )
    obj = dict(page=12, vcc_table=dict(status="no_anchors"), supply_candidate=candidate)
    monkeypatch.setattr(readings, "render_cell", lambda _, n, b: bytes(b))
    monkeypatch.setattr(
        readings, "read_ocr", lambda img: read if img[0] == 2 else "3.6"
    )
    readings.verify_max(b"", "test", obj)
    assert candidate["status"] == expected
    assert candidate["readings"]["decision"] == "accept"
    assert candidate["low_readings"]["source"]["box"] == candidate["low_cell"]
    assert "comparison" not in candidate


@pytest.mark.skipif(not os.getenv("DEEP_RAW"), reason="optional source PDFs")
def test_bounds_with_public_sources():
    from scripts.verify_bounds import measure

    rows = measure()
    assert len(rows) == 8
    for row in rows:
        assert [row["lower"], row["upper"]] == row["expected"]
        assert row["status"] == "candidate"
        assert row["lower_source"]["image"] != row["upper_source"]["image"]


def test_costs_and_counts():
    report = json.loads(Path("reports/deep/paired-summary.json").read_text())
    assert report["baseline"] == pv.DIGEST
    total = 0
    for provider, group in report["commercial"].items():
        for key in [
            "n",
            "completed",
            "correct",
            "input_tokens",
            "output_tokens",
            "sum_ms",
        ]:
            assert sum(group[r][key] for r in pv.PROMPTS) == group["all"][key]
        for r, metrics in group.items():
            cost = pv.price(provider, metrics["input_tokens"], metrics["output_tokens"])
            assert cost / pv.USD == metrics["usd"]
            if r == "all":
                total += cost
            else:
                assert metrics["correct"] == report["exact_out_of_8"][provider][r]
    assert total / pv.USD == report["estimated_usd"]
