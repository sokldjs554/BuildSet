"""한 부품의 패드 관측으로 단자와 연결 관계를 만든다."""
from dataclasses import dataclass

from .identity import expected_node_id, expected_pad_ids, make_terminal_id
from .ontology import Footprint, Net, Pad, Terminal
from .terminal_rule import Edge, terminal_edges


@dataclass(frozen=True, slots=True)
class FootprintConnections:
    terminals: tuple[Terminal, ...]
    edges: tuple[Edge, ...]


def footprint_connections(
    *,
    footprint: Footprint,
    pads: list[Pad],
    net_by_pad: dict[str, Net | None],
) -> FootprintConnections:
    """부품 하나의 모든 패드를 받는다. 미연결 패드도 ID에 None을 명시해야 한다.

    다른 부품에서 같은 핀 번호를 써도 섞이지 않는다. 입력 노드는 변경하지 않는다.
    원본에서 누락된 패드 자체를 알아내려면 별도로 원본과 대조해야 한다.
    """
    if type(footprint) is not Footprint:
        raise TypeError("footprint must be Footprint")
    if type(pads) is not list or any(type(p) is not Pad for p in pads):
        raise TypeError("pads must be a list of Pad nodes")
    if type(net_by_pad) is not dict:
        raise TypeError("net_by_pad must be dict")

    owner = Footprint.model_validate(footprint)
    if expected_node_id(owner) != owner.id:
        raise ValueError("footprint ID mismatch")
    checked = [Pad.model_validate(p) for p in pads]
    pad_ids = {p.id for p in checked}
    if len(pad_ids) != len(checked):
        raise ValueError("duplicate pad ID")
    if pad_ids != net_by_pad.keys():
        raise ValueError("net_by_pad must have one entry per pad")

    expected = expected_pad_ids(footprint=owner, pads=checked)
    edges: list[Edge] = []
    by_pin: dict[str, list[tuple[str, str | None]]] = {}
    for index, (pad, item) in enumerate(zip(checked, expected, strict=True)):
        if pad.id != item.expected_id or pad.identity_basis != item.identity.identity_basis:
            raise ValueError(f"pads[{index}] identity mismatch")
        edges.append((owner.id, "has_pad", pad.id))
        net = net_by_pad[pad.id]
        net_id = None
        if net is not None:
            if type(net) is not Net:
                raise TypeError(f"pads[{index}] requires Net or None")
            net = Net.model_validate(net)
            if net.scope != owner.scope or expected_node_id(net) != net.id:
                raise ValueError(f"pads[{index}] net scope or ID mismatch")
            net_id = net.id
            edges.append((pad.id, "on_net", net_id))
        if pad.pin:
            by_pin.setdefault(pad.pin, []).append((pad.id, net_id))

    terminals = []
    for pin, pairs in by_pin.items():
        terminal_id = make_terminal_id(scope=owner.scope, footprint_uuid=owner.uuid, pin=pin)
        status, links = terminal_edges(terminal_id, tuple(pairs))
        terminals.append(Terminal(
            id=terminal_id, type="Terminal", scope=owner.scope,
            pin=pin, status=status, rule="logical_terminals/1",
        ))
        edges.append((owner.id, "has_terminal", terminal_id))
        edges.extend(links)
    return FootprintConnections(terminals=tuple(terminals), edges=tuple(edges))
