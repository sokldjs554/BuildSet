"""E-3-5 관계 다섯 종류에서 단자 검사의 입력을 준비한다."""
from collections import defaultdict
from dataclasses import dataclass

from .identity import expected_pad_ids, expected_terminal_id
from .ontology import Footprint, Net, Node, Pad, Terminal
from .terminal_rule import Edge

_ENDPOINTS = {
    "has_pad": (Footprint, Pad),
    "has_terminal": (Footprint, Terminal),
    "on_net": (Pad, Net),
    "realized_by": (Terminal, Pad),
    "connected_to": (Terminal, Net),
}


@dataclass(frozen=True, slots=True)
class TerminalCheck:
    terminal: Terminal
    pads: tuple[tuple[str, str | None], ...]
    edges: tuple[Edge, ...]


def prepare_terminal_checks(nodes: list[Node], edges: tuple[Edge, ...]) -> tuple[TerminalCheck, ...]:
    """모델과 구조를 검증한 뒤 물리적 관측과 저장된 논리 관계를 분리한다.

    nodes는 저장된 고유 노드 목록이다. 입력을 고치지 않는다.
    단자 판정은 호출자가 수행한다. 누락된 원본을 복원하지 않는다.
    """
    from .builder import GraphBuilder

    builder = GraphBuilder()
    if builder.add_nodes(nodes).repeated_in_batch:
        raise ValueError("duplicate node ID")
    by_id = {n.id: n for n in builder._snapshot_nodes().iter_nodes()}
    return _checks_for_nodes(by_id, edges)


def _checks_for_nodes(
    by_id: dict[str, Node],
    edges: tuple[Edge, ...],
) -> tuple[TerminalCheck, ...]:
    """재검증된 고유 노드를 기준으로 구조와 소유 관계를 확인한다."""
    if type(edges) is not tuple:
        raise TypeError("edges must be tuple")
    owners = {}
    observations = {}
    outgoing = defaultdict(list)
    seen = set()
    for index, edge in enumerate(edges):
        if type(edge) is not tuple or len(edge) != 3 or any(type(x) is not str for x in edge):
            raise TypeError(f"edges[{index}] must contain three strings")
        if edge in seen:
            raise ValueError(f"edges[{index}] duplicate edge")
        seen.add(edge)
        source, relation, target = edge
        left, right = by_id.get(source), by_id.get(target)
        if _ENDPOINTS.get(relation) != (type(left), type(right)):
            raise ValueError(f"edges[{index}] invalid relation or endpoints")
        if left.scope != right.scope:
            raise ValueError(f"edges[{index}] scope mismatch")
        if relation in ("has_pad", "has_terminal"):
            if target in owners:
                raise ValueError(f"edges[{index}] multiple owners")
            owners[target] = left
        elif relation == "on_net":
            if source in observations:
                raise ValueError(f"edges[{index}] multiple nets for pad")
            observations[source] = target
        else:
            outgoing[source].append(edge)

    groups = defaultdict(list)
    pads_by_owner = defaultdict(list)
    terminals = {}
    for node in by_id.values():
        if type(node) not in (Pad, Terminal):
            continue
        owner = owners.get(node.id)
        if owner is None:
            raise ValueError("missing footprint owner")
        key = (owner.id, node.pin)
        if type(node) is Pad:
            pads_by_owner[owner.id].append(node)
            # 검증 대상인 realized_by를 기준으로 패드를 선정하지 않는다.
            if node.pin:
                groups[key].append((node.id, observations.get(node.id)))
        else:
            if node.rule != "logical_terminals/1":
                raise ValueError("unsupported terminal rule")
            if expected_terminal_id(terminal=node, footprint=owner) != node.id:
                raise ValueError("terminal ID mismatch")
            terminals[key] = node

    for owner_id, pads in pads_by_owner.items():
        expected = expected_pad_ids(footprint=by_id[owner_id], pads=pads)
        for p, item in zip(pads, expected, strict=True):
            if p.id != item.expected_id or p.identity_basis != item.identity.identity_basis:
                raise ValueError("pad identity mismatch")
    if groups.keys() != terminals.keys():
        raise ValueError("numbered pad groups and terminals do not match")

    return tuple(
        TerminalCheck(t, tuple(groups[key]), tuple(outgoing[t.id]))
        for key, t in terminals.items()
    )
