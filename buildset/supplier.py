"""Separate a supplier's independent assembly query from copied BOM columns."""

from collections import Counter, defaultdict
from decimal import Decimal
import re


def dimension(text):
    m = re.search(
        r"(?:L|\b)(\d+(?:\.\d+)?)(?:-W|[x×])(\d+(?:\.\d+)?)(?:mm|[-_]|$)", text, re.I
    )
    if m:
        return (Decimal(m[1]), Decimal(m[2]))


def classify(old, new):
    if not all((old, new)):
        return "incomplete"
    if old == new:
        return "same_label"
    a, b = dimension(old), dimension(new)
    if a and b:
        if a == b:
            return "same_envelope_check_pads"
        return "dimension_conflict"
    if re.fullmatch(r"[LCR]?\d{4}", old) and re.fullmatch(r"[LCR]?\d{4}", new):
        return "code_conflict_check_standard"
    return "check_package_drawing"


def compare(bom, placements, replies):
    by_ref, by_position, by_query = [defaultdict(list) for _ in range(3)]
    for item in bom:
        for ref in item["refs"]:
            by_ref[ref].append(item)
    for item in placements:
        by_position[item["ref"]].append(item)
    for item in replies:
        by_query[item["ref"]].append(item)
    result = []
    for reply in replies:
        if not reply["note"].strip():
            continue
        ref = reply["ref"]
        items = by_ref[ref]
        pos = by_position[ref]
        findings = by_query[ref]
        note = re.search(
            r"Part Number\s*\[([^\]]+)\]\s+is indeed\s+\[([^\]]+)\]",
            reply["note"],
            re.I,
        )
        row = dict(
            ref=ref,
            quote_line=reply["line"],
            bom_lines=[x["line"] for x in items],
            placement_lines=[x["line"] for x in pos],
            status="review",
            reason="unresolved_identity",
        )
        result.append(row)
        if (
            not ref.strip()
            or not note
            or not note[2].strip()
            or len(re.findall(r"Part Number\s*\[", reply["note"], re.I)) != 1
            or any(len(x) != 1 for x in (items, pos, findings))
        ):
            continue
        a = items[0]
        b = pos[0]
        if (
            not note[1].strip()
            or len({note[1].strip(), a["mpn"], b["mpn"], reply["mpn"]}) != 1
        ):
            continue
        if not a["package"] or len({a["package"], b["package"], reply["package"]}) != 1:
            continue
        row.update(
            mpn=a["mpn"],
            original=a["package"],
            proposed=note[2].strip(),
            reason=classify(a["package"], note[2].strip()),
            check=[
                "part_drawing",
                "land_pattern",
                "assembly_orientation",
                "procurement_bom",
            ],
        )
    return dict(
        notes=len(result),
        reasons=dict(Counter(x["reason"] for x in result)),
        reviews=result,
    )
