"""논리적 단자 구성 단위 테스트."""

from copy import deepcopy

from buildset.terminals import logical_terminals


def test_single_terminal():
    """정상적인 단일 패드를 처리한다."""
    result = logical_terminals([{"pin": "6", "net": "/UEXT_SDA"}])

    assert result == {
        "6": {
            "status": "ok",
            "net": "/UEXT_SDA",
            "nets": ["/UEXT_SDA"],
            "sources": [0],
        }
    }


def test_duplicate_same_net():
    """동일 핀과 동일 Net의 중복을 처리한다."""
    result = logical_terminals(
        [
            {"pin": "5", "net": "/UEXT_SCL"},
            {"pin": "5", "net": "/UEXT_SCL"},
        ]
    )

    assert list(result) == ["5"]
    assert result["5"]["status"] == "ok"
    assert result["5"]["net"] == "/UEXT_SCL"
    assert result["5"]["nets"] == ["/UEXT_SCL"]
    assert result["5"]["sources"] == [0, 1]


def test_conflicting_nets():
    """동일 핀의 서로 다른 Net을 충돌로 처리한다."""
    result = logical_terminals(
        [
            {"pin": "7", "net": "/UEXT_MISO"},
            {"pin": "7", "net": "/UEXT_MOSI"},
        ]
    )

    assert list(result) == ["7"]
    assert result["7"]["status"] == "conflict"
    assert result["7"]["net"] is None
    assert result["7"]["nets"] == ["/UEXT_MISO", "/UEXT_MOSI"]
    assert result["7"]["sources"] == [0, 1]


def test_unconnected_terminal():
    """연결되지 않은 단자를 처리한다."""
    result = logical_terminals([{"pin": "8", "net": ""}])

    assert result["8"]["status"] == "unconnected"
    assert result["8"]["net"] is None
    assert result["8"]["nets"] == [""]
    assert result["8"]["sources"] == [0]


def test_connected_and_empty_net():
    """정상 Net과 빈 Net의 혼재를 충돌로 처리한다."""
    result = logical_terminals(
        [
            {"pin": "5", "net": "/UEXT_SCL"},
            {"pin": "5", "net": ""},
        ]
    )

    assert list(result) == ["5"]
    assert result["5"]["status"] == "conflict"
    assert result["5"]["net"] is None
    assert result["5"]["nets"] == ["", "/UEXT_SCL"]
    assert result["5"]["sources"] == [0, 1]


def test_original_data_preserved():
    """입력 원본이 변경되지 않는지 확인한다."""
    pads = [
        {"pin": "5", "net": "/UEXT_SCL", "at": [0.0, 3.125, 270.0]},
        {"pin": "5", "net": "/UEXT_SCL", "at": [0.0, 3.125, 270.0]},
        {"pin": "6", "net": "/UEXT_SDA", "at": [2.54, 3.125, 270.0]},
        {"pin": "7", "net": "/UEXT_MISO", "at": [0.0, 5.665, 270.0]},
        {"pin": "7", "net": "/UEXT_MOSI", "at": [2.54, 5.665, 270.0]},
        {"pin": "8", "net": "", "at": [2.54, 8.205, 270.0]},
        # 함수가 내부에서 정규화하는 값들: 원본에는 그대로 남아야 한다.
        {"pin": 9, "net": None, "at": [0.0, 10.745, 270.0]},
        {"pin": "10", "net": "  ", "at": [2.54, 10.745, 270.0]},
    ]
    original = deepcopy(pads)

    result = logical_terminals(pads)

    assert pads == original

    # 반환값을 고쳐도 원본에 영향을 주지 않는다.
    result["5"]["sources"].append(99)
    result["5"]["nets"].append("/OTHER")
    assert pads == original


def test_different_pins_same_net_are_not_merged():
    """서로 다른 핀은 같은 Net이어도 별개의 단자로 유지한다."""
    result = logical_terminals(
        [
            {"pin": "5", "net": "/UEXT_SCL"},
            {"pin": "999", "net": "/UEXT_SCL"},
        ]
    )

    assert list(result) == ["5", "999"]
    assert result["5"]["status"] == "ok"
    assert result["999"]["status"] == "ok"
    assert result["5"]["net"] == result["999"]["net"] == "/UEXT_SCL"
    assert result["5"]["sources"] == [0]
    assert result["999"]["sources"] == [1]


def test_integer_and_string_pin_are_same_terminal():
    """정수 5와 문자열 "5"를 같은 핀으로 취급한다."""
    result = logical_terminals(
        [
            {"pin": 5, "net": "/UEXT_SCL"},
            {"pin": "5", "net": "/UEXT_SCL"},
        ]
    )

    assert list(result) == ["5"]
    assert result["5"]["status"] == "ok"
    assert result["5"]["sources"] == [0, 1]


def test_empty_input():
    """빈 입력은 빈 결과를 반환한다."""
    assert logical_terminals([]) == {}


def test_net_order_independent_of_input_order():
    """입력 순서가 바뀌어도 Net 목록의 정렬 결과는 같다."""
    pads = [
        {"pin": "7", "net": "/UEXT_MOSI"},
        {"pin": "7", "net": "/UEXT_MISO"},
        {"pin": "6", "net": "/UEXT_SDA"},
    ]
    reordered = list(reversed(pads))

    forward = logical_terminals(pads)
    backward = logical_terminals(reordered)

    assert forward["7"]["nets"] == ["/UEXT_MISO", "/UEXT_MOSI"]
    assert backward["7"]["nets"] == forward["7"]["nets"]
    assert backward["7"]["status"] == forward["7"]["status"] == "conflict"

    # sources는 각 입력에서의 위치이므로 순서가 바뀌면 값도 달라진다.
    assert forward["7"]["sources"] == [0, 1]
    assert backward["7"]["sources"] == [1, 2]
    assert all(pads[i]["pin"] == "7" for i in forward["7"]["sources"])
    assert all(reordered[i]["pin"] == "7" for i in backward["7"]["sources"])
