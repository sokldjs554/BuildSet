import pytest
import json
from pathlib import Path
from lab import units as exercise


pytestmark = pytest.mark.lab_ready


def sample():
    return json.loads(Path("lab/cases/02.json").read_text())


def test_parse_quantity():
    case = sample()
    assert exercise.parse_quantity(case) == 2200
    assert case == sample()


def test_parse_guard():
    case = sample()
    assert exercise.parse_guard(case) is False
    assert case == sample()


@pytest.mark.parametrize(
    "notation,expected",
    [
        ("2k2", 2200),
        ("2K20", 2200),
        ("R47", 0.47),
        ("4R7", 4.7),
        ("2M2", 2200000),
        ("2 mΩ", 0.002),
        ("2 MΩ", 2000000),
        ("0 Ω", 0),
        ("0.05 MOhms", 50000),
        ("  0.05 kΩ ", 50),
        ("2200", None),
        ("2 V", None),
        ("-2 Ω", None),
        ("−1k", None),
        ("5k ±5%", None),
        ("1-2 Ω", None),
        ("M", None),
        (True, None),
        (None, None),
    ],
)
def test_notation(notation, expected):
    assert exercise.parse_quantity({"notation": notation}) == expected


@pytest.mark.parametrize(
    "symbol, answers",
    [
        ("higher than", [False, False, True]),
        ("at least", [False, True, True]),
        ("lower than", [True, False, False]),
        ("at most", [True, True, False]),
        (">", [False, False, True]),
        ("≥", [False, True, True]),
        (">=", [False, True, True]),
        ("<", [True, False, False]),
        ("≤", [True, True, False]),
        ("<=", [True, True, False]),
        ("AT   LEAST", [False, True, True]),
    ],
)
def test_exact_comparison(symbol, answers):
    for number, expected in zip(
        ["49999.99999999999999 Ω", "0.05 MΩ", "50000.00000000000001 Ω"], answers
    ):
        assert (
            exercise.parse_guard(dict(test=number, quote=symbol + " 50kΩ")) is expected
        )


@pytest.mark.parametrize(
    "quote",
    [
        "at least 50000",
        "higher than 50 kΩ and < 70 kΩ",
        "not higher than 50kΩ",
        "> 50 V",
        "≥ 50kΩ ±1%",
        None,
    ],
)
def test_unknown_is_not_false(quote):
    assert exercise.parse_guard(dict(quote=quote, test="50kΩ")) is None
