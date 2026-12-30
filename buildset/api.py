"""Single-user local API. No external requests or paid inference."""

import hashlib
import json
import os
import subprocess
import datetime
from pathlib import Path
from typing import Literal
from threading import Lock
from collections import OrderedDict
from .review_api import router as knowledge_router
from .dc_review import router as dc_router
from .board_review import router as boards_router
from .applicability import resolve_device
from .analysis import prepare, Binding, attach_busreach
from fastapi import File, Form, UploadFile, FastAPI, HTTPException, Request, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictFloat
from starlette.concurrency import run_in_threadpool
from .adapters import native, copper
from .documents import candidates, page_region
from .evidence import Index
from .fusion import BoardSearch
from .graphrag import answer as graph_answer
from .revisions import compare, compare_uploads, READS, PROPERTY_READS
from .supply import supply_range
from . import reviews, readings, production, workbench
from .resistors import pull_checks, assess
from .evaluation import Evaluation, evaluate, voltage_summary
from lab.limits import check_limits

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
facts = json.loads((WEB / "facts.json").read_text())
review_basis = reviews.basis(ROOT, facts)
index = Index(facts)
board_search = BoardSearch(facts, index)
app = FastAPI(title="BuildSet", version="0.1.0")
MAX_BYTES = 50 * 1024 * 1024


class Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    mount: dict[str, Literal["on", "off", "unknown"]] = Field(
        default_factory=dict, max_length=50
    )
    ohms: dict[str, StrictFloat] = Field(default_factory=dict, max_length=50)
    drive: Literal["open-drain", "push-pull", "unknown"] = "unknown"
    supply: float = Field(default=facts["voltage"]["nominal"], strict=True, ge=0, le=30)
    tolerance: float = Field(
        default=0.0,
        strict=True,
        ge=0,
        le=1,
        description="Relative supply tolerance, e.g. 0.05 for ±5%",
    )
    lot: datetime.date | Literal[""] = ""
    rev: Literal["A", "B", "C"] = "A"


class Run(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: Inputs
    before: Inputs | None = None


@app.post("/api/workbench")
def workbench_query(query: workbench.Query):
    try:
        return workbench.run(query)
    except (IndexError, KeyError, ValueError):
        raise HTTPException(422, "invalid scenario or observation")


@app.get("/api/health")
def health():
    return dict(
        status="ok",
        commit=os.getenv("BUILD_SHA", "local"),
        sources=len(facts["sources"]),
    )


memos = OrderedDict()
guard = Lock()


def node(payload):
    try:
        result = subprocess.run(
            ["node", str(ROOT / "scripts/solve.mjs")],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=8,
            check=True,
        )
    except (subprocess.SubprocessError, OSError):
        raise HTTPException(503, "validator unavailable")
    return json.loads(result.stdout)


def supply_margins(state: Inputs):
    # The pinned revision has one operating condition. Never pool different rails.
    groups = {}
    for row in facts["voltage"]["source"]["rows"]:
        if row["unit"] == "V":
            groups.setdefault(row["signal"], []).append(row)
    return {
        signal: check_limits(
            dict(volts=state.supply, tolerance=state.tolerance, ratings=rows)
        )
        for signal, rows in groups.items()
    }


class ResistanceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quote: str = Field(max_length=256)
    notation: str = Field(max_length=128)


@app.post("/api/resistance")
def compare_resistance(request: ResistanceRequest):
    return assess(request.quote, request.notation)


@app.post("/api/check")
def execute(request: Run):
    for state in [request.state, request.before]:
        if state and (
            (set(state.ohms) | set(state.mount)) - set(facts["scope"]["pulls"])
            or any(not 0 <= x <= 1e9 for x in state.ohms.values())
        ):
            raise HTTPException(422, "unknown reference or unsafe range")
    with guard:
        cached = memos.get(request.before.model_dump_json()) if request.before else None
    state, before = request.state, request.before
    if (
        cached
        and before
        and (before.supply, before.tolerance) == (state.supply, state.tolerance)
    ):
        margins = cached[1]
    else:
        margins = supply_margins(state)
    output = node(
        dict(
            state=state.model_dump(mode="json"),
            prior=cached[0] if cached else None,
            altLimit=margins,
            pulls=pull_checks(facts["scope"], facts["parts"], state.ohms),
            pullContext=dict(
                scope=facts["scope"],
                parts=facts["parts"],
                applicability=resolve_device(facts),
            ),
            production=production.pinned(facts),
        )
    )
    # The scoped pair is constant for the lifetime of this facts snapshot.
    a, b = facts["revision"]
    impact = cached[2] if cached else compare([a], [b])
    output["result"]["results"]["fab"]["impact"] = impact
    output["result"]["voltage_event"] = voltage_summary(
        facts, output["result"]["results"]
    )
    with guard:
        memos[state.model_dump_json()] = (output["memo"], margins, impact)
        if len(memos) > 32:
            memos.popitem(last=False)
    return output["result"]


class ReviewRequest(reviews.Context):
    before: Inputs


class ReviewRecord(reviews.Strict):
    version: Literal[1]
    request: ReviewRequest
    basis: reviews.Basis
    snapshot: Inputs
    conflicts: list[reviews.Label] = Field(max_length=50)
    verdict: reviews.Digest
    checksum: reviews.Digest


class Replay(reviews.Strict):
    variant: reviews.Label
    record: ReviewRecord


def run_review(request: ReviewRequest, *, replaying: bool):
    state = Inputs.model_validate(
        reviews.materialize(request, facts["project"], replaying=replaying)
    )
    report = execute(Run(state=state, before=None if replaying else request.before))
    payload = dict(
        version=1,
        request=request.model_dump(mode="json"),
        basis=review_basis.model_dump(),
        snapshot=state.model_dump(mode="json"),
        conflicts=report["conflicts"],
        verdict=reviews.verdict(report),
    )
    return dict(record={**payload, "checksum": reviews.digest(payload)}, result=report)


@app.post("/api/reviews/apply")
def apply_assumption(request: ReviewRequest):
    return run_review(request, replaying=False)


@app.post("/api/reviews/replay")
def replay_assumption(replay: Replay):
    saved = replay.record
    if saved.checksum != reviews.digest(
        saved.model_dump(mode="json", exclude={"checksum"})
    ):
        raise HTTPException(409, "record_mismatch")
    if replay.variant != saved.request.variant:
        raise HTTPException(409, "variant_mismatch")
    if saved.basis != review_basis:
        raise HTTPException(409, "basis_mismatch")
    replayed = run_review(saved.request, replaying=True)
    if replayed["record"] != saved.model_dump(mode="json"):
        raise HTTPException(409, "verdict_mismatch")
    return replayed


@app.post("/api/lineage")
def lineage(request: production.Lineage):
    return production.summarize(request.origins, request.edges)


@app.post("/api/production")
def compare_production(
    bom: UploadFile,
    placement: UploadFile,
    binding: str = Form(),
    previous: UploadFile | None = None,
    pcb: UploadFile | None = None,
):
    import csv

    uploads = {"bom": bom, "placement": placement}
    if previous is not None:
        uploads["previous"] = previous
    if pcb is not None:
        uploads["pcb"] = pcb
    if (
        sum(f.size if f.size is not None else MAX_BYTES for f in uploads.values())
        > MAX_BYTES
    ):
        raise HTTPException(413, "50 MiB total")
    try:
        meta = production.Binding.model_validate_json(binding)
        return production.compare_files(
            meta, {key: f.file.read() for key, f in uploads.items()}
        )
    except production.ScopeMismatch:
        raise HTTPException(409, "scope_mismatch")
    except production.TraceUnavailable:
        raise HTTPException(503, "quantity trace unavailable")
    except (ValueError, csv.Error, KeyError, IndexError, TypeError, OverflowError):
        raise HTTPException(
            422, "check scope, CSV columns, reference uniqueness and DNP flags"
        )


@app.post("/api/evaluate")
def evaluation(batch: Evaluation):
    return evaluate(batch)


@app.post("/api/impact")
def pcb_impact(before: UploadFile, after: UploadFile, track_properties: bool = False):
    files = (before, after)
    # Parse sequentially so a pair of production boards can use the per-file budget.
    if any(f.size is None or f.size > MAX_BYTES for f in files):
        raise HTTPException(413, "50 MiB per PCB")
    try:
        boards, digests = [], []
        for upload in files:
            blob = upload.file.read()
            digests.append(hashlib.sha256(blob).hexdigest())
            boards.append(
                native(
                    blob.decode("utf-8-sig"), "pcb", track_properties=track_properties
                )["objects"]
            )
            del blob
        report = compare_uploads(
            *boards, reads=PROPERTY_READS if track_properties else READS
        )
        report["sha256"] = digests
        return report
    except (ValueError, KeyError, TypeError, IndexError, OverflowError):
        raise HTTPException(
            422, "check KiCad files, unique footprint UUIDs and shared symbol paths"
        )


@app.post("/api/analyze")
def analyze(
    schematic: UploadFile,
    pcb: UploadFile,
    bom: UploadFile,
    datasheet: UploadFile,
    binding: str = Form(),
):
    files = dict(schematic=schematic, pcb=pcb, bom=bom, datasheet=datasheet)
    if sum(v.size or MAX_BYTES for v in files.values()) > MAX_BYTES:
        raise HTTPException(413, "50 MiB total")
    try:
        custom, mount, info = prepare(
            Binding.model_validate_json(binding),
            {k: v.file.read() for k, v in files.items()},
        )
        custom["device_rules"] = facts["device_rules"]
        applicability = resolve_device(custom)
        if applicability["status"] != "matched":
            info.update(limits=[], boxes=[])
        checks = pull_checks(custom["scope"], custom["parts"], {}, custom["bom"])
        report = node(
            dict(
                state=Inputs(mount=mount).model_dump(),
                custom=custom,
                pulls=checks,
                applicability=applicability,
            )
        )
        attach_busreach(custom, mount, report["records"])
        # A correct electrical comparison does not resolve contradictory population data.
        disputed = {issue["bom_line"] for issue in info["quantity_issues"]}
        for row in report["records"]:
            row["electrical_status"] = row["status"]
            row["quantity_review"] = row["line"] in disputed
            if row["quantity_review"] and row["status"] in ("within", "excluded"):
                row["status"] = "unknown"
        return {**info, **report, "applicability": applicability}
    except (ValueError, KeyError, RuntimeError, IndexError, TypeError):
        raise HTTPException(
            422,
            "check project, BOM references, single sheet paths, and specification page",
        )


class GraphQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=180)
    scope: str | None = Field(default=None, max_length=120)


@app.post("/api/graphrag")
def ask(request: GraphQuestion):
    return graph_answer(facts, board_search, request.question, request.scope)


@app.get("/api/search")
def search(
    q: str = Query(min_length=1, max_length=180),
    method: Literal["dense", "hybrid", "bm25", "rrf"] = "hybrid",
    graph: bool = True,
    scope: str | None = Query(default=None, max_length=120),
):
    if method == "rrf":
        return board_search.search(q, graph, scope)
    if scope is not None:
        raise HTTPException(422, "scope is supported by method=rrf only")
    return index.search(q, method, graph)


def ingest(payload, kind, page, ocr, query, verify=False, vlm=False):
    digest = hashlib.sha256(payload).hexdigest()
    if kind == "bom":
        rows, audit = production.inspect_bom(payload)
        return dict(digest=digest, adapter=kind, observations=rows, **audit)
    if kind == "pdf":
        if not payload.startswith(b"%PDF-"):
            raise ValueError("wrong MIME")
        obj = page_region(payload, page, query, ocr, tables=True)
        if obj["vcc_table"]["status"] == "no_anchors":
            # Broader layouts may contain unresolved conditions. Do not pass
            # these candidates to the automatic VCC comparison below.
            obj["supply_candidate"] = supply_range(payload, page)
        obj["limits"] = candidates(obj["text"] or obj.get("ocr", ""))
        if verify or vlm or ocr:
            readings.verify_max(payload, digest, obj, vlm=vlm)
    else:
        text = payload.decode("utf-8-sig")
        obj = native(text, kind)
        if kind == "pcb":
            obj["connections"] = copper(obj)
    if not obj or kind in ("pcb", "sch") and not obj.get("objects"):
        raise ValueError("no usable objects")
    return dict(digest=digest, adapter=kind, observations=obj)


@app.post("/api/documents/{kind}")
async def parse(
    request: Request,
    kind: Literal["bom", "pcb", "sch", "pdf"],
    page: int = Query(default=1, ge=1),
    ocr: bool = False,
    vlm: bool = False,
    rails: bool = False,
    query: str = Query(default="", max_length=64),
    supply: float | None = Query(default=None, ge=0, le=30),
    tolerance: float = Query(default=0, ge=0, le=1),
):
    if (vlm or rails) and kind != "pdf":
        raise HTTPException(422, "VLM or rail extraction requires a PDF")
    if (supply is not None and kind != "pdf") or (tolerance and supply is None):
        raise HTTPException(422, "voltage comparison requires PDF and supply")
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "50 MiB limit")
        payload.extend(chunk)
    try:
        response = await run_in_threadpool(
            ingest, bytes(payload), kind, page, ocr, query, supply is not None, vlm
        )
        if rails:
            from .rails import inspect

            response["observations"]["rail_evidence"] = await run_in_threadpool(
                inspect, bytes(payload), page, ocr or supply is not None
            )
        if supply is not None:
            evidence = response["observations"]["vcc_table"]
            if evidence["status"] == "candidate":
                margins = check_limits(
                    dict(volts=supply, tolerance=tolerance, ratings=evidence["rows"])
                )
                evidence["comparison"] = dict(
                    supply=supply, tolerance=tolerance, margins=margins
                )
        return response
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "OCR timeout")
    except (
        ValueError,
        IndexError,
        KeyError,
        TypeError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as exc:
        raise HTTPException(422, "cannot parse document or region") from exc


@app.get("/")
def home():
    return HTMLResponse(
        (WEB / "index.html")
        .read_text()
        .replace('<button id="guide"', (
            '<button popovertarget="analysis-menu">분석 ▴</button>'
            '<div id="analysis-menu" popover style="margin:auto 10px 32px auto;'
            'padding:18px;background:white;line-height:2.7;border:1px solid #9bb1c1;border-radius:8px">'
            '<a href="/dc.html">DC 회로 진단</a><br>'
            '<a href="/rag.html">근거 질의 · Graph RAG</a><br>'
            '<a href="/knowledge">전체 PCB 검증</a><br>'
            '<a href="/boards.html">여러 보드 검증</a></div><button id="guide"'
        ))
        .replace("<head>", '<head><meta name="buildset-api" content="1">')
    )


@app.get("/api/graph")
def graph():
    from .graph import materialize

    return materialize(facts)


@app.post("/api/hierarchy")
def multi_sheet(
    project: str = Form(max_length=120),
    files: list[UploadFile] = File(...),
    query: str = Form("", max_length=180),
):
    from .hierarchy import resolve, evidence

    remaining = MAX_BYTES
    blobs = {}
    if not 1 <= len(files) <= 128:
        raise HTTPException(422, "project requires 1-128 files")
    for f in files:
        if not f.filename or f.filename in blobs:
            raise HTTPException(422, "duplicate filename")
        data = f.file.read(remaining + 1)
        remaining -= len(data)
        if remaining < 0:
            raise HTTPException(413, "project too large")
        blobs[f.filename] = data
    try:
        result = resolve(project, blobs)
        if query:
            result["answer"] = evidence(result, query)
        return result
    except (KeyError, IndexError, ValueError, TypeError):
        raise HTTPException(422, "invalid or incomplete KiCad project")


class SupplierRow(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_max_length=256
    )
    line: int = Field(gt=0)
    mpn: str
    package: str


class SupplierBom(SupplierRow):
    refs: list[str] = Field(min_length=1, max_length=200)


class SupplierPlace(SupplierRow):
    ref: str = Field(min_length=1)


class SupplierQuery(SupplierPlace):
    note: str = Field(max_length=2048)


class SupplierBundle(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    # Caller declares the project/revision/variant of each input independently.
    scopes: tuple[str, str, str]
    bom: list[SupplierBom] = Field(min_length=1, max_length=2000)
    placements: list[SupplierPlace] = Field(min_length=1, max_length=10000)
    replies: list[SupplierQuery] = Field(min_length=1, max_length=2000)


@app.post("/api/supplier")
def supplier_disputes(bundle: SupplierBundle):
    from .supplier import compare

    if len(set(bundle.scopes)) != 1 or not 0 < len(bundle.scopes[0]) <= 160:
        raise HTTPException(422, "incompatible or missing production scope")
    return compare(**bundle.model_dump(exclude={"scopes"}))


app.include_router(knowledge_router)
app.include_router(dc_router)
app.include_router(boards_router)


@app.get("/knowledge")
def knowledge_review():
    return HTMLResponse((WEB / "knowledge.html").read_text(encoding="utf-8"))


app.mount("/", StaticFiles(directory=WEB), name="workstation")
