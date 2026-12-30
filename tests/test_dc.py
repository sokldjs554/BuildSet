import pytest
from fastapi.testclient import TestClient

from buildset.dc import CIRCUITS, Circuit, cases, diagnose, dictionary, solve
from buildset.dc_app import app
from buildset.dc_review import DCRequest, review

uno = CIRCUITS["uno"]


def data(*values):
    return {f"A{i}": [n] * 6 for i, n in enumerate(values)}


@pytest.mark.parametrize(
    "readings,expected",
    [
        ((93, 1023, 0), "normal"),
        ((0, 0, 0), "supply_open"),
        ((1023, 1023, 1023), "ground_open"),
        ((0, 1023, 0), "R1_open"),
        ((1023, 1023, 0), "R2_open"),
        ((930, 1023, 0), "swap"),
    ],
)
def test_three_points(readings, expected):
    result = diagnose(uno, data(*readings))
    assert result["status"] == "model_match"
    assert result["candidates"] == [expected]


@pytest.mark.parametrize(
    "adc,node,keys",
    [(0, "A1", {"R1_open", "supply_open"}), (1023, "A2", {"R2_open", "ground_open"})],
)
def test_no_forced_winner(adc, node, keys):
    result = diagnose(uno, data(adc))
    assert result["status"] == "ambiguous"
    assert set(result["candidates"]) == keys
    assert result["next_probe"]["node"] == node
    assert result["next_probe"]["gap_adc"] == 1015


def test_floating_does_not_look_like_ground():
    c = Circuit((("R1", "A1", "A2", 2000), ("R2", "A0", "A1", 3000)))
    result = diagnose(c, data(0, 1023, 0))
    assert result["status"] == "floating"
    assert "A0" in next(
        row["floating"] for row in result["ranked"] if row["key"] == "R2_open"
    )


def test_corner_ranges():
    nominal = dictionary(uno)[0]["points"]["A0"]
    assert nominal["adc"] == 93
    assert nominal["lo"] == pytest.approx(1023 * 950 / 11450 - 4)
    assert nominal["hi"] == pytest.approx(1023 * 1050 / 10550 + 4)


def test_all_case_predictions_have_source_paths():
    for c in CIRCUITS.values():
        for hyp in cases(c, True):
            m = solve(c, hyp)
            for n, point in m["points"].items():
                assert point["lo"] <= point["adc"] <= point["hi"]
                assert point["path"][0] == n
                assert point["path"][-1] in dict(hyp.fixed)
                assert set(point["path"][1::2]) <= {e[0] for e in hyp.edges}


def test_no_llm_for_bad_inputs():
    for readings in [data(500), {"A0": [90, 90, 90, 90, 90, 120]}]:
        r = review(
            DCRequest(readings=readings),
            generate=lambda *a, **k: pytest.fail("should abstain"),
        )
        assert not r["candidates"] and r["rag"]["status"] == "abstained"


def test_untrusted_draft_cannot_replace_evidence():
    def wrong(*args, **kwargs):
        return "bad claim injected [OBS]"

    d = review(DCRequest(readings=data(0)), generate=wrong)
    assert not d["rag"]["generated"] and "injected" not in d["rag"]["answer"]
    assert set(d["rag"]["citations"]["DC"]) == {"supply_open", "R1_open"}
    assert d["rag"]["citations"]["DC"]["R1_open"]["paths"]["A0"] == [
        ["A0", "R2", "A2", "GND"]
    ]
    assert d["rag"]["citations"]["NEXT"]["node"] == "A1"


@pytest.mark.parametrize(
    "invalid",
    [
        {},
        data(1024),
        data(-1),
        data(True),
        data("0"),
        {"A0": [0] * 5},
        {"A0": [0] * 6, "A1": [0] * 7},
        {"A5": [1] * 6},
    ],
)
def test_api_rejects_bad_observations(invalid):
    assert (
        TestClient(app).post("/api/dc/diagnose", json={"readings": invalid}).status_code
        == 422
    )


def test_scope_and_fallback(monkeypatch):
    monkeypatch.delenv("BUILDSET_LLM", raising=False)
    client = TestClient(app)
    assert len(client.get("/api/dc/circuits").json()) == 5
    assert client.get("/dc.html").status_code == 200
    r = client.post("/api/dc/diagnose", json={"readings": data(93, 1023, 0)}).json()
    assert r["rag"]["status"] == "unavailable" and not r["rag"]["generated"]
    assert r["rag"]["citations"]["PATH"] == [
        ["A0", "R1", "A1", "V+"],
        ["A0", "R2", "A2", "GND"],
    ]
    assert (
        client.post(
            "/api/dc/diagnose", json={"readings": data(93), "answer": "normal"}
        ).status_code
        == 422
    )


def test_static_assets():
    client = TestClient(app)
    for path in ["/dc.js", "/dc.css"]:
        assert path in client.get("/dc.html").text
        assert client.get(path).status_code == 200
