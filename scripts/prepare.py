from contextlib import closing

"""Rebuild scope-limited facts from pinned upstream sources. Run from repo root."""
import json, re, sys, hashlib, urllib.request, urllib.parse, os, datetime
from pathlib import Path
from xml.etree.ElementTree import fromstring
from buildset.adapters import native, bom, forms, at
from buildset.documents import page_region, candidates

dir = Path(os.getenv("RAW", "raw"))
manifest = json.loads(Path("data/sources.json").read_text())


def raw(k):
    f = dir / k
    if not f.exists() and "--fetch" in sys.argv:
        dir.mkdir(exist_ok=True)
        url = urllib.parse.quote(manifest[k]["url"], safe=":/%?=&")
        import time

        print("fetch", k, flush=True)
        for attempt in range(3):
            try:
                request = urllib.request.Request(
                    url, headers={"User-Agent": "BuildSet-SourceVerifier/1.0"}
                )
                with urllib.request.urlopen(request, timeout=90) as response:
                    b = response.read()
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(2**attempt)
        if hashlib.sha256(b).hexdigest() != manifest[k]["sha256"]:
            raise ValueError("source changed " + k)
        f.write_bytes(b)
    b = f.read_bytes()
    if hashlib.sha256(b).hexdigest() != manifest[k]["sha256"]:
        raise ValueError("digest mismatch " + k)
    return b


def txt(k):
    return raw(k).decode("utf-8-sig")


def obj(key, refs):
    return {p["ref"]: p for p in native(txt(key), "pcb", refs)["objects"]}


def region(k, n, q):
    r = page_region(raw(k), n, q)
    return dict(doc=k, page=n, boxes=r["boxes"], rows=candidates(r["text"]))


def eagle(k, ref):
    line, xml = next(
        (i, s)
        for i, s in enumerate(txt(k).splitlines(), 1)
        if s.startswith('<part name="' + ref + '"')
    )
    return dict(doc=k, line=line, ref=ref, value=fromstring(xml).get("value"))


def pdfrow(k, n, ref):
    r = page_region(raw(k), n, ref)
    import pypdfium2 as pdf

    with closing(pdf.PdfDocument(raw(k))) as d:
        t = d[n - 1].get_textpage()
        x, y, a, b = r["boxes"][0]
        h = r["size"][1]
        s = t.get_text_bounded(0, h - b - 1, r["size"][0], h - y + 1)
        return dict(doc=k, page=n, box=r["boxes"][0], row=" ".join(s.split()))


def supply_annotation(sheet, rail):
    import math

    objects = list(forms(sheet, {"global_label", "text"}))
    labels = [
        o
        for o in objects
        if o[0] == "global_label" and o[1] == rail and o.value("shape") == "output"
    ]
    nearby = []
    for t in objects:
        if t[0] != "text":
            continue
        match = re.fullmatch(r"(\d+(?:\.\d+)?)V/[\d.]+A", t[1])
        if match:
            for l in labels:
                distance = math.dist(at(t)[:2], at(l)[:2])
                if distance < 6:
                    nearby.append(
                        dict(
                            nominal=float(match[1]),
                            annotation=t.line,
                            label=l.line,
                            distance=round(distance, 3),
                        )
                    )
    if len(nearby) != 1:
        raise ValueError("ambiguous supply annotation")
    return nearby[0]


def run():
    for k in manifest:
        raw(k)
    refs = ["U5", "R26", "R27", "UEXT1", "U6", "R5"]
    p = obj("gateAkicad_pcb", refs)
    s = native(txt("gateAkicad_sch"), "sch")
    # Human-reviewed single-board scope. Keep all alternatives for exercise 04.
    symbols = {v["uuid"]: v for v in s["objects"]}
    parts = {
        ref: dict(board=p[ref], symbol=symbols[p[ref]["path"].strip("/")])
        for ref in refs
    }
    ti = region("g3", 17, "higher than")
    wb = region("z1", 58, "Supply Voltage")
    pins = obj("z2", ["U2", "U3", "U4", "U5"])
    (current,) = {x["mpn"] for x in pins.values()}
    (previous,) = {
        a
        for a, b in re.findall(
            r'^-.*"MPN" "([^"]+)".*\n\+.*"MPN" "([^"]+)"', txt("z8"), re.M
        )
        if b == current
    }
    note = txt("gateAtxt")
    date = datetime.datetime.strptime(
        re.search("before (\\w+ \\d+)st (\\d{4})", note).expand(r"\1 \2"), "%B %d %Y"
    ).date()
    change = re.search(r"Increasing (\w+) to ([0-9.]+) ohm", note)
    pairs = json.loads(Path("data/production.json").read_text())
    origins = {
        pair[role]: pair["origin"] for pair in pairs for role in ("bom", "placement")
    }
    if len(origins) != 2 * len(pairs):
        raise ValueError("duplicate production document")
    values = {k: bom(txt(k)) for k in origins}
    facts = dict(
        sources=manifest,
        device_rules=json.loads(Path("data/device_rules.json").read_text()),
        root=s["root"],
        parts=parts,
        project="GateMateA1-EVB_Rev_A",
        # Review scope and explicit interpretation of function/rail are inputs, not labels.
        scope=dict(
            driver="U5",
            connector="UEXT1",
            rail="+3V3",
            pulls=["R26", "R27"],
            filter="R5",
            sibling="U6",
            device="TXB0108",
            source=ti,
        ),
        voltage=dict(
            pins=pins,
            source=wb,
            mpn=current,
            rail="VCC3V3",
            **supply_annotation(txt("z7"), "VCC3V3"),
            previous=previous,
        ),
        shipping=dict(
            before=date.isoformat(),
            fix=float(change[2]),
            target=change[1],
            B=bom(txt("gateBcsv"))[change[1]],
            C=obj("gateCkicad_pcb", [change[1]])[change[1]],
        ),
        revision=[obj(k, ["C26"])["C26"] for k in ["gg2pcb", "gfixpcb"]],
        identity=[
            eagle("flLibelle", "R18"),
            eagle("flLibelle_SmallBoard", "R4"),
            dict(board="flLibelle_SmallBoard", **bom(txt("flLibelle_BOM"))["R4"]),
        ],
        variants=[pdfrow(k, n, "R45") for k, n in [("a16bom1", 2), ("a16bom2", 1)]],
        outputs=values,
        origins=origins,
        production_pairs=pairs,
    )
    Path("web/facts.json").write_text(
        json.dumps(facts, ensure_ascii=False, indent=1) + "\n"
    )
    print(
        "Extracted",
        len(parts),
        "linked locations,",
        len(pins),
        "supplies,",
        len(values),
        "production files",
    )


if __name__ == "__main__":
    run()
