"""GateMate 선택 자료와 그 자료에 한정한 저항 및 전원 역할."""
from fractions import Fraction
from pathlib import Path
import json

from buildset.builder import GraphBuilder
from buildset.pull_inputs import resistor_branches
from next_integrity.gatemate import gatemate_inputs


def board():
    facts = json.loads((Path(__file__).resolve().parents[1]/"web/facts.json").read_text(encoding="utf-8"))
    nodes, edges, _ = gatemate_inputs()
    builder = GraphBuilder()
    builder.add_nodes(nodes)
    graph = builder.build(edges=edges)
    # 이 예제의 원본 심볼 분류와 PCB UUID를 사용한다. 참조번호의 첫 글자로 추정하지 않는다.
    uuids = {p["board"]["uuid"] for p in facts["parts"].values()
             if p["symbol"]["symbol"] == "OLIMEX_RCL:R"}
    ids = tuple(fp.id for fp in graph.iter_nodes(node_type="Footprint") if fp.uuid in uuids)
    names = {net.name: net.id for net in graph.iter_nodes(node_type="Net")}
    row, = facts["scope"]["source"]["rows"]
    if (row["kind"], row["op"], row["unit"]) != ("minimum", ">", "Ω"):
        raise ValueError("unsupported resistance rule")
    return graph, ids, names, Fraction(str(row["limit"]))


if __name__ == "__main__":
    graph, ids, names, limit = board()
    for branch in resistor_branches(graph, ids):
        ref = graph.get_node(branch.footprint_id).ref
        ends = [graph.get_node(n).name if n is not None else "?" for n in branch.ends]
        print(ref, float(branch.ohms), "Ω", ends)
