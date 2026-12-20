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
        result = list(rows(_lines(tokens), w, h))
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
        crops = []
        if ocr:
            for r in result:
                x, y, a, b = r["box"]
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
                    crops.append(f.getvalue())
    for r, blob in zip(result, crops):
        r["ocr"] = read(blob)
        r["reading"] = "match" if r["ocr"] == r["high"] else "review"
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
