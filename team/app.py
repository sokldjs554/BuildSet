"""Invite-only PCB review service. Never mount the unauthenticated workstation here."""

import csv
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4
from xml.etree.ElementTree import ParseError

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from buildset.board_review import Case, review
from buildset.graph_io import canonical
from buildset.dc_review import router as dc_router, DCRequest, review as dc_review
from whole.review import Inputs, evaluate

ROOT = Path(__file__).parent
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
compute = threading.BoundedSemaphore(1)
password_slots = threading.BoundedSemaphore(2)
USER = r"^[a-z][a-z0-9_-]{2,39}$"
LOCAL = os.getenv("TEAM_LOCAL") == "1" and not os.getenv("RENDER")
COOKIE = "bs_session" if LOCAL else "__Host-bs_session"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def stop(status):
    raise HTTPException(status, "request_rejected")


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method not in ("GET", "HEAD"):
        # No CORS middleware. Cross-origin JavaScript cannot set this header.
        if (
            request.headers.get("x-buildset") != "1"
            or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
        ):
            return Response(status_code=403)
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return Response(status_code=415)
        size = request.headers.get("content-length", "")
        if (
            not size.isdecimal()
            or len(size) > 9
            or int(size)
            > (
                18000000
                if request.url.path.endswith("/runs")
                else 49152
                if request.url.path == "/api/dc/diagnose"
                else 4096
            )
        ):
            return Response(status_code=413)
    resp = await call_next(request)
    resp.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'",
        }
    )
    return resp


@app.exception_handler(RequestValidationError)
async def bad(request, exc):
    return Response(status_code=422)


@app.exception_handler(psycopg.Error)
async def db_error(request, exc):
    return Response(status_code=409 if isinstance(exc, psycopg.IntegrityError) else 503)


@app.get("/")
def home():
    return FileResponse(ROOT / "index.html")


@app.get("/team.js")
def js():
    return FileResponse(ROOT / "team.js", media_type="text/javascript")


@app.get("/team.css")
def css():
    return FileResponse(ROOT / "team.css", media_type="text/css")


@app.get("/health")
def health():
    return {
        "live": True,
        "dc": DC_CHECK,
        "commit": os.getenv("RENDER_GIT_COMMIT") or os.getenv("BUILD_SHA", "local"),
    }


@contextmanager
def db(org):
    with psycopg.connect(
        os.environ["TEAM_DSN"], row_factory=dict_row, connect_timeout=6
    ) as c:
        c.execute("set local search_path to bs,pg_catalog")
        c.execute("set local statement_timeout='8s'")
        c.execute("select set_config('bs.org',%s,true)", (org,))
        yield c


@app.get("/ready")
def ready():
    with db("health") as c:
        if not c.execute(
            "select bool_and(row_security_active(oid)) as ok,count(*) as n from pg_class where relnamespace='bs'::regnamespace and relkind='r'"
        ).fetchone() == dict(ok=True, n=9):
            stop(503)
    return {"ready": True}


def audit(c, who, action, p=None, target=None):
    c.execute(
        "insert into audit(org,event,project,actor,action,target) values(%s,%s,%s,%s,%s,%s)",
        (who["org"], uuid4(), p, who["handle"], action, target),
    )


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Login(Strict):
    org: str = Field(pattern=USER)
    handle: str = Field(pattern=USER)
    password: SecretStr = Field(min_length=12, max_length=128)
    ticket: SecretStr | None = Field(default=None, max_length=100)


def derive(pw, salt):
    if not password_slots.acquire(False):
        stop(429)
    try:
        return hashlib.scrypt(
            pw.get_secret_value().encode(),
            salt=salt,
            n=2**15,
            r=8,
            p=3,
            maxmem=64 * 1024**2,
        )
    finally:
        password_slots.release()


def limit(org, name):
    with db(org) as c:
        row = c.execute(
            """insert into throttle values (%s,%s||floor(extract(epoch from now())/300)::text,1)
           on conflict(org,id) do update set tries=throttle.tries+1 returning tries""",
            (org, sha(name.encode())),
        ).fetchone()
        if row["tries"] > 12:
            stop(429)
        c.execute(
            "delete from throttle where substring(id from 65)::bigint < floor(extract(epoch from now())/300)-1"
        )


@app.post("/login")
def login(x: Login, resp: Response):
    limit(x.org, x.handle)
    name = (x.org, x.handle)
    actor = dict(org=x.org, handle=x.handle)
    with db(x.org) as c:
        if x.ticket:
            token = sha(x.ticket.get_secret_value().encode())
            owner = x.org == "buildset" and hmac.compare_digest(
                token, os.getenv("TEAM_OWNER_HASH", "")
            )
            if owner:
                c.execute("select pg_advisory_xact_lock(1201132)")
                if c.execute("select 1 from accounts limit 1").fetchone():
                    stop(403)
            else:
                ticket = c.execute(
                    "delete from tickets where id=%s and expiry>now() returning project,access",
                    (token,),
                ).fetchone()
                if not ticket:
                    stop(403)
            salt = secrets.token_bytes(16)
            c.execute(
                "insert into accounts values(%s,%s,%s,%s,%s)",
                (*name, salt, derive(x.password, salt), owner),
            )
            if not owner:
                c.execute(
                    "insert into members values(%s,%s,%s,%s)",
                    (x.org, ticket["project"], x.handle, ticket["access"]),
                )
            audit(c, actor, "enrolled", None if owner else ticket["project"])
        else:
            record = c.execute(
                "select salt,verifier from accounts where org=%s and handle=%s for share",
                name,
            ).fetchone()
            verifier = derive(x.password, record["salt"] if record else bytes(16))
            if not record or not hmac.compare_digest(verifier, record["verifier"]):
                stop(401)
        sid = secrets.token_urlsafe(32)
        c.execute("delete from sessions where expiry<=now()")
        c.execute(
            "insert into sessions values(%s,%s,%s,now()+interval '8 hours')",
            (x.org, sha(sid.encode()), x.handle),
        )
        audit(c, actor, "login")
    resp.set_cookie(
        COOKIE,
        x.org + "." + sid,
        max_age=28800,
        secure=not LOCAL,
        httponly=True,
        samesite="strict",
        path="/",
    )
    return {"ok": True}


def auth(request: Request):
    org, _, sid = request.cookies.get(COOKIE, "").partition(".")
    if not re.fullmatch(USER, org) or len(sid) != 43:
        stop(401)
    with db(org) as c:
        who = c.execute(
            "select a.org,a.handle,a.owner,s.id from sessions s join accounts a using(org,handle) where s.id=%s and s.expiry>now()",
            (sha(sid.encode()),),
        ).fetchone()
        if not who:
            stop(401)
        yield c, who


# Stateless diagnosis uses the current session and never writes samples to a project.
app.include_router(dc_router, dependencies=[Depends(auth, scope="function")])


@app.get("/dc.html")
def dc_page(pair=Depends(auth, scope="function")):
    return FileResponse(ROOT.parent / "web/dc.html")


@app.get("/dc.js")
def dc_script(pair=Depends(auth, scope="function")):
    return FileResponse(ROOT.parent / "web/dc.js", media_type="text/javascript")


@app.get("/dc.css")
def dc_style(pair=Depends(auth, scope="function")):
    return FileResponse(ROOT.parent / "web/dc.css", media_type="text/css")


def dc_self_test():
    """Check the running application with synthetic input, without external calls."""
    for values, key in [
        ((93, 1023, 0), "normal"),
        ((0, 0, 0), "supply_open"),
        ((1023, 1023, 1023), "ground_open"),
        ((0, 1023, 0), "R1_open"),
        ((1023, 1023, 0), "R2_open"),
        ((930, 1023, 0), "swap"),
    ]:
        sample = DCRequest(readings={f"A{i}": [v] * 6 for i, v in enumerate(values)})
        result = dc_review(sample, generate=lambda *a, **kw: "")
        if result["candidates"] != [key] or key not in result["rag"]["citations"]["DC"]:
            raise RuntimeError("DC start-up check failed")
    return "6/6"


DC_CHECK = dc_self_test()


@app.post("/logout")
def logout(resp: Response, pair=Depends(auth, scope="function")):
    c, u = pair
    c.execute("delete from sessions where id=%s", (u["id"],))
    audit(c, u, "logout")
    resp.delete_cookie(COOKIE, secure=not LOCAL, httponly=True, samesite="strict")
    return {"ok": True}


@app.get("/me")
def me(pair=Depends(auth, scope="function")):
    c, u = pair
    projects = c.execute(
        "select p.id,p.label,m.access from projects p join members m on p.org=m.org and p.id=m.project where m.handle=%s order by p.label",
        (u["handle"],),
    ).fetchall()
    return dict(org=u["org"], handle=u["handle"], owner=u["owner"], projects=projects)


class Project(Strict):
    label: str = Field(min_length=1, max_length=80, pattern=r"^[^\x00-\x1f]+$")


@app.post("/projects")
def create(x: Project, pair=Depends(auth, scope="function")):
    c, u = pair
    if not u["owner"]:
        stop(403)
    p = uuid4()
    c.execute("insert into projects values(%s,%s,%s)", (u["org"], p, x.label))
    c.execute(
        "insert into members values(%s,%s,%s,'admin')", (u["org"], p, u["handle"])
    )
    audit(c, u, "created", p)
    return {"id": p}


def require(pair, p, *roles):
    c, u = pair
    r = c.execute(
        "select access from members where project=%s and handle=%s for share",
        (p, u["handle"]),
    ).fetchone()
    if not r:
        stop(404)
    if roles and r["access"] not in roles:
        stop(403)
    return pair


class Grant(Strict):
    access: Literal["author", "reader", "reviewer"]


@app.post("/projects/{p}/invite")
def invite(p: UUID, x: Grant, pair=Depends(auth, scope="function")):
    c, u = require(pair, p, "admin")
    ticket = secrets.token_urlsafe(32)
    c.execute(
        "insert into tickets values(%s,%s,%s,%s,now()+interval '1 day')",
        (u["org"], sha(ticket.encode()), p, x.access),
    )
    audit(c, u, "invited_" + x.access, p)
    return dict(ticket=ticket)


class Access(Strict):
    handle: str = Field(pattern=USER)
    access: Literal["author", "reader", "reviewer", "remove"]


@app.post("/projects/{p}/access")
def access(p: UUID, x: Access, pair=Depends(auth, scope="function")):
    c, u = require(pair, p, "admin")
    if x.handle == u["handle"]:
        stop(403)
    if x.access == "remove":
        if not c.execute(
            "delete from members where project=%s and handle=%s", (p, x.handle)
        ).rowcount:
            stop(404)
    else:
        if not c.execute(
            "select 1 from accounts where handle=%s", (x.handle,)
        ).fetchone():
            stop(404)
        c.execute(
            "insert into members values(%s,%s,%s,%s) on conflict(org,project,handle) do update set access=excluded.access",
            (u["org"], p, x.handle, x.access),
        )
    audit(c, u, "access_" + x.access, p, x.handle)
    return {"ok": True}


@app.get("/projects/{p}/audit")
def events(p: UUID, pair=Depends(auth, scope="function")):
    c, u = require(pair, p, "admin")
    return c.execute(
        "select actor,action,target,made from audit where project=%s order by made desc limit 200",
        (p,),
    ).fetchall()


class Run(Project):
    scenario: Literal["original", "dual_fault", "r5_22", "upload", "catalog"]
    load_ma: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    board: Case | None = None
    key: str | None = None


def calculate(x, u, p):
    if x.scenario == "upload":
        if not x.board:
            stop(422)
        return review(
            x.board.model_copy(update={"workspace": str(p), "include_graph": False})
        )
    if x.scenario == "catalog":
        item = json.loads((ROOT / "catalog.json").read_bytes()).get(x.key)
        if not item:
            stop(422)
        return {"source": "archived_public_review", "key": x.key, "report": item}
    result = evaluate(Inputs(scenario=x.scenario, load_ma=x.load_ma))
    return {
        "format": result["format"],
        "inputs": result["inputs"],
        "report": result["report"],
        "graph_sha256": result["graph"]["sha256"],
    }


@app.post("/projects/{p}/runs")
def run(p: UUID, x: Run, pair=Depends(auth, scope="function")):
    c, u = require(pair, p, "author", "admin")
    if not compute.acquire(False):
        stop(429)
    try:
        raw = canonical(calculate(x, u, p))
    except (
        ValueError,
        ParseError,
        csv.Error,
        OverflowError,
        KeyError,
        IndexError,
        RecursionError,
    ):
        stop(422)
    finally:
        compute.release()
    if len(raw) > 6000000:
        stop(413)
    rid = uuid4()
    c.execute(
        "insert into runs(org,project,id,actor,label,sha,payload) values(%s,%s,%s,%s,%s,%s,%s)",
        (u["org"], p, rid, u["handle"], x.label, sha(raw), raw),
    )
    audit(c, u, "submitted", p, str(rid))
    return dict(id=rid, sha=sha(raw))


@app.get("/projects/{p}/runs")
def history(p: UUID, pair=Depends(auth, scope="function")):
    c, u = require(pair, p)
    return c.execute(
        """select r.id,r.label,r.actor,r.made,r.sha,d.outcome,d.actor as reviewer
       from runs r left join decisions d on (r.org,r.project,r.id)=(d.org,d.project,d.run)
       where r.project=%s order by r.made desc""",
        (p,),
    ).fetchall()


@app.get("/projects/{p}/runs/{rid}")
def download(p: UUID, rid: UUID, pair=Depends(auth, scope="function")):
    c, u = require(pair, p)
    row = c.execute(
        "select sha,payload from runs where project=%s and id=%s", (p, rid)
    ).fetchone()
    if not row:
        stop(404)
    if sha(row["payload"]) != row["sha"]:
        stop(503)
    audit(c, u, "read", p, str(rid))
    return Response(
        row["payload"],
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="review.json"'},
    )


class Decision(Strict):
    outcome: Literal["reviewed", "revise"]


@app.post("/projects/{p}/runs/{rid}/decision")
def decide(p: UUID, rid: UUID, x: Decision, pair=Depends(auth, scope="function")):
    c, u = require(pair, p, "reviewer", "admin")
    r = c.execute(
        "select actor from runs where project=%s and id=%s", (p, rid)
    ).fetchone()
    if not r:
        stop(404)
    if r["actor"] == u["handle"]:
        stop(403)
    c.execute(
        "insert into decisions(org,project,run,actor,outcome) values(%s,%s,%s,%s,%s)",
        (u["org"], p, rid, u["handle"], x.outcome),
    )
    audit(c, u, x.outcome, p, str(rid))
    return {"ok": True}


@app.post("/archive")
def archive(request: Request):
    from .vault import snapshot

    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer ") or not hmac.compare_digest(
        sha(header[7:].encode()), os.getenv("TEAM_PULL_HASH", "")
    ):
        stop(403)
    with psycopg.connect(
        os.environ["TEAM_DSN"], row_factory=dict_row, connect_timeout=6
    ) as c:
        blob = snapshot(c, "buildset", os.environ["TEAM_ARCHIVE_PUBLIC"])
    return Response(blob, media_type="application/octet-stream")


@app.get("/catalog")
def catalog(pair=Depends(auth, scope="function")):
    return {
        k: r["project"] + " · " + r["revision"]
        for k, r in json.loads((ROOT / "catalog.json").read_bytes()).items()
    }


class PasswordChange(Strict):
    old: SecretStr = Field(min_length=12, max_length=128)
    new: SecretStr = Field(min_length=12, max_length=128)


@app.post("/password")
def rotate(x: PasswordChange, resp: Response, pair=Depends(auth, scope="function")):
    c, u = pair
    limit(u["org"], "rotate:" + u["handle"])
    row = c.execute(
        "select salt,verifier from accounts where handle=%s for update", (u["handle"],)
    ).fetchone()
    if not hmac.compare_digest(derive(x.old, row["salt"]), row["verifier"]):
        stop(403)
    if x.old == x.new:
        stop(422)
    salt = secrets.token_bytes(16)
    c.execute(
        "update accounts set salt=%s,verifier=%s where handle=%s",
        (salt, derive(x.new, salt), u["handle"]),
    )
    c.execute("delete from sessions where handle=%s", (u["handle"],))
    audit(c, u, "password_changed")
    resp.delete_cookie(COOKIE, secure=not LOCAL, httponly=True, samesite="strict")
    return {"ok": True}
