"""경로 판정 함수 작성 후 별도로 실행하는 테스트."""
from itertools import product
import pytest

from .pull_rule import classify_pull_path

V = frozenset({"rail-A", "rail-B"})
G = frozenset({"return"})


def classify(a,b):
    return classify_pull_path(signal_id="sig", ends=(a,b), supply_ids=V, ground_ids=G)


@pytest.mark.parametrize("a,b,expected", [
    ("sig","rail-A","pull_up"), ("rail-B","sig","pull_up"),
    ("sig","return","pull_down"), ("return","sig","pull_down"),
    ("sig",None,"unknown"), (None,"sig","unknown"),
    ("sig","other","other"), ("sig","sig","other"), (None,None,"other"),
    ("rail-A","return","other"), ("other",None,"other"),
    ("sig","GND","other"), ("sig","+3V3","other"), ("SIG","rail-A","other"),
])
def test_direction(a,b,expected):
    assert classify(a,b) == expected


def test_permutation():
    for a,b in product(("sig","rail-A","rail-B","return","other",None), repeat=2):
        assert classify(a,b) == classify(b,a)


def test_gatemate():
    from .gatemate import board
    from .review import review_pulls
    graph, ids, names, minimum = board()
    for signal, ref in (("/UEXT_SCL", "R26"), ("/UEXT_SDA", "R27")):
        results = review_pulls(
            graph, resistor_ids=ids, signal_id=names[signal],
            supply_ids=frozenset({names["+3V3"], names["+2V5"]}),
            ground_ids=frozenset({names["GND"]}), minimum=minimum,
        )
        group, = results.groups
        assert group.kind == "pull_up" and group.rail_id == names["+3V3"]
        assert tuple(graph.get_node(i).ref for i in group.resistor_ids) == (ref,)
        assert group.ohms == 2200 and group.verdict == "fail"


def test_network():
    from fractions import Fraction
    from buildset.builder import GraphBuilder
    from buildset.connections import footprint_connections
    from buildset.identity import PadIdentity, make_pad_id
    from graph_samples import footprint_node, pad_node, net_node
    from .review import review_pulls
    signal, a, b, g = [net_node(name=n) for n in ("sig","power1","power2","ground")]
    builder = GraphBuilder()
    builder.add_nodes([signal,a,b,g])
    edges, ids = [], []
    for i, (target, value, dnp) in enumerate([
        (a,"100k",False), (a,"100k",False), (g,"47k",False),
        (b,"120k",False), (a,"1k",True), (b,"0R",False),
        (None,"10k",False), (g,"?",False),
    ]):
        fp = footprint_node(uuid=f"part{i}",ref=f"R{i}",value=value,dnp_flag=dnp)
        ids.append(fp.id)
        pads = []
        for j in (1,2):
            uid = f"pad{i}-{j}"
            identity = PadIdentity(identity_basis="source_uuid", uuid=uid,
                                   geometry_key=None, ordinal=None)
            pid = make_pad_id(scope=fp.scope, footprint_uuid=fp.uuid, identity=identity)
            pads.append(pad_node(uuid=uid, pin=str(j), order=j).model_copy(update={"id":pid}))
        part = footprint_connections(footprint=fp, pads=pads,
            net_by_pad={pads[0].id:signal, pads[1].id:target})
        builder.add_nodes([fp,*pads,*part.terminals])
        edges.extend(part.edges)
    graph = builder.build(edges=tuple(reversed(edges)))
    results = review_pulls(graph, resistor_ids=tuple(ids), signal_id=signal.id,
        supply_ids=frozenset({a.id,b.id}), ground_ids=frozenset({g.id}), minimum=Fraction(50000))
    by_rail = {r.rail_id:r for r in results.groups}
    assert len(results.groups) == 3
    assert by_rail[a.id].ohms == 50000 and by_rail[a.id].verdict == "fail"
    assert by_rail[a.id].resistor_ids == tuple(ids[:2])
    assert by_rail[g.id].kind == "pull_down" and by_rail[g.id].ohms is None
    assert by_rail[g.id].verdict == "unknown"
    assert by_rail[b.id].ohms == 120000 and by_rail[b.id].verdict == "pass"
    assert results.excluded_dnp == (ids[4],)
    assert results.links == (ids[5],)
    assert results.unresolved == (ids[6],)
