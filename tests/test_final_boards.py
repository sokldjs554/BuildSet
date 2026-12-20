from buildset.network import CircuitIndex
from buildset.import_fields import resistor_value
from scripts.final_boards import profile


def test_blank_value_is_not_absent_component():
    nets = {"source": ["R105"], "wiper": ["R105"], "gnd": ["R105"], "other": []}
    idx = CircuitIndex(nets, {"R105": ""})
    rows = idx.lookup("source", "graph")
    assert rows == [["R105", "", ["gnd", "wiper"]]]
    assert resistor_value(rows[0][1]) is None
    assert idx.lookup("other", "graph") == []
    assert idx.lookup("unknown", "graph") is None
    assert "bm" not in vars(idx) and "docs" not in vars(idx)
    for parts in [{}, {"R105": None}]:
        assert CircuitIndex(nets, parts).lookup("source", "graph") is None
    result = profile((nets, {"R105": ""}), {"source": rows, "other": []})
    assert result["graph"]["exact"] == result["exhaustive"]["exact"] == 1
    assert result["graph"]["fp"] == 0
