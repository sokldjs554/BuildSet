"""E-5 전용 검사. 구현 후 python -m pytest -q next_datasheet/check_constraint.py"""
from dataclasses import replace
from fractions import Fraction as F

import pytest

from .constraint_rule import PullObservation, evaluate_pull_constraint
from .gatemate import load_rule, samples

RULE = load_rule()
MATCH = PullObservation(device=RULE.device, pin_role="data_io", direction="pull_up",
                        bounds_ohms=(F(2200), F(2200)))


@pytest.mark.parametrize("field,wrong", [
    ("device", "Texas Instruments/TXB0104"),
    ("device", "Other/TXB0108"),
    ("pin_role", "control"),
    ("pin_role", "power"),
    ("direction", "pull_down"),
])
def test_known_mismatch(field, wrong):
    assert evaluate_pull_constraint(RULE, replace(MATCH, **{field: wrong})) == "not_applicable"


@pytest.mark.parametrize("field", ["device", "pin_role", "direction", "bounds_ohms"])
def test_missing(field):
    assert evaluate_pull_constraint(RULE, replace(MATCH, **{field: None})) == "unknown"


@pytest.mark.parametrize("changes", [
    dict(device=None, direction="pull_down", bounds_ohms=None),
    dict(device="Other/TXB0108", pin_role=None),
    dict(pin_role="power", direction=None, device=None),
])
def test_known_exclusion_before_missing(changes):
    assert evaluate_pull_constraint(RULE, replace(MATCH, **changes)) == "not_applicable"


@pytest.mark.parametrize("low,high,strict,inclusive", [
    (2200, 2200, "fail", "fail"),
    (47000, 49999, "fail", "fail"),
    (49000, 50000, "fail", "unknown"),
    (50000, 50000, "fail", "pass"),
    (50000, 51000, "unknown", "pass"),
    (49000, 51000, "unknown", "unknown"),
    (51000, 53000, "pass", "pass"),
    (50000 + F(1,10**18), 51000, "pass", "pass"),
    (49000, 50000 - F(1,10**18), "fail", "fail"),
])
@pytest.mark.parametrize("op", [">", ">="])
def test_range(op, low, high, strict, inclusive):
    rule = replace(RULE, op=op, quote="synthetic")
    observation = replace(MATCH, bounds_ohms=(F(low), F(high)))
    assert evaluate_pull_constraint(rule, observation) == (strict if op == ">" else inclusive)


def test_alternate_rule():
    rule = replace(RULE, device="Synthetic/X1", pin_role="control", direction="pull_down",
                   limit_ohms=F(2000), revision="mock", quote="synthetic")
    obs = replace(MATCH, device=rule.device, pin_role=rule.pin_role, direction=rule.direction)
    assert evaluate_pull_constraint(rule, obs) == "pass"
    assert evaluate_pull_constraint(rule, MATCH) == "not_applicable"


def test_board_and_simulation():
    for _, nominal, observation in samples():
        assert evaluate_pull_constraint(RULE, observation) == "unknown"
        assumed = replace(observation, device=RULE.device, pin_role=RULE.pin_role,
                          bounds_ohms=(nominal, nominal))
        assert evaluate_pull_constraint(RULE, assumed) == "fail"
