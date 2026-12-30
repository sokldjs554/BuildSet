"""Run explicitly on a disposable empty database with TEAM_TEST_DSN + TEAM_RESTORE_DSN."""

import os
import hashlib
import secrets
import json
import pytest

pytestmark = pytest.mark.skipif(
    not os.getenv("TEAM_TEST_DSN"), reason="isolated Postgres required"
)


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    from fastapi.testclient import TestClient
    from team.app import app
    from team.vault import initialize

    keys = tmp_path_factory.mktemp("private") / "data"
    initialize(keys)
    with pytest.MonkeyPatch.context() as m:
        for key, value in json.loads((keys / "settings.json").read_text()).items():
            m.setenv(key, value)
        m.setenv("TEAM_DSN", os.environ["TEAM_TEST_DSN"])

        def client():
            return TestClient(
                app, base_url="https://testserver", headers={"x-buildset": "1"}
            )

        def enroll(name, code):
            c = client()
            d = dict(org="buildset", handle=name, password=secrets.token_urlsafe(20))
            assert c.post("/login", json={**d, "ticket": code}).status_code == 200
            return c, d

        owner, creds = enroll("lead", (keys / "first-invite").read_text())

        def new(name):
            return (
                "/projects/"
                + owner.post("/projects", json={"label": name}).json()["id"]
            )

        project = new("first")
        users = {}
        for role in ("reader", "author", "reviewer"):
            token = owner.post(project + "/invite", json={"access": role}).json()[
                "ticket"
            ]
            users[role] = enroll(role, token)[0]
            assert (
                client()
                .post("/login", json={**creds, "handle": "other", "ticket": token})
                .status_code
                == 403
            )
        yield dict(
            owner=owner,
            client=client,
            creds=creds,
            project=project,
            other=new("private"),
            keys=keys,
            **users,
        )


def test_no_public_details(site):
    c = site["client"]()
    assert c.get("/ready").status_code == 200
    for path in ("/catalog", "/me", site["project"] + "/runs"):
        assert c.get(path).status_code == 401
    for path in ("/docs", "/api/boards", "/openapi.json", "/knowledge"):
        assert c.get(path).status_code == 404
    assert c.post("/archive", json={}).status_code == 403
    assert (
        c.post(
            "/login", json=site["creds"], headers={"sec-fetch-site": "cross-site"}
        ).status_code
        == 403
    )
    r = c.post("/login", json={"password": "sensitive"})
    assert r.status_code == 422 and "sensitive" not in r.text


def test_dc_session_and_payload(site):
    sample = {"readings": {"A0": [0] * 300, "A1": [1023] * 300, "A2": [0] * 300}}
    c = site["client"]()
    for path in ["/dc.html", "/dc.css", "/dc.js", "/api/dc/circuits"]:
        assert c.get(path).status_code == 401
        assert site["reader"].get(path).status_code == 200
    url = "/api/dc/diagnose"
    assert c.post(url, json=sample).status_code == 401
    assert (
        site["reader"]
        .post(url, json=sample, headers={"sec-fetch-site": "cross-site"})
        .status_code
        == 403
    )
    response = site["reader"].post(url, json=sample)
    assert response.json()["candidates"] == ["R1_open"]
    assert response.headers["cache-control"] == "no-store"


def test_session(site):
    c = site["client"]()
    user = site["creds"]
    assert (
        c.post("/login", json={**user, "password": "wrong-password"}).status_code == 401
    )
    assert c.post("/login", json=user).status_code == 200
    cookies = dict(c.cookies)
    assert c.post("/logout", json={}).status_code == 200
    c.cookies.update(cookies)
    assert c.get("/me").status_code == 401


def test_first_invite(site):
    r = site["client"]().post(
        "/login",
        json={
            **site["creds"],
            "handle": "owner2",
            "ticket": (site["keys"] / "first-invite").read_text(),
        },
    )
    assert r.status_code == 403


@pytest.mark.parametrize("role", ["author", "reviewer", "reader"])
def test_project_barriers(site, role):
    u = site[role]
    assert u.get(site["other"] + "/runs").status_code == 404
    assert u.get(site["project"] + "/audit").status_code == 403
    assert (
        u.post(site["project"] + "/invite", json={"access": "author"}).status_code
        == 403
    )
    assert u.post("/projects", json={"label": "extra"}).status_code == 403
    assert len(u.get("/me").json()["projects"]) == 1


@pytest.mark.parametrize("scenario", ["original", "r5_22", "dual_fault", "catalog"])
def test_workflow(site, scenario):
    b = site["project"] + "/runs"
    param = dict(label="회로 검토", scenario=scenario, load_ma=3, key="rail")
    for k in ("reader", "reviewer"):
        assert site[k].post(b, json=param).status_code == 403
    m = site["owner"].post(b, json=param).json()
    uri = b + "/" + m["id"]
    r = site["reader"].get(uri)
    assert hashlib.sha256(r.content).hexdigest() == m["sha"]
    result = r.json()["report"]
    if scenario == "catalog":
        assert result["assembly"]["issues"][0]["ref"] == "R12"
    if scenario == "dual_fault":
        assert (
            len(result["comparison"]["pins"]) == len(result["comparison"]["pads"]) == 1
            and result["graph"]["conflicts"] == 0
        )
    if scenario in ("original", "r5_22"):
        assert result["pll"]["model"] == (
            "within" if scenario == "original" else "outside"
        )
    d = uri + "/decision"
    assert site["owner"].post(d, json={"outcome": "reviewed"}).status_code == 403
    assert site["author"].post(d, json={"outcome": "reviewed"}).status_code == 403
    assert site["reviewer"].post(d, json={"outcome": "reviewed"}).status_code == 200
    assert site["reviewer"].post(d, json={"outcome": "revise"}).status_code == 409
    assert site["owner"].get(site["other"] + "/runs/" + m["id"]).status_code == 404
    assert any(
        a["target"] == m["id"] and a["action"] == "reviewed"
        for a in site["owner"].get(site["project"] + "/audit").json()
    )


def test_revoke(site):
    b = site["other"]
    for access, status in [("reader", 200), ("remove", 404)]:
        assert (
            site["owner"]
            .post(b + "/access", json=dict(handle="reviewer", access=access))
            .status_code
            == 200
        )
        assert site["reviewer"].get(b + "/runs").status_code == status


def test_postgres_rls(site):
    import psycopg
    from team.app import db

    with db("other") as c:
        assert not c.execute("select * from accounts").fetchall()
        assert not c.execute("select * from projects").fetchall()
        assert not c.execute("select * from runs").fetchall()
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute(
                "insert into projects values('buildset',gen_random_uuid(),'escape')"
            )
    with pytest.raises(psycopg.Error):
        with db("buildset") as c:
            c.execute("delete from audit")


def test_recover(site, tmp_path):
    import psycopg
    from cryptography.exceptions import InvalidTag
    from team.vault import unpack, restore, save
    from team.app import db

    keys = site["keys"]
    data = (
        site["client"]()
        .post(
            "/archive",
            headers={"authorization": "Bearer " + (keys / "pull-token").read_text()},
            json={},
        )
        .content
    )
    private = (keys / "recovery.key").read_bytes()
    for blob, key in [
        (data[:-1] + bytes([data[-1] ^ 1]), private),
        (data, os.urandom(32)),
    ]:
        with pytest.raises(InvalidTag):
            unpack(blob, key)
    table = unpack(data, private)
    assert "sessions" not in table["tables"] and "tickets" not in table["tables"]
    for _ in range(5):
        save(tmp_path, data, 2)
    assert len(list(tmp_path.glob("*.bsx"))) == 2
    dsn = os.environ["TEAM_RESTORE_DSN"]
    with psycopg.connect(dsn) as c:
        restore(c, table)
    with pytest.raises(ValueError, match="occupied"):
        with psycopg.connect(dsn) as c:
            restore(c, table)
    with db("buildset") as src, psycopg.connect(dsn) as dest:
        dest.execute("select set_config('bs.org','buildset',true)")
        for t in table["tables"]:
            stmt = "select row_to_json(t)::text as row from bs." + t + " t order by 1"
            assert [r["row"] for r in src.execute(stmt)] == [
                r[0] for r in dest.execute(stmt)
            ]
        assert not dest.execute("select 1 from bs.sessions").fetchone()


def test_rate_limit(site):
    c = site["client"]()
    statuses = [
        c.post(
            "/login",
            json=dict(
                org="buildset",
                handle="nobody",
                password="random-invalid",
                ticket="invalid",
            ),
        ).status_code
        for _ in range(13)
    ]
    assert statuses == [403] * 12 + [429]


def test_password_change(site):
    c = site["client"]()
    d = site["creds"]
    assert c.post("/login", json=d).status_code == 200
    n = secrets.token_urlsafe(24)
    assert (
        c.post("/password", json=dict(old="other-password", new=n)).status_code == 403
    )
    assert c.post("/password", json=dict(old=d["password"], new=n)).status_code == 200
    assert c.get("/me").status_code == 401
    assert site["owner"].get("/me").status_code == 401
    assert c.post("/login", json=d).status_code == 401
    assert c.post("/login", json={**d, "password": n}).status_code == 200


def test_distinct_organizations(site):
    from team.organization import create

    pwd = secrets.token_urlsafe(25)
    create("separate", "lead", pwd)
    client = site["client"]()
    assert (
        client.post(
            "/login", json=dict(org="separate", handle="lead", password=pwd)
        ).status_code
        == 200
    )
    assert client.get("/me").json()["projects"] == []
    assert client.post("/projects", json=dict(label="first")).status_code == 200
    for suffix in ("/runs", "/audit"):
        assert client.get(site["project"] + suffix).status_code == 404
    assert (
        client.post(
            site["project"] + "/access", json=dict(handle="reader", access="author")
        ).status_code
        == 404
    )
