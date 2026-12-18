import pytest
from copy import deepcopy
import json
from pathlib import Path
from lab import reading as exercise


pytestmark = pytest.mark.lab_ready


def sample():
    return json.loads(Path("lab/cases/03.json").read_text())


def test_reconcile_readings():
    case = sample()
    assert exercise.reconcile_readings(case) == "review"
    assert case == sample()


@pytest.mark.parametrize(
    "change",
    [
        {"vlm": "1.95"},
        {"vlm": "195"},
        {"native": "195", "vlm": "1.95"},
        {"ocr": "1.95", "vlm": "195"},
        {"ocr": "1.95", "vlm": None},
        {"ocr": "1.95", "vlm": " "},
        {"ocr": "1.950"},
        {"ocr": "1,95"},
        {"ocr": "-1.95"},
        {"ocr": "1.95 V"},
        {"ocr": "1.95 mV", "native": "1.95 V"},
        {"ocr": "1.95V", "native": "1.95 V"},
        {"ocr": 1.95},
        {"native": None},
        {"native": "", "ocr": ""},
        {"native": True, "ocr": True},
    ],
)
def test_no_vote_or_silent_correction(change):
    case = {**sample(), **change}
    original = deepcopy(case)
    assert exercise.reconcile_readings(case) == "review"
    assert case == original


@pytest.mark.parametrize(
    "case",
    [
        {"native": "1.95", "ocr": " 1.95\n"},
        {"native": "1.95 V", "ocr": "1.95 V", "vlm": "  1.95 V "},
        {"native": "195", "ocr": "195", "vlm": "195"},
    ],
)
def test_agreement_only(case):
    assert exercise.reconcile_readings(case) == "accept"


@pytest.mark.parametrize(
    "case", [{}, {"native": "1.95", "vlm": "1.95"}, {"ocr": "1.95", "vlm": "1.95"}]
)
def test_missing_required(case):
    assert exercise.reconcile_readings(case) == "review"
