"""Native observations only. No inferred equivalence based on reference strings."""

import csv, io, re
from collections import defaultdict
from bisect import bisect_right

TOKEN = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')


class Form(list):
    def __init__(self, line):
        super().__init__()
        self.line = line

    def children(self, key):
        return [v for v in self if isinstance(v, Form) and v and v[0] == key]

    def one(self, key):
        return next(iter(self.children(key)), Form(0))

    def value(self, key, default=""):
        v = self.one(key)
        return v[1] if len(v) > 1 else default


def forms(text, kinds):
    """Stream selected top-level objects. Keep physical line positions."""
    starts = [m.end() for m in re.finditer("\n", text)]
    depth = 0
    stack = []
    roots = 0
    for m in TOKEN.finditer(text):
        t = m[0]
        if t == "(":
            depth += 1
            if depth == 1:
                roots += 1
            if depth > 100:
                raise ValueError("excessive nesting")
            if stack or depth == 2:
                stack.append(Form(bisect_right(starts, m.start()) + 1))
        elif t == ")":
            if stack:
                f = stack.pop()
                if not f:
                    raise ValueError("empty form")
                if stack:
                    stack[-1].append(f)
                else:
                    f.end = bisect_right(starts, m.start()) + 1
                    yield f
            depth -= 1
            if depth < 0:
                raise ValueError("unexpected closing parenthesis")
        elif stack:
            if len(stack) == 1 and not stack[0] and t not in kinds:
                stack.clear()
            else:
                stack[-1].append(
                    t[1:-1].replace('\\"', '"') if t.startswith('"') else t
                )
        elif depth == 0:
            raise ValueError("unexpected text")
    if depth or roots != 1:
        raise ValueError("incomplete design")


def at(f):
    return [float(v) for v in f.one("at")[1:4] if v != "locked"]


def native(text, kind, selected=None, *, track_properties=False):
    root, fields = {
        "pcb": ("kicad_pcb", {"footprint", "module", "net"}),
        "sch": ("kicad_sch", {"symbol", "uuid", "wire", "label"}),
    }[kind]
    if not re.match(r"\s*\(" + root + r"\s", text):
        raise ValueError("wrong KiCad file type")
    doc = dict(root=None, objects=[], wires=[], labels=[], nets={})
    for f in forms(text, fields):
        if f[0] == "uuid":
            doc["root"] = f[1]
            continue
        if f[0] == "net":
            if len(f) > 2:
                doc["nets"][f[1]] = f[2]
            continue
        if f[0] == "wire":
            doc["wires"].append(
                [[float(z) for z in p[1:3]] for p in f.one("pts").children("xy")]
            )
            continue
        if f[0] == "label":
            doc["labels"].append([f[1], at(f)[:2]])
            continue
        props = {p[1]: p[2] for p in f.children("property")}
        props.update({p[1].title(): p[2] for p in f.children("fp_text")})
        ref = props.get("Reference", "")
        if selected and ref not in selected:
            continue
        row = dict(
            ref=ref,
            value=props.get("Value", ""),
            mpn=props.get("MPN", ""),
            at=at(f),
            uuid=f.value("uuid", f.value("tstamp")),
            start=f.line,
            end=f.end,
        )
        if kind == "pcb":
            pads = []
            for pad in f.children("pad"):
                net = pad.one("net")
                if len(net) < 2:
                    continue
                pads.append(
                    dict(
                        pin=pad[1],
                        role=pad.value("pinfunction"),
                        net=net[-1]
                        if len(net) > 2
                        else doc["nets"].get(net[1], net[1]),
                        line=net.line,
                        at=at(pad),
                    )
                )
            if track_properties:
                # Custom fields are source annotations, never native assembly flags.
                row["population_note"] = sorted(
                    [p[1], p[2]] for p in f.children("property")
                    if p[1].casefold()=="dnp" and p[2].strip()
                ) or False
            flags = f.one("attr")[1:]
            row.update(
                dnp_flag="dnp" in flags,
                exclude_from_bom="exclude_from_bom" in flags,
                exclude_from_pos_files="exclude_from_pos_files" in flags,
                atLine=f.one("at").line,
                package=f[1],
                layer=f.value("layer"),
                path=f.value("path"),
                pads=pads,
            )
        else:
            instances = [
                dict(project=project[1], path=p[1], ref=p.value("reference"))
                for project in f.one("instances").children("project")
                for p in project.children("path")
            ]
            row.update(
                symbol=f.value("lib_id"),
                instances=instances,
                dnp=f.value("dnp"),
                pins=[p[1] for p in f.children("pin")],
            )
        doc["objects"].append(row)
    return doc


def bom(text):
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    keys = reader.fieldnames or []
    col = next(
        (
            k
            for k in keys
            if k.lower()
            in ("ref", "reference", "references", "parts", "refdes", "designator")
        ),
        None,
    )
    if not col:
        raise ValueError("BOM needs a reference column")
    rows = {}
    for row in reader:
        if not row[col]:
            continue
        for ref in re.split(r"[,;\s]+", row[col].strip()):
            if not ref:
                continue
            if ref in rows:
                raise ValueError("duplicate BOM reference " + ref)
            rows[ref] = dict(
                value=row.get("Value", row.get("Val", "")),
                line=reader.line_num,
                mpn=row.get("MPN", ""),
                dnp=row.get("DNP", ""),
                package=row.get("Footprint", row.get("Package", "")),
            )
    return rows


def copper(doc):
    nets = defaultdict(list)
    for obj in doc["objects"]:
        for p in obj["pads"]:
            nets[p["net"]].append([obj["ref"], p["pin"], p["line"]])
    return dict(nets)
