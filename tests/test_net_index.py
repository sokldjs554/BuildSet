"""Net 기반 논리적 단자 색인 단위 테스트."""

from copy import deepcopy

from buildset.terminals import (
    logical_terminals,
    index_terminals_by_net,
)


def test_single_net():
    """정상 단자를 Net별로 색인한다."""
    terminals = logical_terminals([{"pin": "5", "net": "/UEXT_SCL"}])

    assert index_terminals_by_net(terminals, set()) == {"/UEXT_SCL": ["5"]}


def test_multiple_pins_same_net():
    """동일 Net의 서로 다른 핀을 모두 보존한다."""
    terminals = logical_terminals(
        [
            {"pin": "999", "net": "/UEXT_SCL"},
            {"pin": "6", "net": "/UEXT_SDA"},
            {"pin": "5", "net": "/UEXT_SCL"},
        ]
    )

    index = index_terminals_by_net(terminals, set())


    # 핀은 단자가 처음 나온 순서대로, 하나도 빠지지 않고 남는다.
    assert index == {
        "/UEXT_SCL": ["999", "5"],
        "/UEXT_SDA": ["6"],
    }




def test_excluded_nets():
    """지정된 제외 Net은 색인에 포함하지 않는다."""
    terminals = logical_terminals(
        [
            {"pin": "1", "net": "+3V3"},
            {"pin": "2", "net": "GND"},
            {"pin": "5", "net": "/UEXT_SCL"},
        ]
    )

    assert index_terminals_by_net(terminals, {"+3V3", "GND"}) == {
        "/UEXT_SCL": ["5"]
    }
    # 지정한 Net만 빠진다: GND만 제외하면 +3V3는 남는다.
    assert index_terminals_by_net(terminals, {"GND"}) == {
        "+3V3": ["1"],
        "/UEXT_SCL": ["5"],
    }
    assert index_terminals_by_net(terminals, set()) == {
        "+3V3": ["1"],
        "GND": ["2"],
        "/UEXT_SCL": ["5"],
    }


def test_conflicting_terminal_excluded():
    """충돌 단자는 색인에서 제외한다."""
    terminals = logical_terminals(
        [
            {"pin": "6", "net": "/UEXT_SDA"},
            {"pin": "7", "net": "/UEXT_SCL"},
            {"pin": "7", "net": "/UEXT_SDA"},
        ]
    )
    assert terminals["7"]["status"] == "conflict"

    index = index_terminals_by_net(terminals, set())

    # 핀 7은 자신이 주장한 어느 Net 아래에도 나타나지 않는다.
    assert index == {"/UEXT_SDA": ["6"]}


def test_unconnected_terminal_excluded():
    """미연결 단자는 색인에서 제외한다."""
    terminals = logical_terminals(
        [
            {"pin": "5", "net": "/UEXT_SCL"},
            {"pin": "8", "net": ""},
            {"pin": "9", "net": None},
        ]
    )
    assert terminals["8"]["status"] == "unconnected"
    assert terminals["9"]["status"] == "unconnected"

    index = index_terminals_by_net(terminals, set())

    assert index == {"/UEXT_SCL": ["5"]}
    assert "" not in index
    assert None not in index


def test_duplicate_pad_indexed_once():
    """동일 핀의 중복 패드가 한 번만 색인된다."""
    terminals = logical_terminals(
        [
            {"pin": "5", "net": "/UEXT_SCL"},
            {"pin": "5", "net": "/UEXT_SCL"},
            {"pin": "5", "net": "/UEXT_SCL"},
        ]
    )
    assert terminals["5"]["sources"] == [0, 1, 2]

    assert index_terminals_by_net(terminals, set()) == {"/UEXT_SCL": ["5"]}


def test_empty_terminals():
    """빈 입력을 처리한다."""
    assert index_terminals_by_net({}, set()) == {}
    assert index_terminals_by_net({}, {"+3V3", "GND"}) == {}
    assert index_terminals_by_net(logical_terminals([]), set()) == {}


def test_index_preserves_original():
    """원본 단자와 제외 목록을 변경하지 않는다."""
    terminals = logical_terminals(
        [
            {"pin": "1", "net": "+3V3"},
            {"pin": "5", "net": "/UEXT_SCL"},
            {"pin": "5", "net": "/UEXT_SCL"},
            {"pin": "7", "net": "/UEXT_MISO"},
            {"pin": "7", "net": "/UEXT_MOSI"},
            {"pin": "8", "net": ""},
            {"pin": "999", "net": "/UEXT_SCL"},
        ]
    )
    excluded = {"+3V3", "GND"}
    original_terminals = deepcopy(terminals)
    original_excluded = set(excluded)

    index = index_terminals_by_net(terminals, excluded)

    assert terminals == original_terminals
    assert excluded == original_excluded

    # 반환값을 고쳐도 입력에 영향을 주지 않는다.
    index["/UEXT_SCL"].append("0")
    index["/NEW"] = ["1"]
    assert terminals == original_terminals
    assert excluded == original_excluded


def test_custom_excluded_nets():
    """제외 대상은 호출자가 준 목록뿐이며, 전원 이름을 내장하지 않는다."""
    terminals = logical_terminals(
        [
            {"pin": "1", "net": "CUSTOM_POWER"},
            {"pin": "2", "net": "RETURN"},
            {"pin": "3", "net": "+3V3"},
            {"pin": "4", "net": "GND"},
            {"pin": "5", "net": "/UEXT_SCL"},
        ]
    )

    index = index_terminals_by_net(terminals, {"CUSTOM_POWER", "RETURN"})

    # 흔한 전원·접지 이름이라도 지정하지 않았으면 그대로 색인된다.
    assert index == {
        "+3V3": ["3"],
        "GND": ["4"],
        "/UEXT_SCL": ["5"],
    }


def test_large_input_is_indexed_exactly():
    """서로 다른 핀 10,000개가 100개 Net에 빠짐없이, 중복 없이 색인된다."""
    pin_count, net_count = 10_000, 100
    pads = [
        {"pin": str(number), "net": f"/NET_{number % net_count}"}
        for number in range(pin_count)
    ]
    terminals = logical_terminals(pads)
    assert len(terminals) == pin_count

    index = index_terminals_by_net(terminals, set())

    assert len(index) == net_count
    assert all(len(pins) == pin_count // net_count for pins in index.values())

    indexed = [pin for pins in index.values() for pin in pins]
    assert len(indexed) == pin_count
    assert len(set(indexed)) == pin_count
    assert set(indexed) == {str(number) for number in range(pin_count)}

    # 각 핀은 자신의 Net 아래에만 있다.
    for net, pins in index.items():
        assert all(f"/NET_{int(pin) % net_count}" == net for pin in pins)
