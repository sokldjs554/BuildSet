import copy
import pytest
from scripts.bench_transfer import probe, verify
from buildset.api import facts, board_search
from buildset.graphrag import answer

ROW = {
    "board": "acc",
    "project": "example",
    "case": {
        "model": "Part",
        "ref": "U1",
        "pin": "1",
        "net": "VCC",
        "allowed": [1.2, 3.6],
        "source": "doc",
        "status": "unknown",
    },
}


def exact(q, claims, grammar):
    return "\n".join(c.variants()[0] for c in claims)


def test_revision_warning():
    a = answer(facts, board_search, "R5 출하 공지", generate=exact)
    assert a["generated"] and "22 Ω" in a["answer"]
    assert "4.7 Ω" in a["revision_note"]["message"]
    assert "Rev B" in a["revision_note"]["message"]
    assert "issues/4#issuecomment-2540864084" in a["revision_note"]["url"]
    assert answer(facts, board_search, "R26", generate=exact)["revision_note"] is None


@pytest.mark.parametrize(
    "first,second,expected",
    [
        (True, True, "first"),
        (False, True, "retry"),
        (False, False, "no_verified_generation"),
    ],
)
def test_separate_conclusions(first, second, expected):
    def gen(q, c, grammar):
        return exact(q, c, grammar) if (second if grammar else first) else "3.3 V"

    p = probe(ROW, gen)
    assert p["status"] == expected
    assert verify([p])["electrical"] == {"unknown": 1}


@pytest.mark.parametrize("bad", ["text", "accepted", "status", "net", "dup"])
def test_replay_rejects_mismatch(bad):
    r = copy.deepcopy(probe(ROW, exact))
    if bad == "text":
        r["attempts"][0]["text"] += " faulty"
    if bad == "accepted":
        r["attempts"][0]["accepted"] = False
    if bad == "status":
        r["status"] = "retry"
    if bad == "net":
        r["case"]["net"] = "WRONG"
    with pytest.raises(ValueError):
        verify([r, r] if bad == "dup" else [r])
