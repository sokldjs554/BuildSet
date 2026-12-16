"""Check one explicitly scoped single-sheet bundle. Reject ambiguous evidence."""

from pydantic import BaseModel, Field, ConfigDict
from lab.identity import match_footprint
from .adapters import native, bom
from .documents import candidates, page_region
from hashlib import sha256


class Binding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project: str
    driver: str
    connector: str
    pulls: list[str] = Field(min_length=1, max_length=100)
    device: str = Field(min_length=2)
    rail: str = Field(min_length=1)
    page: int = Field(ge=1)


def prepare(binding: Binding, documents):
    sch = native(documents["schematic"].decode(), "sch")
    pcb = native(documents["pcb"].decode(), "pcb")
    rows = bom(documents["bom"].decode("utf-8-sig"))
    spec = page_region(documents["datasheet"], binding.page, "higher than")
    rules = [x for x in candidates(spec["text"]) if x.get("op") == ">"]
    if len(rules) != 1 or binding.device not in spec["text"]:
        raise ValueError("no unique device limit")
    if not sch["root"]:
        raise ValueError("missing schematic root")
    parts = {}
    anchors = {}
    for ref in [binding.driver, binding.connector, *binding.pulls]:
        footprints = [o for o in pcb["objects"] if o["ref"] == ref]
        if len(footprints) != 1 or ref in parts:
            raise ValueError("ambiguous component")
        f = footprints[0]
        # A multi-unit symbol may have several units sharing the same reference.
        symbols = [s for s in sch["objects"] if "/" + s["uuid"] == f["path"]]
        if len(symbols) != 1:
            raise ValueError("single sheet binding not confirmed")
        case = dict(
            project=binding.project,
            root=sch["root"],
            symbol=symbols[0],
            candidates=footprints,
        )
        footprint_uuid = match_footprint(case)
        if footprint_uuid is None or footprint_uuid != f["uuid"]:
            raise ValueError("ambiguous or invalid footprint binding")
        parts[ref] = {"board": f}
        anchors[ref] = dict(
            symbol=symbols[0]["start"],
            pcb=f["atLine"],
            symbol_uuid=symbols[0]["uuid"],
            footprint_uuid=footprint_uuid,
        )
    if not all(ref in rows for ref in binding.pulls):
        raise ValueError("missing BOM row")
    mounts = {
        r: {"DNP": "off", "NO": "on", "": "unknown"}[rows[r]["dnp"]]
        for r in binding.pulls
    }
    scope = binding.model_dump()
    scope["source"] = dict(doc="datasheet", rows=rules)
    return (
        dict(scope=scope, parts=parts, bom=rows),
        mounts,
        dict(
            anchors=anchors,
            limits=rules,
            page=binding.page,
            boxes=spec["boxes"],
            sources={k: sha256(b).hexdigest() for k, b in documents.items()},
        ),
    )
