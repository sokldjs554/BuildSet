"""Supply evidence from explicit table headers. Never promote a candidate into approval."""

import io, re, subprocess
from contextlib import closing
import pypdfium2 as pdf
from .documents import LOCK
from .supply import _box, _center, _lines, _union

TITLE = re.compile(
    r"^(?:[0-9.]+ )?(?:Recommended Operating Conditions?|Electrical Specifications(?: \(continued\))?)$",
    re.I,
)
LABEL = re.compile(
    r"^(?:VCC[A-Z]? Supply voltage(?:\(\d+\)| [A-Z])?|Power supply \(VDD to GND\)|(?:Operating|Supply) Voltage VDD) ",
    re.I,
)
NUMBER = re.compile(r"\d+(?:\.\d+)?")


def rows(lines, w, h):
    title = cols = None
    prev = []
    for line in lines:
        text = " ".join(x for x, _ in line)
        if TITLE.fullmatch(text):
            title = text
            cols = None
        elif re.search(
            r"absolute maximum|limiting values|^\d+(?:\.\d+)* [A-Z]|^table \d+\.",
            text,
            re.I,
        ):
            title = cols = None
        fields = {k.lower().rstrip("."): v for k, v in line}
        if "min" in fields and "max" in fields:
            cols = None
            unit = fields.get("unit") or fields.get("units")
            if (
                title
                and unit
                and len({k.lower().rstrip(".") for k, v in line}) == len(line)
            ):
                xs = list(map(_center, [fields["min"], fields["max"], unit]))
                if xs[0] < xs[1] < xs[2]:
                    cols = (xs, unit[1], text)
        if (
            re.match(r"^VCC([A-Z]) Supply voltage ([A-Z]) ", text)
            and text[3] != text.split()[3]
        ):
            continue
        if cols and LABEL.match(text) and 0 < line[0][1][1] - cols[1] < 160:
            merged = bool(
                prev
                and prev[0][0] == "Operating"
                and re.fullmatch("VCC Supply voltage V", text, re.I)
                and 0 < line[0][1][1] - prev[0][1][1] < 10
                and prev[0][1][1] > cols[1]
            )
            span = prev + line if merged else line
            xs = cols[0]
            cells = [
                [
                    (s, b)
                    for s, b in span
                    if abs(_center(b) - x)
                    < min(26, (xs[2] - xs[1]) / 2, (xs[1] - xs[0]) / 2)
                ]
                for x in xs
            ]
            if all(len(c) == 1 for c in cells):
                (lo, lb), (hi, hb), (unit, _) = [c[0] for c in cells]
                if not (
                    merged
                    or re.fullmatch(
                        r"(?:\d+(?:\.\d+)? )(?:[—–-] |\d+(?:\.\d+)? )?\d+(?:\.\d+)? V",
                        LABEL.sub("", text),
                    )
                ):
                    continue
                if (
                    NUMBER.fullmatch(lo)
                    and NUMBER.fullmatch(hi)
                    and 0 < float(lo) < float(hi)
                    and unit == "V"
                ):
                    yield dict(
                        section=title,
                        header=cols[2],
                        quote=" ".join(t for t, b in span),
                        condition="Operating" if merged else "check_notes",
                        low=lo,
                        high=hi,
                        unit=unit,
                        box=hb,
                        low_box=lb,
                        row=_union([b for s, b in span], w, h, 1),
                    )
        prev = line


def extra_rows(lines, w, h):
    """Review-only evidence. Track shared units and multi-column part families explicitly."""
    title = header = None

    def quote(line):
        return " ".join(t for t, b in line)

    for i, line in enumerate(lines):
        s = quote(line)
        if re.fullmatch(
            r"(?:(?:Table )?[0-9.]+ )?(?:Electrical (?:characteristics|specifications)(?: \(continued\))?|(?:Recommended )?Operating Conditions?(?:\(\d+\)| [A-Z0-9_-]*\d[A-Z0-9_-]*)?|Specifications)",
            s,
            re.I,
        ):
            title = s
            header = None
            continue
        if re.search(
            r"absolute maximum|limiting values|storage ratings|^\d+(?:\.\d+)+ [A-Za-z]",
            s,
            re.I,
        ) and (
            line[0][1][0] < 0.3 * w
            or re.search(r"absolute maximum|limiting values|storage ratings", s, re.I)
        ):
            header = title = None
            continue

        def boxes(key):
            return [b for k, b in line if k.lower().strip(".") == key]

        if boxes("min") and boxes("max"):
            header = None
            units = boxes("unit") + boxes("units")
            low, high = boxes("min"), boxes("max")
            family = ""
            if (
                len(low) == 2
                and not units
                and i >= 2
                and quote(lines[i - 1]).upper() == "UNIT"
            ):
                units = [lines[i - 1][0][1]]
                family = quote(lines[i - 2])
                if not re.fullmatch(r"[\w.-]+ [\w.-]+", family):
                    continue
            if len(low) != len(high) or len(low) not in (1, 2) or len(units) != 1:
                continue
            if not title and not re.match("PARAMETER TEST CONDITIONS ", s, re.I):
                continue
            coords = [(_center(a), _center(b)) for a, b in zip(low, high)]
            if any(x >= y or y >= _center(units[0]) for x, y in coords):
                continue
            header = (coords, _center(units[0]), line[0][1][1], s, family)
            continue
        if not header:
            continue
        coords, ux, hy, head, family = header
        y = line[0][1][1]
        if not 0 < y - hy < 590:
            continue
        near = [
            row for row in lines[max(0, i - 1) : i + 2] if abs(row[0][1][1] - y) < 10
        ]
        # Only the paired analog supply and ground rows may share this unit.
        if s.startswith("AVDD to AVSS ") and i + 1 < len(lines):
            following = lines[i + 1]
            if 0 < following[0][1][1] - y < 15 and re.fullmatch(
                r"Analog power supply AVSS to DGND [–−-]?\d+(?:\.\d+)? 0 \d+(?:\.\d+)? V",
                quote(following),
                re.I,
            ):
                near = [line, following[:3] + following[-1:]]
        unit = [
            b for row in near for v, b in row if v == "V" and abs(_center(b) - ux) < 12
        ]
        if len(unit) != 1:
            continue
        label = re.match(
            r"^(?:VS Operating supply range|Digital core power supply DVDD to DGND|VVS Operating supply voltage|VSUPPLY Operating[0-9]*|V(?:CC[A-Z]?|DD|S|\+) (?:Analog )?Supply voltage(?:\(\d+\))?|Operating (?:voltage(?: range)?(?: VDD| \(VS\))?|supply range)|Supply voltage VDD) ",
            s,
            re.I,
        )
        if label:
            remainder = s[label.end() :]
        elif s.startswith("AVDD to AVSS ") and any(
            quote(row).lower()
            in ("unipolar analog power supply v", "analog power supply v")
            for row in near
        ):
            remainder = s[len("AVDD to AVSS ") :]
        elif s.startswith("VDD ") and any(
            quote(row).lower() == "supply voltage" for row in near
        ):
            remainder = re.sub(r"^ripple max\. \d+(?:\.\d+)? mVpp ", "", s[4:])
        elif (
            "℃" in s
            and "TA" in s
            and any(quote(row) == "VCC Supply voltage V" for row in near)
        ):
            remainder = s.rsplit("℃", 1)[-1].strip()
        else:
            continue
        if not title and not (
            s.lower().startswith("operating supply range ")
            and i > 0
            and quote(lines[i - 1]) == "POWER SUPPLY"
        ):
            continue
        vals = remainder.removesuffix(" V").split()
        if not all(NUMBER.fullmatch(t) or t in ("—", "–", "-") for t in vals):
            continue
        if len(vals) not in (2 * len(coords), 3 * len(coords)):
            continue
        context = [
            row
            for row in near
            if row is line
            or any(b is unit[0] for _, b in row)
            or quote(row).lower() == "supply voltage"
        ]
        for j, (lx, hx) in enumerate(coords):
            cells = [
                [
                    (v, b)
                    for v, b in line
                    if abs(_center(b) - x) < min(12, (hx - lx) / 3)
                    and NUMBER.fullmatch(v)
                ]
                for x in (lx, hx)
            ]
            if any(len(c) != 1 for c in cells):
                continue
            (lo, lb), (hi, hb) = [c[0] for c in cells]
            stride = len(vals) // len(coords)
            if [lo, hi] != [
                vals[j * stride],
                vals[(j + 1) * stride - 1],
            ] or not 0 < float(lo) < float(hi):
                continue
            variant = family.split()[j] if family else ""
            yield dict(
                section=title or "POWER SUPPLY · verify preceding page",
                header=head,
                quote=(variant + " " + " ".join(quote(row) for row in context)).strip(),
                condition="check_notes",
                low=lo,
                high=hi,
                unit="V",
                box=hb,
                low_box=lb,
                row=_union([b for row in context for _, b in row], w, h, 1),
            )


def raster(p, box, pad):
    x, y, a, b = box
    w, h = p.get_size()
    if not (0 < a - x < 100 and 0 < b - y < 50):
        raise ValueError("bad cell")
    with closing(
        p.render(
            scale=6,
            crop=(
                max(0, x - pad),
                max(0, h - b - pad),
                max(0, w - a - pad),
                max(0, y - pad),
            ),
        )
    ) as bm:
        f = io.BytesIO()
        bm.to_pil().save(f, format="PNG")
        return f.getvalue()


def recognize(page, box, pad=2):
    # Retry only an empty reading. Never replace a conflicting number.
    if pad == 2 and box[3] - box[1] >= 8:
        pad = 1.5
    text = read(raster(page, box, pad))
    return text if text or pad <= 1 else read(raster(page, box, 1))


def inspect(data, page, ocr=False, *, pad=2):
    with LOCK, closing(pdf.PdfDocument(data)) as doc:
        if not 1 <= page <= len(doc):
            raise ValueError("invalid page")
        p = doc[page - 1]
        w, h = p.get_size()
        t = p.get_textpage()
        if not 0 < w * h <= 2000000 or t.count_chars() > 50000:
            raise ValueError("oversize")
        text = t.get_text_range(force_this=True)
        if len(text) != t.count_chars():
            return []
        tokens = []
        indices = {}
        for m in re.finditer(r"\S+", text):
            b = _box(t, h, m.start(), m[0])
            indices[id(b)] = range(m.start(), m.end())
            tokens.append(((b[1] + b[3]) / 2, m[0], b))
        lines = list(_lines(tokens))
        result = list(rows(lines, w, h))
        seen = {tuple(r["box"]) for r in result}
        result.extend(r for r in extra_rows(lines, w, h) if tuple(r["box"]) not in seen)
        if len(result) > 12:
            raise ValueError("too many candidates")
        # Use em boxes for text highlighting, retain ink boxes for raster OCR.
        for r in result:
            chars = [t.get_charbox(i, loose=True) for i in indices[id(r["box"])]]
            r["highlight"] = _union(
                [(l, h - top, right, h - bottom) for l, bottom, right, top in chars],
                w,
                h,
                0,
            )
        if ocr:
            for r in result:
                r["ocr"] = recognize(p, r["box"], pad)
                r["low_ocr"] = recognize(p, r["low_box"], 1.5)
                r["reading"] = (
                    "match"
                    if (r["ocr"], r["low_ocr"]) == (r["high"], r["low"])
                    else "review"
                )
    return result


def read(blob):
    try:
        proc = subprocess.run(
            [
                "tesseract",
                "stdin",
                "stdout",
                "--psm",
                "7",
                "-c",
                "tessedit_char_whitelist=0123456789.",
            ],
            input=blob,
            capture_output=True,
            timeout=4,
        )
        if not proc.returncode:
            return proc.stdout.decode().strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return ""
