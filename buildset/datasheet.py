"""Evidence for explicit, single-column supply tables on one native PDF page."""

import math
import re
from lab import table

TITLE = re.compile(
    r"(?:\d+(?:\.\d+)*\.?\s+)?(Absolute Maximum Ratings?|Operating Ranges?|Recommended Operating Conditions)(?:\s*\(\d+\))?",
    re.I,
)
COLUMNS = re.compile(
    r"(?:PARAMETERS?|SYMBOL|CONDITIONS?|SPEC|RANGE|UNIT|MIN|MAX)(?:\s+|$)", re.I
)
SUPPLY = re.compile(r"Supply Voltage(?:\(\d+\))?\s+VCC\b")


def _box(page, height, offset, text):
    bounds = [
        page.get_charbox(offset + i) for i, ch in enumerate(text) if not ch.isspace()
    ]
    left, bottom, right, top = zip(*bounds)
    return [min(left), height - max(top), max(right), height - min(bottom)]


def _center(box):
    return (box[0] + box[2]) / 2


def _aligned(row, tokens, columns):
    if "CONDITIONS" not in columns and "CONDITION" not in columns:
        return False
    symbol = _center(columns["SYMBOL"])
    guard = _center(columns.get("CONDITIONS") or columns["CONDITION"])
    unit = _center(columns["UNIT"])
    if not (
        symbol < guard < unit
        and abs(_center(tokens[2]) - symbol) < (guard - symbol) / 2
    ):
        return False
    if row["kind"] == "absolute":
        if "RANGE" not in columns or "MIN" in columns or "MAX" in columns:
            return False
        mid = _center(columns["RANGE"])
        return (
            guard < mid < unit
            and (guard + mid) / 2 < _center(tokens[-2]) < (mid + unit) / 2
            and abs(_center(tokens[-1]) - unit) < (unit - mid) / 2
        )
    if not all(k in columns for k in ("MIN", "MAX", "UNIT")) or "RANGE" in columns:
        return False
    left, right = [_center(columns[k]) for k in ("MIN", "MAX")]
    low, high, value_unit = [_center(box) for box in tokens[-3:]]
    return (
        guard < left < right < unit
        and (not row["guard"] or (symbol < _center(tokens[3]) < left))
        and abs(low - left) < (right - left) / 2
        and abs(high - right) < min(right - left, unit - right) / 2
        and abs(value_unit - unit) < (unit - right) / 2
    )


def vcc_table(page, height):
    """Do not inherit a section through notes, unknown headings or missing columns."""
    from .documents import candidates

    result = dict(rows=[], order=[], operating_max_v=None, status="no_anchors")
    count = page.count_chars()
    if not 0 < count <= 100000:
        return result
    text = page.get_text_range(force_this=True)
    if len(text) != count:
        return result
    rows = result["rows"]
    title = None
    incomplete = False
    for line in re.finditer(r"[^\r\n]+", text):
        s = line[0].strip()
        if not s:
            continue
        if len(s) > 512:
            incomplete |= bool(SUPPLY.search(s))
            title = None
            continue
        offset = line.start() + line[0].index(s)
        if TITLE.fullmatch(s):
            title = s
            header = _box(page, height, offset, s)
            columns = {}
            continue
        if title and not COLUMNS.sub("", s):
            for token in re.finditer(r"\S+", s):
                name = token[0].upper()
                box = _box(page, height, offset + token.start(), token[0])
                if name in columns or box[1] <= header[3]:
                    title = None
                    break
                columns[name] = box
            continue
        if not SUPPLY.match(s):
            incomplete |= bool(SUPPLY.search(s))
            title = None
            continue
        parsed = candidates(title + "\n" + s) if title else []
        if len(parsed) != 1 or "SYMBOL" not in columns or "UNIT" not in columns:
            incomplete = True
            continue
        row = parsed[0]
        box = _box(page, height, offset, s)
        tokens = [
            _box(page, height, offset + m.start(), m[0]) for m in re.finditer(r"\S+", s)
        ]
        if (
            max(b[3] for b in columns.values()) >= box[1]
            or not _aligned(row, tokens, columns)
            or not math.isfinite(row["low"])
            or not row["low"] <= row["high"] < float("inf")
        ):
            incomplete = True
            continue
        # Retain the exact printed token before mV conversion or float formatting.
        row.update(
            max_box=tokens[-2], max_text=s.split()[-2], printed_unit=s.split()[-1]
        )
        rows.append(
            dict(row, header=title, header_box=header, box=box, columns=columns.copy())
        )
        title = None

    if not rows and not incomplete:
        return result
    case = dict(rows=rows, boxes=[row["box"] for row in rows])
    result["order"] = table.align_cells(case)
    maximum = table.inherit_headers(case)
    rows.sort(key=lambda r: (r["box"][1], r["box"][0]))
    if incomplete:
        result["status"] = "unbound_row"
    elif maximum is None:
        result["status"] = "no_unique_operating_row"
    elif not next(r["guard"] for r in rows if r["kind"] == "operating"):
        result["status"] = "missing_guard"
    else:
        result.update(status="candidate", operating_max_v=maximum)
    return result
