"""Paired observations. Only page numbers, not answer boxes, are supplied."""

import json
import re
import resource
import time
from contextlib import closing
from hashlib import sha256

import pypdfium2 as pdf
import torch

from buildset.datasheet import _box
from buildset.documents import page_region
from buildset.readings import read_ocr, read_vlm, render_cell, white_margin
from buildset.supply import supply_range
from lab.reading import reconcile_readings
from scripts.deep_inputs import source
from scripts.deep_layout import pages
from scripts.prepare import raw as pinned


def previous():
    for item in page_region(pinned("z1"), 58, tables=True)["vcc_table"]["rows"]:
        yield "z1", 58, item["kind"], item["max_box"], item["max_text"]
    with closing(pdf.PdfDocument(pinned("g3"))) as doc:
        page = doc[16]
        t = page.get_textpage()
        text = t.get_text_range(force_this=True)
        [match] = list(re.finditer(r"higher than\s+([0-9]+(?:\.[0-9]+)?)\s*kΩ", text))
        yield (
            "g3",
            17,
            "pullup",
            _box(t, page.get_height(), match.start(1), match[1]),
            match[1],
        )


def replay():
    gold = {"absolute": "2.5", "operating": "1.95", "pullup": "50"}
    for doc, n, field, box, printed in previous():
        x, y, r, b = box
        for pad, border in ((3, False), (0.5, False), (0.5, True)):
            crop = [x - pad, y - pad, r + pad, b + pad]
            png = render_cell(pinned(doc), n, crop)
            if border:
                png = white_margin(png)
            vals = dict(native=printed, ocr=read_ocr(png), vlm=read_vlm(png))
            yield dict(
                doc=doc,
                page=n,
                field=field,
                pad=pad,
                border=border,
                crop=crop,
                gold=gold[field],
                readings=vals,
                decision=reconcile_readings(vals),
            )


def measure():
    torch.set_num_threads(3)
    runs = []
    for name, (page, lo, hi) in pages.items():
        if hi is None:
            continue
        payload = source(name + ".pdf").read_bytes()
        for n in [page, 1] + {"st": [15], "sht": [7]}.get(name, []):
            old = page_region(payload, n, tables=True)["vcc_table"]
            t = time.perf_counter()
            obs = supply_range(payload, n)
            row = dict(
                doc=name,
                page=n,
                gold=[lo, hi] if n == page else None,
                base=old["status"],
                layout=obs,
                layout_ms=round((time.perf_counter() - t) * 1000, 1),
                reads=[],
            )
            runs.append(row)
            if n != page or obs["status"] != "candidate":
                continue
            for region in ["row", "cell"]:
                png = render_cell(payload, n, obs[region])
                for engine, read in [("ocr", read_ocr), ("vlm", read_vlm)]:
                    t = time.perf_counter()
                    kw = (
                        {
                            "prompt": "Return only the maximum operating supply voltage in volts, as a number."
                        }
                        if region == "row" and engine == "vlm"
                        else {}
                    )
                    raw = read(png, **kw)
                    value = raw.strip()
                    if region == "row" and engine == "ocr":
                        hits = re.findall(r"(?<![.\w])([0-9]+(?:\.[0-9]+)?)\s*V\b", raw)
                        value = hits[0] if len(hits) == 1 else None
                    row["reads"].append(
                        dict(
                            region=region,
                            engine=engine,
                            png=sha256(png).hexdigest(),
                            text=raw,
                            value=value,
                            exact=value == hi,
                            ms=round((time.perf_counter() - t) * 1000, 1),
                        )
                    )
            # Score a less brittle unit delimiter without modifying digits or decimal points.
            tail = re.search(
                r"(?<![.\w])([0-9]+(?:\.[0-9]+)?)[ |}]*Vv?\s*$", row["reads"][0]["text"]
            )
            row["ocr_postprocessed"] = tail[1] if tail else None
            row["decision"] = reconcile_readings(
                dict(
                    native=obs["high"],
                    **{
                        x["engine"]: x["value"]
                        for x in row["reads"]
                        if x["region"] == "cell"
                    },
                )
            )
    return dict(
        replay=list(replay()),
        threads=torch.get_num_threads(),
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        runs=runs,
    )


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
