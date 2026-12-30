"""Read board observations without the schematic. Map independent schematic pins separately."""

import re
import xml.etree.ElementTree as ET
from collections import defaultdict

from whole.board import graph_data, make_graph

from .adapters import forms
from .graph_io import envelope
from .identity import make_scope


def put(d, k, v):
    if k in d:
        raise ValueError("duplicate design identifier")
    d[k] = v


def xml(text):
    if re.search(r"<!ENTITY|<!DOCTYPE[^>]*\[", text, re.IGNORECASE):
        raise ValueError("unsupported XML declaration")
    return ET.fromstring(text)


def kicad(text):
    if not re.match(r"\s*\(kicad_pcb\s", text):
        raise ValueError("expected KiCad board")
    codes = {}
    parts = {}
    origin = [0.0, 0.0]
    revision = None

    def xyz(obj):
        a = [float(v) for v in obj.one("at")[1:] if v not in ("locked", "unlocked")]
        if len(a) == 2:
            a.append(0.0)
        if len(a) != 3:
            raise ValueError("invalid position")
        return a

    version = None
    for f in forms(
        text, {"net", "module", "footprint", "setup", "title_block", "version"}
    ):
        if f[0] == "version":
            if version is not None:
                raise ValueError("duplicate KiCad version")
            version = f[1]
            if f[1] not in ("20171130", "20211014", "20221018", "20240108", "20241229"):
                raise ValueError("unsupported KiCad version")
        elif f[0] == "net":
            put(codes, f[1], f[2].replace("\\\\", "\\"))
        elif f[0] == "title_block":
            revision = f.value("rev", None)
        elif f[0] == "setup":
            if a := f.one("aux_axis_origin"):
                origin = list(map(float, a[1:]))
        else:
            props = {
                p[1].lower(): p[2]
                for p in f.children("property") + f.children("fp_text")
            }
            ref = props.get("reference")
            if not ref:
                raise ValueError("missing PCB reference")
            uid = f.value("uuid") or f.value("tstamp") or "ref:" + ref
            pads = []
            for j, p in enumerate(f.children("pad")):
                net = p.one("net")
                if net and len(net) == 3:
                    net[2] = net[2].replace("\\\\", "\\")
                if net and (
                    len(net) != 3 or net[1] not in codes or codes[net[1]] != net[2]
                ):
                    raise ValueError("net declaration mismatch")
                pads.append(
                    {
                        "pin": p[1],
                        "uuid": p.value("uuid") or p.value("tstamp") or None,
                        "order": j,
                        "at": tuple(xyz(p)),
                        "layers": tuple(p.one("layers")[1:]) or ("*.Cu",),
                        "role": p.value("pinfunction") or None,
                        "pad_type": p[2],
                        "net": (net[2] or None) if net else None,
                        "line": net.line or p.line,
                    }
                )
            flags = f.one("attr")[1:]
            put(
                parts,
                ref,
                {
                    "ref": ref,
                    "value": props.get("value", ""),
                    "uuid": uid,
                    "package": f[1],
                    "layer": f.value("layer"),
                    "at": xyz(f),
                    "pads": pads,
                    "line": f.line,
                    "dnp_flag": "dnp" in flags,
                    "exclude": "exclude_from_bom" in flags,
                    "no_pos": "exclude_from_pos_files" in flags,
                    "mpn": props.get("mpn"),
                },
            )
    if not version:
        raise ValueError("missing board version")
    return {
        "parts": parts,
        "nets": [n for n in codes.values() if n],
        "origin": origin,
        "revision": revision,
    }


def eagle(text):
    b = xml(text).find("./drawing/board")
    if b is None:
        raise ValueError("expected EAGLE board")
    parts = {}
    links = {}
    packages = {}
    nets = []
    for lib in b.findall("libraries/library"):
        for p in lib.findall("packages/package"):
            put(packages, (lib.get("name"), p.get("name")), p)
    for s in b.findall("signals/signal"):
        n = s.attrib["name"]
        nets.append(n)
        for contact in s.findall("contactref"):
            k = contact.attrib["element"], contact.attrib["pad"]
            if links.setdefault(k, n) != n:
                raise ValueError("ambiguous contact")

    def xyz(e):
        return [
            float(e.attrib["x"]),
            float(e.attrib["y"]),
            float(e.get("rot", "R0").split("R")[-1]),
        ]

    for e in b.findall("elements/element"):
        ref = e.attrib["name"]
        package = e.attrib["package"]
        pkg = packages.get((e.get("library"), package))
        if pkg is None:
            raise ValueError("missing EAGLE library package")
        pads = []
        mirror = "M" in e.get("rot", "")
        for p in pkg:
            if p.tag not in ("smd", "pad"):
                continue
            pin = p.attrib["name"]
            layer = p.get("layer")
            if mirror:
                layer = {"1": "16", "16": "1"}.get(layer, layer)
            pads.append(
                {
                    "pin": pin,
                    "order": len(pads),
                    "uuid": None,
                    "at": tuple(xyz(p)),
                    "role": None,
                    "pad_type": p.tag,
                    "net": links.pop((ref, pin), None),
                    "line": None,
                    "layers": (layer or "*.Cu",),
                }
            )
        put(
            parts,
            ref,
            {
                "ref": ref,
                "value": e.get("value", ""),
                "uuid": "eagle:" + ref,
                "package": package,
                "layer": "B.Cu" if mirror else "F.Cu",
                "at": xyz(e),
                "pads": pads,
                "line": None,
                "dnp_flag": e.get("populate") == "no",
                "exclude": False,
                "no_pos": False,
                "mpn": next(
                    (
                        x.get("value")
                        for x in e.findall("attribute")
                        if x.get("name") == "MPN"
                    ),
                    None,
                ),
            },
        )
    if links:
        raise ValueError("unknown EAGLE contact")
    return {"parts": parts, "nets": nets, "origin": [0.0, 0.0], "revision": None}


def read_schematic(text):
    doc = xml(text)
    pins = {}
    unbound = []
    refs = set()
    if doc.tag == "export":
        for c in doc.findall("components/comp"):
            refs.add(c.attrib["ref"])
        for n in doc.findall("nets/net"):
            for c in n.findall("node"):
                put(pins, (c.attrib["ref"], c.attrib["pin"]), n.attrib["name"])
    elif doc.tag == "eagle":
        s = doc.find("./drawing/schematic")
        if s is None or s.find("modules/module") is not None:
            raise ValueError("expected flat EAGLE schematic")
        maps = {}
        parts = {}
        for l in s.findall("libraries/library"):
            for ds in l.findall("devicesets/deviceset"):
                for dev in ds.findall("devices/device"):
                    d = {}
                    for c in dev.findall("connects/connect"):
                        put(d, (c.get("gate"), c.get("pin")), c.get("pad", "").split())
                    key = l.get("name"), ds.get("name"), dev.get("name", "")
                    rule = (d, dev.get("package"))
                    if maps.setdefault(key, rule) != rule:
                        raise ValueError("ambiguous EAGLE device")
        for p in s.findall("parts/part"):
            k = p.attrib["name"]
            d = maps.get((p.get("library"), p.get("deviceset"), p.get("device", "")))
            if d is None:
                raise ValueError("missing schematic device")
            put(parts, k, d)
            if d[1]:
                refs.add(k)
        for net in s.findall("sheets/sheet/nets/net"):
            for pin in net.findall("segment/pinref"):
                ref = pin.attrib["part"]
                d, pkg = parts[ref]
                if not pkg:
                    continue
                targets = d.get((pin.get("gate"), pin.get("pin")))
                if not targets:
                    unbound.append([ref, pin.get("pin")])
                    continue
                for pad in targets:
                    if (
                        pins.setdefault((ref, pad), net.attrib["name"])
                        != net.attrib["name"]
                    ):
                        raise ValueError("conflicting schematic assignments")
    else:
        raise ValueError("expected KiCad XML netlist or EAGLE schematic")
    if not pins:
        raise ValueError("empty schematic connectivity")
    return pins, refs, unbound


def crosscheck(logical, refs, truth):
    expected, schrefs, unbound, *notes = truth
    # Check partitions too. Auto-generated net names can differ across tools.
    forward = defaultdict(set)
    reverse = defaultdict(set)
    for k, n in expected.items():
        if (m := logical.get(k)) is not None:
            forward[n].add(m)
            reverse[m].add(n)
    diff = []
    aliases = []
    for (r, p), n in sorted(expected.items()):
        m = logical.get((r, p))
        if not m:
            reason = "missing_connection"
        elif len(forward[n]) > 1:
            reason = "split"
        elif len(reverse[m]) > 1:
            reason = "merge"
        elif n == m:
            continue
        elif n.replace("{slash}", "/") == m.replace("{slash}", "/") or (
            n.startswith(("Net-", "N$", "unconnected-"))
            and m.startswith(("Net-", "N$", "unconnected-"))
        ):
            aliases.append({"ref": r, "pin": p, "expected": n, "actual": m})
            continue
        else:
            reason = "net_name"
        diff.append({"ref": r, "pin": p, "expected": n, "actual": m, "reason": reason})
    extra = sorted(
        [r, p, n] for (r, p), n in logical.items() if n and (r, p) not in expected
    )
    return {
        "multiple_labels": notes[0] if notes else [],
        "checked": len(expected),
        "exact": len(expected) - len(diff) - len(aliases),
        "alias_candidates": len(aliases),
        "aliases": aliases,
        "issues": diff,
        "extra": extra,
        "unbound": unbound,
        "missing_refs": sorted(schrefs - refs),
        "pcb_only_refs": sorted(refs - schrefs),
    }


def construct(pcb, project, revision, workspace="local"):
    board = kicad(pcb) if pcb.lstrip().startswith("(") else eagle(pcb)
    if not board["parts"] or not any(p["pads"] for p in board["parts"].values()):
        raise ValueError("empty board")
    scope = make_scope(workspace, project, revision)
    graph = make_graph(board, scope=scope)
    logical, _, stats = graph_data(graph)
    return board, logical, stats, envelope(graph)
