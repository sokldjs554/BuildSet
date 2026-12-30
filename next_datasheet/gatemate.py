"""저장된 TI 발췌와 GateMate의 단자별 직접 저항 관측을 별도로 준비한다."""
import json
from fractions import Fraction
from pathlib import Path

from buildset.pull_review import review_pulls
from next_pull.gatemate import board
from .constraint_rule import PullConstraint, PullObservation

FACTS = Path(__file__).resolve().parents[1] / "web" / "facts.json"


def load_rule(*, facts=None):
    if facts is None:
        facts = json.loads(FACTS.read_text(encoding="utf-8"))
    scope = facts["scope"]
    source = scope["source"]
    row, = source["rows"]
    doc, = (d for d in facts["device_rules"] if d["device"] == scope["device"]
            and d["page"] == source["page"]
            and d["sha256"] == facts["sources"][source["doc"]]["sha256"])
    if (row["kind"], row["unit"], row["op"]) != ("minimum", "Ω", ">"):
        raise ValueError("unexpected source rule")
    # 데이터 I/O 외부 풀업은 이번 실습의 적용 범위다. 숫자 발췌만으로 추론하지 않는다.
    return PullConstraint(
        device=f'{doc["manufacturer"]}/{doc["device"]}', pin_role="data_io",
        direction="pull_up", op=row["op"], limit_ohms=Fraction(str(row["limit"])),
        revision=doc["revision"], page=doc["page"], quote=row["quote"],
    )


def samples():
    graph, ids, nets, minimum = board()
    fp, = (n for n in graph.iter_nodes(node_type="Footprint") if n.ref == "U5")
    pins = {graph.get_node(t).pin: t for s, r, t in graph.iter_edges()
            if s == fp.id and r == "has_terminal"}
    linked = {s: t for s, r, t in graph.iter_edges() if r == "connected_to"}
    for pin in ("17", "16"):
        signal = linked[pins[pin]]
        review = review_pulls(
            graph, resistor_ids=ids, signal_id=signal,
            supply_ids=frozenset({nets["+3V3"], nets["+2V5"]}),
            ground_ids=frozenset({nets["GND"]}), minimum=minimum)
        group, = review.groups
        rid, = group.resistor_ids
        path = " → ".join((f"U5.{pin}", graph.get_node(signal).name,
                           graph.get_node(rid).ref, graph.get_node(group.rail_id).name))
        # 부품 표기만으로 제품군을 확정하지 않는다. 검증된 핀 매핑과 허용오차도 없다.
        obs = PullObservation(device=None, pin_role=None, direction=group.kind, bounds_ohms=None)
        yield path, group.ohms, obs
