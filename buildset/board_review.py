"""Single design review from user-provided text or local files. No remote reads."""

import argparse
import csv
import hashlib
from pathlib import Path
from typing import Literal
from xml.etree.ElementTree import ParseError

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from .assembly_audit import audit
from .device_checks import PROFILES, SOURCES, Conditions, Strict, evaluate_devices
from .graph_io import canonical, decode
from .legacy_sheet import legacy_sheet, manufacturer_numbers
from .multi_board import construct, crosscheck, read_schematic
from .review_api import body


class Case(Strict):
    project: str = Field(min_length=1, max_length=140)
    revision: str = Field(min_length=1, max_length=140)
    workspace: str = "local"
    pcb: str = Field(min_length=1)
    schematic: str | None = None
    library: str | None = None
    bom: str | None = None
    placement: str | None = None
    assembly_revision: str | None = None
    frame: Literal["absolute", "kicad_aux", "unspecified"] = "unspecified"
    smt_only: bool = False
    conditions: Conditions = Field(default_factory=Conditions)
    include_graph: bool = False


def review(c: Case):
    if any(
        v is not None and not v.strip()
        for v in (c.schematic, c.bom, c.library, c.placement)
    ):
        raise ValueError("empty input")
    if c.frame == "kicad_aux" and not c.pcb.lstrip().startswith("("):
        raise ValueError("KiCad auxiliary frame requires KiCad PCB")
    if c.placement is not None and c.bom is None:
        raise ValueError("placement requires BOM")
    if c.bom is not None and c.assembly_revision != c.revision:
        raise ValueError("production revision mismatch")
    if c.library is not None and c.schematic is None:
        raise ValueError("missing sheet")
    b, l, stats, g = construct(c.pcb, c.project, c.revision, c.workspace)
    if b["revision"] and b["revision"] != c.revision:
        raise ValueError("PCB revision mismatch")
    checks = None
    if c.assembly_revision and c.bom is None:
        raise ValueError("assembly revision without BOM")
    if c.schematic is not None:
        if c.schematic.lstrip().startswith("<"):
            from .multi_board import xml

            root = xml(c.schematic)
            rev = root.findtext("./design/sheet/title_block/rev")
            if rev and rev != c.revision:
                raise ValueError("schematic revision mismatch")
        truth = (
            legacy_sheet(c.schematic, c.library)
            if c.library is not None
            else read_schematic(c.schematic)
        )
        if not set(b["parts"]) & truth[1]:
            raise ValueError("no common schematic references")
        checks = crosscheck(l, set(b["parts"]), truth)
    assembly = (
        audit(
            b,
            c.bom,
            c.placement,
            c.frame,
            c.smt_only,
            manufacturer_numbers(c.schematic) if c.library else None,
        )
        if c.bom is not None
        else None
    )
    electrical = evaluate_devices(b, l, c.conditions)
    hashes = {
        name: hashlib.sha256(getattr(c, name).encode()).hexdigest()
        for name in ("pcb", "schematic", "library", "bom", "placement")
        if getattr(c, name) is not None
    }
    result = {
        "schema": "buildset.board-review/1",
        "project": c.project,
        "revision": c.revision,
        "workspace": c.workspace,
        "input_sha256": hashes,
        "graph_sha256": g["sha256"],
        "stats": stats,
        "connections": checks,
        "electrical": electrical,
        "sources": {
            k: SOURCES[k] for k in sorted({x["source"] for x in electrical["checks"]})
        },
        "assembly": assembly,
        "conditions": c.conditions.model_dump(),
        "smt_only": c.smt_only,
        "release": "requires_review",
    }
    if c.include_graph:
        result["graph"] = g
    return result


router = APIRouter(prefix="/api/boards")


@router.get("/rules")
def rules():
    return {"profiles": PROFILES, "sources": SOURCES}


@router.post("/review")
async def run_case(request: Request):
    raw = await body(request)
    try:
        return await run_in_threadpool(review, Case.model_validate(raw))
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        ParseError,
        OverflowError,
        RecursionError,
        csv.Error,
    ):
        raise HTTPException(422, "invalid_board_or_incompatible_inputs") from None


def run():
    p = argparse.ArgumentParser(description=__doc__)
    for k in (
        "pcb",
        "project",
        "revision",
        "schematic",
        "library",
        "bom",
        "placement",
        "assembly-revision",
        "conditions",
        "out",
    ):
        p.add_argument("--" + k, required=k in ("project", "revision", "pcb", "out"))
    p.add_argument("--frame", default="unspecified")
    for k in ("smt-only", "include-graph"):
        p.add_argument("--" + k, action="store_true")
    opts = vars(p.parse_args())
    dest = Path(opts.pop("out"))
    for k in ("pcb", "schematic", "library", "bom", "placement", "conditions"):
        path = opts.get(k)
        if path:
            if Path(path).resolve() == dest.resolve():
                raise ValueError("output would overwrite an input")
            raw = Path(path).read_bytes()
            opts[k] = decode(raw) if k == "conditions" else raw.decode("utf-8-sig")
    if opts["conditions"] is None:
        del opts["conditions"]
    dest.write_bytes(canonical(review(Case.model_validate(opts))) + b"\n")


if __name__ == "__main__":
    run()
