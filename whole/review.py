"""GateMate A1 Rev A evidence, engineering scenarios and reproducible re-evaluation."""

from pathlib import Path
from collections import Counter
from tempfile import TemporaryDirectory
from typing import Literal
import csv
import hashlib
import io
import re
from xml.etree import ElementTree as ET

from pydantic import BaseModel, ConfigDict, Field
from buildset.graph_io import canonical, digest, envelope, restore
from buildset.pull_inputs import parse_ohms
from r5_filter import NET, PLL, sample
from .board import parse_board, make_graph, graph_data
from .compare import schematic, compare
from .electric import analyze
from .sources import check, load, HASHES, STEM, digest as file_digest

EV = Path(__file__).resolve().parents[1] / "evidence"
BOM_SHA = "adbe9cf6244b4640b1f425e88dbaad0dd2d7e6e99eda32c9fa43351f173333df"
FORMAT = "gatemate-a1.rev-a.review/1"
RULE = "DS1001 2026-12 Table 4.7"
MODES = {"economy": 1.0, "low": 0.9, "speed": 1.1}


class Inputs(BaseModel):
    model_config = ConfigDict(
        strict=True, validate_default=True, extra="forbid", allow_inf_nan=False
    )
    scenario: Literal["original", "r5_22", "dual_fault"] = "original"
    mode: Literal["economy", "low", "speed"] = "economy"
    load_ma: float | None = Field(default=None, ge=0, le=100)
    ripple_mvpp: float = Field(default=20, ge=0, le=200)
    frequency_hz: float = Field(default=100000, ge=1, le=1e7)
    offset_mv: float = Field(default=0, ge=-100, le=100)
    cap_factor: float = Field(default=1, ge=0.1, le=2)
    pcb: str | None = Field(default=None, max_length=14000000, repr=False)
    xml: str | None = Field(default=None, max_length=4000000, repr=False)
    bom: str | None = Field(default=None, max_length=1000000, repr=False)
    bom_revision: Literal["A"] | None = None


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def read_bom(text):
    """KiCad ungrouped design BOM or explicitly bound production rows."""
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    header = next(reader, [])
    if (
        len(header) != len(set(header))
        or not {"Value", "Footprint", "Qty", "DNP"} <= set(header)
        or len(set(header) & {"Refs", "Ref"}) != 1
    ):
        raise ValueError("BOM header")
    rows = {}
    for cells in reader:
        if len(cells) != len(header):
            raise ValueError("BOM width")
        d = dict(zip(header, cells))
        ref = d.get("Refs", d.get("Ref"))
        flag = d["DNP"].strip().lower()
        if (
            not ref.strip()
            or ref in rows
            or not re.fullmatch("[1-9][0-9]{0,5}", d["Qty"])
            or flag not in ("", "0", "no", "false", "1", "yes", "dnp", "true")
        ):
            raise ValueError("invalid or duplicate BOM reference")
        rows[ref] = dict(
            value=d["Value"],
            package=d["Footprint"],
            qty=int(d["Qty"]),
            dnp=flag in ("1", "yes", "dnp", "true"),
            line=reader.line_num,
        )
    if not rows:
        raise ValueError("empty BOM")
    return rows


def compare_bom(rows, board, sch):
    expected = sch[0]
    pcb = board["parts"]
    findings = []
    refs = (
        set(rows)
        | set(expected)
        | {k for k, v in pcb.items() if v["pads"] or v["path"]}
    )
    for ref in sorted(refs):
        b, p, s = rows.get(ref), pcb.get(ref), expected.get(ref)
        diff = [
            name
            for name, item in (
                ("missing_bom", b),
                ("missing_pcb", p),
                ("missing_sch", s),
            )
            if item is None
        ]
        if b:
            if b["qty"] != 1:
                diff.append("qty")
            if p and b["dnp"] != p["dnp_flag"]:
                diff.append("dnp")
            for field in ("value", "package"):
                if p and b[field] != p[field]:
                    diff.append("pcb_" + field)
                if s and b[field] != s[field]:
                    diff.append("sch_" + field)
        if diff:
            findings.append(
                dict(
                    ref=ref,
                    fields=diff,
                    bom=b,
                    pcb_line=p and p["line"],
                    pcb_value=p and p["value"],
                    sch_value=s and s["value"],
                )
            )
    return dict(
        rows=len(rows),
        checked=len(refs),
        match=len(refs) - len(findings),
        issues=findings,
    )


def sources(inp):
    check(EV)
    manifest = load(EV / "manifest.json")
    if (
        manifest["originals"] != HASHES
        or file_digest(EV / "IMPORTANT-NOTE.txt") != HASHES["IMPORTANT-NOTE.txt"]
    ):
        raise ValueError("unexpected source")
    if inp.bom is not None and inp.bom_revision != "A":
        raise ValueError("BOM revision required")
    bom = (EV / "design-bom.csv").read_bytes().decode() if inp.bom is None else inp.bom
    if inp.bom is None and sha(bom) != BOM_SHA:
        raise ValueError("design BOM changed")
    source = dict(
        pcb=HASHES[STEM + ".kicad_pcb"],
        sch=HASHES[STEM + ".kicad_sch"],
        netlist=manifest["artifacts"]["net.xml"],
        bom=sha(bom),
        bom_kind="design_export" if inp.bom is None else "declared_A",
        advisory=HASHES["IMPORTANT-NOTE.txt"],
        scenario=inp.scenario,
    )
    if inp.pcb is None:
        board = load(EV / "board.json")
    else:
        pcb = inp.pcb
        if (
            not pcb.startswith("(kicad_pcb (version 20221018)")
            or not pcb.strip().endswith(")")
            or not re.search(
                r'(?m)^    \(title "GateMateA1-EVB"\)$', pcb.replace("\r", "")[:2048]
            )
            or not re.search(r'(?m)^    \(rev "A"\)$', pcb.replace("\r", "")[:2048])
        ):
            raise ValueError("expected Rev A KiCad 7 board")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "board.kicad_pcb"
            path.write_bytes(pcb.encode())
            board = parse_board(path)
        if not board["parts"] or not board["nets"]:
            raise ValueError("no parsed board")
        source["pcb"] = sha(pcb)
    if inp.xml is None:
        sch = schematic(EV / "net.xml")
    else:
        if "<!" in inp.xml:
            raise ValueError("unsupported XML")
        tree = ET.fromstring(inp.xml)
        if (
            tree.findtext("./design/sheet/title_block/title") != "GateMateA1-EVB"
            or tree.findtext("./design/sheet/title_block/rev") != "A"
        ):
            raise ValueError("wrong schematic scope")
        sch = schematic(io.StringIO(inp.xml))
        source.update(netlist=sha(inp.xml), sch=None)
    if inp.scenario != "original" and (inp.pcb is not None or inp.xml is not None):
        raise ValueError("scenarios use pinned original sources")
    # Change observations in memory, never edit the independent original.
    if inp.scenario == "dual_fault":
        (pad,) = [p for p in board["parts"]["U5"]["pads"] if p["pin"] == "17"]
        pad["net"] = "/UEXT_SDA"
    elif inp.scenario == "r5_22":
        board["parts"]["R5"]["value"] = "22R/R0402"
    return board, sch, read_bom(bom), source


def filter_check(board, sch, logical, physical, inp):
    info = dict(
        rule=RULE,
        ref="R5",
        mode=inp.mode,
        decision="unknown",
        proof="ideal_rc",
        node="U1.P16",
        status="unverified",
    )
    expected = {k for k, v in NET.items() if v == PLL}
    actual = [(ref, pin) for ref, pin, net in physical.values() if net == PLL]
    if (
        sorted(expected) != sorted(actual)
        or {k for k, v in sch[1].items() if v["net"] == PLL} != expected
        or any(
            logical.get(k) != v or sch[1].get(k, {}).get("net") != v
            for k, v in NET.items()
        )
    ):
        return dict(info, reason="topology_mismatch")
    parts = board["parts"]
    if any(parts[r]["dnp_flag"] or parts[r]["value"].startswith("NA(") for r, _ in NET):
        return dict(info, reason="population_unknown")
    if (
        parts["U1"]["value"] != "CCGM1A1(FBGA-324)"
        or sch[0].get("U1", {}).get("value") != parts["U1"]["value"]
    ):
        return dict(info, reason="device_unknown")
    links = []
    for (r, pin), net in NET.items():
        pads = [p for p in parts[r]["pads"] if p["pin"] == pin]
        if (
            len(pads) != 1
            or pads[0]["net"] != net
            or (r != "U1" and len(parts[r]["pads"]) != 2)
        ):
            return dict(info, reason="topology_mismatch")
        links.append(dict(ref=r, pin=pin, net=net, line=pads[0]["line"]))
    total = 0.0
    for ref in ("C39", "C40", "C41"):
        m = re.fullmatch(r"(\d+(?:\.\d+)?)([unpµ])F(?:/.*)?", parts[ref]["value"])
        if not m:
            return dict(info, reason="cap_unknown")
        total += float(m[1]) * {"u": 1e-6, "µ": 1e-6, "n": 1e-9, "p": 1e-12}[m[2]]
    value = parse_ohms(parts["R5"]["value"])
    if not value or not 0 < value < 1e6 or not 1e-12 <= total <= 0.01:
        return dict(info, reason="component_unknown")
    r = float(value)
    v = MODES[inp.mode]
    rows = []
    for resistance in dict.fromkeys((r, 1.3, 22.0)):
        a = sample(
            resistance,
            inp.frequency_hz,
            total * inp.cap_factor,
            v + inp.offset_mv / 1000,
            (inp.load_ma or 0) / 1000,
            inp.ripple_mvpp / 1000,
            v - 0.05,
        )
        if inp.load_ma is None:
            for k in ("load_mA", "dc_V", "trough_V", "peak_V", "lower_margin_mV"):
                a[k] = None
            a["window"] = "unknown"
        else:
            a["window"] = (
                "within"
                if a["trough_V"] >= v - 0.05 - 1e-12 and a["peak_V"] <= v + 0.05 + 1e-12
                else "outside"
            )
        rows.append(a)
    return dict(
        info,
        reason="load_missing" if inp.load_ma is None else "assumptions_only",
        advisory_match=r == 1.3,
        observed_ohms=r,
        links=links,
        voltage_window=[round(v - 0.05, 3), round(v + 0.05, 3)],
        cases=rows,
        model=rows[0]["window"],
        nominal_uF=total * 1e6,
    )


def native_checks():
    # These are measurements of the pinned source revision, never of a what-if design.
    drc = load(EV / "drc.json")
    erc = load(EV / "erc.json")
    return dict(
        scope="pinned_rev_A",
        opens=len(drc["unconnected_items"]),
        parity=len(drc["schematic_parity"]),
        drc=dict(
            Counter(x["type"] for x in drc["violations"] if not x.get("excluded"))
        ),
        excluded=sum(bool(x.get("excluded")) for x in drc["violations"]),
        erc=dict(
            Counter(x["type"] for sheet in erc["sheets"] for x in sheet["violations"])
        ),
    )


def evaluate(inp):
    board, sch, rows, source = sources(inp)
    uuids = [p["uuid"] for fp in board["parts"].values() for p in fp["pads"]]
    if len(set(uuids)) != len(uuids):
        raise ValueError("duplicate pad UUID")
    graph = make_graph(board)
    log, phys, summary = graph_data(graph)
    comparison = compare(board, graph, sch, load(EV / "native.json"))
    pins = [
        x
        for x in comparison["pins"]
        if x["status"] not in ("match", "escaped", "local_fiducial")
    ]
    pads = [x for x in comparison["pads"] if not x["match"]]
    parts = [x for x in comparison["parts"] if x["result"] not in ("match", "graphic")]
    bom = compare_bom(rows, board, sch)
    pll = filter_check(board, sch, log, phys, inp)
    # Never assign the pinned board's TXB operating conditions to modified connectivity.
    pinned = (
        source["pcb"] == HASHES[STEM + ".kicad_pcb"]
        and source["netlist"] == file_digest(EV / "net.xml")
        and inp.scenario == "original"
    )
    if pins or pads or parts or summary["conflicts"] or not pinned:
        electric = dict(status="unknown", reason="unverified_reference")
    else:
        results = analyze(graph, board, log, sch)
        electric = dict(
            status="nominal_only",
            supplies=results["supplies"],
            resistor_kinds=results["kinds"],
            signals=results["signals"],
            paths=results["paths"],
        )
    discrepancy = bool(pins or pads or parts or bom["issues"] or summary["conflicts"])
    report = dict(
        status="source_difference" if discrepancy else "review",
        sources=source,
        graph=summary,
        bom=bom,
        pll=pll,
        txb=electric,
        kicad=native_checks() if pinned else None,
        comparison=dict(
            schematic_pins=len(sch[1]),
            physical_pads=len(phys),
            pins=pins,
            pads=pads,
            parts=parts,
        ),
        release="hold",
    )
    return dict(
        format=FORMAT, inputs=inp.model_dump(), graph=envelope(graph), report=report
    )


def verify(document):
    if type(document) is not dict or document.get("format") != FORMAT:
        raise ValueError("unsupported review format")
    graph = restore(document["graph"])
    regenerated = evaluate(Inputs.model_validate(document["inputs"]))
    if canonical(regenerated) != canonical(document):
        raise ValueError("report, graph or source changed")
    return graph


def difference(before, after):
    """Scope-independent within Rev A. Use permanent footprint and pad UUIDs."""
    a, b = before[1], after[1]

    def index(g):
        values = {f.uuid: f for f in g.iter_nodes(node_type="Footprint")}
        if len(values) != sum(1 for _ in g.iter_nodes(node_type="Footprint")):
            raise ValueError("ambiguous footprint")
        return values

    x, y = index(a), index(b)
    changes = []
    for uid in sorted(set(x) | set(y)):
        l, r = x.get(uid), y.get(uid)
        if l is None or r is None:
            changes.append(
                dict(ref=(l or r).ref, kind="added" if r else "removed", uuid=uid)
            )
        else:
            fields = {
                k: [getattr(l, k), getattr(r, k)]
                for k in type(l).model_fields
                if k not in ("id", "scope") and getattr(l, k) != getattr(r, k)
            }
            if fields:
                changes.append(
                    dict(ref=l.ref, kind="modified", uuid=uid, fields=fields)
                )
    left, right = graph_data(a)[1], graph_data(b)[1]
    pads = [
        dict(uuid=k, before=left.get(k), after=right.get(k))
        for k in sorted(set(left) | set(right))
        if left.get(k) != right.get(k)
    ]
    one, two = before[0], after[0]
    groups = [
        k
        for k in ("bom", "pll", "txb", "comparison", "status", "kicad")
        if digest(one["report"][k]) != digest(two["report"][k])
    ]
    # A conservative impact set is independent of whether the conclusion actually changed.
    from buildset.impact_rule import find_affected_checks, build_dependency_index

    changed = {k for k, v in one["inputs"].items() if v != two["inputs"][k]}
    checks = {
        "pll": (
            "branch",
            "mode",
            "load_ma",
            "ripple_mvpp",
            "offset_mv",
            "frequency_hz",
            "cap_factor",
        ),
        "branch": ("pcb", "xml", "scenario"),
        "txb": ("branch",),
        "comparison": ("branch",),
        "bom": ("branch", "bom_revision"),
        "kicad": ("branch",),
        "status": ("comparison", "bom"),
    }
    impacted = find_affected_checks(
        build_dependency_index(checks),
        changed=frozenset(changed),
        check_ids=frozenset(set(checks) - {"branch"}),
    )
    return dict(
        parts=changes,
        pads=pads,
        changed_checks=groups,
        affected_checks=list(impacted),
        changed_inputs=[k for k, v in one["inputs"].items() if v != two["inputs"][k]],
        graph_changed=one["graph"]["sha256"] != two["graph"]["sha256"],
    )
