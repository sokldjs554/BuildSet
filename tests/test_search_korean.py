"""Korean case particles must not hide the requested PCB reference."""

import pytest
from fastapi.testclient import TestClient
from buildset.api import app
from buildset.evidence import tokenize

client = TestClient(app)


@pytest.mark.parametrize("ref", ["R26", "R27"])
@pytest.mark.parametrize("particle", ["의", "은", "에서"])
def test_search_anchor_with_particle(ref, particle):
    query = f"{ref}{particle} 풀업 저항값은 왜 문제가 되는가?"
    result = client.get("/api/search", params={"q": query}).json()
    ids = [hit["id"] for hit in result["hits"]]
    assert ids[0] == ref
    assert "pull-spec" in ids[:3]
    assert not ({"R26", "R27"} - {ref}).intersection(ids[:3])


def test_identifier_boundaries():
    assert tokenize("R26과 R27의 TXB0108은") == ["r26", "r27", "txb0108"]
    assert tokenize("R260의 2.2kΩ 회로도 R26의견") == ["r260", "2.2kω", "회로도", "r26의견"]
    assert not client.get("/api/search", params={"q": "R260의"}).json()["hits"]
