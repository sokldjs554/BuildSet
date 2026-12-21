"""Check one explicitly scoped single-sheet bundle. Reject ambiguous evidence."""

from pydantic import BaseModel, Field, ConfigDict
from lab.identity import match_footprint
from lab.paths import trace_path
import re
from .adapters import native
from .production import inspect_bom
from .documents import candidates, page_region
from hashlib import sha256


class Binding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project: str
    driver: str
    connector: str
    pulls: list[str] = Field(min_length=1, max_length=100)
    device: str = Field(
        min_length=2, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.+/-]+$"
    )
    rail: str = Field(min_length=1)
    stop: list[str] = Field(default_factory=list, max_length=100)
    page: int = Field(ge=1)


def prepare(binding: Binding, documents):
    sch = native(documents["schematic"].decode(), "sch")
    pcb = native(documents["pcb"].decode(), "pcb")
    rows, quantity = inspect_bom(documents["bom"])
    spec = page_region(documents["datasheet"], binding.page)
    rules = [x for x in candidates(spec["text"]) if x.get("unit") == "Ω"]
    if (
        len(rules) != 1
        or rules[0]["kind"] != "minimum"
        or not re.search(
            r"(?<![\w-])" + re.escape(binding.device) + r"(?![\w-])", spec["text"]
        )
    ):
        raise ValueError("no unique device limit")
    spec = page_region(documents["datasheet"], binding.page, rules[0]["quote"])
    if len(spec["boxes"]) != 1:
        raise ValueError("ambiguous rule anchor")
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
        parts[ref] = {"board": f, "symbol": {"value": symbols[0]["value"]}}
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
    scope["source"] = dict(doc="datasheet", rows=rules, page=binding.page)
    hashes = {k: sha256(b).hexdigest() for k, b in documents.items()}
    return (
        dict(
            scope=scope,
            parts=parts,
            bom=rows,
            sources={"datasheet": {"sha256": hashes["datasheet"]}},
        ),
        mounts,
        dict(
            **quantity,
            anchors=anchors,
            limits=rules,
            page=binding.page,
            boxes=spec["boxes"],
            sources=hashes,
        ),
    )


def attach_busreach(custom, mounts, records):
    """Check the candidate net against both endpoints and BOM population."""
    scope = custom["scope"]
    driver, connector = scope["driver"], scope["connector"]
    pads = {ref: p["board"]["pads"] for ref, p in custom["parts"].items()}
    stop = set(scope["stop"]) | {scope["rail"], "GND"}
    # The exercise accepts Boolean mounts. Keep the API's third state separate.
    mounted = {ref: value == "on" for ref, value in mounts.items()}
    for endpoint in (driver, connector):
        if custom["bom"].get(endpoint, {}).get("dnp") == "DNP":
            mounted[endpoint] = False
    for row in records:
        trace = {"path": [], "branches": [], "unknown_branches": []}
        if len(row["paths"]) == 1:
            candidate = row["paths"][0]
            case = dict(
                pads=pads,
                stop=stop,
                start=[driver, candidate["driver"]["pin"]],
                target=[connector, candidate["connector"]["pin"]],
            )
            trace.update(trace_path({**case, "mount": mounted}))
            if trace["path"]:
                design = trace_path(case)
                trace["unknown_branches"] = [
                    ref for ref in design["branches"] if mounts.get(ref) == "unknown"
                ]
        row["busreach"] = trace
        if row["fitted"] != "off" and row["ref"] not in (
            trace["branches"] + trace["unknown_branches"]
        ):
            row["status"] = "unknown"
