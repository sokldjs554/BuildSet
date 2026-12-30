"""완성 후 별도 실행하는 단자 무결성 검사."""
import pytest

from graph_samples import terminal_node
from next_integrity.terminal_integrity import terminal_is_consistent


def links(tid, *targets):
    return tuple((tid, "realized_by", target) for target in targets)


T = terminal_node().id
PAIR = (("p1", "scl"), ("p2", "scl"))
PHYSICAL = links(T, "p1", "p2")
SCL = ((T, "connected_to", "scl"),)
SDA = ((T, "connected_to", "sda"),)
CONFLICT = (("p1", "scl"), ("p2", "sda"))
OPEN = (("p1", None), ("p2", None))


@pytest.mark.parametrize("status,pads,edges,expected", [
    ("ok", PAIR, PHYSICAL + SCL, True),
    ("ok", PAIR, SCL + PHYSICAL[::-1], True),
    ("ok", PAIR, PHYSICAL, False),
    ("ok", PAIR, PHYSICAL + SDA, False),
    ("ok", PAIR, PHYSICAL + SCL + SCL, False),
    ("ok", PAIR, PHYSICAL + SCL + SDA, False),
    ("ok", PAIR, PHYSICAL[1:] + SCL, False),
    ("ok", PAIR, PHYSICAL * 2 + SCL, False),
    ("ok", PAIR, links(T, "p1", "p1") + SCL, False),
    ("ok", PAIR, links(T, "p1", "foreign") + SCL, False),
    ("ok", PAIR, links("other", "p1", "p2") + SCL, False),
    ("ok", PAIR, PHYSICAL + (("scl", "connected_to", T),), False),
    ("conflict", PAIR, PHYSICAL + SCL, False),
    ("conflict", CONFLICT, PHYSICAL, True),
    ("conflict", CONFLICT, PHYSICAL + SCL, False),
    ("ok", CONFLICT, PHYSICAL + SCL, False),
    ("conflict", (("p1", None), ("p2", "scl")), PHYSICAL, True),
    ("unconnected", OPEN, PHYSICAL, True),
    ("unconnected", OPEN, PHYSICAL + SCL, False),
    ("conflict", OPEN, PHYSICAL, False),
    ("unconnected", CONFLICT, PHYSICAL, False),
    ("conflict", (), (), False),
])
def test_terminal_consistency(status, pads, edges, expected):
    assert terminal_is_consistent(terminal_node(status=status), pads, edges) is expected


@pytest.mark.parametrize("conflict,stale", [(False, False), (True, False), (True, True)])
def test_gatemate(conflict, stale):
    from next_integrity.gatemate import gatemate
    checks, tid = gatemate(conflict=conflict, stale=stale)
    assert len(checks) == 56
    for check in checks:
        actual = terminal_is_consistent(check.terminal, check.pads, check.edges)
        assert actual is (not (stale and check.terminal.id == tid))
