"""Cross-check declared production exports. No observation implies as-built status."""

import csv
import io
import math
import re
from collections import Counter

from .multi_board import put
from .pull_inputs import parse_ohms


def table(text, placement=False):
    rows = csv.reader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    header = [v.strip() for v in next(rows, [])]
    rail = header[:5] == ["Comment", "Designator", "Footprint", "LCSC", "LCSC"]
    if len(set(header)) != len(header) and not rail:
        raise ValueError("duplicate CSV column")
    if rail:
        header[3] = "spare"
    refs = [
        x
        for x in header
        if x in ("Ref", "Refs", "Designator", "Reference", "References", "RefDes")
    ]
    if len(refs) != 1:
        raise ValueError("expected reference column")
    out = {}
    issues = []
    for row in rows:
        if not row:
            continue
        if len(row) != len(header) and not (rail and 3 <= len(row) <= len(header)):
            raise ValueError("invalid CSV width")
        fields = dict(zip(header, row))

        def get(*keys, fields=fields):
            values = [fields[k].strip() for k in keys if k in fields]
            if len(values) > 1:
                raise ValueError("ambiguous CSV field")
            return values[0] if values else ""

        names = get(*refs)
        if not names:
            raise ValueError("blank reference")
        names = re.split("[,;\\s]+", names)
        if placement and len(names) != 1:
            raise ValueError("multiple placements in one row")
        qty = get("Qty", "Quantity")
        if ("Qty" in fields or "Quantity" in fields) and qty != str(len(names)):
            issues.append(
                {
                    "reason": "quantity",
                    "ref": ",".join(names),
                    "expected": len(names),
                    "actual": qty,
                    "line": rows.line_num,
                }
            )
        value = get("Value", "Val", "Comment")
        flag = get("DNP").upper()
        if flag not in ("", "0", "1", "YES", "NO", "DNP", "TRUE", "FALSE"):
            raise ValueError("invalid population flag")
        dnp = flag in ("1", "YES", "DNP", "TRUE") or value.upper() in ("DNP", "DNI")
        if (
            not value
            and not dnp
            and not placement
            and not get("MPN", "Manufacturer Part Number")
        ):
            raise ValueError("missing BOM value")
        item = {
            "value": value,
            "package": get("Package", "Footprint"),
            "line": rows.line_num,
            "dnp": dnp,
            "mpn": get("MPN", "Manufacturer Part Number"),
        }
        if rail and "," in get("MFG"):
            item["mpn"] = get("MFG").split(",", 1)[1].strip()
        if placement:
            if flag in ("1", "YES", "DNP", "TRUE"):
                raise ValueError("explicit DNP placement")
            item["side"] = get("Side", "Layer").lower()
            if item["side"] not in ("top", "bottom", "f.cu", "b.cu"):
                raise ValueError("unknown board side")
            pos = [
                float(get(*a))
                for a in [
                    ("PosX", "Mid X", "X"),
                    ("PosY", "Mid Y", "Y"),
                    ("Rot", "Rotation"),
                ]
            ]
            if not all(map(math.isfinite, pos)):
                raise ValueError("invalid placement")
            item["at"] = pos
        for r in names:
            if not r:
                raise ValueError("blank reference")
            put(out, r, item)
    if not out:
        raise ValueError("empty production table")
    return out, issues


def audit(board, bom, placement, frame, smt_only=False, schematic_mpn=None):
    parts = board["parts"]
    rows, issues = table(bom)
    pos = {}
    if placement:
        pos, additional = table(placement, True)
        issues.extend(additional)
    if not rows.keys() & parts.keys() or (placement and not pos.keys() & parts.keys()):
        raise ValueError("no common components")
    coverage = Counter()
    grade = "no_placement" if not pos else frame
    for ref in sorted(parts.keys() | rows.keys() | pos.keys()):
        part = parts.get(ref)
        row = rows.get(ref)
        p = pos.get(ref)

        def issue(
            reason, expected=None, actual=None, *, ref=ref, part=part, row=row, p=p
        ):
            issues.append(
                {
                    "ref": ref,
                    "reason": reason,
                    "expected": expected,
                    "actual": actual,
                    "pcb_line": part and part["line"],
                    "bom_line": row and row["line"],
                    "placement_line": p and p["line"],
                }
            )

        if not part:
            issue("missing_pcb")
            continue
        if not row:
            if p:
                issue("placement_without_bom")
            elif not part["exclude"] and part["pads"] and not part["dnp_flag"]:
                issue("missing_bom")
        if part["dnp_flag"] and row and not row["dnp"]:
            issue("pcb_dnp_bom_populated")
        if p and (part["dnp_flag"] or row and row["dnp"]):
            issue("dnp_placed")
        if (
            row
            and not row["dnp"]
            and placement
            and not p
            and not part["no_pos"]
            and not part["dnp_flag"]
        ):
            if (
                smt_only
                and part["pads"]
                and all(
                    item["pad_type"] in ("thru_hole", "pad", "np_thru_hole")
                    for item in part["pads"]
                )
            ):
                coverage["outside_smt"] += 1
            else:
                issue("not_in_placement")
        for tag, source in [("bom", row), ("placement", p)]:
            if not source:
                continue
            for key in ("package", "value", "mpn"):
                a = part[key]
                b = source[key]
                if not a or not b or (source["dnp"] and key == "value"):
                    continue
                coverage[tag + "_" + key] += 1
                if (
                    key == "package"
                    and ":" not in b
                    and not part["uuid"].startswith("eagle:")
                ):
                    a = a.split(":")[-1]
                if (
                    key == "value"
                    and re.fullmatch(r"R\d+", ref)
                    and parse_ohms(a) is not None
                    and parse_ohms(a) == parse_ohms(b)
                ):
                    continue
                if a != b:
                    issue(tag + "_" + key, a, b)
        if row and row["mpn"] and schematic_mpn and ref in schematic_mpn:
            expected, line = schematic_mpn[ref]
            coverage["schematic_mpn"] += 1
            if expected != row["mpn"]:
                issue("schematic_bom_mpn", expected, row["mpn"])
                issues[-1]["schematic_line"] = line
        if row and p and row["mpn"] and p["mpn"] and row["mpn"] != p["mpn"]:
            issue("mpn_change", row["mpn"], p["mpn"])
        if row and row["mpn"] and not part["mpn"]:
            coverage["mpn_without_pcb_reference"] += 1
        if not p:
            continue
        coverage["sides"] += 1
        expected = "top" if part["layer"] == "F.Cu" else "bottom"
        if expected != {"f.cu": "top", "b.cu": "bottom"}.get(p["side"], p["side"]):
            issue("side", expected, p["side"])
        if frame == "unspecified":
            continue
        x, y, angle = part["at"]
        if frame == "kicad_aux":
            x -= board["origin"][0]
            y = board["origin"][1] - y
        elif frame != "absolute":
            raise ValueError("unknown coordinate frame")
        a, b, rot = p["at"]
        coverage["coordinates"] += 1
        if math.hypot(x - a, y - b) > 0.01000001:
            issue("position_mm", [x, y], [a, b])
        if abs((angle - rot + 180) % 360 - 180) > 0.01000001:
            issue("rotation_deg", angle, rot)
    return {
        "bom_refs": len(rows),
        "placed": len(pos) if placement else None,
        "frame": grade,
        "coverage": dict(coverage),
        "counts": dict(Counter(x["reason"] for x in issues)),
        "issues": issues,
        "as_built": "unconfirmed",
    }
