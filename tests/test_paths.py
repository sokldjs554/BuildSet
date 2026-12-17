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
