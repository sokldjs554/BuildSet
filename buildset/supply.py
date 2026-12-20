"""Locate candidate main supplies in native PDF tables. No component approval."""

import re
from contextlib import closing

import pypdfium2 as pdf

from .datasheet import _box, _center
from .documents import LOCK


def _lines(tokens):
    lines = []
    for y, word, box in sorted(tokens):
        if not lines or y - lines[-1][0] > 3.5:
            lines.append((y, []))
        lines[-1][1].append((word, box))
    for _, line in lines:
        yield sorted(line, key=lambda pair: pair[1][0])


def _union(boxes, w, h, pad):
    x, y, r, b = zip(*boxes)
    return [
        max(0, min(x) - pad),
        max(0, min(y) - pad),
        min(w, max(r) + pad),
        min(h, max(b) + pad),
    ]


def _candidates(lines, w, h, extended=True):
    section = None
    header = None
    for line in lines:
        quote = " ".join(s for s, _ in line)
        if re.search(r"absolute maximum|storage ratings", quote, re.I):
            section = header = None
            continue
        if re.search(
            r"electrical (?:specification|characteristic)|^specifications$", quote, re.I
        ) or (
            extended
            and re.match(
                r"^(?:Table .*Parameter specification$|[0-9.]+ Recommended Operating Conditions$)",
                quote,
                re.I,
            )
        ):
            section = quote
            header = None
        heads = {s.lower().rstrip("."): b for s, b in line}
        if {"min", "max"} <= heads.keys():
            unit = heads.get("unit") or heads.get("units")
            header = None
            if (
                section
                and unit
                and (
                    any(k.startswith("typ") for k in heads)
                    or extended
                    and "nom" in heads
                )
            ):
                xs = [_center(b) for b in (heads["min"], heads["max"], unit)]
                if xs[0] < xs[1] < xs[2]:
                    header = (quote, xs, heads["min"][1])
            continue
        if not header or line[0][1][1] - header[2] > (320 if extended else 210):
            continue
        extra = extended and re.match(
            r"^(?:Sensor supply voltage VDD |V\+ Supply voltage, )", quote, re.I
        )
        if not extra and not re.match(
            r"^(?:VDD Supply Voltage|Supply Voltage VDD|Operating Voltage Range (?:VDD|\(VS\))) ",
            quote,
            re.I,
        ):
            continue
        cells = [
            [(s, b) for s, b in line if abs(_center(b) - x) < 11] for x in header[1]
        ]
        if any(len(c) != 1 for c in cells):
            continue
        (lo, low_box), (hi, box), (unit, _) = [c[0] for c in cells]
        if unit != "V" or not all(
            re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", v) for v in (lo, hi)
        ):
            continue
        if 0 < float(lo) < float(hi):
            yield dict(
                section=section,
                header=header[0],
                quote=quote,
                low=lo,
                high=hi,
                unit=unit,
                row=_union([b for _, b in line], w, h, 2),
                low_cell=_union([low_box], w, h, 3),
                cell=_union([box], w, h, 3),
            )


def _interface_row(lines, main, w, h):
    """Only bind a relative I/O limit to its adjacent main rail in the same columns."""

    def quote(line):
        return " ".join(word for word, _ in line)

    indices = [i for i, line in enumerate(lines) if quote(line) == main["quote"]]
    if len(indices) != 1 or indices[0] + 1 >= len(lines):
        return None
    i = indices[0]
    rail = re.fullmatch(
        r"(\w+) Supply voltage .*", main["quote"], re.I
    ) or re.fullmatch(r"Operating Voltage Range \((\w+)\) .*", main["quote"], re.I)
    if not rail:
        return None
    label = r"^(?:\w+ I/O pins supply voltage(?:\(\d+\))?|Interface Voltage Range \([^)]+\)) "
    candidates = [
        j for j, line in enumerate(lines) if re.match(label, quote(line), re.I)
    ]
    if candidates != [i + 1]:
        return None
    line = lines[i + 1]
    if not 0 < line[0][1][1] - lines[i][0][1][1] < 32:
        return None
    axes = [_center(main["low_cell"]), _center(main["cell"]), _center(lines[i][-1][1])]
    cells = [
        [(word, box) for word, box in line if abs(_center(box) - x) < 11] for x in axes
    ]
    if any(len(col) != 1 for col in cells):
        return None
    (low, _), (limit, box), (unit, _) = (col[0] for col in cells)
    expr = re.fullmatch(re.escape(rail[1]) + r"(?:\+(\d+(?:\.\d+)?))?", limit)
    if unit != "V" or not expr or not re.fullmatch(r"\d+(?:\.\d+)?", low):
        return None
    # Do not truncate a split expression, e.g. "VS - 0.1", to just "VS".
    values = re.sub(label, "", quote(line), flags=re.I).split()
    if (
        len(values) not in (3, 4)
        or values[0] != low
        or values[-2:] != [limit, unit]
        or (len(values) == 4 and not re.fullmatch(r"\d+(?:\.\d+)?", values[1]))
    ):
        return None
    return dict(
        quote=quote(line),
        low=low,
        limit=limit,
        offset_v=float(expr[1] or 0),
        row=_union([b for _, b in line], w, h, 2),
        cell=_union([box], w, h, 3),
    )


def supply_range(payload, page, *, extended=True, include_interface=False):
    with LOCK, closing(pdf.PdfDocument(payload)) as doc:
        if not 1 <= page <= len(doc):
            raise ValueError("invalid page")
        sheet = doc[page - 1]
        w, h = sheet.get_size()
        t = sheet.get_textpage()
        if w * h > 2_000_000 or t.count_chars() > 50000:
            raise ValueError("page exceeds limit")
        raw = t.get_text_range(force_this=True)
        if t.count_chars() != len(raw):
            return dict(status="review", reason="ambiguous offsets")
        tokens = []
        for m in re.finditer(r"\S+", raw):
            box = _box(t, h, m.start(), m[0])
            tokens.append(((box[1] + box[3]) / 2, m[0], box))
        lines = list(_lines(tokens))
        found = list(_candidates(lines, w, h, extended))
        if len(found) != 1:
            return dict(status="review", candidates=len(found), alternatives=found)
        if re.search(r"TA\s*=", found[0]["quote"]):
            return dict(status="review", candidates=1, alternatives=found)
        result = dict(status="candidate", page=page, **found[0])
        if include_interface:
            result["interface"] = _interface_row(lines, found[0], w, h)
        return result
