import pytest

from buildset.dc import Circuit
from next_pull.gatemate import board


def test_gatemate_resistor_only_extraction():
    graph, ids, nets, _ = board()
    (r26,) = (i for i in ids if graph.get_node(i).ref == "R26")
    high = nets["+3V3"]
    tap = nets["/UEXT_SCL"]
    aliases = {high: "A1", tap: "A0"}
    c = Circuit.from_graph(graph, (r26,), aliases, high="A1", low="A0", volts=3.3)
    assert c.edges[0][0] == "R26" and c.edges[0][3] == 2200
    assert set(c.edges[0][1:3]) == {"A1", "A0"}
    with pytest.raises(ValueError):
        Circuit.from_graph(graph, (r26,), {high: "A1"})
    with pytest.raises(ValueError):
        Circuit.from_graph(graph, (r26,), {high: "A1", tap: "A1"})
