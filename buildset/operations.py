"""Opt-in isolated review service. Approval covers a review record, never fabrication."""

import hashlib, json, os, secrets, sys, time
from typing import Literal
from uuid import UUID, uuid4
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ConfigDict
from .api import ReviewRequest, Replay, apply_assumption, replay_assumption

app = FastAPI(
    title="BuildSet review queue", docs_url=None, redoc_url=None, openapi_url=None
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS bs_job(
 tenant text NOT NULL, id uuid NOT NULL, submitter text NOT NULL, idem uuid NOT NULL,
 request jsonb NOT NULL, state text NOT NULL DEFAULT 'queued',
 attempts int NOT NULL DEFAULT 0, ready timestamptz NOT NULL DEFAULT now(),
 record jsonb, elapsed_ms int, PRIMARY KEY(tenant,id), UNIQUE(tenant,submitter,idem));
CREATE TABLE IF NOT EXISTS bs_event(
 seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, tenant text NOT NULL, id uuid NOT NULL,
 actor text NOT NULL, action text NOT NULL, reason text NOT NULL, at timestamptz DEFAULT now(),
 FOREIGN KEY(tenant,id) REFERENCES bs_job(tenant,id));
CREATE OR REPLACE FUNCTION bs_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'append only'; END $$;
DO $$ BEGIN
 IF NOT EXISTS(SELECT 1 FROM pg_trigger WHERE tgname='bs_locked' AND tgrelid='bs_event'::regclass) THEN
 CREATE TRIGGER bs_locked BEFORE UPDATE OR DELETE ON bs_event FOR EACH ROW EXECUTE FUNCTION bs_immutable();
 END IF;
END $$;
"""


def db():
    return psycopg.connect(
        os.environ["BUILDSET_DSN"], row_factory=dict_row, connect_timeout=4
    )


class Identity(BaseModel):
    tenant: str = Field(min_length=1, max_length=100)
    project: str = Field(min_length=1, max_length=160)
    actor: str = Field(min_length=1, max_length=100)
    role: Literal["author", "reviewer", "reader"]


def principal(bearer: HTTPAuthorizationCredentials = Depends(HTTPBearer())):
    h = hashlib.sha256(bearer.credentials.encode()).hexdigest()
    entries = json.loads(os.environ.get("BUILDSET_USERS", "{}"))
    for k, v in entries.items():
        if secrets.compare_digest(k, h):
            return Identity(**v)
    raise HTTPException(401, "unknown token")


@app.exception_handler(psycopg.Error)
def unavailable(request, exc):
    return JSONResponse({"detail": "database unavailable"}, 503)


@contextmanager
def scope(user):
    with db() as c:
        yield c, json.dumps([user.tenant, user.project], separators=(",", ":"))


def event(c, key, jid, actor, action, reason=""):
    c.execute(
        "INSERT INTO bs_event(tenant,id,actor,action,reason) VALUES (%s,%s,%s,%s,%s)",
        (key, jid, actor, action, reason),
    )


class Submit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: UUID
    review: ReviewRequest


@app.post("/jobs", status_code=202)
def submit(body: Submit, u=Depends(principal)):
    if u.role != "author" or body.review.project != u.project:
        raise HTTPException(403)
    data = body.review.model_dump(mode="json")
    if len(json.dumps(data)) > 64000:
        raise HTTPException(413)
    with scope(u) as (c, k):
        row = c.execute(
            "INSERT INTO bs_job(tenant,id,submitter,idem,request) VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id,state",
            (k, uuid4(), u.actor, body.key, Jsonb(data)),
        ).fetchone()
        if row:
            event(c, k, row["id"], u.actor, "queued")
            return row
        row = c.execute(
            "SELECT id,state,request FROM bs_job WHERE tenant=%s AND submitter=%s AND idem=%s",
            (k, u.actor, body.key),
        ).fetchone()
        if row.pop("request") != data:
            raise HTTPException(409, "key reused")
        return row


@app.get("/jobs/{jid}")
def lookup(jid: UUID, u=Depends(principal)):
    with scope(u) as (c, k):
        row = c.execute(
            "SELECT id,submitter,state,attempts,record,request,elapsed_ms FROM bs_job WHERE tenant=%s AND id=%s",
            (k, jid),
        ).fetchone()
        if not row:
            raise HTTPException(404)
        row["history"] = c.execute(
            "SELECT at,actor,action,reason FROM bs_event WHERE tenant=%s AND id=%s ORDER BY seq",
            (k, jid),
        ).fetchall()
        return row


@app.get("/metrics")
def metrics(u=Depends(principal)):
    with scope(u) as (c, k):
        return c.execute(
            """SELECT state,count(*) AS jobs,sum(greatest(0,attempts-1)) AS retries,
         percentile_disc(0.95) WITHIN GROUP (ORDER BY elapsed_ms) AS p95_ms
         FROM bs_job WHERE tenant=%s GROUP BY state ORDER BY state""",
            (k,),
        ).fetchall()


class Decision(BaseModel):
    action: Literal["approve", "reject"]
    reason: str = Field(min_length=1, max_length=1000, pattern=r"\S")
    checksum: str = Field(pattern="^[0-9a-f]{64}$")


@app.post("/jobs/{jid}/decision")
def decide(jid: UUID, d: Decision, u=Depends(principal)):
    if u.role != "reviewer":
        raise HTTPException(403)
    with scope(u) as (c, k):
        r = c.execute(
            "SELECT state,record,submitter FROM bs_job WHERE tenant=%s AND id=%s FOR UPDATE",
            (k, jid),
        ).fetchone()
        if not r:
            raise HTTPException(404)
        if r["submitter"] == u.actor:
            raise HTTPException(403)
        if r["state"] != "review" or r["record"]["checksum"] != d.checksum:
            raise HTTPException(409, "stale review")
        if d.action == "approve":
            replay_assumption(
                Replay(record=r["record"], variant=r["record"]["request"]["variant"])
            )
        state = "approved" if d.action == "approve" else "rejected"
        c.execute(
            "UPDATE bs_job SET state=%s WHERE tenant=%s AND id=%s", (state, k, jid)
        )
        event(c, k, jid, u.actor, state, d.reason)
        return {"state": state, "scope": "review_record_only"}


def step():
    # All work is side-effect free until commit. A killed worker releases the lock.
    with db() as c:
        job = c.execute("""SELECT * FROM bs_job WHERE state='queued' AND ready<=now()
            ORDER BY ready,id LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
        if not job:
            return False
        start = time.monotonic()
        n = job["attempts"] + 1
        record = None
        reason = ""
        try:
            record = apply_assumption(ReviewRequest.model_validate(job["request"]))[
                "record"
            ]
            state = "review"
        except Exception as exc:
            permanent = (
                isinstance(exc, ValueError)
                or isinstance(exc, HTTPException)
                and exc.status_code < 500
            )
            state = "failed" if permanent or n >= 3 else "queued"
            reason = type(exc).__name__
        elapsed = round(1000 * (time.monotonic() - start))
        k, jid = job["tenant"], job["id"]
        c.execute(
            """UPDATE bs_job SET state=%s,attempts=%s,record=%s,elapsed_ms=%s,
          ready=now()+make_interval(secs=>%s) WHERE tenant=%s AND id=%s""",
            (state, n, Jsonb(record) if record else None, elapsed, 2**n, k, jid),
        )
        event(c, k, jid, "worker", "retry" if state == "queued" else state, reason)
        return True


if __name__ == "__main__":
    if sys.argv[1:] == ["init"]:
        with db() as c:
            c.execute(SCHEMA)
    elif sys.argv[1:] == ["worker"]:
        while True:
            try:
                if not step():
                    time.sleep(1)
            except psycopg.Error:
                print("database unavailable", file=sys.stderr, flush=True)
                time.sleep(5)
    else:
        raise SystemExit("use init or worker")
