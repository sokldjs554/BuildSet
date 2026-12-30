"""완성된 그래프에서 단자별 패드와 실제 신호 관측을 모은다."""
from collections import defaultdict
from dataclasses import dataclass

from .builder import KnowledgeGraph


@dataclass(frozen=True, slots=True)
class SignalObservation:
    footprint_id: str
    terminal_id: str
    pads: tuple[tuple[str, str | None], ...]


def signal_observations(graph: KnowledgeGraph) -> tuple[SignalObservation, ...]:
    """단자와 패드의 등록 순서로 반환한다. 충돌로 connected_to가 없어도 관측은 남는다."""
    if type(graph) is not KnowledgeGraph:
        raise TypeError("graph must be KnowledgeGraph")
    owner = {}
    terminal_by_pad = {}
    net_by_pad = {}
    for source, relation, target in graph.iter_edges():
        if relation == "has_terminal":
            owner[target] = source
        elif relation == "realized_by":
            terminal_by_pad[target] = source
        elif relation == "on_net":
            net_by_pad[source] = target

    grouped = defaultdict(list)
    for pad in graph.iter_nodes(node_type="Pad"):
        if pad.pin:
            grouped[terminal_by_pad[pad.id]].append((pad.id, net_by_pad.get(pad.id)))
    return tuple(
        SignalObservation(owner[t.id], t.id, tuple(grouped[t.id]))
        for t in graph.iter_nodes(node_type="Terminal")
    )
