"""Only the exact public reference bundle selected at release may be installed."""

import hashlib
import io
import os
from pathlib import Path
from zipfile import ZipFile

import psycopg
from fastapi import FastAPI, Request, Response
from starlette.concurrency import run_in_threadpool

from .manifest import SHA256

ROOT = Path(__file__).resolve().parent.parent


def activate(data):
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("reference mismatch")
    with ZipFile(io.BytesIO(data)) as z:
        z.extractall(ROOT)
    from .app import app as service

    return service


def start():
    with psycopg.connect(os.environ["TEAM_DSN"]) as db:
        row = db.execute(
            "select packet from public.bs_reference where id=%s", (SHA256,)
        ).fetchone()
        if row:
            return activate(row[0])
    return None


def install(data):
    with psycopg.connect(os.environ["TEAM_DSN"]) as db:
        db.execute(
            "insert into public.bs_reference values(%s,%s) on conflict do nothing",
            (SHA256, data),
        )
    return activate(data)


service = start()
setup = FastAPI(openapi_url=None)


@setup.get("/ready")
def ready():
    return {"ready": False, "phase": "reference"}


@setup.post("/reference")
async def upload(request: Request):
    global service
    data = bytearray()
    async for part in request.stream():
        if len(data) + len(part) > 2000000:
            return Response(status_code=413)
        data.extend(part)
    if hashlib.sha256(data).hexdigest() != SHA256:
        return Response(status_code=403)
    service = await run_in_threadpool(install, bytes(data))
    return {"ready": True}


async def app(scope, receive, send):
    await (service or setup)(scope, receive, send)
