"""Read only the pinned public samples. Never export price or customer fields."""

import hashlib, json, sys, urllib.request
from pathlib import Path
from buildset.supplier import compare
from xml.etree import ElementTree as ET
from zipfile import ZipFile


def read_sheet(p):
    with ZipFile(p) as z:
        strings = [
            "".join(x.itertext()) for x in ET.fromstring(z.read("xl/sharedStrings.xml"))
        ]
        for row in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).findall(
            ".//{*}row"
        ):
            data = {}
            for c in row.findall("{*}c"):
                value = c.findtext("{*}v", "")
                if value and c.get("t") == "s":
                    value = strings[int(value)]
                data[c.get("r").rstrip("0123456789")] = value
            yield int(row.get("r")), data


def inputs(fetch=False):
    import xlrd

    root = Path("raw/field")
    for name, src in json.loads(Path("data/field-production.json").read_text()).items():
        path = root / name
        if fetch and not path.exists():
            root.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(src["url"], timeout=45) as response:
                blob = response.read()
            if hashlib.sha256(blob).hexdigest() != src["sha256"]:
                raise ValueError(name)
            path.write_bytes(blob)
        if hashlib.sha256(path.read_bytes()).hexdigest() != src["sha256"]:
            raise ValueError(name)
    bom = [
        dict(
            line=i,
            refs=[v.strip() for v in r["D"].split(",")],
            mpn=r.get("G", ""),
            package=r["E"],
        )
        for i, r in read_sheet(root / "original.xlsx")
        if i > 1 and r.get("D")
    ]
    pos = [
        dict(line=i, ref=r["A"], mpn=r["B"], package=r["C"])
        for i, r in read_sheet(root / "placement.xlsx")
        if i > 1 and r.get("A")
    ]
    book = xlrd.open_workbook(root / "feedback.xls", on_demand=True)
    try:
        sh = book.sheet_by_index(0)
        feedback = [
            dict(
                line=i + 1,
                ref=sh.cell_value(i, 1),
                mpn=sh.cell_value(i, 4),
                package=sh.cell_value(i, 7),
                note=str(sh.cell_value(i, 11)),
            )
            for i in range(2, sh.nrows)
            if sh.cell_value(i, 1)
        ]
        return bom, pos, feedback
    finally:
        book.release_resources()


if __name__ == "__main__":
    b, p, f = inputs("--fetch" in sys.argv)
    print(
        json.dumps(
            dict(
                bom_groups=len(b),
                placements=len(p),
                quote_groups=len(f),
                **compare(b, p, f),
            ),
            ensure_ascii=False,
            indent=1,
        )
    )
