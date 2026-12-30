from buildset.pin_answer import respond
from scripts.new_board_qa import retrieve, grade
import pytest

TABLE = {"U5.1": "GND", "U5.2": "SDA", "U51.1": "SCL", "Q2.1": "VIN"}


def model(text):
    return {"raw": text, "finish": "stop"}


@pytest.mark.parametrize(
    "q",
    [
        "U5.1의 신호와 U5.2의 신호",
        "U5 1번 핀 실제 전압",
        "Rev C의 U5 핀 1 연결",
        "U5 101번 신호",
        "U5 연결",
        "U5 1번 신호 리플",
        "U5 1번 신호와 Q2 전압",
        "U5 1번 핀 온도",
        "U5 1번 핀 주파수",
        "U5 1번 출하 검사",
        "U5 1번 연결의 전류",
    ],
)
def test_abstain(q):
    assert respond(q, TABLE, model("GND [U5.1]")) == {"answer": None, "mode": "abstain"}


@pytest.mark.parametrize(
    "bad", ["GND [U51.1]", "SDA [U5.1]", "GND [U5.1] 5V", "UNKNOWN", "GND"]
)
def test_bad_citation(bad):
    assert respond("U5 1번 신호", TABLE, model(bad)) == {
        "mode": "extract",
        "answer": "GND [U5.1]",
    }


def test_model():
    assert respond("U5.2 어느 망?", TABLE, model("SDA [U5.2]"))["mode"] == "model"
    assert retrieve("U5의 신호", TABLE) == {"U5.1": "GND", "U5.2": "SDA"}


def test_scoring():
    assert grade({"want": None}, TABLE, model("UNKNOWN")) == "held"
    assert grade({"want": "GND", "cite": "U5.1"}, TABLE, model("GND [Q2.1]")) == "other"


def test_korean_net():
    assert (
        respond("U5 핀 2 네트 이름은?", TABLE, model("SDA [U5.2]"))["answer"]
        == "SDA [U5.2]"
    )
