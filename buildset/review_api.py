"""Same-origin local review API. No client-supplied file paths or code."""

import csv
import os
import sqlite3
from xml.etree.ElementTree import ParseError
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import Response, FileResponse
from starlette.concurrency import run_in_threadpool

from whole.review import Inputs, evaluate, difference, verify, EV
from .graph_io import canonical, decode, restore
from .revision_store import RevisionStore, StaleRevision

router = APIRouter(prefix="/api/knowledge", tags=["KnowledgeGraph"])
MAX_SIZE = 48 * 1024 * 1024


def store():
    return RevisionStore(os.environ.get("BUILDSET_REVIEW_DB", "state/reviews.sqlite3"))


def checked(action, *args):
    try:
        return action(*args)
    except StaleRevision:
        raise HTTPException(409, "review_head_changed") from None
    except sqlite3.Error:
        raise HTTPException(503, "review_storage_unavailable") from None
    except (
        TypeError,
        ValueError,
        KeyError,
        IndexError,
        ParseError,
        csv.Error,
        RecursionError,
        OverflowError,
    ):
        raise HTTPException(422, "invalid_revision_or_sources") from None


async def body(request):
    if (
        request.headers.get("content-type", "").split(";")[0].strip()
        != "application/json"
    ):
        raise HTTPException(415, "json_required")
    if request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
        raise HTTPException(403, "same_origin_only")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_SIZE:
            raise HTTPException(413, "review_too_large")
        data.extend(chunk)
    value = checked(decode, data)
    if type(value) is not dict:
        raise HTTPException(422, "object_required")
    return value


def result(doc):
    return dict(
        graph_sha256=doc["graph"]["sha256"],
        report=doc["report"],
        conditions={
            k: v for k, v in doc["inputs"].items() if k not in ("pcb", "xml", "bom")
        },
    )


def post(action, payload):
    repo = store()
    if action == "evaluate":
        return result(evaluate(Inputs.model_validate(payload)))
    if action == "validate-graph":
        g = restore(payload)
        return dict(nodes=len(g), edges=len(g.edges), status="graph_valid")
    if action == "activate":
        if set(payload) != {"seq", "key"}:
            raise ValueError("invalid selection")
        if payload["key"] is not None:
            verify(repo.read(payload["key"])[0])
        return repo.select(payload["key"], payload["seq"])
    field = "inputs" if action == "save" else "document"
    if set(payload) != {"seq", "label", field}:
        raise ValueError("unexpected fields")
    if field == "inputs":
        doc = evaluate(Inputs.model_validate(payload[field]))
    else:
        doc = payload[field]
        verify(doc)
    return dict(repo.save(payload["label"], doc, payload["seq"]), **result(doc))


@router.post("/{action}")
async def run(action: str, request: Request):
    if action not in {"evaluate", "validate-graph", "save", "import", "activate"}:
        raise HTTPException(404)
    return await run_in_threadpool(checked, post, action, await body(request))


@router.get("/history")
def history():
    return checked(store().history)


@router.get("/bom")
def template():
    return FileResponse(EV / "design-bom.csv", filename="GateMate-A-design-bom.csv")


def read(key):
    try:
        return store().read(key)
    except KeyError:
        raise HTTPException(404, "unknown_revision") from None


@router.get("/review/{key}")
def review(key: str):
    doc, _ = checked(read, key)
    checked(verify, doc)
    return result(doc)


@router.get("/diff/{before}/{after}")
def diff(before: str, after: str):
    return checked(difference, checked(read, before), checked(read, after))


@router.get("/export/{key}/{part}")
def export(key: str, part: str):
    if part not in ("graph", "report", "document"):
        raise HTTPException(404)
    doc, _ = checked(read, key)
    return Response(
        canonical(doc if part == "document" else doc[part]),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{part}-{key[:12]}.json"',
            "Cache-Control": "no-store",
        },
    )
