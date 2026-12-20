"""Offline MIN/MAX follow-up. Requires the pinned PDFs and Tesseract English data."""

import json
import re
from pathlib import Path
from hashlib import sha256

from buildset.readings import verify_max, render_cell, read_ocr, white_margin
from buildset.supply import supply_range
from scripts.deep_inputs import source


def measure():
    rows = []
    for item in json.loads(Path("reports/deep/vision.json").read_text())["runs"]:
        if not item["gold"]:
            continue
        doc, page = item["doc"], item["page"]
        payload = source(doc + ".pdf").read_bytes()
        candidate = supply_range(payload, page)
        obj = dict(
            vcc_table=dict(status="no_anchors"), supply_candidate=candidate, page=page
        )
        verify_max(payload, sha256(payload).hexdigest(), obj)
        lo, hi = item["gold"]
        low = candidate["low_readings"]
        high = candidate["readings"]
        padded = read_ocr(
            white_margin(render_cell(payload, page, candidate["low_cell"]))
        )
        row = next(
            x["text"]
            for x in item["reads"]
            if x["engine"] == "ocr" and x["region"] == "row"
        )
        rows.append(
            dict(
                doc=doc,
                page=page,
                expected=item["gold"],
                lower_token_in_row=lo
                in re.findall(r"(?<![.\w])[0-9]+(?:\.[0-9]+)?(?![.\w])", row),
                lower_with_margin=padded,
                lower=low["values"]["ocr"],
                upper=high["values"]["ocr"],
                lower_source=low["source"],
                upper_source=high["source"],
                status=candidate["status"],
            )
        )
    return rows


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
