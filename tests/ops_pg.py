import os, hashlib, json, secrets, time, uuid
import pytest
from fastapi.testclient import TestClient

pytest.importorskip("psycopg")
from buildset import operations as ops, api


@pytest.mark.skipif(
    not os.getenv("BUILDSET_TEST_DB"), reason="dedicated disposable PostgreSQL only"
)
def test_db(monkeypatch):
    monkeypatch.setenv("BUILDSET_DSN", os.environ["BUILDSET_TEST_DB"])
    with ops.db() as c:
        c.execute(ops.SCHEMA)
    client = TestClient(ops.app)
    project = api.facts["project"]
    users = {}

    def user(name, role, tenant="a"):
        key = secrets.token_hex(32)
        users[hashlib.sha256(key.encode()).hexdigest()] = dict(
            actor=name, tenant=tenant, project=project, role=role
        )
        return {"Authorization": "Bearer " + key}

    author = user("a", "author")
    reviewer = user("b", "reviewer")
    self_review = user("a", "reviewer")
    other = user("b", "reviewer", "z")
    monkeypatch.setenv("BUILDSET_USERS", json.dumps(users))
    request = dict(
        key=str(uuid.uuid4()),
        review=dict(
            **json.load(open("lab/cases/11.json")),
            project=project,
            variant="LOT-7",
            evidence="test",
        ),
    )

    def post():
        return client.post("/jobs", headers=author, json=request)

    assert client.get("/metrics").status_code in (401, 403)
    assert client.post("/jobs", headers=reviewer, json=request).status_code == 403
    jid = post().json()["id"]
    assert post().json()["id"] == jid
    request["review"]["variant"] = "lot-8"
    assert post().status_code == 409
    path = "/jobs/" + jid
    assert client.get(path, headers=other).status_code == 404

    def get():
        return client.get(path, headers=reviewer).json()

    with monkeypatch.context() as m:

        def fail(*a):
            raise RuntimeError("private")

        m.setattr(ops, "apply_assumption", fail)
        assert ops.step()
        assert get()["history"][-1]["action"] == "retry"
        assert not ops.step()
    time.sleep(2.1)
    assert ops.step()
    row = get()
    assert row["attempts"] == 2 and row["state"] == "review"
    decision = dict(action="approve", reason="ack", checksum=row["record"]["checksum"])

    def decide(headers, **kw):
        return client.post(path + "/decision", headers=headers, json={**decision, **kw})

    assert decide(other).status_code == 404
    assert decide(self_review).status_code == 403
    assert decide(author).status_code == 403
    assert decide(reviewer, checksum="0" * 64).status_code == 409
    assert decide(reviewer).json()["state"] == "approved"
    assert decide(reviewer).status_code == 409
    assert [x["action"] for x in get()["history"]] == [
        "queued",
        "retry",
        "review",
        "approved",
    ]
    assert client.get("/metrics", headers=other).json() == []
    with pytest.raises(ops.psycopg.Error), ops.db() as c:
        c.execute("DELETE FROM bs_event WHERE id=%s", (jid,))
    request["key"] = str(uuid.uuid4())
    request["review"]["expires_on"] = "2000-01-01"
    path = "/jobs/" + post().json()["id"]
    assert ops.step() and get()["state"] == "failed"
