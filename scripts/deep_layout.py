"""Exhaustive page sweep. Cases hand-checked on the identified target pages."""

import json
from contextlib import closing

import pypdfium2 as pdf

from buildset.documents import page_region
from buildset.supply import supply_range
from scripts.deep_inputs import source

pages = {
    "bosch": (8, "1.71", "3.6"),
    "st": (12, "1.71", "3.6"),
    "adi": (4, "2.0", "3.6"),
    "micro": (3, "2.7", "5.5"),
    "sht": (6, "2.15", "5.5"),
    "lis2": (12, "1.71", "3.6"),
    "ad375": (3, "2.0", "3.6"),
    "bmp": (7, "1.71", "3.6"),
    "tmp117": (5, None, None),
}


def sweep():
    for k, (page, lo, hi) in pages.items():
        b = source(k + ".pdf").read_bytes()
        with closing(pdf.PdfDocument(b)) as doc:
            count = len(doc)
        before = []
        after = []
        for n in range(1, count + 1):
            for extended, out in [(False, before), (True, after)]:
                result = supply_range(b, n, extended=extended)
                if result["status"] == "candidate" or result.get("alternatives"):
                    out.append(dict(result, page=n))
        yield dict(
            doc=k,
            pages=count,
            page=page,
            gold=[lo, hi] if lo else "review",
            original=page_region(b, page, tables=True)["vcc_table"]["status"],
            first=before,
            second=after,
        )


if __name__ == "__main__":
    print(json.dumps(list(sweep()), indent=2, ensure_ascii=False))
