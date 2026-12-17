import json
import pytest
from pathlib import Path
from lab import limits as exercise

pytestmark = pytest.mark.lab_ready


def sample():
    return json.loads(Path("lab/cases/07.json").read_text())


def test_check_limits():
    case = sample()
    assert exercise.check_limits(case) == {"operating": -1.35, "absolute": -0.8}
    assert case == sample()


@pytest.mark.parametrize(
    "volts,tolerance,operating,absolute",
    [
        (2.2, 0, -0.25, 0.30),
        (1.95, 0, 0, 0.55),
        (1.7, 0, 0, 0.8),
        (1.951, 0, -0.001, 0.549),
        (1.95000001, 0, -0.000001, 0.55),
        (1.8, 0.05, 0.01, 0.61),
        (1.8, 0.06, -0.008, 0.592),
        (0, 0.05, -1.7, 0.6),
    ],
)
def test_worst_case(volts, tolerance, operating, absolute):
    case = dict(sample(), volts=volts, tolerance=tolerance)
    assert exercise.check_limits(case) == dict(operating=operating, absolute=absolute)


def test_negative_rail_and_overlapping_ratings():
    rating = dict(kind="operating", low=-8, high=8, unit="V")
    case = dict(volts=-7.6, tolerance=0.05, ratings=[rating])
    assert exercise.check_limits(case) == {"operating": 0.02}
    case["ratings"].append(dict(rating, low=-7.9))
    assert exercise.check_limits(case) == {"operating": -0.08}
    case["ratings"].reverse()
    assert exercise.check_limits(case) == {"operating": -0.08}


@pytest.mark.parametrize(
    "change",
    [
        {"volts": True},
        {"volts": float("nan")},
        {"tolerance": -0.01},
        {"tolerance": float("inf")},
        {"tolerance": None},
    ],
)
def test_invalid_supply(change):
    with pytest.raises(ValueError):
        exercise.check_limits({**sample(), **change})


@pytest.mark.parametrize(
    "change",
    [
        {"unit": "mV"},
        {"unit": None},
        {"low": 4},
        {"high": float("inf")},
        {"kind": " "},
    ],
)
def test_invalid_rating(change):
    case = sample()
    case["ratings"][0].update(change)
    with pytest.raises(ValueError):
        exercise.check_limits(case)


def test_missing_ratings_give_no_evidence():
    assert exercise.check_limits(dict(sample(), ratings=[])) == {}
