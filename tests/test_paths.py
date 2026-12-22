import json
from copy import deepcopy
from pathlib import Path

import pytest

from lab import paths as exercise

pytestmark = pytest.mark.lab_ready


def sample():
    return json.loads(Path("lab/cases/06.json").read_text())


def check(case, path=(), branches=()):
    original = deepcopy(case)
    assert exercise.trace_path(case) == {"path": list(path), "branches": list(branches)}
    assert case == original


def test_trace_path():
    check(sample(), ["U5.17", "/UEXT_SCL", "UEXT1.5"], ["R26"])


def test_pull_dnp_preserves_signal():
    case = sample()
    case["mount"]["R26"] = False
    check(case, ["U5.17", "/UEXT_SCL", "UEXT1.5"])


def test_other_signal_and_numeric_pin():
    case = sample()
    case.update(start=["U5", 16], target=["UEXT1", 6], mount={"R27": True})
    check(case, ["U5.16", "/UEXT_SDA", "UEXT1.6"], ["R27"])


@pytest.mark.parametrize("ref", ["U5", "UEXT1"])
def test_endpoint_dnp(ref):
    case = sample()
    case["mount"][ref] = False
    check(case)


@pytest.mark.parametrize(
    "start,target",
    [
        (["U5", "17"], ["UEXT1", "6"]),
        (["U5", "17"], ["U6", "17"]),
        (["U5", "19"], ["U6", "19"]),
        (["U5", "2"], ["U6", "2"]),
        (["U5", "11"], ["U6", "11"]),
        (["U5", "17"], ["Missing", "5"]),
        (["U5", "99"], ["UEXT1", "5"]),
    ],
)
def test_no_signal_path(start, target):
    case = sample()
    case.update(start=start, target=target)
    check(case)


def test_pin_net_is_ambiguous():
    case = sample()
    case["pads"]["U5"].append({"pin": "17", "net": "/UEXT_SDA"})
    check(case)


def test_duplicate_copper_same_pin_same_net():
    case = sample()
    case["pads"]["U5"].append({"pin": "17", "net": "/UEXT_SCL"})
    check(case, ["U5.17", "/UEXT_SCL", "UEXT1.5"], ["R26"])


@pytest.mark.parametrize("net", [None, "", "   "])
def test_missing_net(net):
    case = sample()
    for ref, pin in [case["start"], case["target"]]:
        for pad in case["pads"][ref]:
            if pad["pin"] == pin:
                pad["net"] = net
    check(case)


def test_parallel_pulls_and_ground_alias():
    case = sample()
    case["stop"].append("RETURN")

    def branch(net):
        return [{"net": "/UEXT_SCL", "pin": "1"}, {"net": net, "pin": "2"}]

    case["pads"].update(
        {
            "R80": branch("+3V3"),
            "R21": branch("+3V3"),
            "R4": branch("GND"),
            "C90": branch("+3V3"),
            "R71": branch("RETURN"),
            "U100": [{"role": "VSS", "net": "RETURN", "pin": "1"}],
            "R2": branch("+3V3") + [{"pin": "3", "net": "GND"}],
        }
    )
    check(case, ["U5.17", "/UEXT_SCL", "UEXT1.5"], ["R21", "R26", "R80"])


def test_no_reference_or_net_name_dependency():
    case = dict(
        start=["IC7", "P"],
        target=["J4", "9"],
        stop=["VCC", "GND"],
        pads={
            "IC7": [{"pin": "P", "net": "INT"}],
            "J4": [{"pin": "9", "net": "INT"}],
            "R301": [{"pin": "1", "net": "VCC"}, {"pin": "2", "net": "INT"}],
        },
    )
    check(case, ["IC7.P", "INT", "J4.9"], ["R301"])


@pytest.mark.parametrize("net", ["/UEXT_SCL", "+3V3"])
def test_duplicate_copper_on_pull_resistor(net):
    """풀업 저항의 같은 핀 패드가 중복되어도 분기로 인정한다."""
    case = sample()
    pad = next(p for p in case["pads"]["R26"] if p["net"] == net)
    case["pads"]["R26"].append(deepcopy(pad))
    check(case, ["U5.17", "/UEXT_SCL", "UEXT1.5"], ["R26"])


@pytest.mark.parametrize("net", ["/UEXT_SDA", "", None])
def test_pull_resistor_pin_net_is_ambiguous(net):
    """저항의 한 핀이 서로 다른 Net을 주장하면 분기로 쓰지 않는다."""
    case = sample()
    pad = next(p for p in case["pads"]["R26"] if p["net"] == "/UEXT_SCL")
    case["pads"]["R26"].append({**deepcopy(pad), "net": net})
    check(case, ["U5.17", "/UEXT_SCL", "UEXT1.5"])


def test_pull_resistor_with_one_pin_is_not_a_branch():
    """두 패드가 같은 핀 번호이면 단자가 하나뿐이므로 분기가 아니다."""
    case = sample()
    for pad in case["pads"]["R26"]:
        pad["pin"] = "1"
    check(case, ["U5.17", "/UEXT_SCL", "UEXT1.5"])


def test_three_terminals_with_two_nets():
    """세 단자가 두 Net을 공유해도 일반 풀업 저항으로 인정하지 않는다."""
    case = sample()
    case["pads"]["R26"] = [
        {"pin": "1", "net": "+3V3"},
        {"pin": "2", "net": "/UEXT_SCL"},
        {"pin": "3", "net": "/UEXT_SCL"},
    ]

    # 전제: 단자는 3개지만 Net은 2개뿐이라 Net 개수 검사로는 걸러지지 않는다.
    assert len({pad["pin"] for pad in case["pads"]["R26"]}) == 3
    assert {pad["net"] for pad in case["pads"]["R26"]} == {"+3V3", "/UEXT_SCL"}

    check(case, ["U5.17", "/UEXT_SCL", "UEXT1.5"])


def test_conflicting_pin_with_existing_supply():
    """같은 핀이 신호와 전원을 동시에 주장하면 분기로 인정하지 않는다."""
    case = sample()
    case["pads"]["R26"] = [
        {"pin": "1", "net": "+3V3"},
        {"pin": "2", "net": "/UEXT_SCL"},
        {"pin": "2", "net": "+3V3"},
    ]

    # 전제: 단자 2개, Net 2개라 단자 수와 Net 개수 검사는 모두 통과한다.
    assert len({pad["pin"] for pad in case["pads"]["R26"]}) == 2
    assert {pad["net"] for pad in case["pads"]["R26"]} == {"+3V3", "/UEXT_SCL"}
    pin2 = {pad["net"] for pad in case["pads"]["R26"] if pad["pin"] == "2"}
    assert pin2 == {"/UEXT_SCL", "+3V3"}

    check(case, ["U5.17", "/UEXT_SCL", "UEXT1.5"])
