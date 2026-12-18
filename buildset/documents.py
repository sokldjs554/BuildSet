from contextlib import closing

"""PDF text geometry, raster OCR and conservative extraction of candidate limits."""
import re, subprocess, threading
import pypdfium2 as pdf

LOCK = threading.Lock()


def page_region(payload, number, query="", ocr=False, crop=None, *, tables=False):
    # PDFium coordinates are in points from bottom left. UI bboxes use top left.
    with LOCK, closing(pdf.PdfDocument(payload)) as d:
        if not 1 <= number <= len(d):
            raise ValueError("page outside document")
        p = d[number - 1]
        w, h = p.get_size()
        if w <= 0 or h <= 0 or w * h > 2_000_000:
            raise ValueError("page size exceeds policy")
        t = p.get_textpage()
        text = t.get_text_bounded().replace("\r", "")
        out = dict(page=number, size=[w, h], text=text, boxes=[])
        if tables:
            from .datasheet import vcc_table

            out["vcc_table"] = vcc_table(t, h)
        if query:
            search = t.search(query)
            while (hit := search.get_next()) is not None:
                a, n = hit
                boxes = [t.get_charbox(i) for i in range(a, a + n)]
                out["boxes"].append(
                    [
                        min(x[0] for x in boxes),
                        h - max(x[3] for x in boxes),
                        max(x[2] for x in boxes),
                        h - min(x[1] for x in boxes),
                    ]
                )
        if ocr:
            image = p.render(scale=3).to_pil().copy()
            if crop:
                x, y, r, b = crop
                if not 0 <= x < r <= w or not 0 <= y < b <= h:
                    raise ValueError("invalid region")
                image = image.crop(tuple(round(v * 3) for v in crop))
    if ocr:
        from io import BytesIO

        buf = BytesIO()
        image.save(buf, format="PNG")
        out["ocr"] = subprocess.run(
            ["tesseract", "stdin", "stdout", "--psm", "6" if crop else "3"],
            input=buf.getvalue(),
            capture_output=True,
            timeout=35,
            check=True,
        ).stdout.decode()
    return out


def candidates(text):
    normalized = text.replace("–", "-").replace("−", "-")
    rows = []
    for m in re.finditer(
        r"higher\s+than\s+(\d+(?:\.\d+)?)\s*([kM]?)(Ω|ohms?)", normalized
    ):
        rows.append(
            dict(
                kind="minimum",
                op=">",
                limit=float(m[1]) * {"k": 1000, "M": 1e6, "": 1}[m[2]],
                unit="Ω",
                quote=m[0],
            )
        )
    section = None
    for line in normalized.splitlines():
        if re.search(r"Absolute Maximum", line, re.I):
            section = "absolute"
        if re.search("Operating Ranges|Recommended Operating Conditions", line, re.I):
            section = "operating"
        m = re.search(
            r"Supply Voltage(?:\(\d+\))?\s+(\w+)\s+(.*?)(-?\d+(?:\.\d+)?)\s+(?:to\s+)?(-?\d+(?:\.\d+)?)\s+(m?V)\s*$",
            line,
        )
        if m and section:
            scale = 0.001 if m[5] == "mV" else 1
            rows.append(
                dict(
                    kind=section,
                    signal=m[1],
                    guard=m[2].strip(),
                    low=float(m[3]) * scale,
                    high=float(m[4]) * scale,
                    unit="V",
                    quote=line,
                )
            )
    return rows
