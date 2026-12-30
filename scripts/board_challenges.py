"""Controlled changes on copies. Stop on missed detections, never write to source files."""

import argparse
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from buildset.board_review import Case, review
from buildset.graph_io import canonical
from buildset.multi_board import kicad, read_schematic

from .board_suite import CATALOG, get_case


def disconnect(c):
    """Drop one existing contact whose assignment is present in the second document."""
    if c.pcb.lstrip().startswith("<"):
        b = ET.fromstring(c.pcb)
        expected = read_schematic(c.schematic)[0]
        for s in b.findall("drawing/board/signals/signal"):
            for e in s.findall("contactref"):
                k = e.attrib["element"], e.attrib["pad"]
                if k in expected and expected[k] == s.attrib["name"]:
                    old = s.attrib["name"]
                    for a in list(s.findall("contactref")):
                        if (a.get("element"), a.get("pad")) == k:
                            s.remove(a)
                    changed = ET.tostring(b, encoding="unicode")
                    return changed, *k, old
    else:
        b = kicad(c.pcb)
        for ref, part in b["parts"].items():
            for p in part["pads"]:
                if (
                    p["net"] != "GND"
                    or not p["pin"]
                    or sum(x["pin"] == p["pin"] for x in part["pads"]) != 1
                ):
                    continue
                lines = c.pcb.splitlines(keepends=True)
                line = p["line"] - 1
                lines[line], count = re.subn(
                    r'\(net\s+\d+\s+"?GND"?\)', "", lines[line]
                )
                if count == 1:
                    return "".join(lines), ref, p["pin"], "GND"
    raise ValueError("no eligible target")


def run(cache):
    cases = []

    def save(k, kind, target, detected, **facts):
        if not detected:
            raise RuntimeError((k, kind, target, facts))
        cases.append(
            dict(board=k, change=kind, target=target, detected=detected, **facts)
        )

    for k in sorted(CATALOG):
        case = get_case(k, cache).model_copy(update={"include_graph": False})
        pcb, ref, pin, old = disconnect(case)
        report = review(case.model_copy(update={"pcb": pcb}))
        found = any(
            (i["ref"], i["pin"], i["reason"]) == (ref, pin, "missing_connection")
            for i in report["connections"]["issues"]
        )
        save(k, "disconnect", [ref, pin], found, net=old)

    def run_one(k, options):
        c = get_case(k, cache).model_dump()
        c.update(options, include_graph=False)
        return review(Case.model_validate(c))

    for k, net, value, target in [
        ("stm", "+3V3", 4.1, "U$3"),
        ("esp", "3.3V", 2.8, "X3"),
        ("ada", "3.3V", 4.2, "U1"),
        ("n04", "3.3V", 3.7, "U1"),
        ("gma", "+2V5", 3.5, "U5"),
    ]:
        check = "rail_order" if k == "gma" else "supply"
        d = run_one(k, {"conditions": {"rails": {net: [value, value]}}})
        save(
            k,
            "supply_assumption",
            target,
            any(
                i["ref"] == target and i["rule"] == check and i["status"] == "fail"
                for i in d["electrical"]["checks"]
            ),
            volts=value,
            net=net,
        )
    for pf, status in [(25, "pass"), (100, "fail")]:
        bus = {
            "sda": "SDI_3V",
            "scl": "SCK_3V",
            "capacitance_pf": pf,
            "sink_ma": 3,
            "vol": 0.4,
        }
        rows = run_one("ada", {"conditions": {"buses": [bus]}})["electrical"]["checks"]
        rc = [r for r in rows if r["rule"] == "pull_rc"]
        save(
            "ada",
            "bus_capacitance",
            pf,
            len(rc) == 2 and all(r["status"] == status for r in rc),
            status=status,
            ns=rc[0]["rise_ns"],
        )
    c = get_case("rail", cache)
    for field, before, after, ref, reason in [
        ("placement", "C1,100nF,", "C1,10nF,", "C1", "placement_value"),
        (
            "placement",
            c.placement.splitlines(keepends=True)[1],
            "",
            "C1",
            "not_in_placement",
        ),
        (
            "placement",
            "-61.595000,106.680000",
            "-60.595000,106.680000",
            "C1",
            "position_mm",
        ),
        ("bom", '"100nF","C1,C3', '"200nF","C1,C3', "C1", "bom_value"),
    ]:
        changed = getattr(c, field).replace(before, after, 1)
        a = run_one("rail", {field: changed})["assembly"]
        save(
            "rail",
            reason,
            ref,
            any(i["reason"] == reason and i["ref"] == ref for i in a["issues"]),
        )
    return cases


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    rows = run(args.cache)
    args.out.write_bytes(canonical(rows) + b"\n")
    print(len(rows), "controlled checks matched")
